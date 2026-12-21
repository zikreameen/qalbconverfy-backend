"""Notification endpoints."""

from __future__ import annotations

from typing import cast

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.common.errors import service_errors
from apps.common.pagination import DefaultCursorPagination
from apps.mehfils.models import Mehfil
from apps.mehfils.selectors import mehfil_for_owner
from apps.notifications import selectors, services
from apps.notifications.api.serializers import (
    DeviceRegisterSerializer,
    DeviceSerializer,
    NotificationSerializer,
    PreferenceSerializer,
    PreferenceUpdateSerializer,
)


def current_user(request: Request) -> User:
    return cast(User, request.user)


def own_mehfil(request: Request) -> Mehfil:
    mehfil = mehfil_for_owner(current_user(request))
    if mehfil is None:
        raise NotFound("You do not have a Mehfil yet.")
    return mehfil


class NotificationListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = NotificationSerializer
    pagination_class = DefaultCursorPagination

    @extend_schema(
        parameters=[OpenApiParameter("unread", OpenApiTypes.BOOL, OpenApiParameter.QUERY)],
        responses=NotificationSerializer(many=True),
    )
    def get(self, request: Request, *args, **kwargs) -> Response:
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        mehfil = mehfil_for_owner(current_user(self.request))
        if mehfil is None:
            return selectors.none_queryset()
        unread_only = self.request.query_params.get("unread") in {"1", "true", "yes"}
        return selectors.notifications_for(mehfil, unread_only=unread_only)


class NotificationReadView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses={200: NotificationSerializer})
    @service_errors
    def post(self, request: Request, notification_id) -> Response:
        mehfil = own_mehfil(request)
        notification = selectors.notification_for(mehfil, notification_id)
        if notification is None:
            raise NotFound("Notification not found.")
        services.mark_read(notification=notification, mehfil=mehfil)
        return Response(NotificationSerializer(notification).data)


class NotificationReadAllView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses={200: OpenApiTypes.OBJECT})
    def post(self, request: Request) -> Response:
        mehfil = own_mehfil(request)
        return Response({"updated": services.mark_all_read(mehfil=mehfil)})


class UnreadCountView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request) -> Response:
        mehfil = mehfil_for_owner(current_user(request))
        if mehfil is None:
            return Response({"unread": 0})
        return Response({"unread": services.unread_count(mehfil)})


class PreferenceView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=PreferenceSerializer)
    def get(self, request: Request) -> Response:
        return Response(PreferenceSerializer(services.get_preference(own_mehfil(request))).data)

    @extend_schema(request=PreferenceUpdateSerializer, responses=PreferenceSerializer)
    @service_errors
    def patch(self, request: Request) -> Response:
        serializer = PreferenceUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        preference = services.update_preference(own_mehfil(request), serializer.validated_data)
        return Response(PreferenceSerializer(preference).data)


class DeviceRegisterView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=DeviceRegisterSerializer, responses={201: DeviceSerializer})
    @service_errors
    def post(self, request: Request) -> Response:
        serializer = DeviceRegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        device = services.register_device(
            mehfil=own_mehfil(request),
            token=serializer.validated_data["token"],
            platform=serializer.validated_data["platform"],
        )
        return Response(DeviceSerializer(device).data, status=status.HTTP_201_CREATED)


class DeviceDeleteView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses={204: None})
    def delete(self, request: Request, token: str) -> Response:
        services.unregister_device(mehfil=own_mehfil(request), token=token)
        return Response(status=status.HTTP_204_NO_CONTENT)
