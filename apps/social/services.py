"""Follow, block, mute and close-friend rules.

Counters are denormalised on ``Mehfil`` and always moved with ``F()`` expressions
so two concurrent follows cannot lose an increment. ``reconcile_follow_counters``
rebuilds them from the edges and runs on a schedule.
"""

from __future__ import annotations

from typing import Any

import structlog
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, F, Q, Value
from django.db.models.functions import Greatest
from django.utils import timezone

from apps.accounts.constants import SecurityEventType
from apps.accounts.services import record_security_event
from apps.mehfils.constants import MehfilVisibility
from apps.mehfils.models import Mehfil
from apps.social.constants import FollowState
from apps.social.models import Block, CloseFriend, Follow, Mute

logger = structlog.get_logger(__name__)

COUNTER_FLOOR = Value(0)


def _incr_followers(mehfil_id, delta: int) -> None:
    field = "followers_count"
    if delta > 0:
        Mehfil.objects.filter(pk=mehfil_id).update(**{field: F(field) + delta})
    else:
        Mehfil.objects.filter(pk=mehfil_id).update(
            **{field: Greatest(F(field) - abs(delta), COUNTER_FLOOR)}
        )


def _incr_following(mehfil_id, delta: int) -> None:
    field = "following_count"
    if delta > 0:
        Mehfil.objects.filter(pk=mehfil_id).update(**{field: F(field) + delta})
    else:
        Mehfil.objects.filter(pk=mehfil_id).update(
            **{field: Greatest(F(field) - abs(delta), COUNTER_FLOOR)}
        )


# ---------------------------------------------------------------------------
# Guards
# ---------------------------------------------------------------------------
def _assert_not_self(actor: Mehfil, target: Mehfil, field: str = "mehfil") -> None:
    if actor.pk == target.pk:
        raise ValidationError({field: ["You cannot do that to your own Mehfil."]})


def _assert_not_blocked(actor: Mehfil, target: Mehfil) -> None:
    if Block.objects.filter(
        Q(blocker=actor, blocked=target) | Q(blocker=target, blocked=actor)
    ).exists():
        raise ValidationError({"detail": ["This profile is blocked."]})


def _assert_visible(actor: Mehfil, target: Mehfil) -> None:
    if target.status != "active":
        raise ValidationError({"detail": ["This Mehfil is not available."]})


# ---------------------------------------------------------------------------
# Follow
# ---------------------------------------------------------------------------
def follow(*, actor: Mehfil, target: Mehfil, request=None) -> dict[str, Any]:
    _assert_not_self(actor, target)
    _assert_visible(actor, target)
    _assert_not_blocked(actor, target)

    state = (
        FollowState.PENDING
        if target.visibility == MehfilVisibility.PRIVATE
        else FollowState.ACCEPTED
    )

    with transaction.atomic():
        existing = (
            Follow.objects.select_for_update().filter(follower=actor, followee=target).first()
        )
        if existing is not None:
            return {"state": existing.state, "created": False, "follow_id": str(existing.id)}

        follow_row = Follow.objects.create(
            follower=actor,
            followee=target,
            state=state,
            accepted_at=timezone.now() if state == FollowState.ACCEPTED else None,
        )
        if state == FollowState.ACCEPTED:
            _incr_followers(target.pk, 1)
            _incr_following(actor.pk, 1)

    from apps.engagement.services import emit_event

    emit_event(
        "follow" if state == FollowState.ACCEPTED else "follow_request",
        actor=actor,
        payload={"target_mehfil_id": str(target.pk), "state": state},
    )
    record_security_event(
        event_type=SecurityEventType.ADMIN_ACTION,
        user=actor.owner,
        request=request,
        metadata={
            "social_action": "follow",
            "state": state,
            "target_mehfil_id": target.mehfil_id,
        },
    )
    logger.info("social.follow", actor=actor.mehfil_id, target=target.mehfil_id, state=state)
    return {"state": state, "created": True, "follow_id": str(follow_row.id)}


def unfollow(*, actor: Mehfil, target: Mehfil, request=None) -> bool:
    with transaction.atomic():
        follow_row = (
            Follow.objects.select_for_update().filter(follower=actor, followee=target).first()
        )
        if follow_row is None:
            return False
        was_accepted = follow_row.state == FollowState.ACCEPTED
        follow_row.delete()
        if was_accepted:
            _incr_followers(target.pk, -1)
            _incr_following(actor.pk, -1)
    logger.info("social.unfollow", actor=actor.mehfil_id, target=target.mehfil_id)
    return True


