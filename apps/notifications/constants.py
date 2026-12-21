"""Notification vocabulary."""

from __future__ import annotations

from django.db import models


class NotificationType(models.TextChoices):
    LIKE = "like", "Like"
    COMMENT = "comment", "Comment"
    REPLY = "reply", "Reply"
    SAVE = "save", "Save"
    REPOST = "repost", "Repost"
    MENTION = "mention", "Mention"
    FOLLOW = "follow", "Follow"
    FOLLOW_REQUEST = "follow_request", "Follow request"
    FOLLOW_ACCEPTED = "follow_accepted", "Follow accepted"
    MODERATION = "moderation", "Moderation"


class DigestFrequency(models.TextChoices):
    IMMEDIATE = "immediate", "Immediate"
    DAILY = "daily", "Daily"
    WEEKLY = "weekly", "Weekly"


class PushPlatform(models.TextChoices):
    ANDROID = "android", "Android"
    IOS = "ios", "iOS"
    WEB = "web", "Web"


# Outbox event type -> notification type. Anything missing is ignored.
OUTBOX_TO_NOTIFICATION = {
    "like": NotificationType.LIKE,
    "comment": NotificationType.COMMENT,
    "reply": NotificationType.REPLY,
    "save": NotificationType.SAVE,
    "repost": NotificationType.REPOST,
    "mention": NotificationType.MENTION,
    "follow": NotificationType.FOLLOW,
    "follow_request": NotificationType.FOLLOW_REQUEST,
    "follow_accepted": NotificationType.FOLLOW_ACCEPTED,
}
