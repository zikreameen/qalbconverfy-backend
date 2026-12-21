"""Following feed, trending, hashtag pages and search."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import structlog
from django.conf import settings
from django.core.cache import cache
from django.db.models import QuerySet
from django.utils import timezone

from apps.content.models import Content
from apps.discovery import redis_store, selectors
from apps.discovery.constants import FEED_CACHE_PREFIX, HASHTAG_CACHE_PREFIX
from apps.discovery.search_backends import get_search_backend
from apps.mehfils.models import Mehfil

logger = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# Following feed
# ---------------------------------------------------------------------------
def following_feed_queryset(viewer: Mehfil) -> QuerySet[Content]:
    """Content from Mehfils the viewer follows, plus their own.

    Visibility still runs through the content selectors, so a followers-only
    post of someone you follow is visible and a private Mehfil you do not follow
    is not. Muted and blocked Mehfils are removed here.
    """
    author_ids = set(selectors.following_ids(viewer))
    author_ids.add(viewer.pk)
    hidden = selectors.hidden_ids(viewer)

    queryset = selectors.visible_content(viewer).filter(mehfil_id__in=list(author_ids))
    if hidden:
        queryset = queryset.exclude(mehfil_id__in=hidden)
    return queryset.order_by("-published_at", "-id")


def feed_cache_key(viewer: Mehfil) -> str:
    return f"{FEED_CACHE_PREFIX}:following:{viewer.pk}:v1"


def invalidate_feed_cache(mehfil: Mehfil | None) -> None:
    """Drop the author's own first page (their new post must appear at once)."""
    if mehfil is None:
        return
    cache.delete(feed_cache_key(mehfil))


def cache_get_feed(viewer: Mehfil) -> dict | None:
    return cache.get(feed_cache_key(viewer))


def cache_set_feed(viewer: Mehfil, payload: dict) -> None:
    cache.set(feed_cache_key(viewer), payload, timeout=settings.FEED_CACHE_SECONDS)


def hashtag_cache_key(hashtag_key: str) -> str:
    return f"{HASHTAG_CACHE_PREFIX}:{hashtag_key}:v1"


# ---------------------------------------------------------------------------
# Trending / explore
# ---------------------------------------------------------------------------
def trending_score(content: Content, *, now=None) -> float:
    weights = settings.TRENDING_WEIGHTS
    raw = (
        content.like_count * weights["like"]
        + content.comment_count * weights["comment"]
        + content.save_count * weights["save"]
        + content.repost_count * weights["repost"]
        + content.view_count * weights["view"]
    )
    reference = now or timezone.now()
    published = content.published_at or content.created_at
    age_hours = max((reference - published).total_seconds() / 3600.0, 0.0)
    return round(raw / ((age_hours + 2) ** settings.TRENDING_GRAVITY), 6)


def refresh_trending(*, now=None) -> int:
    """Recompute the Redis sorted set from recent published content."""
    reference = now or timezone.now()
    window_start = reference - timedelta(days=settings.TRENDING_MAX_AGE_DAYS)

    queryset = (
        Content.objects.published()
        .not_expired()
        .filter(published_at__gte=window_start)
        .order_by("-published_at")[: settings.TRENDING_REFRESH_LIMIT]
    )
    scores = {str(content.id): trending_score(content, now=reference) for content in queryset}
    written = redis_store.store_scores(scores)
    logger.info("discovery.trending_refreshed", rows=written)
    return written


def trending_content(viewer: Mehfil | None, *, limit: int = 20) -> list[Content]:
    """Top trending content the viewer may actually see, in score order."""
    rows = redis_store.top_scores(limit * 3)
    if rows:
        ids = [row[0] for row in rows]
        allowed = {
            str(content_id): content
            for content_id in ids
            for content in selectors.visible_content(viewer).filter(id=content_id)
        }
        ordered = [allowed[content_id] for content_id in ids if content_id in allowed]
        if ordered:
            return ordered[:limit]

    # Redis empty (cold start) or everything filtered out: fall back to the
    # database with the same weighting computed inline.
    return list(
        selectors.visible_content(viewer).order_by("-like_count", "-view_count", "-published_at")[
            :limit
        ]
    )


def explore_queryset(viewer: Mehfil | None, *, limit: int = 20) -> list[Content]:
    return trending_content(viewer, limit=limit)


# ---------------------------------------------------------------------------
# Hashtags
# ---------------------------------------------------------------------------
def hashtag_feed(hashtag_key: str, viewer: Mehfil | None) -> QuerySet[Content]:
    return selectors.hashtag_content(hashtag_key, viewer).order_by("-published_at", "-id")


def normalise_hashtag(raw: str) -> str:
    from apps.content.parsing import normalize_tag

    return normalize_tag((raw or "").lstrip("#"))


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------
def search_content(query: str, viewer: Mehfil | None, *, limit: int = 20) -> list[Content]:
    backend = get_search_backend()
    base = selectors.visible_content(viewer)
    return list(backend.search_content(base, query)[:limit])


def search_mehfils(query: str, viewer: Mehfil | None, *, limit: int = 20) -> list[Mehfil]:
    backend = get_search_backend()
    base = selectors.searchable_mehfils()
    if viewer is not None:
        hidden = selectors.hidden_ids(viewer)
        if hidden:
            base = base.exclude(pk__in=hidden)
    return list(backend.search_mehfils(base, query)[:limit])


def discovery_summary(viewer: Mehfil | None) -> dict[str, Any]:
    return {
        "trending": len(redis_store.top_scores(50)),
        "following_authors": len(selectors.following_ids(viewer)) if viewer else 0,
    }
