"""Celery tasks for moderation."""

from __future__ import annotations

import structlog
from celery import shared_task

from apps.moderation.services import flag_overdue_reports as flag_service

logger = structlog.get_logger(__name__)


@shared_task
def flag_overdue_reports() -> int:
    count = flag_service()
    if count:
        logger.warning("moderation.overdue_task", reports=count)
    return count
