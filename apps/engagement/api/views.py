"""Engagement endpoints: likes, comments, saves, reposts, views."""

from __future__ import annotations

from typing import cast

import structlog
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import NotFound, Throttled, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts import throttling
from apps.accounts.models import User
from apps.accounts.utils import client_ip, user_agent
from apps.common.errors import service_errors
from apps.common.pagination import DefaultCursorPagination
from apps.content import selectors as content_selectors
from apps.content.api.serializers import ContentPublicSerializer
from apps.content.models import Content
from apps.engagement import selectors, services
from apps.engagement.api.serializers import (
    CollectionCreateSerializer,
    CollectionSerializer,
    CommentCreateSerializer,
    CommentSerializer,
    CommentUpdateSerializer,
    LikeStateSerializer,
    RepostStateSerializer,
    SavedItemSerializer,
    SaveRequestSerializer,
    SaveStateSerializer,
    ViewStateSerializer,
)
from apps.engagement.models import Collection
from apps.mehfils.models import Mehfil
from apps.mehfils.selectors import mehfil_for_owner
from apps.social.api.serializers import MehfilSummarySerializer

logger = structlog.get_logger(__name__)

ENGAGEMENT_LIMIT = throttling.Limit(max_requests=600, window_seconds=60 * 60)


def current_user(request: Request) -> User:
    return cast(User, request.user)


def _viewer(request: Request) -> Mehfil | None:
    user = getattr(request, "user", None)
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    return mehfil_for_owner(current_user(request))


def _require_mehfil(request: Request) -> Mehfil:
    mehfil = _viewer(request)
    if mehfil is None:
        raise NotFound("You do not have a Mehfil yet.")
    return mehfil


def _visible_content(request: Request, content_id) -> Content:
    content = content_selectors.content_detail(content_id, viewer_mehfil=_viewer(request))
    if content is None:
        raise NotFound("Content not found.")
    return content


def _enforce_rate_limit(request: Request) -> None:
    result = throttling.consume(
        "engagement", "account", str(current_user(request).pk), ENGAGEMENT_LIMIT
    )
    if not result.allowed:
        raise Throttled(wait=result.retry_after)


class _ContentActionView(APIView):
    """Shared plumbing: resolve visible content + the viewer's Mehfil."""

    permission_classes = [IsAuthenticated]

    def get_content(self, request: Request, content_id) -> Content:
        return _visible_content(request, content_id)


class LikeView(_ContentActionView):
    @extend_schema(request=None, responses=LikeStateSerializer)
    @service_errors
    def post(self, request: Request, content_id) -> Response:
        _enforce_rate_limit(request)
        result = services.like_content(
            content=self.get_content(request, content_id), mehfil=_require_mehfil(request)
        )
        return Response({"liked": True, "like_count": result["like_count"]})

    @extend_schema(request=None, responses=LikeStateSerializer)
    @service_errors
    def delete(self, request: Request, content_id) -> Response:
        result = services.unlike_content(
            content=self.get_content(request, content_id), mehfil=_require_mehfil(request)
        )
        return Response({"liked": False, "like_count": result["like_count"]})


class LikeListView(APIView):
    """GET /api/v1/content/{id}/likes — who liked it."""

    permission_classes = [AllowAny]

    @extend_schema(responses=MehfilSummarySerializer(many=True))
    def get(self, request: Request, content_id) -> Response:
        content = _visible_content(request, content_id)
        likes = selectors.likes_for(content)[:50]
        return Response({"results": [MehfilSummarySerializer(like.mehfil).data for like in likes]})


class CommentCreateView(_ContentActionView):
    @extend_schema(request=CommentCreateSerializer, responses={201: CommentSerializer})
    @service_errors
    def post(self, request: Request, content_id) -> Response:
        _enforce_rate_limit(request)
        content = self.get_content(request, content_id)
        serializer = CommentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        parent = None
        parent_id = serializer.validated_data.get("parent_id")
        if parent_id:
            parent = selectors.comment_for(content, parent_id)
            if parent is None:
                raise NotFound("The comment you are replying to was not found.")

        comment = services.create_comment(
            content=content,
            author=_require_mehfil(request),
            text=serializer.validated_data["text"],
            parent=parent,
        )
        return Response(
            CommentSerializer(comment, context={"liked_comment_ids": set()}).data,
            status=status.HTTP_201_CREATED,
        )


class CommentListView(APIView):
    permission_classes = [AllowAny]
    pagination_class = DefaultCursorPagination

    @extend_schema(responses=CommentSerializer(many=True))
    def get(self, request: Request, content_id) -> Response:
        content = _visible_content(request, content_id)
        queryset = selectors.comments_for(content)
        paginator = DefaultCursorPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        page = page if page is not None else list(queryset)

        viewer = _viewer(request)
        ids: list = []
        for comment in page:
            ids.append(comment.pk)
            ids.extend(reply.pk for reply in comment.replies.all())
        liked = selectors.liked_comment_ids(viewer, ids)
        data = CommentSerializer(page, many=True, context={"liked_comment_ids": liked}).data
        return paginator.get_paginated_response(data)


class CommentUpdateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=CommentUpdateSerializer, responses=CommentSerializer)
    @service_errors
    def patch(self, request: Request, comment_id) -> Response:
        comment = selectors.any_comment(comment_id)
        if comment is None:
            raise NotFound("Comment not found.")
        serializer = CommentUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = services.edit_comment(
            comment=comment, author=_require_mehfil(request), text=serializer.validated_data["text"]
        )
        return Response(CommentSerializer(updated, context={"liked_comment_ids": set()}).data)


