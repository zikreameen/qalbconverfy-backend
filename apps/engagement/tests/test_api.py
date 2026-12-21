"""Engagement endpoints end to end."""

from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from apps.content.constants import Visibility
from apps.engagement.models import Collection, Comment, Like, Repost, Save
from apps.engagement.tests.helpers import published_post

pytestmark = pytest.mark.django_db


@pytest.fixture
def creator(make_mehfil, user):
    return make_mehfil(owner=user, handle="creatorx"), user


@pytest.fixture
def post(creator):
    mehfil, user = creator
    return published_post(mehfil, user, caption="hello world")


@pytest.fixture
def fan_client(make_mehfil, make_user):
    mehfil = make_mehfil(owner=make_user(email="fan@example.com"), handle="fanx")
    client = APIClient()
    client.force_login(mehfil.owner)
    return client, mehfil


def like_url(post) -> str:
    return f"/api/v1/content/{post.id}/like"


def test_like_and_unlike_endpoints(fan_client, post):
    client, _mehfil = fan_client

    liked = client.post(like_url(post))
    assert liked.status_code == 200
    assert liked.json() == {"liked": True, "like_count": 1}

    unliked = client.delete(like_url(post))
    assert unliked.status_code == 200
    assert unliked.json() == {"liked": False, "like_count": 0}
    assert Like.objects.count() == 0


def test_like_requires_authentication(anon_client, post):
    assert anon_client.post(like_url(post)).status_code == 403


def test_like_requires_a_mehfil(make_user, post):
    """A user without a Mehfil cannot like anything."""
    client = APIClient()
    client.force_login(make_user(email="nomehfil@example.com"))

    response = client.post(like_url(post))

    assert response.status_code == 404


def test_cannot_like_invisible_content(fan_client, creator):
    mehfil, user = creator
    private = published_post(mehfil, user, caption="secret", visibility=Visibility.PRIVATE)
    client, _fan = fan_client

    assert client.post(like_url(private)).status_code == 404


def test_likes_list(fan_client, post):
    client, mehfil = fan_client
    client.post(like_url(post))

    response = client.get(f"/api/v1/content/{post.id}/likes")

    assert response.status_code == 200
    assert response.json()["results"][0]["handle"] == mehfil.handle


def test_comment_endpoints(fan_client, post):
    client, mehfil = fan_client

    created = client.post(f"/api/v1/content/{post.id}/comments", {"text": "wah"}, format="json")
    assert created.status_code == 201
    body = created.json()
    assert body["text"] == "wah"
    assert body["author"]["handle"] == mehfil.handle
    assert body["replies"] == []

    reply = client.post(
        f"/api/v1/content/{post.id}/comments",
        {"text": "shukriya", "parent_id": body["id"]},
        format="json",
    )
    assert reply.status_code == 201

    listing = client.get(f"/api/v1/content/{post.id}/comments/list")
    assert listing.status_code == 200
    results = listing.json()["results"]
    assert len(results) == 1
    assert len(results[0]["replies"]) == 1


def test_comment_edit_window_through_the_api(fan_client, post):
    client, _mehfil = fan_client
    created = client.post(
        f"/api/v1/content/{post.id}/comments", {"text": "first"}, format="json"
    ).json()

    edited = client.patch(
        f"/api/v1/comments/{created['id']}/edit", {"text": "second"}, format="json"
    )

    assert edited.status_code == 200
    assert edited.json()["text"] == "second"
    assert edited.json()["edited_at"] is not None


def test_comment_delete_endpoint(fan_client, post):
    client, _mehfil = fan_client
    created = client.post(
        f"/api/v1/content/{post.id}/comments", {"text": "bye"}, format="json"
    ).json()

    assert client.delete(f"/api/v1/comments/{created['id']}/delete").status_code == 204

    listing = client.get(f"/api/v1/content/{post.id}/comments/list").json()
    assert listing["results"] == []
    assert Comment.objects.filter(id=created["id"]).exists()


