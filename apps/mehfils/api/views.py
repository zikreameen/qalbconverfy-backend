"""Mehfil API: owner endpoints and cached public lookups."""

from __future__ import annotations

from typing import cast

import structlog
from django.conf import settings
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.common.errors import service_errors
from apps.common.idempotency import idempotent
from apps.common.public_cache import (
    cached_public_response,
    public_handle_key,
    public_id_key,
)
from apps.common.throttling import TrustedProxyScopedRateThrottle
from apps.mehfils import selectors, services
from apps.mehfils.api.serializers import (
    HandleAvailabilitySerializer,
    HandleChangeSerializer,
    MehfilCreateSerializer,
    MehfilOwnerSerializer,
    MehfilUpdateSerializer,
    SubdomainToggleSerializer,
)

logger = structlog.get_logger(__name__)


def current_user(request: Request) -> User:
    return cast(User, request.user)


def _require_mehfil(request: Request):
    mehfil = selectors.mehfil_for_owner(current_user(request))
    if mehfil is None:
        raise NotFound("You do not have a Mehfil yet.")
    return mehfil


class MehfilCreateView(APIView):
    """POST /api/v1/mehfils — create the caller's Mehfil."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=MehfilCreateSerializer,
        responses={201: MehfilOwnerSerializer, 400: OpenApiTypes.OBJECT},
        description="Create a Mehfil. Send an Idempotency-Key to make retries safe.",
    )
    @idempotent("mehfils.create")
    @service_errors
    def post(self, request: Request) -> Response:
        serializer = MehfilCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        mehfil = services.create_mehfil(
            owner=current_user(request),
            request=request,
            **serializer.validated_data,
        )
        return Response(MehfilOwnerSerializer(mehfil).data, status=status.HTTP_201_CREATED)


class MyMehfilView(APIView):
    """GET/PATCH /api/v1/mehfils/me."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request: Request) -> Response:
        mehfil = selectors.mehfil_for_owner(current_user(request))
        checks = services.owner_can_create(current_user(request))
        return Response(
            {
                "mehfil": MehfilOwnerSerializer(mehfil).data if mehfil else None,
                "can_create": all(check["ok"] for check in checks.values()),
                "checks": {
                    name: {"ok": check["ok"], "reason": check["reason"]}
                    for name, check in checks.items()
                },
            }
        )

    @extend_schema(request=MehfilUpdateSerializer, responses=MehfilOwnerSerializer)
    @service_errors
    def patch(self, request: Request) -> Response:
        mehfil = _require_mehfil(request)
        serializer = MehfilUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        mehfil = services.update_mehfil(mehfil=mehfil, **serializer.validated_data)
        return Response(MehfilOwnerSerializer(mehfil).data)


class HandleChangeView(APIView):
    """POST /api/v1/mehfils/me/handle — 2 changes per 14 days."""

    permission_classes = [IsAuthenticated]

    @extend_schema(request=HandleChangeSerializer, responses=MehfilOwnerSerializer)
    @service_errors
    def post(self, request: Request) -> Response:
        mehfil = _require_mehfil(request)
        serializer = HandleChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        mehfil = services.change_handle(
            mehfil=mehfil,
            new_handle=serializer.validated_data["handle"],
            request=request,
        )
        return Response(MehfilOwnerSerializer(mehfil).data)


class SubdomainToggleView(APIView):
    """POST /api/v1/mehfils/me/subdomain — the owner's toggle only."""

    permission_classes = [IsAuthenticated]

    @extend_schema(request=SubdomainToggleSerializer, responses=MehfilOwnerSerializer)
    @service_errors
    def post(self, request: Request) -> Response:
        mehfil = _require_mehfil(request)
        serializer = SubdomainToggleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        mehfil = services.set_subdomain_enabled(
            mehfil=mehfil, enabled=serializer.validated_data["enabled"]
        )
        return Response(MehfilOwnerSerializer(mehfil).data)


class HandleAvailabilityView(APIView):
    """GET /api/v1/mehfils/handle-availability?handle=… (public)."""

    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_classes = [TrustedProxyScopedRateThrottle]
    throttle_scope = "public_read"

    @extend_schema(
        parameters=[
            OpenApiParameter("handle", OpenApiTypes.STR, OpenApiParameter.QUERY, required=True)
        ],
        responses=HandleAvailabilitySerializer,
    )
    def get(self, request: Request) -> Response:
        raw = request.query_params.get("handle", "")
        if not raw:
            raise ValidationError({"handle": ["A handle query parameter is required."]})
        return Response(services.handle_availability(raw))


class _PublicProfileView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_classes = [TrustedProxyScopedRateThrottle]
    throttle_scope = "public_read"
    cache_seconds = 60

    def respond(self, request: Request, cache_key: str, builder) -> Response:
        return cached_public_response(
            request,
            cache_key=cache_key,
            builder=builder,
            timeout=getattr(settings, "MEHFIL_PUBLIC_CACHE_SECONDS", self.cache_seconds),
        )


class PublicByHandleView(_PublicProfileView):
    """GET /api/v1/mehfils/by-handle/{handle}

    Also serves creator subdomains: when the request host is
    ``<handle>.qalbconverfy.zeaipc.in`` the subdomain rules apply and an
    ineligible Mehfil answers ``status: "unavailable_subdomain"``.
    """

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request: Request, handle: str) -> Response:
        label = services.subdomain_label_from_host(request.get_host())
        target = label or handle
        key = services.safe_handle_key(target)
        if key is None:
            raise NotFound("Mehfil not found.")
        return self.respond(
            request,
            public_handle_key(key, subdomain=label is not None),
            lambda: services.resolve_by_handle(target, subdomain_lookup=label is not None),
        )


class PublicByMehfilIdView(_PublicProfileView):
    """GET /api/v1/mehfils/{mehfil_id}"""

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request: Request, mehfil_id: str) -> Response:
        if not mehfil_id.isdigit() or len(mehfil_id) != 15:
            raise NotFound("Mehfil not found.")
        label = services.subdomain_label_from_host(request.get_host())
        return self.respond(
            request,
            public_id_key(mehfil_id, subdomain=label is not None),
            lambda: services.resolve_by_mehfil_id(mehfil_id, subdomain_lookup=label is not None),
        )
