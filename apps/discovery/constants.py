"""Discovery vocabulary."""

from __future__ import annotations

from django.db import models


class FeedKind(models.TextChoices):
    FOLLOWING = "following", "Following"
    EXPLORE = "explore", "Explore"


TRENDING_ZSET_KEY = "discovery:trending"
TRENDING_CACHE_VERSION_KEY = "discovery:trending:version"
FEED_CACHE_PREFIX = "discovery:feed"
HASHTAG_CACHE_PREFIX = "discovery:hashtag"
