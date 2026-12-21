"""Celery tasks: data export and account anonymisation."""

from __future__ import annotations

import json
from datetime import timedelta

import structlog
from celery import shared_task
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.utils import timezone

from apps.accounts.constants import ExportStatus, SecurityEventType
from apps.accounts.models import DataExport, User
from apps.accounts.services import (
    _delete_export_file,
    build_export_payload,
    due_for_anonymization,
    record_security_event,
)
from apps.accounts.services import anonymize_user as anonymize_user_service

logger = structlog.get_logger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=30)
def export_user_data(self, export_id: str) -> str:
    """Write the user's data to a JSON file and mark the export ready."""
    try:
        export = DataExport.objects.select_related("user").get(id=export_id)
    except DataExport.DoesNotExist:
        logger.warning("export.missing", export_id=export_id)
        return "missing"

    if export.status == ExportStatus.READY:
        return "already_ready"

    export.status = ExportStatus.RUNNING
    export.save(update_fields=["status"])

    try:
        payload = build_export_payload(export.user)
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        name = f"exports/{export.user_id}/{export.id}.json"
        stored_name = default_storage.save(name, ContentFile(body))
        export.file_name = stored_name
        export.status = ExportStatus.READY
        export.completed_at = timezone.now()
        export.expires_at = timezone.now() + timedelta(seconds=settings.EXPORT_FILE_TTL_SECONDS)
        export.save(update_fields=["file_name", "status", "completed_at", "expires_at"])
        record_security_event(
            event_type=SecurityEventType.DATA_EXPORT_READY,
            user=export.user,
            metadata={"export_id": str(export.id)},
        )
        logger.info("export.ready", export_id=str(export.id))
        return "ready"
    except Exception as exc:
        export.status = ExportStatus.FAILED
        export.error = type(exc).__name__[:255]
        export.save(update_fields=["status", "error"])
        logger.exception("export.failed", export_id=export_id)
        raise self.retry(exc=exc) from exc


@shared_task
def anonymize_user(user_id: str) -> str:
    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return "missing"
    anonymize_user_service(user=user)
    return "anonymized"


@shared_task
def process_due_deletions() -> int:
    """Anonymise accounts whose grace period has elapsed; purge old exports."""
    count = 0
    for user in due_for_anonymization():
        anonymize_user_service(user=user)
        count += 1

    expired = DataExport.objects.filter(expires_at__lte=timezone.now(), status=ExportStatus.READY)
    for export in expired:
        _delete_export_file(export)
        export.status = ExportStatus.EXPIRED
        export.file_name = ""
        export.save(update_fields=["status", "file_name"])

    logger.info("deletion.sweep", anonymized=count, exports_expired=expired.count())
    return count
