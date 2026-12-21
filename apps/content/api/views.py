"""Content API: create, read, list, update, soft delete, publish, drafts."""

from __future__ import annotations

from typing import cast

import structlog
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.common.errors import service_errors
from apps.common.idempotency import idempotent
from apps.common.pagination import DefaultCursorPagination
from apps.common.throttling import TrustedProxyScopedRateThrottle
from apps.content import selectors, services
from apps.content.api.serializers import (
    ContentCreateSerializer,
    ContentOwnerSerializer,
    ContentPublicSerializer,
    ContentUpdateSerializer,
)
from apps.content.models import Content
from apps.mehfils.models import Mehfil
from apps.mehfils.selectors import mehfil_for_owner

logger = structlog.get_logger(__name__)


def current_user(request: Request) -> User:
    return cast(User, request.user)


def _viewer_mehfil(request: Request) -> Mehfil | None:
    user = getattr(request, "user", None)
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    return mehfil_for_owner(current_user(request))


def _own_mehfil(request: Request) -> Mehfil:
    mehfil = mehfil_for_owner(current_user(request))
    if mehfil is None:
        raise NotFound("You do not have a Mehfil yet.")
    return mehfil


def _owned_content(request: Request, content_id) -> Content:
    content = (
        Content.objects.alive()
        .select_related("mehfil")
        .filter(id=content_id, mehfil__owner=current_user(request))
        .first()
    )
    if content is None:
        raise NotFound("Content not found.")
    return content


class ContentCreateView(APIView):
    """POST /api/v1/content"""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=ContentCreateSerializer,
        responses={201: ContentOwnerSerializer, 400: OpenApiTypes.OBJECT},
        description=(
            "Create a draft. Reference media asset ids returned by "
            "POST /api/v1/uploads/sign; they must belong to you."
        ),
    )
    @idempotent("content.create")
    @service_errors
    def post(self, request: Request) -> Response:
        serializer = ContentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        mehfil = _own_mehfil(request)

        content = services.create_content(
            mehfil=mehfil,
            kind=data["kind"],
            caption=data.get("caption", ""),
            visibility=data.get("visibility", "public"),
            language=data.get("language", "en"),
            alt_text=data.get("alt_text", ""),
            location=data.get("location", ""),
            title=data.get("title", ""),
            description=data.get("description", ""),
            chapters=data.get("chapters") or None,
            poll=data.get("poll") or None,
            media_asset_ids=[str(asset_id) for asset_id in data.get("media", [])],
            scheduled_at=data.get("scheduled_at"),
            request=request,
        )
        content = Content.objects.with_relations().get(id=content.id)
        return Response(ContentOwnerSerializer(content).data, status=status.HTTP_201_CREATED)


class ContentDetailView(APIView):
    """GET /api/v1/content/{id} — public, visibility aware."""

    permission_classes = [AllowAny]
    throttle_classes = [TrustedProxyScopedRateThrottle]
    throttle_scope = "public_read"

    @extend_schema(responses=ContentPublicSerializer)
    def get(self, request: Request, content_id) -> Response:
        # The viewer's own Mehfil is resolved from the session when present.
        viewer = None
        user = getattr(request, "user", None)
        if user is not None and getattr(user, "is_authenticated", False):
            viewer = mehfil_for_owner(current_user(request))
        content = selectors.content_detail(content_id, viewer_mehfil=viewer)
        if content is None:
            raise NotFound("Content not found.")
        serializer = (
            ContentOwnerSerializer
            if viewer and content.mehfil_id == viewer.pk
            else ContentPublicSerializer
        )
        return Response(serializer(content).data)


class ContentUpdateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=ContentUpdateSerializer, responses=ContentOwnerSerializer)
    @service_errors
    def patch(self, request: Request, content_id) -> Response:
        content = _owned_content(request, content_id)
        serializer = ContentUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        content = services.update_content(content=content, **serializer.validated_data)
        content = Content.objects.with_relations().get(id=content.id)
        return Response(ContentOwnerSerializer(content).data)


class ContentDeleteView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses={204: None})
    def delete(self, request: Request, content_id) -> Response:
        content = _owned_content(request, content_id)
        services.soft_delete_content(content=content)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ContentPublishView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses=ContentOwnerSerializer)
    @service_errors
    def post(self, request: Request, content_id) -> Response:
        content = _owned_content(request, content_id)
        content = services.publish_content(content=content)
        content = Content.objects.with_relations().get(id=content.id)
        return Response(ContentOwnerSerializer(content).data)


class MehfilContentListView(generics.ListAPIView):
    """GET /api/v1/mehfils/{mehfil_id}/content — newest first."""

    permission_classes = [AllowAny]
    serializer_class = ContentPublicSerializer
    pagination_class = DefaultCursorPagination
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "public_read"

    @extend_schema(
        parameters=[OpenApiParameter("cursor", OpenApiTypes.STR, OpenApiParameter.QUERY)],
    )
    def get(self, request: Request, *args, **kwargs) -> Response:
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        mehfil = Mehfil.objects.filter(mehfil_id=self.kwargs["mehfil_id"]).first()
        if mehfil is None:
            raise NotFound("Mehfil not found.")
        viewer = None
        user = getattr(self.request, "user", None)
        if user is not None and getattr(user, "is_authenticated", False):
            viewer = mehfil_for_owner(current_user(self.request))
        return selectors.content_for_mehfil(mehfil, viewer_mehfil=viewer)


class MyDraftsView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ContentOwnerSerializer
    pagination_class = DefaultCursorPagination

    def get_queryset(self):
        mehfil = mehfil_for_owner(current_user(self.request))
        if mehfil is None:
            return Content.objects.none()
        return selectors.drafts_for(mehfil)