def test_pin_endpoints(creator, post, fan_client):
    owner_client = APIClient()
    owner_client.force_login(post.mehfil.owner)
    client, _mehfil = fan_client
    created = client.post(
        f"/api/v1/content/{post.id}/comments", {"text": "pin me"}, format="json"
    ).json()

    denied = client.post(f"/api/v1/comments/{created['id']}/pin/pin")
    assert denied.status_code == 400

    pinned = owner_client.post(f"/api/v1/comments/{created['id']}/pin/pin")
    assert pinned.status_code == 200
    assert pinned.json()["pinned"] is True

    unpinned = owner_client.post(f"/api/v1/comments/{created['id']}/pin/unpin")
    assert unpinned.status_code == 200
    assert unpinned.json()["pinned"] is False


def test_comment_like_endpoint(fan_client, post):
    client, _mehfil = fan_client
    created = client.post(
        f"/api/v1/content/{post.id}/comments", {"text": "nice"}, format="json"
    ).json()

    liked = client.post(f"/api/v1/comments/{created['id']}/like")
    assert liked.status_code == 200
    assert liked.json()["like_count"] == 1

    unliked = client.delete(f"/api/v1/comments/{created['id']}/like")
    assert unliked.json()["like_count"] == 0


def test_save_endpoints_and_collections(fan_client, post):
    client, mehfil = fan_client

    saved = client.post(f"/api/v1/content/{post.id}/save", {}, format="json")
    assert saved.status_code == 200
    assert saved.json()["saved"] is True
    assert Save.objects.filter(mehfil=mehfil).count() == 1

    collections = client.get("/api/v1/me/collections")
    assert collections.status_code == 200
    assert collections.json()["results"][0]["name"] == "All saved"

    created = client.post("/api/v1/me/collections", {"name": "Recipes"}, format="json")
    assert created.status_code == 201

    moved = client.post(
        f"/api/v1/content/{post.id}/save",
        {"collection_id": created.json()["id"]},
        format="json",
    )
    assert moved.status_code == 200
    assert (
        Save.objects.get(mehfil=mehfil).collection_id == Collection.objects.get(name="Recipes").pk
    )

    saved_list = client.get("/api/v1/me/saved")
    assert saved_list.status_code == 200
    assert saved_list.json()["results"][0]["collection"] == "Recipes"
    assert saved_list.json()["results"][0]["content"]["id"] == str(post.id)

    unsaved = client.delete(f"/api/v1/content/{post.id}/save")
    assert unsaved.json()["saved"] is False


def test_save_into_unknown_collection_is_404(fan_client, post):
    client, _mehfil = fan_client
    response = client.post(
        f"/api/v1/content/{post.id}/save",
        {"collection_id": "00000000-0000-0000-0000-000000000000"},
        format="json",
    )
    assert response.status_code == 404


def test_duplicate_collection_name_is_a_400(fan_client, post):
    client, _mehfil = fan_client
    client.post("/api/v1/me/collections", {"name": "Recipes"}, format="json")
    response = client.post("/api/v1/me/collections", {"name": "Recipes"}, format="json")
    assert response.status_code == 400


def test_repost_endpoints(fan_client, post):
    client, mehfil = fan_client

    reposted = client.post(f"/api/v1/content/{post.id}/repost")
    assert reposted.status_code == 200
    assert reposted.json()["repost_count"] == 1
    assert Repost.objects.filter(mehfil=mehfil).count() == 1

    undone = client.delete(f"/api/v1/content/{post.id}/repost")
    assert undone.json()["repost_count"] == 0


def test_cannot_repost_own_content(creator, post):
    owner_client = APIClient()
    owner_client.force_login(post.mehfil.owner)
    response = owner_client.post(f"/api/v1/content/{post.id}/repost")
    assert response.status_code == 400


def test_view_endpoint_counts_once(anon_client, post):
    first = anon_client.post(f"/api/v1/content/{post.id}/view")
    second = anon_client.post(f"/api/v1/content/{post.id}/view")

    assert first.status_code == 200
    assert first.json()["counted"] is True
    assert second.json()["counted"] is False


def test_view_endpoint_404_for_invisible_content(anon_client, creator):
    mehfil, user = creator
    private = published_post(mehfil, user, caption="secret", visibility=Visibility.PRIVATE)
    assert anon_client.post(f"/api/v1/content/{private.id}/view").status_code == 404


def test_engagement_endpoints_404_for_unknown_content(fan_client):
    client, _mehfil = fan_client
    missing = "00000000-0000-0000-0000-000000000000"
    assert client.post(f"/api/v1/content/{missing}/like").status_code == 404
    assert client.post(f"/api/v1/content/{missing}/view").status_code == 404
