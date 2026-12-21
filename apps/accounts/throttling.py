"""Redis-backed fixed-window rate limiting.

One counter per (scope, dimension, identifier, window). ``cache.add`` +
``cache.incr`` on the Redis backend is atomic, so two workers cannot both win
the same slot. Identifiers are hashed before they reach Redis: no email address
is ever stored as a cache key.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from django.conf import settings
from django.core.cache import cache

from apps.accounts.utils import hash_email


@dataclass(frozen=True)
class Limit:
    max_requests: int
    window_seconds: int


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    count: int
    limit: int
    retry_after: int

    @property
    def remaining(self) -> int:
        return max(self.limit - self.count, 0)


def configured_limits(scope: str) -> dict[str, Limit]:
    raw = settings.AUTH_RATE_LIMITS.get(scope, {})
    return {dimension: Limit(*values) for dimension, values in raw.items()}


def _bucket_key(scope: str, dimension: str, identifier: str, window_seconds: int) -> str:
    now = int(time.time())
    bucket = now // window_seconds
    return f"{settings.RATE_LIMIT_KEY_PREFIX}:{scope}:{dimension}:{identifier}:{bucket}"


def consume(scope: str, dimension: str, identifier: str, limit: Limit) -> RateLimitResult:
    """Count one request against ``limit`` and report whether it is allowed."""
    key = _bucket_key(scope, dimension, identifier, limit.window_seconds)
    timeout = limit.window_seconds + 5
    try:
        count = 1 if cache.add(key, 1, timeout=timeout) else cache.incr(key)
    except ValueError:
        # The key expired between add() and incr(): start a fresh window.
        cache.set(key, 1, timeout=timeout)
        count = 1

    allowed = count <= limit.max_requests
    now = int(time.time())
    retry_after = 0 if allowed else max(limit.window_seconds - (now % limit.window_seconds), 1)
    return RateLimitResult(
        allowed=allowed, count=count, limit=limit.max_requests, retry_after=retry_after
    )


def account_identifier(email: str) -> str:
    """Opaque identifier for the 'account' dimension."""
    return hash_email(email)


def reset(scope: str, dimension: str, identifier: str, limit: Limit | None = None) -> None:
    """Clear the counter for one key. Used by tests and support tooling."""
    windows = {lim.window_seconds for lim in configured_limits(scope).values()}
    if limit is not None:
        windows.add(limit.window_seconds)
    for window in windows or {60}:
        cache.delete(_bucket_key(scope, dimension, identifier, window))
