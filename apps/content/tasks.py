"""Celery tasks for scheduled publishing, story expiry and the transcode seam."""

from __future__ import annotations

import structlog
from celery import shared_task

from apps.content.services import expire_stories as expire_stories_service
from apps.content.services import publish_due_content

logger = structlog.get_logger(__name__)


@shared_task
def publish_scheduled_content() -> int:
    """Publish drafts whose scheduled_at has passed. Safe to run repeatedly."""
    published = publish_due_content()
    if published:
        logger.info("content.scheduled_published", count=published)
    return published


@shared_task
def expire_stories() -> int:
    expired = expire_stories_service()
    if expired:
        logger.info("content.stories_expired", count=expired)
    return expired


@shared_task
def transcode_media(media_id: str) -> None:
    """FFmpeg/HLS pipeline seam — deliberately NOT implemented in M6.

    The interface exists so the pipeline can land later without touching the
    content API: it takes a ``ContentMedia`` id, reads ``renditions`` and writes
    the HLS playlists back. It raises instead of pretending to succeed.
    """
    raise NotImplementedError(
        "Video transcoding (FFmpeg/HLS) is out of scope for M6; "
        "ContentMedia.processing_state stays 'ready' for direct-play assets."
    )
