"""Social graph endpoints."""

from __future__ import annotations

from typing import cast

import structlog
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import NotFound, Throttled
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts import throttling
from apps.accounts.models import User
from apps.common.errors import service_errors
from apps.common.pagination import DefaultCursorPagination
from apps.mehfils.models import Mehfil
from apps.mehfils.selectors import mehfil_for_owner
from apps.social import selectors, services
from apps.social.api.serializers import (
    FollowRequestSerializer,
    FollowResultSerializer,
    MehfilSummarySerializer,
    RelationshipSerializer,
)
from apps.social.models import Follow

logger = structlog.get_logger(__name__)

FOLLOW_LIMIT = throttling.Limit(max_requests=120, window_seconds=60 * 60)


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


def _target_mehfil(mehfil_id: str) -> Mehfil:
    mehfil = Mehfil.objects.filter(mehfil_id=mehfil_id).exclude(status="deleted").first()
    if mehfil is None:
        raise NotFound("Mehfil not found.")
    return mehfil


class FollowView(APIView):
    """POST/DELETE /api/v1/mehfils/{mehfil_id}/follow"""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=None, responses={200: FollowResultSerializer, 201: FollowResultSerializer}
    )
    @service_errors
    def post(self, request: Request, mehfil_id: str) -> Response:
        result = throttling.consume(
            "follow", "account", str(current_user(request).pk), FOLLOW_LIMIT
        )
        if not result.allowed:
            raise Throttled(wait=result.retry_after)
        outcome = services.follow(
            actor=_own_mehfil(request),
            target=_target_mehfil(mehfil_id),
            request=request,
        )
        return Response(
            outcome,
            status=status.HTTP_201_CREATED if outcome["created"] else status.HTTP_200_OK,
        )

    @extend_schema(request=None, responses={204: None})
    def delete(self, request: Request, mehfil_id: str) -> Response:
        services.unfollow(
            actor=_own_mehfil(request), target=_target_mehfil(mehfil_id), request=request
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class _SocialListView(generics.ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = MehfilSummarySerializer
    pagination_class = DefaultCursorPagination
    ordering_field = "-created_at"

    def base_queryset(self, target: Mehfil):
        """Subclasses return the follower or following queryset."""
        raise NotImplementedError

    def get_queryset(self):
        target = _target_mehfil(self.kwargs["mehfil_id"])
        viewer = _viewer_mehfil(self.request)
        if not selectors.can_view_social_lists(viewer, target):
            raise NotFound("This list is private.")
        return self.base_queryset(target)


class FollowersListView(_SocialListView):
    @extend_schema(responses=MehfilSummarySerializer(many=True))
    def get(self, request: Request, *args, **kwargs) -> Response:
        return super().get(request, *args, **kwargs)

    def base_queryset(self, target: Mehfil):
        return selectors.followers_of(target)


class FollowingListView(_SocialListView):
    @extend_schema(responses=MehfilSummarySerializer(many=True))
    def get(self, request: Request, *args, **kwargs) -> Response:
        return super().get(request, *args, **kwargs)

    def base_queryset(self, target: Mehfil):
        return selectors.following_of(target)


class RelationshipView(APIView):
    """GET /api/v1/mehfils/{mehfil_id}/relationship"""

    permission_classes = [AllowAny]

    @extend_schema(responses=RelationshipSerializer)
    def get(self, request: Request, mehfil_id: str) -> Response:
        target = _target_mehfil(mehfil_id)
        viewer = _viewer_mehfil(request)
        return Response(selectors.relationship_state(viewer, target))


class FollowRequestListView(generics.ListAPIView):
    """GET /api/v1/me/follow-requests — pending requests for my Mehfil."""

    permission_classes = [IsAuthenticated]
    serializer_class = FollowRequestSerializer
    pagination_class = DefaultCursorPagination

    def get_queryset(self):
        return selectors.pending_requests(_own_mehfil(self.request))


class FollowRequestDecisionView(APIView):
    """POST /api/v1/me/follow-requests/{id}/approve or /reject"""

    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses={200: OpenApiTypes.OBJECT})
    @service_errors
    def post(self, request: Request, follow_id, action: str) -> Response:
        owner = _own_mehfil(request)
        follow_row = Follow.objects.filter(id=follow_id, followee=owner).first()
        if follow_row is None:
            raise NotFound("Follow request not found.")

        if action == "approve":
            services.approve_follow_request(follow_row=follow_row, owner=owner, request=request)
            return Response({"state": "accepted"})
        services.reject_follow_request(follow_row=follow_row, owner=owner, request=request)
        return Response({"state": "rejected"})


class _RelationshipActionView(APIView):
    permission_classes = [IsAuthenticated]
    action_name = ""
    delete_action_name = ""

    @extend_schema(request=None, responses={200: OpenApiTypes.OBJECT})
    @service_errors
    def post(self, request: Request, mehfil_id: str) -> Response:
        getattr(services, self.action_name)(
            actor=_own_mehfil(request), target=_target_mehfil(mehfil_id), request=request
        )
        return Response({"status": "ok"})

    @extend_schema(request=None, responses={204: None})
    def delete(self, request: Request, mehfil_id: str) -> Response:
        getattr(services, self.delete_action_name)(
            actor=_own_mehfil(request), target=_target_mehfil(mehfil_id)
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class BlockView(_RelationshipActionView):
    action_name = "block"
    delete_action_name = "unblock"


class MuteView(_RelationshipActionView):
    action_name = "mute"
    delete_action_name = "unmute"


class CloseFriendView(APIView):
    """POST/DELETE /api/v1/mehfils/{mehfil_id}/close-friend (Qalb Circles)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses={200: OpenApiTypes.OBJECT})
    @service_errors
    def post(self, request: Request, mehfil_id: str) -> Response:
        services.add_close_friend(owner=_own_mehfil(request), friend=_target_mehfil(mehfil_id))
        return Response({"status": "ok"})

    @extend_schema(request=None, responses={204: None})
    def delete(self, request: Request, mehfil_id: str) -> Response:
        services.remove_close_friend(owner=_own_mehfil(request), friend=_target_mehfil(mehfil_id))
        return Response(status=status.HTTP_204_NO_CONTENT)


class CloseFriendListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = MehfilSummarySerializer
    pagination_class = DefaultCursorPagination

    def get_queryset(self):
        return selectors.close_friends_of(_own_mehfil(self.request))
