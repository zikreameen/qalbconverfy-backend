"""Engagement vocabulary."""

from __future__ import annotations

from django.db import models


class OutboxEventType(models.TextChoices):
    LIKE = "like", "Like"
    UNLIKE = "unlike", "Unlike"
    COMMENT = "comment", "Comment"
    REPLY = "reply", "Reply"
    COMMENT_LIKE = "comment_like", "Comment like"
    SAVE = "save", "Save"
    REPOST = "repost", "Repost"
    MENTION = "mention", "Mention"


DEFAULT_COLLECTION_NAME = "All saved"
COMMENT_TEXT_MAX = 2200
COMMENT_EDIT_WINDOW_MINUTES = 15
VIEW_DEDUPE_SECONDS = 24 * 60 * 60
