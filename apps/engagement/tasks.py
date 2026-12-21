"""Celery tasks for engagement."""

from __future__ import annotations

import structlog
from celery import shared_task

from apps.engagement.services import flush_view_counts as flush_service

logger = structlog.get_logger(__name__)


@shared_task
def flush_view_counts() -> int:
    """Move Redis-buffered view counts into Content.view_count."""
    rows = flush_service()
    if rows:
        logger.info("engagement.views_flushed_task", rows=rows)
    return rows
