"""Device sessions: listing, revoking, and last-seen bookkeeping."""

from __future__ import annotations

import datetime as dt

import pytest
from django.test import Client
from django.utils import timezone

from apps.accounts.constants import SecurityEventType
from apps.accounts.models import LoginSession, SecurityEvent
from apps.accounts.tests.helpers import STRONG_PASSWORD

pytestmark = pytest.mark.django_db

LOGIN_URL = "/_allauth/browser/v1/auth/login"
SESSIONS_URL = "/api/v1/me/sessions"
REVOKE_OTHERS_URL = "/api/v1/me/sessions/revoke-others"


def login(client: Client, user) -> None:
    response = client.post(
        LOGIN_URL,
        {"email": user.email, "password": STRONG_PASSWORD},
        content_type="application/json",
    )
    assert response.status_code == 200


def test_login_creates_one_session_and_marks_it_current(user):
    client = Client()
    login(client, user)

    response = client.get(SESSIONS_URL)

    assert response.status_code == 200
    results = response.json()["results"]
    assert len(results) == 1
    assert results[0]["is_current"] is True
    assert results[0]["device_name"]
    assert set(results[0]) == {
        "id",
        "device_name",
        "ip_address",
        "user_agent",
        "created_at",
        "last_seen",
        "is_current",
    }


def test_two_devices_are_listed_and_one_can_be_revoked(user):
    first, second = Client(), Client()
    login(first, user)
    login(second, user)
    assert LoginSession.objects.filter(user=user, revoked_at__isnull=True).count() == 2

    first_key = first.cookies["qalb_session"].value
    target = LoginSession.objects.exclude(session_key=first_key).get(user=user)
    response = first.delete(f"{SESSIONS_URL}/{target.id}")

    assert response.status_code == 204
    target.refresh_from_db()
    assert target.revoked_at is not None
    assert second.get("/api/v1/me").status_code == 403  # that session is gone
    assert first.get("/api/v1/me").status_code == 200
    assert SecurityEvent.objects.filter(user=user, type=SecurityEventType.SESSION_REVOKED).exists()


def test_revoke_unknown_session_returns_404(user):
    client = Client()
    login(client, user)

    response = client.delete(f"{SESSIONS_URL}/00000000-0000-0000-0000-000000000000")

    assert response.status_code == 404


def test_revoking_your_own_session_signs_you_out(user):
    client = Client()
    login(client, user)
    own = LoginSession.objects.get(user=user)

    response = client.delete(f"{SESSIONS_URL}/{own.id}")

    assert response.status_code == 204
    assert client.get("/api/v1/me").status_code == 403


def test_revoke_others_keeps_the_current_session(user):
    first, second, third = Client(), Client(), Client()
    for client in (first, second, third):
        login(client, user)

    response = first.post(REVOKE_OTHERS_URL)

    assert response.status_code == 200
    assert response.json()["revoked"] == 2
    assert LoginSession.objects.filter(user=user, revoked_at__isnull=True).count() == 1
    assert first.get("/api/v1/me").status_code == 200
    assert second.get("/api/v1/me").status_code == 403


def test_last_seen_is_refreshed_at_most_once_a_minute(user):
    client = Client()
    login(client, user)
    session = LoginSession.objects.get(user=user)
    stale = timezone.now() - dt.timedelta(minutes=5)
    LoginSession.objects.filter(id=session.id).update(last_seen=stale)

    client.get("/api/v1/me")
    session.refresh_from_db()
    assert session.last_seen > stale

    fresh = session.last_seen
    client.get("/api/v1/me")
    session.refresh_from_db()
    assert session.last_seen == fresh
