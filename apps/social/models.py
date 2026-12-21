"""Follow, Block, Mute and CloseFriend edges between Mehfils.

Every edge is a pair of Mehfils (never users): the social graph is about public
identities, so deleting or transferring a Mehfil does not drag user rows around.
"""

from __future__ import annotations

import uuid
from typing import Any

from django.db import models
from django.db.models import F, Q

from apps.social.constants import FollowState


class FollowQuerySet(models.QuerySet["Follow"]):
    def accepted(self) -> FollowQuerySet:
        return self.filter(state=FollowState.ACCEPTED)

    def pending(self) -> FollowQuerySet:
        return self.filter(state=FollowState.PENDING)


class Follow(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    follower = models.ForeignKey(
        "mehfils.Mehfil", on_delete=models.CASCADE, related_name="following_edges"
    )
    followee = models.ForeignKey(
        "mehfils.Mehfil", on_delete=models.CASCADE, related_name="follower_edges"
    )
    state = models.CharField(
        max_length=20, choices=FollowState.choices, default=FollowState.ACCEPTED, db_index=True
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    accepted_at = models.DateTimeField(null=True, blank=True)

    objects = FollowQuerySet.as_manager()

    class Meta:
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(fields=("follower", "followee"), name="social_follow_unique"),
            models.CheckConstraint(
                condition=~Q(follower=F("followee")), name="social_follow_no_self"
            ),
            models.CheckConstraint(
                condition=Q(state__in=FollowState.values), name="social_follow_state_valid"
            ),
        ]
        indexes = [
            models.Index(fields=("followee", "state"), name="social_follow_followee_state"),
            models.Index(fields=("follower", "state"), name="social_follow_follower_state"),
        ]

    def __str__(self) -> str:
        return f"{self.follower_id} -> {self.followee_id} ({self.state})"


class Block(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    blocker = models.ForeignKey("mehfils.Mehfil", on_delete=models.CASCADE, related_name="blocking")
    blocked = models.ForeignKey(
        "mehfils.Mehfil", on_delete=models.CASCADE, related_name="blocked_by"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(fields=("blocker", "blocked"), name="social_block_unique"),
            models.CheckConstraint(condition=~Q(blocker=F("blocked")), name="social_block_no_self"),
        ]
        indexes = [
            models.Index(fields=("blocker", "blocked"), name="social_block_pair"),
            models.Index(fields=("blocked", "blocker"), name="social_block_reverse"),
        ]

    def __str__(self) -> str:
        return f"{self.blocker_id} blocked {self.blocked_id}"


class Mute(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    muter = models.ForeignKey("mehfils.Mehfil", on_delete=models.CASCADE, related_name="muting")
    muted = models.ForeignKey("mehfils.Mehfil", on_delete=models.CASCADE, related_name="muted_by")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(fields=("muter", "muted"), name="social_mute_unique"),
            models.CheckConstraint(condition=~Q(muter=F("muted")), name="social_mute_no_self"),
        ]
        indexes = [models.Index(fields=("muter", "muted"), name="social_mute_pair")]

    def __str__(self) -> str:
        return f"{self.muter_id} muted {self.muted_id}"


class CloseFriend(models.Model):
    """The "Qalb Circles" list: people who may see close_friends content."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        "mehfils.Mehfil", on_delete=models.CASCADE, related_name="close_friends"
    )
    friend = models.ForeignKey(
        "mehfils.Mehfil", on_delete=models.CASCADE, related_name="close_friend_of"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(fields=("owner", "friend"), name="social_close_unique"),
            models.CheckConstraint(condition=~Q(owner=F("friend")), name="social_close_no_self"),
        ]
        indexes = [models.Index(fields=("owner", "friend"), name="social_close_pair")]

    def __str__(self) -> str:
        return f"{self.owner_id} + {self.friend_id}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        super().save(*args, **kwargs)
