"""Content vocabulary."""

from __future__ import annotations

from django.db import models


class ContentKind(models.TextChoices):
    POST = "post", "Post"
    LOOP = "loop", "Loop"
    VIDEO = "video", "Video"
    STORY = "story", "Story"
    COMMUNITY = "community", "Community post"


class Visibility(models.TextChoices):
    PUBLIC = "public", "Public"
    FOLLOWERS = "followers", "Followers"
    CLOSE_FRIENDS = "close_friends", "Close friends"
    PRIVATE = "private", "Private"


class ContentStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    PROCESSING = "processing", "Processing"
    PUBLISHED = "published", "Published"
    REMOVED = "removed", "Removed"


class ContentLanguage(models.TextChoices):
    EN = "en", "English"
    HI = "hi", "Hindi"
    UR = "ur", "Urdu"
    OTHER = "other", "Other"


class MediaType(models.TextChoices):
    IMAGE = "image", "Image"
    VIDEO = "video", "Video"
    AUDIO = "audio", "Audio"


class ProcessingState(models.TextChoices):
    PENDING = "pending", "Pending"
    READY = "ready", "Ready"
    FAILED = "failed", "Failed"
    SKIPPED = "skipped", "Skipped (no transcode)"
