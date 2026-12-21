"""Edge models: uniqueness, self-edge protection and states."""

from __future__ import annotations

import pytest
from django.db import IntegrityError, transaction

from apps.social.constants import FollowState
from apps.social.models import Block, CloseFriend, Follow, Mute

pytestmark = pytest.mark.django_db


def test_follow_defaults_to_accepted(make_mehfil):
    a = make_mehfil(handle="follower1")
    b = make_mehfil(handle="followee1")
    follow = Follow.objects.create(follower=a, followee=b)
    assert follow.state == FollowState.ACCEPTED


def test_duplicate_follow_is_rejected(make_mehfil):
    a = make_mehfil(handle="follower2")
    b = make_mehfil(handle="followee2")
    Follow.objects.create(follower=a, followee=b)
    with pytest.raises(IntegrityError), transaction.atomic():
        Follow.objects.create(follower=a, followee=b)


def test_self_follow_is_rejected(make_mehfil):
    a = make_mehfil(handle="self1")
    with pytest.raises(IntegrityError), transaction.atomic():
        Follow.objects.create(follower=a, followee=a)


@pytest.mark.parametrize("model", [Block, Mute, CloseFriend])
def test_self_edges_are_rejected(model, make_mehfil):
    a = make_mehfil(handle=f"self-{model.__name__.lower()}")
    fields = {
        Block: {"blocker": a, "blocked": a},
        Mute: {"muter": a, "muted": a},
        CloseFriend: {"owner": a, "friend": a},
    }[model]
    with pytest.raises(IntegrityError), transaction.atomic():
        model.objects.create(**fields)


def test_blocks_and_mutes_are_unique(make_mehfil):
    a = make_mehfil(handle="uniq-a")
    b = make_mehfil(handle="uniq-b")
    Block.objects.create(blocker=a, blocked=b)
    Mute.objects.create(muter=a, muted=b)
    with pytest.raises(IntegrityError), transaction.atomic():
        Block.objects.create(blocker=a, blocked=b)
    with pytest.raises(IntegrityError), transaction.atomic():
        Mute.objects.create(muter=a, muted=b)


def test_str_representations(make_mehfil):
    a = make_mehfil(handle="str-a")
    b = make_mehfil(handle="str-b")
    assert "->" in str(Follow.objects.create(follower=a, followee=b))
    assert "blocked" in str(Block.objects.create(blocker=a, blocked=b))
    assert "muted" in str(Mute.objects.create(muter=a, muted=b))
    assert "+" in str(CloseFriend.objects.create(owner=a, friend=b))
