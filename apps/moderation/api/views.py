"""Reporting, appeals, the staff queue and the grievance officer endpoint."""

from __future__ import annotations

from typing import cast

from django.conf import settings
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.common.errors import service_errors
from apps.common.pagination import DefaultCursorPagination
from apps.mehfils.models import Mehfil
from apps.mehfils.selectors import mehfil_for_owner
from apps.moderation import services
from apps.moderation.api.permissions import IsStaffUser
from apps.moderation.api.serializers import (
    AppealCreateSerializer,
    AppealDecisionSerializer,
    AppealSerializer,
    GrievanceSerializer,
    ReportCreateSerializer,
    ReportSerializer,
    ResolveSerializer,
)
from apps.moderation.constants import TargetType
from apps.moderation.models import Appeal, Report


def current_user(request: Request) -> User:
    return cast(User, request.user)


def own_mehfil(request: Request) -> Mehfil:
    mehfil = mehfil_for_owner(current_user(request))
    if mehfil is None:
        raise NotFound("You do not have a Mehfil yet.")
    return mehfil


def _target_kwargs(target_type: str, target_id) -> dict:
    if target_type == TargetType.CONTENT:
        return {"content_id": target_id}
    if target_type == TargetType.COMMENT:
        return {"comment_id": target_id}
    return {"mehfil_id": target_id}


class ReportCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=ReportCreateSerializer, responses={201: ReportSerializer})
    @service_errors
    def post(self, request: Request) -> Response:
        serializer = ReportCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        report = services.create_report(
            reporter=own_mehfil(request),
            target_type=data["target_type"],
            reason=data["reason"],
            details=data.get("details", ""),
            request=request,
            **_target_kwargs(data["target_type"], data["target_id"]),
        )
        return Response(ReportSerializer(report).data, status=status.HTTP_201_CREATED)


class MyReportsView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ReportSerializer
    pagination_class = DefaultCursorPagination

    @extend_schema(responses=ReportSerializer(many=True))
    def get(self, request: Request, *args, **kwargs) -> Response:
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        mehfil = mehfil_for_owner(current_user(self.request))
        if mehfil is None:
            return Report.objects.none()
        return services.reports_by(mehfil)


class AppealCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=AppealCreateSerializer, responses={201: AppealSerializer})
    @service_errors
    def post(self, request: Request, report_id) -> Response:
        report = Report.objects.filter(id=report_id).first()
        if report is None:
            raise NotFound("Report not found.")
        serializer = AppealCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        appeal = services.create_appeal(
            report=report,
            appellant=own_mehfil(request),
            message=serializer.validated_data["message"],
        )
        return Response(AppealSerializer(appeal).data, status=status.HTTP_201_CREATED)


class ModerationQueueView(generics.ListAPIView):
    permission_classes = [IsStaffUser]
    serializer_class = ReportSerializer
    pagination_class = DefaultCursorPagination

    @extend_schema(responses=ReportSerializer(many=True))
    def get(self, request: Request, *args, **kwargs) -> Response:
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        return services.open_reports().order_by("sla_due_at")


class ModerationOverdueView(APIView):
    permission_classes = [IsStaffUser]

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request: Request) -> Response:
        reports = services.overdue_reports()[:100]
        return Response(
            {
                "stats": services.report_stats(),
                "results": ReportSerializer(reports, many=True).data,
            }
        )


class ResolveReportView(APIView):
    permission_classes = [IsStaffUser]

    @extend_schema(request=ResolveSerializer, responses={200: ReportSerializer})
    @service_errors
    def post(self, request: Request, report_id) -> Response:
        report = Report.objects.filter(id=report_id).first()
        if report is None:
            raise NotFound("Report not found.")
        serializer = ResolveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        resolved = services.resolve_report(
            report=report,
            action=serializer.validated_data["action"],
            notes=serializer.validated_data.get("notes", ""),
            actor=current_user(request),
            request=request,
        )
        return Response(ReportSerializer(resolved).data)


class DecideAppealView(APIView):
    permission_classes = [IsStaffUser]

    @extend_schema(request=AppealDecisionSerializer, responses={200: AppealSerializer})
    @service_errors
    def post(self, request: Request, appeal_id) -> Response:
        appeal = Appeal.objects.filter(id=appeal_id).select_related("report").first()
        if appeal is None:
            raise NotFound("Appeal not found.")
        serializer = AppealDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        decided = services.decide_appeal(
            appeal=appeal,
            status=serializer.validated_data["status"],
            actor=current_user(request),
            request=request,
        )
        return Response(AppealSerializer(decided).data)


class GrievanceView(APIView):
    """Public: who to contact, and how fast we must answer (IT Rules)."""

    permission_classes = [AllowAny]

    @extend_schema(responses=GrievanceSerializer)
    def get(self, request: Request) -> Response:
        return Response(
            {
                "officer_name": settings.GRIEVANCE_OFFICER_NAME,
                "officer_email": settings.GRIEVANCE_OFFICER_EMAIL,
                "officer_phone": settings.GRIEVANCE_OFFICER_PHONE,
                "officer_address": settings.GRIEVANCE_OFFICER_ADDRESS,
                "sla_hours": settings.MODERATION_SLA_HOURS,
                "appeal_window_days": 15,
            }
        )
