"""Uploaded media assets.

A row is created when the client asks for an upload signature and is completed
when the client references the asset id while creating content. The row is what
makes ownership verifiable: content can only attach assets that belong to the
caller and that respect the size/type limits recorded here.
"""

from __future__ import annotations

import uuid
from typing import Any

from django.conf import settings
from django.db import models

from apps.media.constants import AssetStatus, MediaKind, StorageProvider


class MediaAsset(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="media_assets"
    )
    provider = models.CharField(
        max_length=20, choices=StorageProvider.choices, default=StorageProvider.CLOUDINARY
    )
    asset_key = models.CharField(max_length=255, db_index=True)
    kind = models.CharField(max_length=10, choices=MediaKind.choices)
    mime = models.CharField(max_length=100)
    size_bytes = models.BigIntegerField()
    width = models.PositiveIntegerField(null=True, blank=True)
    height = models.PositiveIntegerField(null=True, blank=True)
    duration_ms = models.PositiveIntegerField(null=True, blank=True)
    status = models.CharField(
        max_length=20, choices=AssetStatus.choices, default=AssetStatus.PENDING, db_index=True
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    attached_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [
            models.CheckConstraint(
                condition=models.Q(size_bytes__gt=0), name="media_asset_size_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(kind__in=MediaKind.values), name="media_asset_kind_valid"
            ),
        ]
        indexes = [
            models.Index(fields=("owner", "status"), name="media_asset_owner_status"),
            models.Index(fields=("owner", "-created_at"), name="media_asset_owner_created"),
        ]

    def __str__(self) -> str:
        return f"{self.kind} {self.asset_key}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        super().save(*args, **kwargs)

    @property
    def duration_seconds(self) -> float | None:
        if self.duration_ms is None:
            return None
        return self.duration_ms / 1000
