"""Social graph vocabulary."""

from __future__ import annotations

from django.db import models


class FollowState(models.TextChoices):
    ACCEPTED = "accepted", "Accepted"
    PENDING = "pending", "Pending"


class RelationshipAction(models.TextChoices):
    FOLLOW = "follow", "Follow"
    UNFOLLOW = "unfollow", "Unfollow"
    BLOCK = "block", "Block"
    UNBLOCK = "unblock", "Unblock"
    MUTE = "mute", "Mute"
    UNMUTE = "unmute", "Unmute"
    CLOSE_FRIEND = "close_friend", "Close friend"
    UNCLOSE_FRIEND = "unclose_friend", "Remove close friend"
