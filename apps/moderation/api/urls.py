from __future__ import annotations

from django.urls import path

from apps.moderation.api import views

app_name = "moderation"

urlpatterns = [
    path("reports", views.ReportCreateView.as_view(), name="report-create"),
    path("me/reports", views.MyReportsView.as_view(), name="my-reports"),
    path("reports/<uuid:report_id>/appeal", views.AppealCreateView.as_view(), name="appeal"),
    path("moderation/queue", views.ModerationQueueView.as_view(), name="queue"),
    path("moderation/overdue", views.ModerationOverdueView.as_view(), name="overdue"),
    path(
        "moderation/reports/<uuid:report_id>/resolve",
        views.ResolveReportView.as_view(),
        name="resolve",
    ),
    path(
        "moderation/appeals/<uuid:appeal_id>/decide",
        views.DecideAppealView.as_view(),
        name="decide-appeal",
    ),
    path("grievance", views.GrievanceView.as_view(), name="grievance"),
]
