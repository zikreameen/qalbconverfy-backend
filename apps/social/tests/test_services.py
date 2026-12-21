"""Follow, block, mute, close-friend services and counter integrity."""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError

from apps.mehfils.constants import MehfilVisibility
from apps.mehfils.models import Mehfil
from apps.social import services
from apps.social.constants import FollowState
from apps.social.models import Block, CloseFriend, Follow, Mute

pytestmark = pytest.mark.django_db


@pytest.fixture
def public_mehfil(make_mehfil):
    return make_mehfil(handle="publicone", name="Public One")


@pytest.fixture
def private_mehfil(make_mehfil):
    return make_mehfil(handle="privateone", name="Private One", visibility=MehfilVisibility.PRIVATE)


def test_follow_public_mehfil_is_accepted_and_counts(public_mehfil, make_mehfil):
    actor = make_mehfil(handle="actor1")

    result = services.follow(actor=actor, target=public_mehfil)

    assert result["state"] == FollowState.ACCEPTED
    assert result["created"] is True
    public_mehfil.refresh_from_db()
    actor.refresh_from_db()
    assert public_mehfil.followers_count == 1
    assert actor.following_count == 1


def test_follow_private_mehfil_is_pending_and_does_not_count(private_mehfil, make_mehfil):
    actor = make_mehfil(handle="actor2")

    result = services.follow(actor=actor, target=private_mehfil)

    assert result["state"] == FollowState.PENDING
    private_mehfil.refresh_from_db()
    actor.refresh_from_db()
    assert private_mehfil.followers_count == 0
    assert actor.following_count == 0


def test_following_twice_is_idempotent(public_mehfil, make_mehfil):
    actor = make_mehfil(handle="actor3")
    services.follow(actor=actor, target=public_mehfil)
    second = services.follow(actor=actor, target=public_mehfil)

    assert second["created"] is False
    public_mehfil.refresh_from_db()
    assert public_mehfil.followers_count == 1


def test_cannot_follow_yourself(make_mehfil):
    mehfil = make_mehfil(handle="selfy")
    with pytest.raises(ValidationError):
        services.follow(actor=mehfil, target=mehfil)


def test_approve_request_accepts_and_counts(private_mehfil, make_mehfil):
    actor = make_mehfil(handle="actor4")
    services.follow(actor=actor, target=private_mehfil)
    request_row = Follow.objects.get(follower=actor, followee=private_mehfil)

    services.approve_follow_request(follow_row=request_row, owner=private_mehfil)

    request_row.refresh_from_db()
    private_mehfil.refresh_from_db()
    assert request_row.state == FollowState.ACCEPTED
    assert request_row.accepted_at is not None
    assert private_mehfil.followers_count == 1


def test_approve_is_idempotent(private_mehfil, make_mehfil):
    actor = make_mehfil(handle="actor5")
    services.follow(actor=actor, target=private_mehfil)
    request_row = Follow.objects.get(follower=actor, followee=private_mehfil)

    services.approve_follow_request(follow_row=request_row, owner=private_mehfil)
    services.approve_follow_request(follow_row=request_row, owner=private_mehfil)

    private_mehfil.refresh_from_db()
    assert private_mehfil.followers_count == 1


def test_only_the_owner_can_decide(private_mehfil, make_mehfil):
    actor = make_mehfil(handle="actor6")
    stranger = make_mehfil(handle="stranger6")
    services.follow(actor=actor, target=private_mehfil)
    request_row = Follow.objects.get(follower=actor, followee=private_mehfil)

    with pytest.raises(ValidationError):
        services.approve_follow_request(follow_row=request_row, owner=stranger)
    with pytest.raises(ValidationError):
        services.reject_follow_request(follow_row=request_row, owner=stranger)


def test_reject_removes_the_request(private_mehfil, make_mehfil):
    actor = make_mehfil(handle="actor7")
    services.follow(actor=actor, target=private_mehfil)
    request_row = Follow.objects.get(follower=actor, followee=private_mehfil)

    services.reject_follow_request(follow_row=request_row, owner=private_mehfil)

    assert not Follow.objects.filter(id=request_row.id).exists()
    private_mehfil.refresh_from_db()
    assert private_mehfil.followers_count == 0


