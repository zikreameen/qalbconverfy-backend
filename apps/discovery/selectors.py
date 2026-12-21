"""Read-side discovery queries. Visibility always comes from the content app."""

from __future__ import annotations

from django.db.models import Q, QuerySet

from apps.content import selectors as content_selectors
from apps.content.models import Content
from apps.mehfils.models import Mehfil
from apps.social.constants import FollowState
from apps.social.models import Block, CloseFriend, Follow, Mute


def visible_content(viewer: Mehfil | None) -> QuerySet[Content]:
    return content_selectors.visible_content(viewer_mehfil=viewer)


def following_ids(viewer: Mehfil) -> list:
    return list(
        Follow.objects.filter(follower=viewer, state=FollowState.ACCEPTED).values_list(
            "followee_id", flat=True
        )
    )


def muted_ids(viewer: Mehfil | None) -> list:
    if viewer is None:
        return []
    return list(Mute.objects.filter(muter=viewer).values_list("muted_id", flat=True))


def hidden_ids(viewer: Mehfil | None) -> list:
    """Mehfils hidden from the viewer: blocked either way, or muted."""
    if viewer is None:
        return []
    blocked = set()
    for blocker_id, blocked_id in Block.objects.filter(
        Q(blocker=viewer) | Q(blocked=viewer)
    ).values_list("blocker_id", "blocked_id"):
        blocked.add(blocker_id)
        blocked.add(blocked_id)
    blocked.discard(viewer.pk)
    return list(blocked | set(muted_ids(viewer)))


def close_friend_ids(viewer: Mehfil | None) -> list:
    if viewer is None:
        return []
    return list(CloseFriend.objects.filter(owner=viewer).values_list("friend_id", flat=True))


def searchable_mehfils() -> QuerySet[Mehfil]:
    """Public, active profiles (a private Mehfil is not a discovery surface)."""
    return Mehfil.objects.filter(status="active", visibility="public")


def hashtag_content(hashtag_key: str, viewer: Mehfil | None) -> QuerySet[Content]:
    return visible_content(viewer).filter(hashtags__hashtag__key=hashtag_key).distinct()