def approve_follow_request(*, follow_row: Follow, owner: Mehfil, request=None) -> Follow:
    if follow_row.followee_id != owner.pk:
        raise ValidationError({"detail": ["This request is not yours to approve."]})
    with transaction.atomic():
        locked = Follow.objects.select_for_update().get(pk=follow_row.pk)
        if locked.state == FollowState.ACCEPTED:
            return locked
        locked.state = FollowState.ACCEPTED
        locked.accepted_at = timezone.now()
        locked.save(update_fields=["state", "accepted_at"])
        _incr_followers(locked.followee_id, 1)
        _incr_following(locked.follower_id, 1)
        from apps.engagement.services import emit_event

        emit_event(
            "follow",
            actor=locked.follower,
            payload={"target_mehfil_id": str(locked.followee_id), "state": "accepted"},
        )
    logger.info("social.follow_approved", follow_id=str(follow_row.id))
    return locked


def reject_follow_request(*, follow_row: Follow, owner: Mehfil, request=None) -> None:
    if follow_row.followee_id != owner.pk:
        raise ValidationError({"detail": ["This request is not yours to reject."]})
    if follow_row.state != FollowState.PENDING:
        raise ValidationError({"detail": ["This request is not pending."]})
    follow_row.delete()
    logger.info("social.follow_rejected", follow_id=str(follow_row.id))


# ---------------------------------------------------------------------------
# Block
# ---------------------------------------------------------------------------
def block(*, actor: Mehfil, target: Mehfil, request=None) -> Block:
    _assert_not_self(actor, target)
    with transaction.atomic():
        block_row, created = Block.objects.get_or_create(blocker=actor, blocked=target)

        # Blocking removes every follow edge in both directions.
        for edge in Follow.objects.select_for_update().filter(
            Q(follower=actor, followee=target) | Q(follower=target, followee=actor)
        ):
            if edge.state == FollowState.ACCEPTED:
                _incr_followers(edge.followee_id, -1)
                _incr_following(edge.follower_id, -1)
            edge.delete()

        CloseFriend.objects.filter(
            Q(owner=actor, friend=target) | Q(owner=target, friend=actor)
        ).delete()
        Mute.objects.filter(muter=actor, muted=target).delete()

    if created:
        logger.info("social.block", actor=actor.mehfil_id, target=target.mehfil_id)
    return block_row


def unblock(*, actor: Mehfil, target: Mehfil) -> bool:
    deleted, _ = Block.objects.filter(blocker=actor, blocked=target).delete()
    return bool(deleted)


# ---------------------------------------------------------------------------
# Mute and close friends
# ---------------------------------------------------------------------------
def mute(*, actor: Mehfil, target: Mehfil, request=None) -> Mute:
    _assert_not_self(actor, target)
    mute_row, _created = Mute.objects.get_or_create(muter=actor, muted=target)
    return mute_row


def unmute(*, actor: Mehfil, target: Mehfil, request=None) -> bool:
    deleted, _ = Mute.objects.filter(muter=actor, muted=target).delete()
    return bool(deleted)


def add_close_friend(*, owner: Mehfil, friend: Mehfil) -> CloseFriend:
    _assert_not_self(owner, friend, field="friend")
    close_row, _created = CloseFriend.objects.get_or_create(owner=owner, friend=friend)
    return close_row


def remove_close_friend(*, owner: Mehfil, friend: Mehfil) -> bool:
    deleted, _ = CloseFriend.objects.filter(owner=owner, friend=friend).delete()
    return bool(deleted)


# ---------------------------------------------------------------------------
# Counters
# ---------------------------------------------------------------------------
def reconcile_follow_counters(*, mehfil: Mehfil | None = None) -> int:
    """Rebuild ``followers_count`` / ``following_count`` from the edges."""
    queryset = Mehfil.objects.all()
    if mehfil is not None:
        queryset = queryset.filter(pk=mehfil.pk)

    followers = dict(
        Follow.objects.accepted().values_list("followee_id").annotate(total=Count("id"))
    )
    following = dict(
        Follow.objects.accepted().values_list("follower_id").annotate(total=Count("id"))
    )

    updated = 0
    for row in queryset.only("id", "followers_count", "following_count").iterator():
        expected_followers = followers.get(row.id, 0)
        expected_following = following.get(row.id, 0)
        if (row.followers_count, row.following_count) != (expected_followers, expected_following):
            Mehfil.objects.filter(pk=row.id).update(
                followers_count=expected_followers, following_count=expected_following
            )
            updated += 1
    if updated:
        logger.info("social.counters_reconciled", mehfils=updated)
    return updated
