"""Following feed: membership, ordering, cache and pagination."""

from __future__ import annotations

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.discovery import services
from apps.engagement.tests.helpers import published_post
from apps.social import services as social_services

pytestmark = pytest.mark.django_db

FEED_URL = "/api/v1/feed/following"


@pytest.fixture
def world(make_mehfil, make_user):
    creator_user = make_user(email="creator@example.com")
    creator = make_mehfil(owner=creator_user, handle="creatorf")
    stranger_user = make_user(email="stranger@example.com")
    stranger = make_mehfil(owner=stranger_user, handle="strangerf")
    viewer_user = make_user(email="viewer@example.com")
    viewer = make_mehfil(owner=viewer_user, handle="viewerf")
    return {
        "creator": creator,
        "creator_user": creator_user,
        "stranger": stranger,
        "stranger_user": stranger_user,
        "viewer": viewer,
        "viewer_user": viewer_user,
    }


def login(mehfil):
    client = APIClient()
    client.force_login(mehfil.owner)
    return client


def test_feed_contains_followed_and_own_content(world):
    followed_post = published_post(world["creator"], world["creator_user"], caption="followed")
    own_post = published_post(world["viewer"], world["viewer_user"], caption="own")
    published_post(world["stranger"], world["stranger_user"], caption="stranger")
    social_services.follow(actor=world["viewer"], target=world["creator"])

    response = login(world["viewer"]).get(FEED_URL)

    assert response.status_code == 200
    captions = [item["caption"] for item in response.json()["results"]]
    assert captions == ["own", "followed"]
    assert str(followed_post.id) in str(response.json())
    assert str(own_post.id) in str(response.json())


def test_feed_excludes_muted_and_blocked_authors(world):
    published_post(world["creator"], world["creator_user"], caption="muted-author")
    other_user = world["stranger_user"]
    published_post(world["stranger"], other_user, caption="blocked-author")
    social_services.follow(actor=world["viewer"], target=world["creator"])
    social_services.follow(actor=world["viewer"], target=world["stranger"])
    social_services.mute(actor=world["viewer"], target=world["creator"])
    social_services.block(actor=world["viewer"], target=world["stranger"])

    response = login(world["viewer"]).get(FEED_URL)

    assert response.json()["results"] == []


def test_feed_respects_visibility(world):
    published_post(
        world["creator"],
        world["creator_user"],
        caption="followers-only",
        visibility="followers",
    )
    social_services.follow(actor=world["viewer"], target=world["creator"])
    assert login(world["viewer"]).get(FEED_URL).json()["results"][0]["caption"] == "followers-only"

    # A second viewer who does not follow sees nothing.
    stranger_client = login(world["stranger"])
    assert stranger_client.get(FEED_URL).json()["results"] == []


def test_feed_is_newest_first(world):
    social_services.follow(actor=world["viewer"], target=world["creator"])
    published_post(world["creator"], world["creator_user"], caption="first")
    published_post(world["creator"], world["creator_user"], caption="second")

    captions = [item["caption"] for item in login(world["viewer"]).get(FEED_URL).json()["results"]]

    assert captions == ["second", "first"]


def test_feed_requires_a_mehfil(make_user):
    client = APIClient()
    client.force_login(make_user(email="nomehfil@example.com"))
    assert client.get(FEED_URL).status_code == 404


def test_feed_requires_authentication(anon_client):
    assert anon_client.get(FEED_URL).status_code == 403


def test_first_page_is_cached_and_invalidated_on_publish(world):
    social_services.follow(actor=world["viewer"], target=world["creator"])
    published_post(world["creator"], world["creator_user"], caption="first")
    client = login(world["viewer"])

    first = client.get(FEED_URL).json()
    assert len(first["results"]) == 1
    assert cache.get(services.feed_cache_key(world["viewer"])) is not None

    # A new post by the viewer clears their cached page immediately.
    published_post(world["viewer"], world["viewer_user"], caption="own-new")
    second = client.get(FEED_URL).json()
    assert [item["caption"] for item in second["results"]] == ["own-new", "first"]


def test_cursor_pagination_walks_the_feed(world):
    from django.test import override_settings

    social_services.follow(actor=world["viewer"], target=world["creator"])
    for index in range(5):
        published_post(world["creator"], world["creator_user"], caption=f"post-{index}")

    with override_settings(FEED_PAGE_SIZE=2):
        from apps.common.pagination import DefaultCursorPagination

        old_size = DefaultCursorPagination.page_size
        DefaultCursorPagination.page_size = 2
        try:
            client = login(world["viewer"])
            page_one = client.get(FEED_URL).json()
            assert len(page_one["results"]) == 2
            assert page_one["next"]

            page_two = client.get(page_one["next"].replace("http://testserver", "")).json()
            assert len(page_two["results"]) == 2
            ids_one = {item["id"] for item in page_one["results"]}
            ids_two = {item["id"] for item in page_two["results"]}
            assert not ids_one & ids_two  # no duplicates across pages
        finally:
            DefaultCursorPagination.page_size = old_size