class CommentDeleteView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses={204: None})
    @service_errors
    def delete(self, request: Request, comment_id) -> Response:
        comment = selectors.any_comment(comment_id)
        if comment is None:
            raise NotFound("Comment not found.")
        services.delete_comment(comment=comment, actor=_require_mehfil(request))
        return Response(status=status.HTTP_204_NO_CONTENT)


class CommentPinView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses=CommentSerializer)
    @service_errors
    def post(self, request: Request, comment_id, action: str) -> Response:
        comment = selectors.any_comment(comment_id)
        if comment is None:
            raise NotFound("Comment not found.")
        if action not in {"pin", "unpin"}:
            raise ValidationError({"action": ["Use pin or unpin."]})
        updated = services.pin_comment(
            comment=comment, actor=_require_mehfil(request), pinned=action == "pin"
        )
        return Response(CommentSerializer(updated, context={"liked_comment_ids": set()}).data)


class CommentLikeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses=OpenApiTypes.OBJECT)
    @service_errors
    def post(self, request: Request, comment_id) -> Response:
        comment = selectors.any_comment(comment_id)
        if comment is None:
            raise NotFound("Comment not found.")
        return Response(services.like_comment(comment=comment, mehfil=_require_mehfil(request)))

    @extend_schema(request=None, responses=OpenApiTypes.OBJECT)
    @service_errors
    def delete(self, request: Request, comment_id) -> Response:
        comment = selectors.any_comment(comment_id)
        if comment is None:
            raise NotFound("Comment not found.")
        return Response(services.unlike_comment(comment=comment, mehfil=_require_mehfil(request)))


class SaveView(_ContentActionView):
    @extend_schema(request=SaveRequestSerializer, responses=SaveStateSerializer)
    @service_errors
    def post(self, request: Request, content_id) -> Response:
        _enforce_rate_limit(request)
        serializer = SaveRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        collection = None
        collection_id = serializer.validated_data.get("collection_id")
        mehfil = _require_mehfil(request)
        if collection_id:
            collection = Collection.objects.filter(id=collection_id, owner=mehfil).first()
            if collection is None:
                raise NotFound("Collection not found.")
        result = services.save_content(
            content=self.get_content(request, content_id), mehfil=mehfil, collection=collection
        )
        return Response(
            {
                "saved": True,
                "save_count": result["save_count"],
                "collection_id": result["collection_id"],
            }
        )

    @extend_schema(request=None, responses=SaveStateSerializer)
    @service_errors
    def delete(self, request: Request, content_id) -> Response:
        result = services.unsave_content(
            content=self.get_content(request, content_id), mehfil=_require_mehfil(request)
        )
        return Response({"saved": False, "save_count": result["save_count"]})


class RepostView(_ContentActionView):
    @extend_schema(request=None, responses=RepostStateSerializer)
    @service_errors
    def post(self, request: Request, content_id) -> Response:
        _enforce_rate_limit(request)
        result = services.repost_content(
            content=self.get_content(request, content_id), mehfil=_require_mehfil(request)
        )
        return Response({"reposted": True, "repost_count": result["repost_count"]})

    @extend_schema(request=None, responses=RepostStateSerializer)
    @service_errors
    def delete(self, request: Request, content_id) -> Response:
        result = services.unrepost_content(
            content=self.get_content(request, content_id), mehfil=_require_mehfil(request)
        )
        return Response({"reposted": False, "repost_count": result["repost_count"]})


class ViewCountView(APIView):
    """POST /api/v1/content/{id}/view — one count per viewer per 24 h."""

    permission_classes = [AllowAny]

    @extend_schema(request=None, responses=ViewStateSerializer)
    def post(self, request: Request, content_id) -> Response:
        content = _visible_content(request, content_id)
        key = services.viewer_key(
            mehfil=_viewer(request), ip=client_ip(request), user_agent=user_agent(request)
        )
        counted = services.record_view(content=content, key=key)
        content.refresh_from_db(fields=["view_count"])
        return Response({"counted": counted, "view_count": content.view_count})


class MySavedView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    pagination_class = DefaultCursorPagination

    @extend_schema(responses=SavedItemSerializer(many=True))
    def get(self, request: Request, *args, **kwargs) -> Response:
        mehfil = _viewer(request)
        if mehfil is None:
            return Response({"results": [], "next": None, "previous": None})
        queryset = selectors.saved_for(mehfil)
        page = self.paginate_queryset(queryset)
        items = [
            {
                "saved_at": row.created_at,
                "collection": row.collection.name,
                "content": ContentPublicSerializer(row.content).data,
            }
            for row in (page if page is not None else queryset)
        ]
        return self.get_paginated_response(items)


class CollectionListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=CollectionSerializer(many=True))
    def get(self, request: Request) -> Response:
        mehfil = _require_mehfil(request)
        services.default_collection(owner=mehfil)  # always offer "All saved"
        data = CollectionSerializer(selectors.collections_for(mehfil), many=True).data
        return Response({"results": data})

    @extend_schema(request=CollectionCreateSerializer, responses={201: CollectionSerializer})
    @service_errors
    def post(self, request: Request) -> Response:
        serializer = CollectionCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        collection = services.create_collection(
            owner=_require_mehfil(request), name=serializer.validated_data["name"]
        )
        return Response(CollectionSerializer(collection).data, status=status.HTTP_201_CREATED)
