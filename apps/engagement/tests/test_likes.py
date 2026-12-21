"""Likes: counters, idempotency, uniqueness and concurrency."""

from __future__ import annotations

import threading

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, connections, transaction

from apps.content.models import Content
from apps.engagement import services
from apps.engagement.models import Like, OutboxEvent
from apps.engagement.tests.helpers import published_post

pytestmark = pytest.mark.django_db


@pytest.fixture
def author(make_mehfil, make_user):
    user = make_user(email="author@example.com")
    return make_mehfil(owner=user, handle="authorx"), user


@pytest.fixture
def post(author):
    mehfil, user = author
    return published_post(mehfil, user)


@pytest.fixture
def fan(make_mehfil):
    return make_mehfil(handle="fanx")


def test_like_increments_counter_and_writes_outbox(post, fan):
    result = services.like_content(content=post, mehfil=fan)

    assert result["liked"] is True
    assert result["created"] is True
    assert result["like_count"] == 1
    assert Like.objects.filter(content=post, mehfil=fan).count() == 1
    assert OutboxEvent.objects.filter(type="like", actor=fan, content=post).exists()


def test_liking_twice_is_idempotent(post, fan):
    services.like_content(content=post, mehfil=fan)
    second = services.like_content(content=post, mehfil=fan)

    assert second["created"] is False
    assert second["like_count"] == 1
    assert Like.objects.count() == 1
    assert OutboxEvent.objects.filter(type="like").count() == 1


def test_unlike_decrements_and_is_idempotent(post, fan):
    services.like_content(content=post, mehfil=fan)

    first = services.unlike_content(content=post, mehfil=fan)
    second = services.unlike_content(content=post, mehfil=fan)

    assert first["like_count"] == 0
    assert second["removed"] is False
    assert second["like_count"] == 0
    assert OutboxEvent.objects.filter(type="unlike").count() == 1


def test_counter_never_goes_negative(post, fan):
    Content.objects.filter(pk=post.pk).update(like_count=0)
    services.unlike_content(content=post, mehfil=fan)
    post.refresh_from_db()
    assert post.like_count == 0


def test_two_people_like_the_same_post(post, fan, make_mehfil):
    other = make_mehfil(handle="fan2x")
    services.like_content(content=post, mehfil=fan)
    services.like_content(content=post, mehfil=other)
    post.refresh_from_db()
    assert post.like_count == 2


def test_database_rejects_duplicate_likes(post, fan):
    Like.objects.create(content=post, mehfil=fan)
    with pytest.raises(IntegrityError), transaction.atomic():
        Like.objects.create(content=post, mehfil=fan)


def test_cannot_like_unpublished_content(author, fan):
    from apps.content import services as content_services

    mehfil, _user = author
    draft = content_services.create_content(mehfil=mehfil, kind="community", caption="draft only")
    with pytest.raises(ValidationError):
        services.like_content(content=draft, mehfil=fan)


def test_cannot_like_expired_story(author, fan):
    import datetime as dt

    from django.utils import timezone

    from apps.content.models import Content as ContentModel

    mehfil, user = author
    story = published_post(mehfil, user, kind="story")
    ContentModel.objects.filter(pk=story.pk).update(
        expires_at=timezone.now() - dt.timedelta(minutes=1)
    )
    story.refresh_from_db()

    with pytest.raises(ValidationError):
        services.like_content(content=story, mehfil=fan)


@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(
    connection.vendor == "sqlite", reason="SQLite locks the whole database for writes"
)
def test_concurrent_likes_count_once(make_mehfil, make_user):
    """Two threads like at the same time: one row, counter 1."""
    owner_user = make_user(email="concurrent-author@example.com")
    author_mehfil = make_mehfil(owner=owner_user, handle="conc-author")
    post = published_post(author_mehfil, owner_user, caption="concurrent")
    fan = make_mehfil(owner=make_user(email="concurrent-fan@example.com"), handle="conc-fan")
    barrier = threading.Barrier(2)
    errors: list[Exception] = []

    def worker() -> None:
        try:
            barrier.wait(timeout=5)
            services.like_content(
                content=Content.objects.get(pk=post.pk), mehfil=type(fan).objects.get(pk=fan.pk)
            )
        except Exception as exc:
            errors.append(exc)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)

    post.refresh_from_db()
    assert not errors
    assert Like.objects.filter(content=post, mehfil=fan).count() == 1
    assert post.like_count == 1
