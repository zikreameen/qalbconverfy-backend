"""Social graph endpoints."""

from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from apps.mehfils.constants import MehfilVisibility
from apps.social.models import Block, CloseFriend, Follow, Mute

pytestmark = pytest.mark.django_db


@pytest.fixture
def actor(make_mehfil, user):
    return make_mehfil(owner=user, handle="actor")


@pytest.fixture
def target(make_mehfil):
    return make_mehfil(handle="target")


def url(mehfil, suffix: str) -> str:
    return f"/api/v1/mehfils/{mehfil.mehfil_id}/{suffix}"


def test_follow_and_unfollow(auth_client, actor, target):
    created = auth_client.post(url(target, "follow"))

    assert created.status_code == 201
    assert created.json()["state"] == "accepted"
    assert created.json()["created"] is True
    target.refresh_from_db()
    assert target.followers_count == 1

    again = auth_client.post(url(target, "follow"))
    assert again.status_code == 200
    assert again.json()["created"] is False

    assert auth_client.delete(url(target, "follow")).status_code == 204
    target.refresh_from_db()
    assert target.followers_count == 0


def test_follow_requires_authentication(anon_client, target):
    response = anon_client.post(url(target, "follow"))
    assert response.status_code == 403


def test_follow_requires_own_mehfil(auth_client, target, make_user):
    """A user without a Mehfil cannot follow anyone."""
    other = APIClient()
    other.force_login(make_user(email="nomehfil@example.com"))
    response = other.post(url(target, "follow"))
    assert response.status_code == 404


def test_follow_unknown_mehfil_is_404(auth_client, actor):
    assert auth_client.post("/api/v1/mehfils/123456789012345/follow").status_code == 404


def test_private_mehfil_creates_a_request(auth_client, actor, make_mehfil):
    private = make_mehfil(handle="privately", visibility=MehfilVisibility.PRIVATE)

    response = auth_client.post(url(private, "follow"))

    assert response.status_code == 201
    assert response.json()["state"] == "pending"
    assert Follow.objects.filter(followee=private, state="pending").exists()


def test_request_list_approve_and_reject(auth_client, actor, make_mehfil, make_user):
    private = make_mehfil(
        owner=make_user(email="private-owner@example.com"),
        handle="privateowner",
        visibility=MehfilVisibility.PRIVATE,
    )
    auth_client.post(url(private, "follow"))

    owner_client = APIClient()
    owner_client.force_login(private.owner)
    pending = owner_client.get("/api/v1/me/follow-requests")
    assert pending.status_code == 200
    request_id = pending.json()["results"][0]["id"]

    approved = owner_client.post(f"/api/v1/me/follow-requests/{request_id}/approve")
    assert approved.status_code == 200
    assert approved.json()["state"] == "accepted"
    private.refresh_from_db()
    assert private.followers_count == 1


def test_reject_removes_the_request(auth_client, actor, make_mehfil, make_user):
    private = make_mehfil(
        owner=make_user(email="reject-owner@example.com"),
        handle="rejectowner",
        visibility=MehfilVisibility.PRIVATE,
    )
    auth_client.post(url(private, "follow"))
    owner_client = APIClient()
    owner_client.force_login(private.owner)
    request_id = owner_client.get("/api/v1/me/follow-requests").json()["results"][0]["id"]

    rejected = owner_client.post(f"/api/v1/me/follow-requests/{request_id}/reject")

    assert rejected.status_code == 200
    assert rejected.json()["state"] == "rejected"
    assert not Follow.objects.filter(id=request_id).exists()


def test_someone_elses_request_cannot_be_approved(auth_client, actor, make_mehfil, make_user):
    private = make_mehfil(
        owner=make_user(email="victim@example.com"),
        handle="victim",
        visibility=MehfilVisibility.PRIVATE,
    )
    auth_client.post(url(private, "follow"))
    request_id = Follow.objects.get(followee=private).id

    # The follower tries to approve their own request.
    response = auth_client.post(f"/api/v1/me/follow-requests/{request_id}/approve")

    assert response.status_code == 404


def test_followers_and_following_lists(auth_client, actor, target):
    auth_client.post(url(target, "follow"))

    followers = auth_client.get(url(target, "followers"))
    following = auth_client.get(url(actor, "following"))

    assert followers.status_code == 200
    assert followers.json()["results"][0]["handle"] == "actor"
    assert following.status_code == 200
    assert following.json()["results"][0]["handle"] == "target"


def test_private_mehfil_hides_its_lists(anon_client, auth_client, target):
    target.visibility = MehfilVisibility.PRIVATE
    target.save(update_fields=["visibility"])

    assert anon_client.get(url(target, "followers")).status_code == 404
    # The owner always sees their own lists.
    owner_client = APIClient()
    owner_client.force_login(target.owner)
    assert owner_client.get(url(target, "followers")).status_code == 200


def test_block_and_unblock(auth_client, actor, target):
    auth_client.post(url(target, "follow"))

    blocked = auth_client.post(url(target, "block"))
    assert blocked.status_code == 200
    assert Block.objects.filter(blocker=actor, blocked=target).exists()
    assert Follow.objects.count() == 0

    assert auth_client.delete(url(target, "block")).status_code == 204
    assert not Block.objects.exists()


def test_mute_and_unmute(auth_client, actor, target):
    assert auth_client.post(url(target, "mute")).status_code == 200
    assert Mute.objects.count() == 1
    assert auth_client.delete(url(target, "mute")).status_code == 204
    assert Mute.objects.count() == 0


def test_close_friend_endpoints(auth_client, actor, target):
    assert auth_client.post(url(target, "close-friend")).status_code == 200
    assert CloseFriend.objects.filter(owner=actor, friend=target).exists()

    listed = auth_client.get("/api/v1/me/close-friends")
    assert listed.status_code == 200
    assert listed.json()["results"][0]["handle"] == "target"

    assert auth_client.delete(url(target, "close-friend")).status_code == 204
    assert CloseFriend.objects.count() == 0


def test_relationship_endpoint(auth_client, actor, target):
    auth_client.post(url(target, "follow"))
    auth_client.post(url(target, "close-friend"))

    body = auth_client.get(url(target, "relationship")).json()

    assert body["is_following"] is True
    assert body["is_close_friend"] is True
    assert body["is_blocked"] is False


def test_relationship_for_anonymous(anon_client, target):
    body = anon_client.get(url(target, "relationship")).json()
    assert body["is_following"] is False
    assert body["is_blocked"] is False


def test_cannot_follow_yourself(auth_client, actor):
    response = auth_client.post(url(actor, "follow"))
    assert response.status_code == 400


def test_follow_rate_limit_is_enforced(auth_client, actor, target, monkeypatch):
    from apps.social.api import views

    monkeypatch.setattr(views, "FOLLOW_LIMIT", views.throttling.Limit(2, 3600))
    from apps.accounts import throttling

    throttling.reset("follow", "account", str(actor.owner_id))
    assert auth_client.post(url(target, "follow")).status_code in (200, 201)
    assert auth_client.post(url(target, "follow")).status_code == 200
    blocked = auth_client.post(url(target, "follow"))
    assert blocked.status_code == 429
