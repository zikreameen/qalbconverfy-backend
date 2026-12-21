"""Upload signing and asset verification."""

from __future__ import annotations

import uuid
from typing import Any

import structlog
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.media.constants import AssetStatus, MediaKind
from apps.media.models import MediaAsset
from apps.media.storage import get_provider

logger = structlog.get_logger(__name__)

MIME_ALLOWLIST: dict[str, set[str]] = {}


def _allowed_mimes(kind: str) -> set[str]:
    if kind == MediaKind.IMAGE:
        return set(settings.CONTENT_ALLOWED_IMAGE_MIMES)
    if kind == MediaKind.VIDEO:
        return set(settings.CONTENT_ALLOWED_VIDEO_MIMES)
    return set(settings.CONTENT_ALLOWED_AUDIO_MIMES)


def max_bytes_for(kind: str) -> int:
    if kind == MediaKind.IMAGE:
        return settings.MEDIA_IMAGE_MAX_BYTES
    if kind == MediaKind.VIDEO:
        return settings.MEDIA_VIDEO_MAX_BYTES
    return settings.MEDIA_AUDIO_MAX_BYTES


def validate_upload_request(
    *, kind: str, mime: str, size_bytes: int, duration_ms: int | None
) -> None:
    if kind not in MediaKind.values:
        raise ValidationError({"kind": ["Choose image, video or audio."]})
    mime = (mime or "").strip().lower()
    if mime not in _allowed_mimes(kind):
        raise ValidationError({"mime": [f"{mime or 'unknown'} is not an allowed {kind} type."]})
    if size_bytes <= 0:
        raise ValidationError({"size_bytes": ["A file size is required."]})
    limit = max_bytes_for(kind)
    if size_bytes > limit:
        raise ValidationError(
            {"size_bytes": [f"{kind} uploads are limited to {limit // (1024 * 1024)} MB."]}
        )
    if duration_ms is not None and duration_ms < 0:
        raise ValidationError({"duration_ms": ["Duration cannot be negative."]})


def sign_upload(
    *,
    owner: User,
    kind: str,
    mime: str,
    size_bytes: int,
    width: int | None = None,
    height: int | None = None,
    duration_ms: int | None = None,
) -> tuple[MediaAsset, dict[str, Any]]:
    """Create a pending asset row and return provider upload parameters."""
    validate_upload_request(kind=kind, mime=mime, size_bytes=size_bytes, duration_ms=duration_ms)
    provider = get_provider()
    asset_key = f"{owner.pk}/{uuid.uuid4().hex}"

    with transaction.atomic():
        asset = MediaAsset.objects.create(
            owner=owner,
            provider=provider.name,
            asset_key=asset_key,
            kind=kind,
            mime=mime.strip().lower(),
            size_bytes=size_bytes,
            width=width,
            height=height,
            duration_ms=duration_ms,
            status=AssetStatus.PENDING,
        )
        signature = provider.sign_upload(
            asset_key=asset_key,
            kind=kind,
            mime=asset.mime,
            size_bytes=size_bytes,
            ttl_seconds=settings.UPLOAD_SIGNATURE_TTL_SECONDS,
        )

    logger.info(
        "upload.signed",
        asset_id=str(asset.id),
        provider=provider.name,
        kind=kind,
        size_bytes=size_bytes,
    )
    return asset, signature.as_dict()


def assets_for_owner(*, owner: User, asset_ids: list[str]) -> list[MediaAsset]:
    """Fetch assets and prove they belong to ``owner`` and are usable."""
    if not asset_ids:
        return []
    unique_ids = list(dict.fromkeys(asset_ids))
    assets = list(MediaAsset.objects.filter(id__in=unique_ids, owner=owner))
    found = {str(asset.id) for asset in assets}
    missing = [asset_id for asset_id in unique_ids if asset_id not in found]
    if missing:
        raise ValidationError(
            {"media": [f"Unknown or unauthorised asset: {asset_id}" for asset_id in missing]}
        )
    for asset in assets:
        if asset.status == AssetStatus.FAILED:
            raise ValidationError({"media": [f"Asset {asset.id} failed to upload."]})
    return assets


def mark_attached(assets: list[MediaAsset]) -> None:
    now = timezone.now()
    MediaAsset.objects.filter(id__in=[asset.id for asset in assets]).update(
        status=AssetStatus.ATTACHED, attached_at=now
    )


def public_url(media) -> str:
    """CDN URL for a stored media row (never a secret)."""
    from apps.media.constants import StorageProvider

    if media.asset is not None and media.asset.provider == StorageProvider.S3:
        base = settings.S3_PUBLIC_BASE_URL.rstrip("/")
        return f"{base}/{media.provider_key}" if base else media.provider_key
    cloud = settings.CLOUDINARY_CLOUD_NAME
    resource = "video" if media.type in {"video", "audio"} else "image"
    if not cloud:
        return media.provider_key
    return f"https://res.cloudinary.com/{cloud}/{resource}/upload/{media.provider_key}"
