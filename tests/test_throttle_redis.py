"""Rate limiting against a real Redis (M5-d).

These tests run only when ``CACHE_URL``/``REDIS_URL`` points at a reachable
Redis; on a plain SQLite-only run they skip. CI's PostgreSQL job provides Redis,
so the real backend is exercised there.
"""

from __future__ import annotations

import os
import uuid

import pytest
from django.core.cache import cache
from django.test import Client, override_settings

from apps.accounts import throttling

CACHE_URL = os.environ.get("CACHE_URL") or os.environ.get("REDIS_URL") or ""


def _redis_reachable() -> bool:
    if not CACHE_URL.startswith(("redis://", "rediss://", "unix://")):
        return False
    try:
        import redis

        client = redis.Redis.from_url(CACHE_URL, socket_connect_timeout=1, socket_timeout=1)
        return bool(client.ping())
    except Exception:
        return False


requires_redis = pytest.mark.skipif(
    not _redis_reachable(),
    reason="no reachable Redis at CACHE_URL/REDIS_URL (SQLite-only run)",
)

REDIS_CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": CACHE_URL,
        "KEY_PREFIX": f"qalb-test-{uuid.uuid4().hex[:8]}",
    }
}


@pytest.fixture
def redis_cache():
    with override_settings(CACHES=REDIS_CACHES):
        cache.clear()
        yield cache
        cache.clear()


@requires_redis
@pytest.mark.django_db
def test_consume_counts_atomically_on_redis(redis_cache):
    limit = throttling.Limit(max_requests=2, window_seconds=60)
    identifier = throttling.account_identifier("redis@example.com")

    first = throttling.consume("login", "account", identifier, limit)
    second = throttling.consume("login", "account", identifier, limit)
    third = throttling.consume("login", "account", identifier, limit)

    assert (first.allowed, first.count) == (True, 1)
    assert (second.allowed, second.count) == (True, 2)
    assert third.allowed is False
    assert third.retry_after > 0


@requires_redis
@pytest.mark.django_db
def test_redis_keys_never_contain_the_email(redis_cache):
    import redis

    client = redis.Redis.from_url(CACHE_URL)
    limit = throttling.Limit(max_requests=5, window_seconds=60)
    throttling.consume(
        "login", "account", throttling.account_identifier("secret@example.com"), limit
    )

    prefix = redis_cache.make_key("")  # includes the test key prefix
    keys = [key for key in client.scan_iter(f"{prefix}*") if "rl:" in key.decode()]

    assert keys, "expected a rate-limit key in Redis"
    for key in keys:
        assert "secret@example.com" not in key.decode()
        assert "secret" not in key.decode()


@requires_redis
@pytest.mark.django_db
def test_middleware_answers_429_through_redis(redis_cache, make_user):
    user = make_user(email="redis-limit@example.com")
    client = Client()

    statuses = [
        client.post(
            "/_allauth/browser/v1/auth/login",
            {"email": user.email, "password": "Wrong-Passphrase-11"},
            content_type="application/json",
        ).status_code
        for _ in range(6)
    ]

    assert statuses[:5] == [400] * 5
    assert statuses[5] == 429


@requires_redis
@pytest.mark.django_db
def test_public_read_throttle_uses_the_resolved_client_ip(redis_cache):
    """A spoofed left-most X-Forwarded-For value must not reset the bucket."""
    client = Client()
    url = "/api/v1/mehfils/handle-availability?handle=someone"

    for index in range(120):
        client.get(url, HTTP_X_FORWARDED_FOR=f"10.9.9.{index % 250}, 203.0.113.50")

    blocked = client.get(url, HTTP_X_FORWARDED_FOR="10.9.9.1, 203.0.113.50")

    assert blocked.status_code == 429
