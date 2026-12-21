"""Redis (locmem in tests) rate limits on the auth endpoints."""

from __future__ import annotations

import pytest
from django.test import Client

from apps.accounts import throttling
from apps.accounts.tests.helpers import STRONG_PASSWORD

pytestmark = pytest.mark.django_db

LOGIN_URL = "/_allauth/browser/v1/auth/login"
SIGNUP_URL = "/api/v1/accounts/signup"


def test_login_is_limited_per_account(make_user):
    user = make_user(email="limit@example.com")
    client = Client()

    statuses = [
        client.post(
            LOGIN_URL,
            {"email": user.email, "password": "Wrong-Passphrase-11"},
            content_type="application/json",
        ).status_code
        for _ in range(6)
    ]

    assert statuses[:5] == [400] * 5
    assert statuses[5] == 429


def test_rate_limited_response_uses_the_error_envelope(make_user):
    user = make_user(email="envelope@example.com")
    client = Client()
    for _ in range(5):
        client.post(
            LOGIN_URL,
            {"email": user.email, "password": "Wrong-Passphrase-11"},
            content_type="application/json",
        )

    response = client.post(
        LOGIN_URL,
        {"email": user.email, "password": STRONG_PASSWORD},
        content_type="application/json",
    )

    assert response.status_code == 429
    payload = response.json()["error"]
    assert payload["code"] == "rate_limited"
    assert payload["details"]["retry_after"] > 0
    assert response["Retry-After"] == str(payload["details"]["retry_after"])
    assert response["Cache-Control"] == "no-store"
    assert payload["request_id"]


def test_signup_is_limited_per_ip(api_client):
    payload = {
        "email": "spam@example.com",
        "password": STRONG_PASSWORD,
        "display_name": "Spam",
        "date_of_birth": "1990-01-01",
        "locale": "en",
        "accept_terms": True,
        "accept_privacy": True,
    }
    statuses = []
    for index in range(11):
        payload["email"] = f"spam{index}@example.com"
        statuses.append(api_client.post(SIGNUP_URL, payload, format="json").status_code)

    assert statuses[:10] == [200] * 10
    assert statuses[10] == 429


def test_limits_are_scoped_per_dimension():
    limit = throttling.Limit(max_requests=2, window_seconds=60)
    identifier = throttling.account_identifier("a@example.com")

    assert throttling.consume("login", "account", identifier, limit).allowed is True
    assert throttling.consume("login", "account", identifier, limit).allowed is True
    third = throttling.consume("login", "account", identifier, limit)
    assert third.allowed is False
    assert third.retry_after > 0
    # A different scope has its own counter.
    assert throttling.consume("signup", "account", identifier, limit).allowed is True


def test_reset_clears_the_window():
    limit = throttling.Limit(max_requests=1, window_seconds=60)
    identifier = throttling.account_identifier("b@example.com")
    throttling.consume("login", "account", identifier, limit)
    assert throttling.consume("login", "account", identifier, limit).allowed is False

    throttling.reset("login", "account", identifier, limit)

    assert throttling.consume("login", "account", identifier, limit).allowed is True


def test_consume_recovers_when_the_bucket_disappears(monkeypatch):
    from django.core.cache import cache

    limit = throttling.Limit(max_requests=3, window_seconds=60)
    identifier = throttling.account_identifier("c@example.com")

    def gone(*args, **kwargs):
        raise ValueError("key vanished")

    monkeypatch.setattr(cache, "add", lambda *a, **k: False)
    monkeypatch.setattr(cache, "incr", gone)

    result = throttling.consume("login", "account", identifier, limit)

    assert result.allowed is True
    assert result.count == 1