def test_unfollow_decrements(public_mehfil, make_mehfil):
    actor = make_mehfil(handle="actor8")
    services.follow(actor=actor, target=public_mehfil)

    assert services.unfollow(actor=actor, target=public_mehfil) is True

    public_mehfil.refresh_from_db()
    actor.refresh_from_db()
    assert public_mehfil.followers_count == 0
    assert actor.following_count == 0


def test_counters_never_go_negative(public_mehfil, make_mehfil):
    actor = make_mehfil(handle="actor9")
    Mehfil.objects.filter(pk=public_mehfil.pk).update(followers_count=0)

    services.unfollow(actor=actor, target=public_mehfil)  # nothing to remove

    public_mehfil.refresh_from_db()
    assert public_mehfil.followers_count == 0


def test_block_removes_follows_both_ways_and_hides(public_mehfil, make_mehfil):
    actor = make_mehfil(handle="actor10")
    services.follow(actor=actor, target=public_mehfil)
    services.follow(actor=public_mehfil, target=actor)

    services.block(actor=actor, target=public_mehfil)

    assert Block.objects.filter(blocker=actor, blocked=public_mehfil).exists()
    assert Follow.objects.count() == 0
    public_mehfil.refresh_from_db()
    actor.refresh_from_db()
    assert public_mehfil.followers_count == 0
    assert public_mehfil.following_count == 0
    assert actor.following_count == 0
    assert actor.followers_count == 0

    with pytest.raises(ValidationError):
        services.follow(actor=actor, target=public_mehfil)


def test_block_is_idempotent_and_unblock_reopens_following(public_mehfil, make_mehfil):
    actor = make_mehfil(handle="actor11")
    services.block(actor=actor, target=public_mehfil)
    services.block(actor=actor, target=public_mehfil)
    assert Block.objects.count() == 1

    assert services.unblock(actor=actor, target=public_mehfil) is True
    services.follow(actor=actor, target=public_mehfil)
    public_mehfil.refresh_from_db()
    assert public_mehfil.followers_count == 1


def test_block_clears_close_friend_and_mute(public_mehfil, make_mehfil):
    actor = make_mehfil(handle="actor12")
    services.add_close_friend(owner=actor, friend=public_mehfil)
    services.mute(actor=actor, target=public_mehfil)

    services.block(actor=actor, target=public_mehfil)

    assert CloseFriend.objects.count() == 0
    assert Mute.objects.count() == 0


def test_mute_and_unmute(public_mehfil, make_mehfil):
    actor = make_mehfil(handle="actor13")
    services.mute(actor=actor, target=public_mehfil)
    services.mute(actor=actor, target=public_mehfil)
    assert Mute.objects.count() == 1
    assert services.unmute(actor=actor, target=public_mehfil) is True
    assert Mute.objects.count() == 0


def test_close_friends(public_mehfil, make_mehfil):
    owner = make_mehfil(handle="circles")
    services.add_close_friend(owner=owner, friend=public_mehfil)
    services.add_close_friend(owner=owner, friend=public_mehfil)
    assert CloseFriend.objects.count() == 1
    assert services.remove_close_friend(owner=owner, friend=public_mehfil) is True
    assert CloseFriend.objects.count() == 0


def test_reconcile_repairs_corrupted_counters(public_mehfil, make_mehfil):
    actor = make_mehfil(handle="actor14")
    services.follow(actor=actor, target=public_mehfil)
    Mehfil.objects.filter(pk=public_mehfil.pk).update(followers_count=99)

    assert services.reconcile_follow_counters() >= 1

    public_mehfil.refresh_from_db()
    actor.refresh_from_db()
    assert public_mehfil.followers_count == 1
    assert actor.following_count == 1


def test_reconcile_for_a_single_mehfil(public_mehfil, make_mehfil):
    other = make_mehfil(handle="other15")
    Mehfil.objects.filter(pk=other.pk).update(followers_count=5)
    services.reconcile_follow_counters(mehfil=other)
    other.refresh_from_db()
    assert other.followers_count == 0
