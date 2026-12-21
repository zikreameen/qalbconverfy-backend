"""Storage providers for direct-to-cloud uploads.

The client never sees a secret: it receives a short-lived signature (Cloudinary)
or a presigned URL (S3-compatible) and uploads straight to the provider. The
backend only records the asset key and metadata.

Cloudinary signing follows their documented scheme: SHA-1 over the
alphabetically sorted ``key=value`` pairs (excluding ``file``, ``api_key``,
``resource_type`` and ``signature``) appended with the API secret.
The S3 adapter implements AWS Signature Version 4 for a presigned PUT, so it
works with R2, S3 and MinIO without pulling in boto3.
"""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from urllib.parse import quote, urlparse

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from apps.media.constants import StorageProvider


@dataclass(frozen=True)
class UploadSignature:
    provider: str
    upload_url: str
    fields: dict[str, str] = field(default_factory=dict)
    asset_key: str = ""
    method: str = "POST"
    expires_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def as_dict(self) -> dict:
        return {
            "provider": self.provider,
            "upload_url": self.upload_url,
            "method": self.method,
            "fields": self.fields,
            "asset_key": self.asset_key,
            "expires_at": self.expires_at.isoformat(),
        }


class BaseProvider:
    name = "base"

    def sign_upload(
        self,
        *,
        asset_key: str,
        kind: str,
        mime: str,
        size_bytes: int,
        ttl_seconds: int,
    ) -> UploadSignature:  # pragma: no cover - abstract
        raise NotImplementedError


class CloudinaryProvider(BaseProvider):
    """Signed direct upload (default provider)."""

    name = StorageProvider.CLOUDINARY

    def __init__(self) -> None:
        self.cloud_name = settings.CLOUDINARY_CLOUD_NAME
        self.api_key = settings.CLOUDINARY_API_KEY
        self.api_secret = settings.CLOUDINARY_API_SECRET
        self.folder = settings.CLOUDINARY_UPLOAD_FOLDER

    @property
    def configured(self) -> bool:
        return bool(self.cloud_name and self.api_key and self.api_secret)

    def sign_upload(
        self, *, asset_key: str, kind: str, mime: str, size_bytes: int, ttl_seconds: int
    ) -> UploadSignature:
        if not self.configured:
            raise ImproperlyConfigured(
                "Cloudinary is not configured: set CLOUDINARY_CLOUD_NAME, "
                "CLOUDINARY_API_KEY and CLOUDINARY_API_SECRET."
            )
        now = datetime.now(UTC)
        timestamp = int(now.timestamp())
        public_id = asset_key
        params = {
            "folder": self.folder,
            "public_id": public_id,
            "timestamp": str(timestamp),
        }
        to_sign = "&".join(f"{key}={params[key]}" for key in sorted(params))
        # Cloudinary's upload signature is defined as SHA-1 over the sorted
        # parameters; it is an integrity check against a shared secret, not a
        # password hash, so ``usedforsecurity=False`` states that intent.
        signature = hashlib.sha1(
            f"{to_sign}{self.api_secret}".encode(), usedforsecurity=False
        ).hexdigest()
        resource_type = "video" if kind in {"video", "audio"} else "image"
        return UploadSignature(
            provider=self.name,
            upload_url=f"https://api.cloudinary.com/v1_1/{self.cloud_name}/{resource_type}/upload",
            method="POST",
            fields={**params, "api_key": self.api_key, "signature": signature},
            asset_key=public_id,
            expires_at=now + timedelta(seconds=ttl_seconds),
        )


class S3Provider(BaseProvider):
    """Presigned PUT for any S3-compatible bucket (R2, S3, MinIO)."""

    name = StorageProvider.S3

    def __init__(self) -> None:
        self.bucket = settings.S3_BUCKET
        self.region = settings.S3_REGION
        self.access_key = settings.S3_ACCESS_KEY_ID
        self.secret_key = settings.S3_SECRET_ACCESS_KEY
        self.endpoint = settings.S3_ENDPOINT_URL
        self.public_base_url = settings.S3_PUBLIC_BASE_URL

    @property
    def configured(self) -> bool:
        return bool(self.bucket and self.access_key and self.secret_key and self.endpoint)

    @staticmethod
    def _sign(key: bytes, message: str) -> bytes:
        return hmac.new(key, message.encode(), hashlib.sha256).digest()

    def sign_upload(
        self, *, asset_key: str, kind: str, mime: str, size_bytes: int, ttl_seconds: int
    ) -> UploadSignature:
        if not self.configured:
            raise ImproperlyConfigured(
                "S3 storage is not configured: set S3_BUCKET, S3_ENDPOINT_URL, "
                "S3_ACCESS_KEY_ID and S3_SECRET_ACCESS_KEY."
            )
        now = datetime.now(UTC)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        datestamp = now.strftime("%Y%m%d")
        credential_scope = f"{datestamp}/{self.region}/s3/aws4_request"

        endpoint = urlparse(self.endpoint)
        host = endpoint.netloc
        canonical_uri = "/" + quote(f"{self.bucket}/{asset_key}".lstrip("/"), safe="/-_.~")

        query_params = {
            "X-Amz-Algorithm": "AWS4-HMAC-SHA256",
            "X-Amz-Credential": f"{self.access_key}/{credential_scope}",
            "X-Amz-Date": amz_date,
            "X-Amz-Expires": str(ttl_seconds),
            "X-Amz-SignedHeaders": "host",
        }
        canonical_query = "&".join(
            f"{quote(key, safe='-_.~')}={quote(value, safe='-_.~')}"
            for key, value in sorted(query_params.items())
        )
        canonical_headers = f"host:{host}\n"
        canonical_request = "\n".join(
            [
                "PUT",
                canonical_uri,
                canonical_query,
                canonical_headers,
                "host",
                "UNSIGNED-PAYLOAD",
            ]
        )
        string_to_sign = "\n".join(
            [
                "AWS4-HMAC-SHA256",
                amz_date,
                credential_scope,
                hashlib.sha256(canonical_request.encode()).hexdigest(),
            ]
        )
        date_key = self._sign(f"AWS4{self.secret_key}".encode(), datestamp)
        region_key = self._sign(date_key, self.region)
        service_key = self._sign(region_key, "s3")
        signing_key = self._sign(service_key, "aws4_request")
        signature = hmac.new(signing_key, string_to_sign.encode(), hashlib.sha256).hexdigest()

        upload_url = (
            f"{endpoint.scheme}://{host}{canonical_uri}?{canonical_query}"
            f"&X-Amz-Signature={signature}"
        )
        return UploadSignature(
            provider=self.name,
            upload_url=upload_url,
            method="PUT",
            fields={"Content-Type": mime},
            asset_key=asset_key,
            expires_at=now + timedelta(seconds=ttl_seconds),
        )


_PROVIDERS: dict[str, type[BaseProvider]] = {
    StorageProvider.CLOUDINARY: CloudinaryProvider,
    StorageProvider.S3: S3Provider,
}


def get_provider(name: str | None = None) -> BaseProvider:
    provider_name = name or settings.MEDIA_STORAGE_PROVIDER
    try:
        return _PROVIDERS[provider_name]()
    except KeyError as exc:
        raise ImproperlyConfigured(
            f"Unknown MEDIA_STORAGE_PROVIDER {provider_name!r}; choose one of {sorted(_PROVIDERS)}."
        ) from exc
