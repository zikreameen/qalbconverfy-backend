"""Celery tasks for discovery."""

from __future__ import annotations

import structlog
from celery import shared_task

from apps.discovery.services import refresh_trending as refresh_service

logger = structlog.get_logger(__name__)


@shared_task
def refresh_trending() -> int:
    rows = refresh_service()
    if rows:
        logger.info("discovery.trending_task", rows=rows)
    return rows
