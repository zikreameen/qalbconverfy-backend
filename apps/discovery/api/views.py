"""Feed, explore, hashtag and search endpoints."""

from __future__ import annotations

from typing import cast

import structlog
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.common.pagination import DefaultCursorPagination
from apps.common.throttling import TrustedProxyScopedRateThrottle
from apps.content.api.serializers import ContentPublicSerializer
from apps.discovery import selectors, services
from apps.mehfils.models import Mehfil
from apps.mehfils.selectors import mehfil_for_owner
from apps.social.api.serializers import MehfilSummarySerializer

logger = structlog.get_logger(__name__)


def current_user(request: Request) -> User:
    return cast(User, request.user)


def viewer_mehfil(request: Request) -> Mehfil | None:
    user = getattr(request, "user", None)
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    return mehfil_for_owner(current_user(request))


class FollowingFeedView(generics.ListAPIView):
    """GET /api/v1/feed/following — newest first, cursor paginated.

    The first page is cached in Redis for ``FEED_CACHE_SECONDS`` and dropped
    when the viewer publishes, so a creator sees their own post immediately.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = ContentPublicSerializer
    pagination_class = DefaultCursorPagination

    @extend_schema(
        parameters=[OpenApiParameter("cursor", OpenApiTypes.STR, OpenApiParameter.QUERY)],
        responses=ContentPublicSerializer(many=True),
    )
    def get(self, request: Request, *args, **kwargs) -> Response:
        viewer = viewer_mehfil(request)
        if viewer is None:
            raise NotFound("You do not have a Mehfil yet.")
        return super().get(request, *args, **kwargs)

    def list(self, request: Request, *args, **kwargs) -> Response:
        viewer = viewer_mehfil(request)
        assert viewer is not None
        is_first_page = not request.query_params.get("cursor")

        if is_first_page:
            cached = services.cache_get_feed(viewer)
            if cached is not None:
                return Response(cached)

        response = super().list(request, *args, **kwargs)
        if is_first_page and response.status_code == 200:
            services.cache_set_feed(viewer, response.data)
        return response

    def get_queryset(self):
        viewer = viewer_mehfil(self.request)
        if viewer is None:
            from apps.content.models import Content

            return Content.objects.none()
        return services.following_feed_queryset(viewer)


class ExploreView(APIView):
    """GET /api/v1/feed/explore — trending, score-ordered."""

    permission_classes = [AllowAny]
    throttle_classes = [TrustedProxyScopedRateThrottle]
    throttle_scope = "public_read"

    @extend_schema(
        parameters=[OpenApiParameter("limit", OpenApiTypes.INT, OpenApiParameter.QUERY)],
        responses=ContentPublicSerializer(many=True),
    )
    def get(self, request: Request) -> Response:
        try:
            limit = min(max(int(request.query_params.get("limit", 20)), 1), 50)
        except ValueError:
            limit = 20
        items = services.explore_queryset(viewer_mehfil(request), limit=limit)
        return Response({"results": ContentPublicSerializer(items, many=True).data})


class HashtagContentView(generics.ListAPIView):
    """GET /api/v1/hashtags/{key}/content"""

    permission_classes = [AllowAny]
    serializer_class = ContentPublicSerializer
    pagination_class = DefaultCursorPagination
    throttle_classes = [TrustedProxyScopedRateThrottle]
    throttle_scope = "public_read"

    @extend_schema(responses=ContentPublicSerializer(many=True))
    def get(self, request: Request, *args, **kwargs) -> Response:
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        key = services.normalise_hashtag(self.kwargs["key"])
        if not key:
            from apps.content.models import Content

            return Content.objects.none()
        return services.hashtag_feed(key, viewer_mehfil(self.request))


class SearchView(APIView):
    """GET /api/v1/search?q=&type=content|mehfils|all"""

    permission_classes = [AllowAny]
    throttle_classes = [TrustedProxyScopedRateThrottle]
    throttle_scope = "public_read"

    @extend_schema(
        parameters=[
            OpenApiParameter("q", OpenApiTypes.STR, OpenApiParameter.QUERY, required=True),
            OpenApiParameter("type", OpenApiTypes.STR, OpenApiParameter.QUERY),
            OpenApiParameter("limit", OpenApiTypes.INT, OpenApiParameter.QUERY),
        ],
        responses=OpenApiTypes.OBJECT,
    )
    def get(self, request: Request) -> Response:
        query = (request.query_params.get("q") or "").strip()
        scope = (request.query_params.get("type") or "all").lower()
        try:
            limit = min(max(int(request.query_params.get("limit", 20)), 1), 50)
        except ValueError:
            limit = 20

        if len(query) < 2:
            return Response(
                {"content": [], "mehfils": [], "detail": "Search needs at least 2 characters."}
            )

        viewer = viewer_mehfil(request)
        payload: dict = {"query": query, "content": [], "mehfils": []}
        if scope in {"content", "all"}:
            payload["content"] = ContentPublicSerializer(
                services.search_content(query, viewer, limit=limit), many=True
            ).data
        if scope in {"mehfils", "all"}:
            payload["mehfils"] = MehfilSummarySerializer(
                services.search_mehfils(query, viewer, limit=limit), many=True
            ).data
        return Response(payload)


__all__ = ["selectors"]
