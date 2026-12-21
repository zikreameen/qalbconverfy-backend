"""Celery tasks for notifications."""

from __future__ import annotations

import structlog
from celery import shared_task

from apps.notifications import services
from apps.notifications.constants import DigestFrequency

logger = structlog.get_logger(__name__)


@shared_task
def relay_outbox_events() -> int:
    return services.relay_outbox()


@shared_task
def purge_old_notifications() -> int:
    return services.purge_old_notifications()


@shared_task
def send_daily_digest() -> int:
    return services.send_digest(frequency=DigestFrequency.DAILY)


@shared_task
def send_weekly_digest() -> int:
    return services.send_digest(frequency=DigestFrequency.WEEKLY)
