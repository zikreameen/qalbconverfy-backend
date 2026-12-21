"""Outbox relay -> notifications, preferences, quiet hours and digests."""

from __future__ import annotations

import datetime as dt

import pytest
from django.core import mail
from freezegun import freeze_time

from apps.engagement import services as engagement
from apps.engagement.models import OutboxEvent
from apps.engagement.tests.helpers import published_post
from apps.notifications import services
from apps.notifications.constants import NotificationType
from apps.notifications.models import Notification, NotificationPreference
from apps.social import services as social

pytestmark = pytest.mark.django_db


@pytest.fixture
def world(make_mehfil, make_user):
    author_user = make_user(email="author@example.com")
    author = make_mehfil(owner=author_user, handle="notifauthor")
    fan = make_mehfil(owner=make_user(email="fan@example.com"), handle="notiffan")
    return {"author": author, "author_user": author_user, "fan": fan}


def test_like_creates_a_notification(world):
    post = published_post(world["author"], world["author_user"], caption="like me")
    engagement.like_content(content=post, mehfil=world["fan"])

    created = services.relay_outbox()

    assert created == 1
    notification = Notification.objects.get()
    assert notification.recipient_id == world["author"].pk
    assert notification.actor_id == world["fan"].pk
    assert notification.type == NotificationType.LIKE


def test_self_actions_are_never_notified(world):
    post = published_post(world["author"], world["author_user"], caption="mine")
    engagement.like_content(content=post, mehfil=world["author"])

    assert services.relay_outbox() == 0
    assert Notification.objects.count() == 0


def test_comment_and_reply_notify_the_right_people(world, make_mehfil):
    post = published_post(world["author"], world["author_user"], caption="comment me")
    commenter = world["fan"]
    comment = engagement.create_comment(content=post, author=commenter, text="first")
    other = make_mehfil(
        owner=world["author_user"].__class__.objects.create(
            email="replier@example.com", display_name="Replier", date_of_birth=dt.date(1995, 1, 1)
        ),
        handle="replier",
    )
    engagement.create_comment(content=post, author=other, text="reply", parent=comment)

    services.relay_outbox()

    recipients = set(Notification.objects.values_list("recipient_id", flat=True))
    assert world["author"].pk in recipients  # content author gets both
    assert commenter.pk in recipients  # the parent author gets the reply


def test_follow_and_mention_notifications(world, make_mehfil):
    social.follow(actor=world["fan"], target=world["author"])
    post = published_post(world["fan"], world["fan"].owner, caption="hello @notifauthor")
    assert post.mentions.count() == 1

    services.relay_outbox()

    types = set(Notification.objects.values_list("type", flat=True))
    assert NotificationType.FOLLOW in types
    assert NotificationType.MENTION in types


def test_relay_is_idempotent(world):
    post = published_post(world["author"], world["author_user"], caption="once")
    engagement.like_content(content=post, mehfil=world["fan"])

    services.relay_outbox()
    services.relay_outbox()

    assert Notification.objects.count() == 1
    assert OutboxEvent.objects.filter(processed_at__isnull=True).count() == 0


def test_inapp_preference_off_suppresses_the_row(world):
    post = published_post(world["author"], world["author_user"], caption="off")
    services.update_preference(world["author"], {"inapp": False})
    engagement.like_content(content=post, mehfil=world["fan"])

    services.relay_outbox()

    assert Notification.objects.count() == 0


def test_quiet_hours_keep_the_row_but_skip_email(world):
    post = published_post(world["author"], world["author_user"], caption="quiet")
    preference = services.get_preference(world["author"])
    preference.email = True
    preference.quiet_hours_start = dt.time(0, 0)
    preference.quiet_hours_end = dt.time(23, 59)
    preference.save()
    engagement.like_content(content=post, mehfil=world["fan"])

    services.relay_outbox()

    assert Notification.objects.count() == 1
    assert mail.outbox == []


def test_email_is_sent_outside_quiet_hours(world):
    post = published_post(world["author"], world["author_user"], caption="loud")
    preference = services.get_preference(world["author"])
    preference.email = True
    preference.save()
    engagement.like_content(content=post, mehfil=world["fan"])

    services.relay_outbox()

    assert len(mail.outbox) == 1
    assert "QalbConverfy" in mail.outbox[0].subject


def test_digest_preference_defers_delivery(world):
    post = published_post(world["author"], world["author_user"], caption="digest")
    preference = services.get_preference(world["author"])
    preference.email = True
    preference.digest = "daily"
    preference.save()
    engagement.like_content(content=post, mehfil=world["fan"])

    services.relay_outbox()
    assert mail.outbox == []

    assert services.send_digest(frequency="daily") == 1
    assert len(mail.outbox) == 1


def test_quiet_window_helper(world):
    preference = services.get_preference(world["author"])
    preference.quiet_hours_start = dt.time(22, 0)
    preference.quiet_hours_end = dt.time(6, 0)
    preference.save()

    with freeze_time("2026-12-21 23:30:00"):
        assert services.is_quiet_now(preference) is True
    with freeze_time("2026-12-21 12:00:00"):
        assert services.is_quiet_now(preference) is False


def test_read_state_and_counts(world):
    post = published_post(world["author"], world["author_user"], caption="read")
    engagement.like_content(content=post, mehfil=world["fan"])
    services.relay_outbox()
    notification = Notification.objects.get()

    assert services.unread_count(world["author"]) == 1
    services.mark_read(notification=notification, mehfil=world["author"])
    assert services.unread_count(world["author"]) == 0

    engagement.like_content(content=post, mehfil=world["fan"])
    Notification.objects.create(recipient=world["author"], type="like")
    assert services.mark_all_read(mehfil=world["author"]) == 1


def test_mark_read_rejects_someone_elses_notification(world):
    post = published_post(world["author"], world["author_user"], caption="x")
    engagement.like_content(content=post, mehfil=world["fan"])
    services.relay_outbox()
    notification = Notification.objects.get()

    with pytest.raises(PermissionError):
        services.mark_read(notification=notification, mehfil=world["fan"])


def test_purge_removes_only_old_notifications(world):
    from django.utils import timezone

    Notification.objects.create(recipient=world["author"], type="like")
    old = Notification.objects.create(recipient=world["author"], type="like")
    Notification.objects.filter(pk=old.pk).update(
        created_at=timezone.now() - dt.timedelta(days=120)
    )

    assert services.purge_old_notifications() == 1
    assert Notification.objects.count() == 1


def test_device_registration_and_removal(world):
    device = services.register_device(mehfil=world["fan"], token="tok-1", platform="android")
    again = services.register_device(mehfil=world["fan"], token="tok-1", platform="ios")
    assert device.pk == again.pk
    assert again.platform == "ios"

    assert services.unregister_device(mehfil=world["fan"], token="tok-1") is True
    assert services.unregister_device(mehfil=world["fan"], token="tok-1") is False


def test_preference_update_clears_half_set_quiet_hours(world):
    preference = services.update_preference(world["author"], {"quiet_hours_start": dt.time(22, 0)})
    assert preference.quiet_hours_start is None  # both or neither

    preference = services.update_preference(
        world["author"],
        {"quiet_hours_start": dt.time(22, 0), "quiet_hours_end": dt.time(6, 0)},
    )
    assert preference.quiet_hours_end == dt.time(6, 0)
    assert NotificationPreference.objects.count() == 1
