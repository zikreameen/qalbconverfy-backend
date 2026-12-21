"""Content business logic: create, update, publish, schedule, soft delete."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import structlog
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.content.constants import ContentKind, ContentStatus, MediaType
from apps.content.models import (
    Content,
    ContentHashtag,
    ContentMedia,
    ContentMention,
    Hashtag,
    Playlist,
    PlaylistItem,
    allowed_playlist_kinds,
)
from apps.content.parsing import extract_hashtags, extract_mentions
from apps.content.validators import validate_content_shape, validate_poll
from apps.media.constants import MediaKind
from apps.media.models import MediaAsset
from apps.media.services import assets_for_owner, mark_attached
from apps.mehfils.models import Mehfil

logger = structlog.get_logger(__name__)

_KIND_TO_MEDIA_TYPE: dict[str, str] = {
    MediaKind.IMAGE: MediaType.IMAGE,
    MediaKind.VIDEO: MediaType.VIDEO,
    MediaKind.AUDIO: MediaType.AUDIO,
}


def _asset_specs(assets: list[MediaAsset]) -> list[dict[str, Any]]:
    return [
        {
            "type": _KIND_TO_MEDIA_TYPE[asset.kind],
            "mime": asset.mime,
            "size_bytes": asset.size_bytes,
            "width": asset.width,
            "height": asset.height,
            "duration_ms": asset.duration_ms,
            "provider_key": asset.asset_key,
        }
        for asset in assets
    ]


def _sync_hashtags(content: Content, caption: str) -> list[str]:
    pairs = extract_hashtags(caption)
    ContentHashtag.objects.filter(content=content).delete()
    keys: list[str] = []
    for position, (display, key) in enumerate(pairs):
        hashtag, _created = Hashtag.objects.get_or_create(key=key, defaults={"display": display})
        ContentHashtag.objects.create(content=content, hashtag=hashtag, position=position)
        keys.append(key)
    return keys


def _sync_mentions(content: Content, caption: str) -> list[str]:
    tokens = extract_mentions(caption)
    ContentMention.objects.filter(content=content).delete()
    handles: list[str] = []
    for position, token in enumerate(tokens):
        mehfil = Mehfil.objects.filter(handle_key=token.casefold()).first()
        if mehfil is None:
            continue  # unknown handles are parsed but not linked
        ContentMention.objects.create(content=content, mehfil=mehfil, position=position)
        from apps.engagement.services import emit_event

        emit_event(
            "mention",
            actor=content.mehfil,
            content=content,
            payload={"target_mehfil_id": str(mehfil.pk)},
        )
        handles.append(mehfil.handle)
    return handles


def create_content(
    *,
    mehfil: Mehfil,
    kind: str,
    caption: str = "",
    visibility: str = "public",
    language: str = "en",
    alt_text: str = "",
    location: str = "",
    title: str = "",
    description: str = "",
    chapters: Any = None,
    poll: Any = None,
    media_asset_ids: list[str] | None = None,
    scheduled_at=None,
    request=None,
) -> Content:
    asset_ids = media_asset_ids or []
    assets = assets_for_owner(owner=mehfil.owner, asset_ids=asset_ids)
    specs = _asset_specs(assets)
    cleaned = validate_content_shape(
        kind=kind,
        media=specs,
        caption=caption,
        title=title,
        description=description,
        chapters=chapters,
        poll=poll,
    )

    if scheduled_at is not None and scheduled_at <= timezone.now():
        raise ValidationError({"scheduled_at": ["Scheduling must be in the future."]})
    if scheduled_at is not None and kind == ContentKind.STORY:
        raise ValidationError({"scheduled_at": ["Stories cannot be scheduled."]})

    with transaction.atomic():
        content = Content.objects.create(
            mehfil=mehfil,
            kind=kind,
            visibility=visibility,
            status=ContentStatus.DRAFT,
            caption=caption or "",
            language=language,
            alt_text=alt_text or "",
            location=location or "",
            title=(title or "").strip(),
            description=description or "",
            chapters=cleaned["chapters"],
            poll=cleaned["poll"],
            scheduled_at=scheduled_at,
        )
        for position, (asset, spec) in enumerate(zip(assets, specs, strict=True)):
            ContentMedia.objects.create(
                content=content,
                asset=asset,
                position=position,
                type=spec["type"],
                provider_key=spec["provider_key"],
                mime=spec["mime"],
                size_bytes=spec["size_bytes"],
                width=spec["width"],
                height=spec["height"],
                duration_ms=spec["duration_ms"],
            )
        _sync_hashtags(content, content.caption)
        _sync_mentions(content, content.caption)
        mark_attached(assets)

    logger.info(
        "content.created",
        content_id=str(content.id),
        kind=kind,
        mehfil_id=mehfil.mehfil_id,
        media=len(assets),
    )
    return content


def update_content(
    *,
    content: Content,
    caption: str | None = None,
    visibility: str | None = None,
    alt_text: str | None = None,
    location: str | None = None,
    title: str | None = None,
    description: str | None = None,
) -> Content:
    fields: list[str] = []
    if caption is not None:
        validate_content_shape(
            kind=content.kind,
            media=_asset_specs([item.asset for item in content.media.all() if item.asset]),
            caption=caption,
            title=title if title is not None else content.title,
            description=description if description is not None else content.description,
            chapters=content.chapters,
            poll=content.poll,
        )
        content.caption = caption
        fields.append("caption")
    if visibility is not None:
        content.visibility = visibility
        fields.append("visibility")
    if alt_text is not None:
        content.alt_text = alt_text[:1000]
        fields.append("alt_text")
    if location is not None:
        content.location = location[:200]
        fields.append("location")
    if title is not None:
        content.title = title[: settings.CONTENT_VIDEO_TITLE_MAX]
        fields.append("title")
    if description is not None:
        content.description = description[: settings.CONTENT_VIDEO_DESCRIPTION_MAX]
        fields.append("description")

    if fields:
        with transaction.atomic():
            content.save(update_fields=[*fields, "updated_at"])
            if caption is not None:
                _sync_hashtags(content, content.caption)
                _sync_mentions(content, content.caption)
    return content


def publish_content(*, content: Content, now=None) -> Content:
    if content.is_deleted:
        raise ValidationError({"detail": ["Deleted content cannot be published."]})
    if content.status == ContentStatus.PUBLISHED:
        return content  # idempotent

    moment = now or timezone.now()
    content.status = ContentStatus.PUBLISHED
    content.published_at = moment
    if content.kind == ContentKind.STORY:
        content.expires_at = moment + timedelta(hours=settings.CONTENT_STORY_TTL_HOURS)
    content.save(update_fields=["status", "published_at", "expires_at", "updated_at"])
    # The author's own following-feed page must show the new post immediately.
    from apps.discovery.services import invalidate_feed_cache

    invalidate_feed_cache(content.mehfil)
    logger.info("content.published", content_id=str(content.id), kind=content.kind)
    return content


def publish_due_content(*, now=None) -> int:
    """Publish every draft whose scheduled time has arrived. Idempotent."""
    moment = now or timezone.now()
    due = Content.objects.alive().filter(
        status=ContentStatus.DRAFT, scheduled_at__isnull=False, scheduled_at__lte=moment
    )
    published = 0
    for content in due.iterator():
        publish_content(content=content, now=moment)
        published += 1
    return published


def expire_stories(*, now=None) -> int:
    """Soft-remove stories whose 24 hours are up. Idempotent."""
    moment = now or timezone.now()
    return (
        Content.objects.alive()
        .filter(
            kind=ContentKind.STORY,
            expires_at__isnull=False,
            expires_at__lte=moment,
            deleted_at__isnull=True,
        )
        .update(deleted_at=moment)
    )


def soft_delete_content(*, content: Content) -> Content:
    if content.deleted_at is None:
        content.deleted_at = timezone.now()
        content.save(update_fields=["deleted_at", "updated_at"])
        logger.info("content.soft_deleted", content_id=str(content.id))
    return content


def create_playlist(
    *, mehfil: Mehfil, title: str, description: str = "", visibility: str = "public"
) -> Playlist:
    title = (title or "").strip()
    if not 1 <= len(title) <= 100:
        raise ValidationError({"title": ["A playlist title must be 1-100 characters."]})
    return Playlist.objects.create(
        mehfil=mehfil, title=title, description=description[:500], visibility=visibility
    )


def add_to_playlist(*, playlist: Playlist, content: Content) -> PlaylistItem:
    if content.mehfil_id != playlist.mehfil_id:
        raise ValidationError({"content": ["You can only add your own content."]})
    if content.kind not in allowed_playlist_kinds():
        raise ValidationError({"content": ["Playlists hold videos and loops only."]})
    if content.is_deleted or content.status != ContentStatus.PUBLISHED:
        raise ValidationError({"content": ["Only published content can be added."]})
    position = playlist.items.count()
    item, _created = PlaylistItem.objects.get_or_create(
        playlist=playlist, content=content, defaults={"position": position}
    )
    return item


def normalise_poll(poll: Any) -> dict:
    return validate_poll(poll)
