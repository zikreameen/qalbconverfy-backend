"""Table-driven proof that every viewer relationship sees the right content."""

from __future__ import annotations

import pytest

from apps.content import selectors, services
from apps.content.constants import Visibility
from apps.content.tests.helpers import image_asset
from apps.mehfils.constants import MehfilVisibility
from apps.social import services as social_services

pytestmark = pytest.mark.django_db

ALL = {"public", "followers", "close", "private"}


def publish_all(mehfil, user) -> None:
    for caption, visibility in (
        ("public", Visibility.PUBLIC),
        ("followers", Visibility.FOLLOWERS),
        ("close", Visibility.CLOSE_FRIENDS),
        ("private", Visibility.PRIVATE),
    ):
        content = services.create_content(
            mehfil=mehfil,
            kind="post",
            caption=caption,
            visibility=visibility,
            media_asset_ids=[str(image_asset(user).id)],
        )
        services.publish_content(content=content)


def visible_captions(owner_mehfil, viewer) -> set[str]:
    queryset = selectors.visible_content(viewer_mehfil=viewer).filter(mehfil=owner_mehfil)
    return set(queryset.values_list("caption", flat=True))


@pytest.fixture
def world(make_mehfil, make_user):
    """One creator with four posts and one Mehfil per viewer relationship."""
    creator_user = make_user(email="creator@example.com")
    creator = make_mehfil(owner=creator_user, handle="creator", name="Creator")
    publish_all(creator, creator_user)

    followers = make_mehfil(owner=make_user(email="follower@example.com"), handle="follower")
    pending = make_mehfil(owner=make_user(email="pending@example.com"), handle="pendinguser")
    stranger = make_mehfil(owner=make_user(email="stranger@example.com"), handle="stranger")
    close = make_mehfil(owner=make_user(email="close@example.com"), handle="closefriend")
    close_only = make_mehfil(owner=make_user(email="closeonly@example.com"), handle="closeonly")
    blocked = make_mehfil(owner=make_user(email="blocked@example.com"), handle="blockeduser")
    blocker = make_mehfil(owner=make_user(email="blocker@example.com"), handle="blockeruser")

    social_services.follow(actor=followers, target=creator)
    social_services.follow(actor=close, target=creator)
    social_services.add_close_friend(owner=creator, friend=close)
    social_services.add_close_friend(owner=creator, friend=close_only)
    social_services.follow(actor=blocked, target=creator)
    social_services.block(actor=creator, target=blocked)
    social_services.follow(actor=blocker, target=creator)
    social_services.block(actor=blocker, target=creator)

    # A pending request needs a private creator; use a separate private Mehfil.
    private_creator = make_mehfil(
        owner=make_user(email="privatecreator@example.com"),
        handle="privatecreator",
        visibility=MehfilVisibility.PRIVATE,
    )
    social_services.follow(actor=pending, target=private_creator)

    return {
        "creator": creator,
        "private_creator": private_creator,
        "followers": followers,
        "pending": pending,
        "stranger": stranger,
        "close": close,
        "close_only": close_only,
        "blocked": blocked,
        "blocker": blocker,
    }


@pytest.mark.parametrize(
    ("viewer_key", "expected"),
    [
        ("creator", ALL),
        ("followers", {"public", "followers"}),
        ("close", {"public", "followers", "close"}),
        ("close_only", {"public", "close"}),
        ("stranger", {"public"}),
        ("blocked", set()),
        ("blocker", set()),
        (None, {"public"}),
    ],
)
def test_visibility_matrix(world, viewer_key, expected):
    viewer = None if viewer_key is None else world[viewer_key]
    assert visible_captions(world["creator"], viewer) == expected


def test_pending_follower_sees_only_public_content(world):
    """A pending request grants nothing until the owner approves it."""
    creator = world["creator"]
    viewer = world["pending"]
    assert visible_captions(creator, viewer) == {"public"}

    request_row = world["private_creator"].follower_edges.first()
    social_services.approve_follow_request(follow_row=request_row, owner=world["private_creator"])
    # Still nothing from the public creator: approval was for another Mehfil.
    assert visible_captions(creator, viewer) == {"public"}


def test_private_mehfil_gates_its_content(make_mehfil, make_user):
    private_user = make_user(email="private-owner2@example.com")
    private = make_mehfil(
        owner=private_user, handle="private2", visibility=MehfilVisibility.PRIVATE
    )
    publish_all(private, private_user)

    follower = make_mehfil(owner=make_user(email="pf@example.com"), handle="pfuser")
    social_services.follow(actor=follower, target=private)
    request_row = private.follower_edges.get()
    social_services.approve_follow_request(follow_row=request_row, owner=private)

    stranger = make_mehfil(owner=make_user(email="ps@example.com"), handle="psuser")

    assert visible_captions(private, None) == set()
    assert visible_captions(private, stranger) == set()
    assert visible_captions(private, follower) == {"public", "followers"}
    assert visible_captions(private, private) == ALL


def test_blocking_hides_existing_content_both_ways(world):
    creator, viewer = world["creator"], world["followers"]
    assert visible_captions(creator, viewer) == {"public", "followers"}

    social_services.block(actor=viewer, target=creator)

    assert visible_captions(creator, viewer) == set()
    # And the other direction.
    assert visible_captions(viewer, creator) == set()


def test_mute_does_not_hide_profile_content(world):
    creator, viewer = world["creator"], world["followers"]
    social_services.mute(actor=viewer, target=creator)
    assert visible_captions(creator, viewer) == {"public", "followers"}


def test_unapproved_close_friend_still_sees_close_content(world):
    """Qalb Circles works without a follow: the owner chose them explicitly."""
    assert visible_captions(world["creator"], world["close_only"]) == {"public", "close"}
