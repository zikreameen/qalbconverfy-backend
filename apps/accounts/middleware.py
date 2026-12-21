"""Rate limiting for the allauth (non-DRF) authentication endpoints and
session bookkeeping for the device list.
"""

from __future__ import annotations

import json
import re
from datetime import timedelta

import structlog
from django.conf import settings
from django.http import HttpRequest, JsonResponse
from django.utils import timezone

from apps.accounts import throttling
from apps.accounts.models import LoginSession
from apps.accounts.utils import client_ip
from apps.common.errors import error_payload

logger = structlog.get_logger(__name__)

ALLAUTH_PREFIX = "/_allauth/"
TOUCH_INTERVAL_SECONDS = 60

# (HTTP method, path suffix, scope). First match wins.
_RULES: tuple[tuple[str, re.Pattern[str], str], ...] = (
    ("POST", re.compile(r"/auth/login$"), "login"),
    ("POST", re.compile(r"/auth/signup$"), "signup"),
    ("POST", re.compile(r"/auth/password/request$"), "password_reset"),
    ("POST", re.compile(r"/auth/password/reset$"), "password_reset"),
    ("POST", re.compile(r"/auth/email/verify$"), "email_verify"),
    ("PUT", re.compile(r"/auth/email/verify$"), "email_verify"),
    ("POST", re.compile(r"/auth/code/request$"), "otp_send"),
    ("POST", re.compile(r"/auth/code/confirm$"), "login_code_verify"),
    ("POST", re.compile(r"/auth/2fa/authenticate$"), "login_code_verify"),
    ("POST", re.compile(r"/auth/provider/(redirect|token|signup)$"), "social_login"),
    ("POST", re.compile(r"/auth/webauthn/login$"), "login"),
    ("PUT", re.compile(r"/auth/(email/verify|code)/resend$"), "otp_send"),
    ("POST", re.compile(r"/auth/(email/verify|code)/resend$"), "otp_send"),
)

_EMAIL_KEYS = ("email", "login")


def resolve_scope(method: str, path: str) -> str | None:
    if not path.startswith(ALLAUTH_PREFIX):
        return None
    for rule_method, pattern, scope in _RULES:
        if method == rule_method and pattern.search(path):
            return scope
    return None


def _extract_email(request: HttpRequest) -> str:
    """Best-effort account identifier from a JSON or form body.

    Reading the body here is safe for these endpoints (small JSON payloads) and
    Django caches it, so the view still sees it.
    """
    try:
        if request.content_type == "application/json":
            payload = json.loads(request.body or b"{}")
            if isinstance(payload, dict):
                for key in _EMAIL_KEYS:
                    value = payload.get(key)
                    if isinstance(value, str) and value:
                        return value
        for key in _EMAIL_KEYS:
            value = request.POST.get(key)
            if value:
                return value
    except (ValueError, UnicodeDecodeError):
        return ""
    return ""


class AuthRateLimitMiddleware:
    """429 with the uniform error envelope once a limit is exceeded."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> JsonResponse | object:
        scope = resolve_scope(request.method or "", request.path)
        if scope is None:
            return self.get_response(request)

        ip = client_ip(request) or "unknown"
        if ip in settings.AUTH_RATE_LIMIT_EXEMPT_IPS:
            return self.get_response(request)

        limits = throttling.configured_limits(scope)
        checks: list[tuple[str, str, throttling.Limit]] = []
        if "ip" in limits:
            checks.append(("ip", ip, limits["ip"]))
        if "account" in limits:
            email = _extract_email(request)
            if email:
                checks.append(("account", throttling.account_identifier(email), limits["account"]))

        worst_retry = 0
        for dimension, identifier, limit in checks:
            result = throttling.consume(scope, dimension, identifier, limit)
            if not result.allowed:
                worst_retry = max(worst_retry, result.retry_after)
                logger.warning(
                    "auth.rate_limited",
                    scope=scope,
                    dimension=dimension,
                    identifier=identifier if dimension == "ip" else "hashed",
                    limit=limit.max_requests,
                    window_seconds=limit.window_seconds,
                )

        if worst_retry:
            response = JsonResponse(
                error_payload(
                    "rate_limited",
                    "Too many attempts. Please wait and try again.",
                    details={"retry_after": worst_retry},
                    request=request,
                ),
                status=429,
            )
            response["Retry-After"] = str(worst_retry)
            response["Cache-Control"] = "no-store"
            return response
        return self.get_response(request)


class LoginSessionTouchMiddleware:
    """Keep ``LoginSession.last_seen`` fresh with one UPDATE per minute."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> object:
        response = self.get_response(request)
        user = getattr(request, "user", None)
        if user is None or not getattr(user, "is_authenticated", False):
            return response
        if getattr(user, "pk", None) is None:
            # The account was deleted earlier in this request (underage purge).
            return response
        session_key = getattr(request.session, "session_key", None)
        if not session_key:
            return response
        cutoff = timezone.now() - timedelta(seconds=TOUCH_INTERVAL_SECONDS)
        LoginSession.objects.filter(
            session_key=session_key, user=user, revoked_at__isnull=True, last_seen__lt=cutoff
        ).update(last_seen=timezone.now())
        return response
