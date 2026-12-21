"""Media vocabulary."""

from __future__ import annotations

from django.db import models


class MediaKind(models.TextChoices):
    IMAGE = "image", "Image"
    VIDEO = "video", "Video"
    AUDIO = "audio", "Audio"


class AssetStatus(models.TextChoices):
    PENDING = "pending", "Pending upload"
    UPLOADED = "uploaded", "Uploaded"
    ATTACHED = "attached", "Attached to content"
    FAILED = "failed", "Failed"


class StorageProvider(models.TextChoices):
    CLOUDINARY = "cloudinary", "Cloudinary"
    S3 = "s3", "S3-compatible"
