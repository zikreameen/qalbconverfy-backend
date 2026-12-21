"""Shared helpers for the content tests."""

from __future__ import annotations

from apps.media.constants import AssetStatus, MediaKind, StorageProvider
from apps.media.models import MediaAsset

IMAGE = {"kind": MediaKind.IMAGE, "mime": "image/jpeg", "size_bytes": 2048}
VIDEO = {
    "kind": MediaKind.VIDEO,
    "mime": "video/mp4",
    "size_bytes": 5 * 1024 * 1024,
    "duration_ms": 30_000,
}


def make_asset(owner, **overrides) -> MediaAsset:
    data = {
        "owner": owner,
        "provider": StorageProvider.CLOUDINARY,
        "asset_key": f"{owner.pk}/asset-{MediaAsset.objects.count() + 1}",
        "kind": MediaKind.IMAGE,
        "mime": "image/jpeg",
        "size_bytes": 2048,
        "width": 1080,
        "height": 1080,
        "status": AssetStatus.PENDING,
    }
    data.update(overrides)
    return MediaAsset.objects.create(**data)


def image_asset(owner, **overrides) -> MediaAsset:
    return make_asset(owner, **overrides)


def video_asset(
    owner, *, duration_ms: int = 30_000, width: int = 1080, height: int = 1920, **extra
):
    return make_asset(
        owner,
        kind=MediaKind.VIDEO,
        mime="video/mp4",
        size_bytes=5 * 1024 * 1024,
        duration_ms=duration_ms,
        width=width,
        height=height,
        **extra,
    )
