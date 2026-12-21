"""Trending score storage.

Production uses a Redis sorted set (``ZADD`` / ``ZREVRANGE``). When the cache
backend is not Redis (the offline test run uses locmem) the same API is served
from a sorted list in the cache, so behaviour and tests stay identical.
"""

from __future__ import annotations

from typing import Any

from django.core.cache import cache

from apps.discovery.constants import TRENDING_ZSET_KEY

TRENDING_FALLBACK_TIMEOUT = 900


def _redis_client() -> Any | None:
    """Return the raw redis client behind Django's cache, when there is one."""
    backend = getattr(cache, "_cache", None)
    get_client = getattr(backend, "get_client", None)
    if get_client is None:
        return None
    try:
        return get_client(write=True)
    except Exception:
        return None


def store_scores(scores: dict[str, float]) -> int:
    """Replace the trending set with ``scores`` (member -> score)."""
    client = _redis_client()
    if client is not None:
        pipe = client.pipeline()
        pipe.delete(TRENDING_ZSET_KEY)
        if scores:
            pipe.zadd(TRENDING_ZSET_KEY, dict(scores))
        pipe.execute()
        return len(scores)

    ordered = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    cache.set(TRENDING_ZSET_KEY, ordered, timeout=TRENDING_FALLBACK_TIMEOUT)
    return len(ordered)


def top_scores(limit: int) -> list[tuple[str, float]]:
    """Highest scoring members first."""
    client = _redis_client()
    if client is not None:
        rows = client.zrevrange(TRENDING_ZSET_KEY, 0, max(limit - 1, 0), withscores=True)
        return [
            (member.decode() if isinstance(member, bytes) else str(member), float(score))
            for member, score in rows
        ]

    stored = cache.get(TRENDING_ZSET_KEY) or []
    return [(str(member), float(score)) for member, score in stored[:limit]]


def clear_scores() -> None:
    client = _redis_client()
    if client is not None:
        client.delete(TRENDING_ZSET_KEY)
        return
    cache.delete(TRENDING_ZSET_KEY)
