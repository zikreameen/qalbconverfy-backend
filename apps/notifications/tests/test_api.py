"""Notification endpoints."""

from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from apps.engagement import services as engagement
from apps.engagement.tests.helpers import published_post
from apps.notifications import services

pytestmark = pytest.mark.django_db


@pytest.fixture
def world(make_mehfil, make_user):
    author_user = make_user(email="author@example.com")
    author = make_mehfil(owner=author_user, handle="apialerts")
    fan = make_mehfil(owner=make_user(email="fan@example.com"), handle="apifan")
    client = APIClient()
    client.force_login(author_user)
    return {"author": author, "author_user": author_user, "fan": fan, "client": client}


def test_list_and_unread_count(world):
    post = published_post(world["author"], world["author_user"], caption="alert")
    engagement.like_content(content=post, mehfil=world["fan"])
    services.relay_outbox()

    listing = world["client"].get("/api/v1/me/notifications")
    count = world["client"].get("/api/v1/me/notifications/unread-count")

    assert listing.status_code == 200
    assert listing.json()["results"][0]["type"] == "like"
    assert count.json() == {"unread": 1}

    unread_only = world["client"].get("/api/v1/me/notifications?unread=true")
    assert len(unread_only.json()["results"]) == 1


def test_mark_read_and_read_all(world):
    post = published_post(world["author"], world["author_user"], caption="alert2")
    engagement.like_content(content=post, mehfil=world["fan"])
    services.relay_outbox()
    notification_id = world["client"].get("/api/v1/me/notifications").json()["results"][0]["id"]

    read = world["client"].post(f"/api/v1/me/notifications/{notification_id}/read")
    assert read.status_code == 200
    assert read.json()["read_at"] is not None

    # A new comment produces a fresh event (a repeated like would not).
    engagement.create_comment(content=post, author=world["fan"], text="ping")
    services.relay_outbox()
    all_read = world["client"].post("/api/v1/me/notifications/read-all")
    assert all_read.json()["updated"] == 1


def test_notification_of_someone_else_is_404(world, make_mehfil, make_user):
    post = published_post(world["author"], world["author_user"], caption="alert3")
    engagement.like_content(content=post, mehfil=world["fan"])
    services.relay_outbox()
    notification_id = world["client"].get("/api/v1/me/notifications").json()["results"][0]["id"]

    other = APIClient()
    other.force_login(make_user(email="other@example.com"))
    make_mehfil(owner=other.handler._force_user, handle="otherapi")

    assert other.post(f"/api/v1/me/notifications/{notification_id}/read").status_code == 404


def test_preferences_get_and_patch(world):
    current = world["client"].get("/api/v1/me/notification-preferences")
    assert current.status_code == 200
    assert current.json()["inapp"] is True

    patched = world["client"].patch(
        "/api/v1/me/notification-preferences",
        {
            "email": True,
            "digest": "daily",
            "quiet_hours_start": "22:00:00",
            "quiet_hours_end": "06:00:00",
        },
        format="json",
    )
    assert patched.status_code == 200
    assert patched.json()["email"] is True
    assert patched.json()["digest"] == "daily"


def test_device_register_and_delete(world):
    created = world["client"].post(
        "/api/v1/me/push-devices", {"token": "device-1", "platform": "android"}, format="json"
    )
    assert created.status_code == 201

    removed = world["client"].delete("/api/v1/me/push-devices/device-1")
    assert removed.status_code == 204


def test_endpoints_need_a_mehfil(make_user):
    client = APIClient()
    client.force_login(make_user(email="nomehfil@example.com"))
    assert client.get("/api/v1/me/notifications").status_code == 200
    assert client.get("/api/v1/me/notification-preferences").status_code == 404
