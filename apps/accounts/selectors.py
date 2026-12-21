"""Read-side queries. Views must not build querysets inline."""

from __future__ import annotations

from django.db.models import QuerySet

from apps.accounts.constants import ExportStatus
from apps.accounts.models import DataExport, LoginSession, SecurityEvent, User


def active_sessions_for(user: User) -> QuerySet[LoginSession]:
    return LoginSession.objects.filter(user=user, revoked_at__isnull=True)


def all_sessions_for(user: User) -> QuerySet[LoginSession]:
    return LoginSession.objects.filter(user=user)


def security_events_for(user: User) -> QuerySet[SecurityEvent]:
    return SecurityEvent.objects.filter(user=user)


def export_for(user: User, export_id) -> DataExport | None:
    return DataExport.objects.filter(user=user, id=export_id).first()


def ready_export_for(user: User, export_id) -> DataExport | None:
    return DataExport.objects.filter(user=user, id=export_id, status=ExportStatus.READY).first()
