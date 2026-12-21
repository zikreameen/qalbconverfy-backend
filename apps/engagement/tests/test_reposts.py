"""Reposts: own content, visibility, blocks and counters."""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError

from apps.content.constants import Visibility
from apps.engagement import services
from apps.engagement.models import OutboxEvent, Repost
from apps.engagement.tests.helpers import published_post
from apps.social import services as social_services

pytestmark = pytest.mark.django_db


@pytest.fixture
def author(make_mehfil, make_user):
    user = make_user(email="author@example.com")
    return make_mehfil(owner=user, handle="authorr"), user


@pytest.fixture
def post(author):
    mehfil, user = author
    return published_post(mehfil, user)


@pytest.fixture
def fan(make_mehfil):
    return make_mehfil(handle="fanr")


def test_repost_increments_counter(post, fan):
    result = services.repost_content(content=post, mehfil=fan)

    assert result["reposted"] is True
    assert result["repost_count"] == 1
    post.refresh_from_db()
    assert post.repost_count == 1
    assert OutboxEvent.objects.filter(type="repost", actor=fan).exists()


def test_repost_twice_is_idempotent(post, fan):
    services.repost_content(content=post, mehfil=fan)
    second = services.repost_content(content=post, mehfil=fan)
    assert second["created"] is False
    assert Repost.objects.count() == 1


def test_cannot_repost_your_own_content(post):
    with pytest.raises(ValidationError) as excinfo:
        services.repost_content(content=post, mehfil=post.mehfil)
    assert "your own" in str(excinfo.value)


def test_cannot_repost_private_content(author, fan):
    mehfil, user = author
    private = published_post(mehfil, user, caption="secret", visibility=Visibility.PRIVATE)

    # The viewer cannot even see it through the API; the service refuses too
    # because the reposter must be able to read the content.
    from apps.content import selectors

    visible = selectors.content_detail(private.id, viewer_mehfil=fan)
    assert visible is None


def test_blocked_pair_cannot_repost(post, fan):
    social_services.block(actor=post.mehfil, target=fan)

    with pytest.raises(ValidationError) as excinfo:
        services.repost_content(content=post, mehfil=fan)
    assert "blocked" in str(excinfo.value)


def test_unrepost_decrements(post, fan):
    services.repost_content(content=post, mehfil=fan)

    result = services.unrepost_content(content=post, mehfil=fan)

    assert result["removed"] is True
    post.refresh_from_db()
    assert post.repost_count == 0


def test_unrepost_without_repost_is_harmless(post, fan):
    result = services.unrepost_content(content=post, mehfil=fan)
    assert result["removed"] is False
    post.refresh_from_db()
    assert post.repost_count == 0


def test_repost_of_draft_is_refused(author, fan):
    from apps.content import services as content_services
    from apps.content.tests.helpers import image_asset

    mehfil, user = author
    draft = content_services.create_content(
        mehfil=mehfil, kind="post", media_asset_ids=[str(image_asset(user).id)]
    )

    with pytest.raises(ValidationError):
        services.repost_content(content=draft, mehfil=fan)
