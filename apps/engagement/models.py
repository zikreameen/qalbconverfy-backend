"""Engagement models: likes, comments, saves, reposts and the outbox.

Every counter that a feed needs lives denormalised on ``content.Content`` and is
moved with ``F()`` expressions inside the same transaction as the row change, so
a reader never aggregates likes at request time.
"""

from __future__ import annotations

import uuid
from typing import Any

from django.db import models
from django.db.models import Q

from apps.engagement.constants import DEFAULT_COLLECTION_NAME


class Like(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    content = models.ForeignKey("content.Content", on_delete=models.CASCADE, related_name="likes")
    mehfil = models.ForeignKey("mehfils.Mehfil", on_delete=models.CASCADE, related_name="likes")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(fields=("content", "mehfil"), name="engagement_like_unique"),
        ]
        indexes = [models.Index(fields=("mehfil", "-created_at"), name="engagement_like_mehfil")]

    def __str__(self) -> str:
        return f"{self.mehfil_id} likes {self.content_id}"


class Comment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    content = models.ForeignKey(
        "content.Content", on_delete=models.CASCADE, related_name="comments"
    )
    author = models.ForeignKey("mehfils.Mehfil", on_delete=models.CASCADE, related_name="comments")
    parent = models.ForeignKey(
        "self", on_delete=models.CASCADE, null=True, blank=True, related_name="replies"
    )
    text = models.CharField(max_length=2200)
    pinned = models.BooleanField(default=False)
    like_count = models.PositiveIntegerField(default=0)
    edited_at = models.DateTimeField(null=True, blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-pinned", "created_at")
        constraints = [
            # A live comment must have text; a soft-deleted one is allowed to be
            # empty because deletion scrubs the body.
            models.CheckConstraint(
                condition=Q(deleted_at__isnull=False) | ~Q(text=""),
                name="engagement_comment_text_not_empty",
            ),
        ]
        indexes = [
            models.Index(
                fields=("content", "parent", "created_at"), name="engagement_comment_thread"
            ),
            models.Index(fields=("author", "-created_at"), name="engagement_comment_author"),
        ]

    def __str__(self) -> str:
        return f"comment {self.id} on {self.content_id}"

    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None

    @property
    def is_reply(self) -> bool:
        return self.parent_id is not None


class CommentLike(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    comment = models.ForeignKey(Comment, on_delete=models.CASCADE, related_name="likes")
    mehfil = models.ForeignKey(
        "mehfils.Mehfil", on_delete=models.CASCADE, related_name="comment_likes"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=("comment", "mehfil"), name="engagement_comment_like_unique"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.mehfil_id} likes comment {self.comment_id}"


class Collection(models.Model):
    """A saved-items folder. Every Mehfil gets "All saved" on first use."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        "mehfils.Mehfil", on_delete=models.CASCADE, related_name="collections"
    )
    name = models.CharField(max_length=60, default=DEFAULT_COLLECTION_NAME)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(fields=("owner", "name"), name="engagement_collection_unique"),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.owner_id})"

    @property
    def is_default(self) -> bool:
        return self.name == DEFAULT_COLLECTION_NAME


class Save(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    content = models.ForeignKey("content.Content", on_delete=models.CASCADE, related_name="saves")
    mehfil = models.ForeignKey("mehfils.Mehfil", on_delete=models.CASCADE, related_name="saves")
    collection = models.ForeignKey(Collection, on_delete=models.CASCADE, related_name="saves")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(fields=("content", "mehfil"), name="engagement_save_unique"),
        ]
        indexes = [
            models.Index(fields=("collection", "-created_at"), name="engagement_save_collection")
        ]

    def __str__(self) -> str:
        return f"{self.mehfil_id} saved {self.content_id}"


class Repost(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    content = models.ForeignKey("content.Content", on_delete=models.CASCADE, related_name="reposts")
    mehfil = models.ForeignKey("mehfils.Mehfil", on_delete=models.CASCADE, related_name="reposts")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(fields=("content", "mehfil"), name="engagement_repost_unique"),
            # "You cannot repost your own content" is enforced in
            # apps.engagement.services: it compares two tables, and a database
            # CheckConstraint may not reference a joined field.
        ]
        indexes = [models.Index(fields=("mehfil", "-created_at"), name="engagement_repost_mehfil")]

    def __str__(self) -> str:
        return f"{self.mehfil_id} reposted {self.content_id}"


class PendingView(models.Model):
    """Content ids whose buffered view counts still need flushing.

    The counts themselves live in Redis; this table is only the work index, so
    the flush task never has to scan the cache (which has no key listing).
    """

    id = models.BigAutoField(primary_key=True)
    content = models.OneToOneField(
        "content.Content", on_delete=models.CASCADE, related_name="pending_view"
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("created_at",)

    def __str__(self) -> str:
        return f"pending views for {self.content_id}"


class OutboxEvent(models.Model):
    """Domain events for notifications (M10) written in the same transaction."""

    id = models.BigAutoField(primary_key=True)
    type = models.CharField(max_length=32, db_index=True)
    actor = models.ForeignKey(
        "mehfils.Mehfil",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="outbox_events",
    )
    content = models.ForeignKey(
        "content.Content",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="outbox_events",
    )
    comment = models.ForeignKey(
        Comment,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="outbox_events",
    )
    payload = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    processed_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=("processed_at", "created_at"), name="engagement_outbox_pending"),
            models.Index(fields=("type", "-created_at"), name="engagement_outbox_type"),
        ]

    def __str__(self) -> str:
        return f"{self.type} @ {self.created_at:%Y-%m-%d %H:%M}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        super().save(*args, **kwargs)
