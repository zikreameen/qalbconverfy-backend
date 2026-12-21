"""Accounts API. Thin views: validation in serializers, logic in services."""

from __future__ import annotations

from typing import cast

import structlog
from django.conf import settings
from django.core.files.storage import default_storage
from django.http import FileResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import NotFound, Throttled, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts import selectors, services, throttling
from apps.accounts.api.serializers import (
    DataExportSerializer,
    LoginSessionSerializer,
    MeSerializer,
    MeUpdateSerializer,
    SecurityEventSerializer,
)
from apps.accounts.constants import ExportStatus, UserStatus
from apps.accounts.models import DataExport, User
from apps.accounts.tokens import read_export_token
from apps.common.idempotency import idempotent
from apps.common.pagination import (
    LoginSessionCursorPagination,
    SecurityEventCursorPagination,
)

logger = structlog.get_logger(__name__)


def current_user(request: Request) -> User:
    """The authenticated user. ``permission_classes`` guarantees authentication."""
    return cast(User, request.user)


EXPORTS_PER_DAY = throttling.Limit(max_requests=3, window_seconds=24 * 60 * 60)


class MeView(generics.RetrieveUpdateAPIView):
    """GET/PATCH the signed-in account."""

    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user

    def get_serializer_class(self):
        if self.request.method in {"PATCH", "PUT"}:
            return MeUpdateSerializer
        return MeSerializer

    @extend_schema(responses=MeSerializer)
    def get(self, request: Request, *args, **kwargs) -> Response:
        return super().get(request, *args, **kwargs)

    @extend_schema(request=MeUpdateSerializer, responses=MeSerializer)
    def patch(self, request: Request, *args, **kwargs) -> Response:
        instance = self.get_object()
        serializer = MeUpdateSerializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(MeSerializer(instance).data)


class DeactivateView(APIView):
    """Reversible: signing in again reactivates the account."""

    @extend_schema(request=None, responses={200: OpenApiTypes.OBJECT})
    def post(self, request: Request) -> Response:
        if current_user(request).status == UserStatus.PENDING_DELETION:
            raise ValidationError({"detail": "Cancel the pending deletion request first."})
        services.deactivate_account(user=current_user(request), request=request)
        return Response({"status": UserStatus.DEACTIVATED})


class DeleteRequestView(APIView):
    """Start the grace period. All sessions are ended immediately."""

    @extend_schema(request=None, responses={202: OpenApiTypes.OBJECT})
    def post(self, request: Request) -> Response:
        user = services.request_account_deletion(user=current_user(request), request=request)
        return Response(
            {
                "status": user.status,
                "deletion_due_at": user.deletion_due_at,
                "grace_days": settings.ACCOUNT_DELETION_GRACE_DAYS,
            },
            status=status.HTTP_202_ACCEPTED,
        )


class DeleteCancelView(APIView):
    @extend_schema(request=None, responses={200: OpenApiTypes.OBJECT})
    def post(self, request: Request) -> Response:
        if current_user(request).status != UserStatus.PENDING_DELETION:
            raise ValidationError({"detail": "There is no pending deletion request."})
        services.cancel_account_deletion(user=current_user(request), request=request)
        return Response({"status": UserStatus.ACTIVE})


class ExportCreateView(APIView):
    """Queue a data export. Idempotent when the client sends a key."""

    @extend_schema(request=None, responses={202: DataExportSerializer})
    @idempotent("accounts.export_create")
    def post(self, request: Request) -> Response:
        result = throttling.consume("data_export", "account", str(request.user.pk), EXPORTS_PER_DAY)
        if not result.allowed:
            raise Throttled(wait=result.retry_after)
        export = services.request_data_export(user=current_user(request), request=request)
        return Response(DataExportSerializer(export).data, status=status.HTTP_202_ACCEPTED)


class ExportDetailView(APIView):
    @extend_schema(responses=DataExportSerializer)
    def get(self, request: Request, export_id) -> Response:
        export = selectors.export_for(current_user(request), export_id)
        if export is None:
            raise NotFound("Export not found.")
        return Response(DataExportSerializer(export).data)


class ExportDownloadView(APIView):
    """Signed, expiring download link. No session required: the token is the proof."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(
        parameters=[
            OpenApiParameter("token", OpenApiTypes.STR, OpenApiParameter.QUERY, required=True)
        ],
        responses={200: OpenApiTypes.BINARY},
    )
    def get(self, request: Request, export_id) -> FileResponse:
        token = request.query_params.get("token", "")
        payload = read_export_token(token) if token else None
        if payload is None:
            raise NotFound("This download link is invalid or has expired.")

        export = DataExport.objects.filter(
            id=payload["eid"], user_id=payload["uid"], status=ExportStatus.READY
        ).first()
        if export is None or str(export.id) != str(export_id) or not export.file_name:
            raise NotFound("This download link is invalid or has expired.")
        if export.is_expired:
            raise NotFound("This download link has expired.")

        try:
            handle = default_storage.open(export.file_name, "rb")
        except FileNotFoundError as exc:
            logger.warning("export.file_missing", export_id=str(export.id))
            raise NotFound("The export file is no longer available.") from exc

        return FileResponse(
            handle,
            as_attachment=True,
            filename=f"qalbconverfy-export-{export.id}.json",
            content_type="application/json",
        )


class SessionListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = LoginSessionSerializer
    pagination_class = LoginSessionCursorPagination

    def get_queryset(self):
        return selectors.active_sessions_for(current_user(self.request))

    def get_serializer_context(self) -> dict:
        context: dict = dict(super().get_serializer_context())
        context["current_session_key"] = getattr(self.request.session, "session_key", None)
        return context


class SessionRevokeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses={204: None})
    def delete(self, request: Request, session_id) -> Response:
        revoked = services.revoke_login_session(
            user=current_user(request), session_id=session_id, request=request
        )
        if not revoked:
            raise NotFound("Session not found.")
        return Response(status=status.HTTP_204_NO_CONTENT)


class SessionRevokeOthersView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses={200: OpenApiTypes.OBJECT})
    def post(self, request: Request) -> Response:
        count = services.revoke_other_sessions(
            user=current_user(request),
            keep_session_key=getattr(request.session, "session_key", None),
            request=request,
        )
        return Response({"revoked": count})


class SecurityEventListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = SecurityEventSerializer
    pagination_class = SecurityEventCursorPagination

    def get_queryset(self):
        return selectors.security_events_for(current_user(self.request))
