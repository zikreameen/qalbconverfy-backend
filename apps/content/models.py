"""Content models: posts, loops, videos, stories, community posts.

Media rows are separate so a carousel is one ``Content`` with several ordered
``ContentMedia`` rows, and so the processing pipeline can update one asset
without touching the post.
"""

from __future__ import annotations

import uuid
from typing import Any

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.content.constants import (
    ContentKind,
    ContentLanguage,
    ContentStatus,
    MediaType,
    ProcessingState,
    Visibility,
)


class ContentQuerySet(models.QuerySet["Content"]):
    def alive(self) -> ContentQuerySet:
        return self.filter(deleted_at__isnull=True)

    def published(self) -> ContentQuerySet:
        return self.alive().filter(status=ContentStatus.PUBLISHED)

    def not_expired(self) -> ContentQuerySet:
        return self.filter(
            models.Q(expires_at__isnull=True) | models.Q(expires_at__gt=timezone.now())
        )

    def for_mehfil(self, mehfil) -> ContentQuerySet:
        return self.filter(mehfil=mehfil)

    def with_relations(self) -> ContentQuerySet:
        """Everything the serializers read, in a constant number of queries."""
        return self.select_related("mehfil").prefetch_related(
            "media__asset", "hashtags__hashtag", "mentions__mehfil"
        )


class Content(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    mehfil = models.ForeignKey("mehfils.Mehfil", on_delete=models.CASCADE, related_name="contents")
    kind = models.CharField(max_length=20, choices=ContentKind.choices, db_index=True)
    visibility = models.CharField(
        max_length=20, choices=Visibility.choices, default=Visibility.PUBLIC
    )
    status = models.CharField(
        max_length=20, choices=ContentStatus.choices, default=ContentStatus.DRAFT, db_index=True
    )
    caption = models.CharField(max_length=2200, blank=True, default="")
    language = models.CharField(
        max_length=10, choices=ContentLanguage.choices, default=ContentLanguage.EN
    )
    alt_text = models.CharField(max_length=1000, blank=True, default="")
    location = models.CharField(max_length=200, blank=True, default="")
    # Video fields
    title = models.CharField(max_length=100, blank=True, default="")
    description = models.CharField(max_length=5000, blank=True, default="")
    chapters = models.JSONField(default=list, blank=True)
    # Community post field
    poll = models.JSONField(default=dict, blank=True)
    scheduled_at = models.DateTimeField(null=True, blank=True, db_index=True)
    published_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True)
    # Denormalised counters: written atomically with F() expressions in M8.
    like_count = models.PositiveIntegerField(default=0)
    comment_count = models.PositiveIntegerField(default=0)
    save_count = models.PositiveIntegerField(default=0)
    repost_count = models.PositiveIntegerField(default=0)
    view_count = models.PositiveIntegerField(default=0)
    deleted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ContentQuerySet.as_manager()

    class Meta:
        ordering = ("-created_at", "-id")
        verbose_name = "content"
        verbose_name_plural = "content"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(kind__in=ContentKind.values), name="content_kind_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(visibility__in=Visibility.values),
                name="content_visibility_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=ContentStatus.values), name="content_status_valid"
            ),
        ]
        indexes = [
            models.Index(fields=("mehfil", "-created_at"), name="content_mehfil_created"),
            models.Index(fields=("mehfil", "status"), name="content_mehfil_status"),
            models.Index(fields=("status", "scheduled_at"), name="content_status_scheduled"),
            models.Index(fields=("kind", "status"), name="content_kind_status"),
            # Feed and trending both read "published, newest first".
            models.Index(fields=("status", "-published_at"), name="content_status_published"),
        ]

    def __str__(self) -> str:
        return f"{self.kind} {self.id}"

    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None

    @property
    def is_published(self) -> bool:
        return self.status == ContentStatus.PUBLISHED and not self.is_deleted

    @property
    def is_expired(self) -> bool:
        return self.expires_at is not None and self.expires_at <= timezone.now()

    @property
    def media_count(self) -> int:
        return len(self.media.all())


