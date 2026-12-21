"""Trending scores, Redis-backed ordering and the database fallback."""

from __future__ import annotations

import datetime as dt

import pytest
from freezegun import freeze_time

from apps.content.models import Content
from apps.discovery import redis_store, services
from apps.discovery.tasks import refresh_trending
from apps.engagement.tests.helpers import published_post

pytestmark = pytest.mark.django_db


@pytest.fixture
def world(make_mehfil, make_user):
    creator_user = make_user(email="creator@example.com")
    creator = make_mehfil(owner=creator_user, handle="trendcreator")
    viewer_user = make_user(email="viewer@example.com")
    viewer = make_mehfil(owner=viewer_user, handle="trendviewer")
    return {"creator": creator, "creator_user": creator_user, "viewer": viewer}


def test_score_rewards_engagement_and_decays_with_age(world):
    post = published_post(world["creator"], world["creator_user"], caption="score")
    Content.objects.filter(pk=post.pk).update(like_count=10, comment_count=5, view_count=100)
    post.refresh_from_db()
    now = post.published_at

    fresh = services.trending_score(post, now=now)
    older = services.trending_score(post, now=now + dt.timedelta(hours=24))

    assert fresh > older > 0
    assert fresh == pytest.approx((10 * 1 + 5 * 2 + 100 * 0.1) / (2**1.5), rel=1e-6)


def test_refresh_writes_the_sorted_set(world):
    post = published_post(world["creator"], world["creator_user"], caption="ranked")
    Content.objects.filter(pk=post.pk).update(like_count=50)

    assert refresh_trending() >= 1

    rows = redis_store.top_scores(10)
    assert rows
    assert rows[0][0] == str(post.pk)


def test_explore_returns_visible_trending_content(world):
    popular = published_post(world["creator"], world["creator_user"], caption="popular")
    Content.objects.filter(pk=popular.pk).update(like_count=100)
    quiet = published_post(world["creator"], world["creator_user"], caption="quiet")
    refresh_trending()

    items = services.explore_queryset(world["viewer"], limit=10)

    assert [item.caption for item in items] == ["popular", "quiet"]
    assert quiet.pk != popular.pk


def test_explore_falls_back_to_the_database_when_redis_is_empty(world):
    redis_store.clear_scores()
    post = published_post(world["creator"], world["creator_user"], caption="fallback")
    Content.objects.filter(pk=post.pk).update(like_count=7)

    items = services.explore_queryset(world["viewer"], limit=5)

    assert [item.caption for item in items] == ["fallback"]


def test_explore_skips_content_the_viewer_may_not_see(world):
    private = published_post(
        world["creator"], world["creator_user"], caption="secret", visibility="private"
    )
    Content.objects.filter(pk=private.pk).update(like_count=500)
    refresh_trending()

    assert services.explore_queryset(world["viewer"], limit=5) == []


def test_explore_ignores_content_older_than_the_window(world):
    post = published_post(world["creator"], world["creator_user"], caption="ancient")
    old = dt.datetime(2020, 1, 1, tzinfo=dt.UTC)
    Content.objects.filter(pk=post.pk).update(published_at=old)

    with freeze_time(dt.datetime(2026, 12, 21, tzinfo=dt.UTC)):
        refresh_trending()

    assert redis_store.top_scores(10) == []


def test_explore_endpoint(world, anon_client):
    post = published_post(world["creator"], world["creator_user"], caption="endpoint")
    Content.objects.filter(pk=post.pk).update(like_count=10)
    refresh_trending()

    response = anon_client.get("/api/v1/feed/explore?limit=5")

    assert response.status_code == 200
    assert response.json()["results"][0]["caption"] == "endpoint"


def test_explore_limit_is_clamped(anon_client):
    assert anon_client.get("/api/v1/feed/explore?limit=999").status_code == 200
    assert anon_client.get("/api/v1/feed/explore?limit=abc").status_code == 200
