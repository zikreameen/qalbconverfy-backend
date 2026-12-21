"""Scheduled publishing, story expiry and the transcode seam."""

from __future__ import annotations

import datetime as dt

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone
from freezegun import freeze_time

from apps.content import services
from apps.content.constants import ContentStatus
from apps.content.models import Content
from apps.content.tasks import expire_stories, publish_scheduled_content, transcode_media
from apps.content.tests.helpers import image_asset

pytestmark = pytest.mark.django_db


@pytest.fixture
def creator(make_mehfil, user):
    return make_mehfil(owner=user, handle="scheduler")


def test_future_content_stays_draft(creator, user):
    content = services.create_content(
        mehfil=creator,
        kind="post",
        media_asset_ids=[str(image_asset(user).id)],
        scheduled_at=timezone.now() + dt.timedelta(hours=1),
    )

    assert publish_scheduled_content() == 0
    content.refresh_from_db()
    assert content.status == ContentStatus.DRAFT


def test_due_content_is_published_once(creator, user):
    content = services.create_content(
        mehfil=creator,
        kind="post",
        media_asset_ids=[str(image_asset(user).id)],
        scheduled_at=timezone.now() + dt.timedelta(minutes=5),
    )

    with freeze_time(timezone.now() + dt.timedelta(minutes=10)):
        assert publish_scheduled_content() == 1
        assert publish_scheduled_content() == 0  # idempotent

    content.refresh_from_db()
    assert content.status == ContentStatus.PUBLISHED
    assert content.published_at is not None


def test_scheduling_in_the_past_is_rejected(creator, user):
    with pytest.raises(ValidationError) as excinfo:
        services.create_content(
            mehfil=creator,
            kind="post",
            media_asset_ids=[str(image_asset(user).id)],
            scheduled_at=timezone.now() - dt.timedelta(minutes=1),
        )
    assert "scheduled_at" in excinfo.value.message_dict


def test_stories_cannot_be_scheduled(creator, user):
    with pytest.raises(ValidationError):
        services.create_content(
            mehfil=creator,
            kind="story",
            media_asset_ids=[str(image_asset(user).id)],
            scheduled_at=timezone.now() + dt.timedelta(minutes=5),
        )


def test_publishing_a_story_sets_a_24_hour_expiry(creator, user):
    content = services.create_content(
        mehfil=creator, kind="story", media_asset_ids=[str(image_asset(user).id)]
    )

    published = services.publish_content(content=content)

    assert published.expires_at is not None
    delta = published.expires_at - published.published_at
    assert dt.timedelta(hours=23, minutes=59) < delta <= dt.timedelta(hours=24)


def test_publish_is_idempotent(creator, user):
    content = services.create_content(
        mehfil=creator, kind="post", media_asset_ids=[str(image_asset(user).id)]
    )
    first = services.publish_content(content=content)
    second = services.publish_content(content=first)
    assert first.published_at == second.published_at


def test_expire_stories_soft_deletes_old_stories(creator, user):
    story = services.create_content(
        mehfil=creator, kind="story", media_asset_ids=[str(image_asset(user).id)]
    )
    services.publish_content(content=story)

    with freeze_time(timezone.now() + dt.timedelta(hours=25)):
        assert expire_stories() == 1
        assert expire_stories() == 0  # idempotent

    story.refresh_from_db()
    assert story.deleted_at is not None


def test_deleted_content_cannot_be_published(creator, user):
    content = services.create_content(
        mehfil=creator, kind="post", media_asset_ids=[str(image_asset(user).id)]
    )
    services.soft_delete_content(content=content)

    with pytest.raises(ValidationError):
        services.publish_content(content=content)


def test_transcode_task_is_an_honest_stub():
    with pytest.raises(NotImplementedError) as excinfo:
        transcode_media("00000000-0000-0000-0000-000000000000")
    assert "M6" in str(excinfo.value)


def test_soft_delete_is_idempotent(creator, user):
    content = services.create_content(
        mehfil=creator, kind="post", media_asset_ids=[str(image_asset(user).id)]
    )
    services.soft_delete_content(content=content)
    first_deleted_at = Content.objects.get(id=content.id).deleted_at
    services.soft_delete_content(content=content)
    assert Content.objects.get(id=content.id).deleted_at == first_deleted_at