class ContentMedia(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    content = models.ForeignKey(Content, on_delete=models.CASCADE, related_name="media")
    asset = models.ForeignKey(
        "media.MediaAsset",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="content_media",
    )
    position = models.PositiveSmallIntegerField(default=0)
    type = models.CharField(max_length=10, choices=MediaType.choices)
    provider_key = models.CharField(max_length=255)
    mime = models.CharField(max_length=100)
    size_bytes = models.BigIntegerField()
    width = models.PositiveIntegerField(null=True, blank=True)
    height = models.PositiveIntegerField(null=True, blank=True)
    duration_ms = models.PositiveIntegerField(null=True, blank=True)
    processing_state = models.CharField(
        max_length=20, choices=ProcessingState.choices, default=ProcessingState.READY
    )
    thumbnail_key = models.CharField(max_length=255, blank=True, default="")
    renditions = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ("position",)
        constraints = [
            models.UniqueConstraint(
                fields=("content", "position"), name="content_media_position_unique"
            ),
        ]
        indexes = [models.Index(fields=("content", "position"), name="content_media_order")]

    def __str__(self) -> str:
        return f"{self.type} #{self.position} of {self.content_id}"

    @property
    def duration_seconds(self) -> float | None:
        return None if self.duration_ms is None else self.duration_ms / 1000


class Hashtag(models.Model):
    id = models.BigAutoField(primary_key=True)
    key = models.CharField(max_length=100, unique=True)
    display = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("key",)

    def __str__(self) -> str:
        return f"#{self.display}"


class ContentHashtag(models.Model):
    id = models.BigAutoField(primary_key=True)
    content = models.ForeignKey(Content, on_delete=models.CASCADE, related_name="hashtags")
    hashtag = models.ForeignKey(Hashtag, on_delete=models.CASCADE, related_name="contents")
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ("position",)
        constraints = [
            models.UniqueConstraint(fields=("content", "hashtag"), name="content_hashtag_unique"),
        ]

    def __str__(self) -> str:
        return f"{self.content_id} -> #{self.hashtag_id}"


class ContentMention(models.Model):
    id = models.BigAutoField(primary_key=True)
    content = models.ForeignKey(Content, on_delete=models.CASCADE, related_name="mentions")
    mehfil = models.ForeignKey(
        "mehfils.Mehfil", on_delete=models.CASCADE, related_name="mentioned_in"
    )
    position = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("position",)
        constraints = [
            models.UniqueConstraint(fields=("content", "mehfil"), name="content_mention_unique"),
        ]
        indexes = [models.Index(fields=("mehfil", "-created_at"), name="mention_mehfil_created")]

    def __str__(self) -> str:
        return f"{self.content_id} -> @{self.mehfil_id}"


class Playlist(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    mehfil = models.ForeignKey("mehfils.Mehfil", on_delete=models.CASCADE, related_name="playlists")
    title = models.CharField(max_length=100)
    description = models.CharField(max_length=500, blank=True, default="")
    visibility = models.CharField(
        max_length=20, choices=Visibility.choices, default=Visibility.PUBLIC
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=("mehfil", "title"), name="playlist_mehfil_title_unique"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.mehfil_id})"


class PlaylistItem(models.Model):
    """Only videos and loops belong in a playlist (validated in the service)."""

    id = models.BigAutoField(primary_key=True)
    playlist = models.ForeignKey(Playlist, on_delete=models.CASCADE, related_name="items")
    content = models.ForeignKey(Content, on_delete=models.CASCADE, related_name="playlist_items")
    position = models.PositiveIntegerField(default=0)
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("position", "id")
        constraints = [
            models.UniqueConstraint(fields=("playlist", "content"), name="playlist_item_unique"),
        ]

    def __str__(self) -> str:
        return f"{self.content_id} in {self.playlist_id}"


def allowed_playlist_kinds() -> tuple[str, ...]:
    return (ContentKind.VIDEO, ContentKind.LOOP)


def media_summary(content: Content) -> list[dict[str, Any]]:
    return [
        {
            "type": item.type,
            "provider_key": item.provider_key,
            "mime": item.mime,
            "size_bytes": item.size_bytes,
            "width": item.width,
            "height": item.height,
            "duration_ms": item.duration_ms,
            "thumbnail_key": item.thumbnail_key,
        }
        for item in content.media.all()
    ]


__all__ = [
    "Content",
    "ContentHashtag",
    "ContentMedia",
    "ContentMention",
    "Hashtag",
    "Playlist",
    "PlaylistItem",
    "allowed_playlist_kinds",
    "media_summary",
    "settings",
]
