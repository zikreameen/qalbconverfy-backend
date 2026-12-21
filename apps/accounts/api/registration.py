"""Registration endpoints.

Why these exist: allauth's headless signup input only carries the fields listed
in ``ACCOUNT_SIGNUP_FIELDS`` (email/password), so it cannot collect a date of
birth or a consent record. QalbConverfy must refuse under-13 signups and must
record consent at the moment the account is created, so signup, email
verification and Google onboarding live here and reuse allauth's models
(``EmailAddress``) and login flow.
"""

from __future__ import annotations

import structlog
from django.conf import settings
from django.db import IntegrityError
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import Throttled, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts import services, throttling
from apps.accounts.api.serializers import (
    MeSerializer,
    OnboardingSerializer,
    ResendVerificationSerializer,
    SignupSerializer,
    VerifyEmailSerializer,
)
from apps.accounts.api.views import current_user
from apps.accounts.email import send_account_exists_email, send_verification_code_email
from apps.accounts.models import User
from apps.accounts.utils import client_ip
from apps.accounts.validators import calculate_age

logger = structlog.get_logger(__name__)

GENERIC_CODE_ERROR = "Invalid or expired code."


def enforce_rate_limit(scope: str, request: Request, *, email: str = "") -> None:
    """Apply the same Redis limits used for the allauth endpoints."""
    limits = throttling.configured_limits(scope)
    checks: list[tuple[str, str, throttling.Limit]] = []
    ip = client_ip(request) or "unknown"
    if "ip" in limits:
        checks.append(("ip", ip, limits["ip"]))
    if "account" in limits and email:
        checks.append(("account", throttling.account_identifier(email), limits["account"]))

    wait = 0
    for dimension, identifier, limit in checks:
        result = throttling.consume(scope, dimension, identifier, limit)
        if not result.allowed:
            wait = max(wait, result.retry_after)
            logger.warning("auth.rate_limited", scope=scope, dimension=dimension)
    if wait:
        raise Throttled(wait=wait)


class SignupView(APIView):
    """POST /api/v1/accounts/signup

    Always answers the same way, whether or not the address is already
    registered (no user enumeration).
    """

    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(
        request=SignupSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
        description="Create an account and send a 6-digit verification code. The "
        "response never reveals whether the address is already registered.",
    )
    def post(self, request: Request) -> Response:
        serializer = SignupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        email = data["email"]

        enforce_rate_limit("signup", request, email=email)

        existing = User.objects.filter(email=email).first()
        if existing is not None:
            if existing.anonymized_at is None:
                send_account_exists_email(user=existing)
            return Response({"status": "verification_sent"})

        try:
            user = services.create_account(
                email=email,
                password=data["password"],
                display_name=data["display_name"],
                date_of_birth=data["date_of_birth"],
                locale=data["locale"],
                request=request,
            )
        except IntegrityError:
            # Lost a race with a concurrent signup for the same address.
            return Response({"status": "verification_sent"})

        code = services.issue_email_verification_code(user=user, request=request)
        try:
            send_verification_code_email(user=user, code=code)
        except Exception:
            logger.exception("signup.email_failed", user_id=str(user.id))
        return Response(
            {
                "status": "verification_sent",
                "expires_in": settings.ACCOUNT_EMAIL_VERIFICATION_BY_CODE_TIMEOUT,
            }
        )


class VerifyEmailView(APIView):
    """POST /api/v1/accounts/verify-email {email, code}"""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(
        request=VerifyEmailSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
        description="Exchange the 6-digit code for a verified email address.",
    )
    def post(self, request: Request) -> Response:
        serializer = VerifyEmailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]
        code = serializer.validated_data["code"]

        enforce_rate_limit("email_verify", request, email=email)

        user = User.objects.filter(email=email, anonymized_at__isnull=True).first()
        if user is None:
            raise ValidationError({"code": [GENERIC_CODE_ERROR]})
        if services.has_verified_email(user):
            return Response({"status": "email_verified"})
        try:
            services.verify_email_code(user=user, code=code, request=request)
        except services.VerificationCodeError as exc:
            raise ValidationError({"code": [GENERIC_CODE_ERROR]}) from exc
        return Response({"status": "email_verified"})


class ResendVerificationView(APIView):
    """POST /api/v1/accounts/verify-email/resend {email}"""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(
        request=ResendVerificationSerializer,
        responses={200: OpenApiTypes.OBJECT},
        description="Send a new verification code. Always answers the same way.",
    )
    def post(self, request: Request) -> Response:
        serializer = ResendVerificationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]

        enforce_rate_limit("otp_send", request, email=email)

        user = User.objects.filter(email=email, anonymized_at__isnull=True).first()
        if user is not None and not services.has_verified_email(user):
            code = services.issue_email_verification_code(user=user, request=request)
            try:
                send_verification_code_email(user=user, code=code)
            except Exception:
                logger.exception("verify_email.resend_failed", user_id=str(user.id))
        return Response({"status": "verification_sent"})


class OnboardingView(APIView):
    """POST /api/v1/accounts/onboarding — completes a Google-created account."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=OnboardingSerializer,
        responses={200: MeSerializer, 403: OpenApiTypes.OBJECT},
        description="Complete a Google-created account (date of birth and consent). "
        "An under-13 date of birth deletes the account and returns 403.",
    )
    def post(self, request: Request) -> Response:
        serializer = OnboardingSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        if calculate_age(data["date_of_birth"]) < settings.MIN_AGE:
            services.purge_underage_account(user=current_user(request), request=request)
            return Response(
                {
                    "error": {
                        "code": "underage",
                        "message": (
                            f"You must be at least {settings.MIN_AGE} years old "
                            "to use QalbConverfy."
                        ),
                        "details": {},
                        "request_id": getattr(request, "request_id", None),
                    }
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        user = services.complete_onboarding(
            user=current_user(request),
            display_name=data["display_name"],
            date_of_birth=data["date_of_birth"],
            locale=data["locale"],
            request=request,
        )
        return Response(MeSerializer(user).data)
