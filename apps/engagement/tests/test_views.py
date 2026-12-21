"""View counting: dedupe, buffering and the flush task."""

from __future__ import annotations

import pytest
from django.core.cache import cache

from apps.content.models import Content
from apps.engagement import services
from apps.engagement.models import PendingView
from apps.engagement.tasks import flush_view_counts
from apps.engagement.tests.helpers import published_post

pytestmark = pytest.mark.django_db


@pytest.fixture
def author(make_mehfil, make_user):
    user = make_user(email="author@example.com")
    return make_mehfil(owner=user, handle="authorv"), user


@pytest.fixture
def post(author):
    mehfil, user = author
    return published_post(mehfil, user)


def test_first_view_counts(post):
    assert services.record_view(content=post, key="m:someone") is True
    assert PendingView.objects.filter(content=post).exists()


def test_second_view_within_24h_does_not_count(post):
    services.record_view(content=post, key="m:someone")
    assert services.record_view(content=post, key="m:someone") is False


def test_different_viewers_count_separately(post):
    assert services.record_view(content=post, key="m:one") is True
    assert services.record_view(content=post, key="m:two") is True


def test_anonymous_fingerprint_keys(post):
    from apps.engagement.services import viewer_key

    first = viewer_key(mehfil=None, ip="203.0.113.7", user_agent="UA-1")
    same = viewer_key(mehfil=None, ip="203.0.113.7", user_agent="UA-1")
    other = viewer_key(mehfil=None, ip="203.0.113.8", user_agent="UA-1")

    assert first == same
    assert first != other
    assert first.startswith("a:")
    assert viewer_key(mehfil=post.mehfil, ip=None, user_agent=None).startswith("m:")


def test_flush_moves_buffered_counts_into_the_database(post):
    services.record_view(content=post, key="m:one")
    services.record_view(content=post, key="m:two")

    assert flush_view_counts() == 1

    post.refresh_from_db()
    assert post.view_count == 2
    assert not PendingView.objects.exists()
    assert cache.get(f"engagement:view:buffer:{post.pk}") is None


def test_flush_is_idempotent(post):
    services.record_view(content=post, key="m:one")
    flush_view_counts()
    flush_view_counts()

    post.refresh_from_db()
    assert post.view_count == 1


def test_flush_accumulates_across_windows(post):
    services.record_view(content=post, key="m:one")
    flush_view_counts()
    services.record_view(content=post, key="m:two")
    flush_view_counts()

    post.refresh_from_db()
    assert post.view_count == 2


def test_flush_skips_content_without_a_buffer(post):
    PendingView.objects.create(content=post)
    assert flush_view_counts() == 0
    post.refresh_from_db()
    assert post.view_count == 0


def test_view_count_is_not_derived_from_rows(post):
    """Counters are denormalised; the task writes with F() so reads stay cheap."""
    services.record_view(content=post, key="m:one")
    flush_view_counts()
    Content.objects.filter(pk=post.pk).update(view_count=10)
    services.record_view(content=post, key="m:two")
    flush_view_counts()
    post.refresh_from_db()
    assert post.view_count == 11
