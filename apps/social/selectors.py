"""Read-side social graph queries."""

from __future__ import annotations

from django.db.models import Q, QuerySet

from apps.mehfils.constants import MehfilVisibility
from apps.mehfils.models import Mehfil
from apps.social.constants import FollowState
from apps.social.models import Block, CloseFriend, Follow, Mute


def followers_of(mehfil: Mehfil) -> QuerySet[Mehfil]:
    return Mehfil.objects.filter(
        following_edges__followee=mehfil, following_edges__state=FollowState.ACCEPTED
    )


def following_of(mehfil: Mehfil) -> QuerySet[Mehfil]:
    return Mehfil.objects.filter(
        follower_edges__follower=mehfil, follower_edges__state=FollowState.ACCEPTED
    )


def pending_requests(mehfil: Mehfil) -> QuerySet[Follow]:
    return (
        Follow.objects.filter(followee=mehfil, state=FollowState.PENDING)
        .select_related("follower")
        .order_by("-created_at")
    )


def close_friends_of(mehfil: Mehfil) -> QuerySet[Mehfil]:
    return Mehfil.objects.filter(close_friend_of__owner=mehfil)


def blocked_mehfil_ids(viewer: Mehfil) -> set:
    pairs = Block.objects.filter(Q(blocker=viewer) | Q(blocked=viewer)).values_list(
        "blocker_id", "blocked_id"
    )
    ids: set = set()
    for blocker_id, blocked_id in pairs:
        ids.add(blocker_id)
        ids.add(blocked_id)
    ids.discard(viewer.pk)
    return ids


def relationship_state(viewer: Mehfil | None, target: Mehfil) -> dict[str, bool]:
    if viewer is None:
        return {
            "is_following": False,
            "is_follow_requested": False,
            "is_followed_by": False,
            "is_blocked": False,
            "is_blocked_by": False,
            "is_muted": False,
            "is_close_friend": False,
        }
    outgoing = Follow.objects.filter(follower=viewer, followee=target).first()
    return {
        "is_following": bool(outgoing and outgoing.state == FollowState.ACCEPTED),
        "is_follow_requested": bool(outgoing and outgoing.state == FollowState.PENDING),
        "is_followed_by": Follow.objects.filter(
            follower=target, followee=viewer, state=FollowState.ACCEPTED
        ).exists(),
        "is_blocked": Block.objects.filter(blocker=viewer, blocked=target).exists(),
        "is_blocked_by": Block.objects.filter(blocker=target, blocked=viewer).exists(),
        "is_muted": Mute.objects.filter(muter=viewer, muted=target).exists(),
        "is_close_friend": CloseFriend.objects.filter(owner=viewer, friend=target).exists(),
    }


def can_view_social_lists(viewer: Mehfil | None, target: Mehfil) -> bool:
    """A private Mehfil hides its followers/following lists from strangers."""
    if viewer is not None and viewer.pk == target.pk:
        return True
    if target.visibility == MehfilVisibility.PUBLIC:
        return True
    if viewer is None:
        return False
    return Follow.objects.filter(
        follower=viewer, followee=target, state=FollowState.ACCEPTED
    ).exists()
