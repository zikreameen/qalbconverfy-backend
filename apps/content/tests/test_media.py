"""Upload signing, limits and asset ownership."""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError
from django.test import override_settings

from apps.content.tests.helpers import image_asset
from apps.media import services as media_services
from apps.media.constants import AssetStatus, MediaKind, StorageProvider
from apps.media.models import MediaAsset
from apps.media.storage import get_provider

pytestmark = pytest.mark.django_db

CLOUDINARY = {
    "MEDIA_STORAGE_PROVIDER": "cloudinary",
    "CLOUDINARY_CLOUD_NAME": "qalb-demo",
    "CLOUDINARY_API_KEY": "123456789",
    "CLOUDINARY_API_SECRET": "super-secret-value",
    "CLOUDINARY_UPLOAD_FOLDER": "qalbconverfy",
}
S3 = {
    "MEDIA_STORAGE_PROVIDER": "s3",
    "S3_BUCKET": "qalb-media",
    "S3_ENDPOINT_URL": "https://account.r2.cloudflarestorage.com",
    "S3_REGION": "auto",
    "S3_ACCESS_KEY_ID": "AKIDEXAMPLE",
    "S3_SECRET_ACCESS_KEY": "secret-example-key",
    "S3_PUBLIC_BASE_URL": "https://cdn.example.com",
}


@override_settings(**CLOUDINARY)
def test_cloudinary_signature_never_leaks_the_secret(make_user):
    owner = make_user()
    asset, signature = media_services.sign_upload(
        owner=owner, kind=MediaKind.IMAGE, mime="image/jpeg", size_bytes=1024
    )

    assert asset.status == AssetStatus.PENDING
    assert signature["provider"] == "cloudinary"
    assert signature["upload_url"].startswith("https://api.cloudinary.com/v1_1/qalb-demo/image")
    assert signature["fields"]["api_key"] == "123456789"
    assert "signature" in signature["fields"]
    assert "super-secret-value" not in str(signature)
    assert asset.asset_key in signature["fields"]["public_id"]


@override_settings(**CLOUDINARY)
def test_cloudinary_signature_is_deterministic_for_the_same_timestamp(make_user):
    provider = get_provider()
    first = provider.sign_upload(
        asset_key="k1", kind="image", mime="image/jpeg", size_bytes=1, ttl_seconds=600
    )
    second = provider.sign_upload(
        asset_key="k1", kind="image", mime="image/jpeg", size_bytes=1, ttl_seconds=600
    )
    assert first.fields["signature"] == second.fields["signature"]


@override_settings(**S3)
def test_s3_presigned_url_is_well_formed(make_user):
    _asset, signature = media_services.sign_upload(
        owner=make_user(), kind=MediaKind.VIDEO, mime="video/mp4", size_bytes=2048, duration_ms=1000
    )

    url = signature["upload_url"]
    assert signature["method"] == "PUT"
    assert "X-Amz-Signature=" in url
    assert "X-Amz-Credential=AKIDEXAMPLE" in url
    assert "X-Amz-Expires=600" in url
    assert "secret-example-key" not in url
    assert url.startswith("https://account.r2.cloudflarestorage.com/qalb-media/")


@override_settings(**S3)
def test_s3_signature_is_stable_for_identical_inputs():
    provider = get_provider()
    first = provider.sign_upload(
        asset_key="a/b.mp4", kind="video", mime="video/mp4", size_bytes=10, ttl_seconds=60
    )
    second = provider.sign_upload(
        asset_key="a/b.mp4", kind="video", mime="video/mp4", size_bytes=10, ttl_seconds=60
    )
    assert (
        first.upload_url.split("X-Amz-Date=")[1][:15]
        == second.upload_url.split("X-Amz-Date=")[1][:15]
    )


@override_settings(MEDIA_STORAGE_PROVIDER="cloudinary", CLOUDINARY_CLOUD_NAME="")
def test_unconfigured_provider_is_a_clear_error(make_user):
    from django.core.exceptions import ImproperlyConfigured

    with pytest.raises(ImproperlyConfigured):
        media_services.sign_upload(
            owner=make_user(), kind=MediaKind.IMAGE, mime="image/jpeg", size_bytes=1024
        )


@override_settings(**CLOUDINARY)
def test_disallowed_mime_is_rejected(make_user):
    with pytest.raises(ValidationError) as excinfo:
        media_services.sign_upload(
            owner=make_user(), kind=MediaKind.IMAGE, mime="application/pdf", size_bytes=1024
        )
    assert "mime" in excinfo.value.message_dict


@override_settings(**CLOUDINARY)
def test_oversized_upload_is_rejected(make_user):
    with pytest.raises(ValidationError) as excinfo:
        media_services.sign_upload(
            owner=make_user(),
            kind=MediaKind.IMAGE,
            mime="image/jpeg",
            size_bytes=settings_image_limit() + 1,
        )
    assert "size_bytes" in excinfo.value.message_dict


def settings_image_limit() -> int:
    from django.conf import settings

    return settings.MEDIA_IMAGE_MAX_BYTES


@override_settings(**CLOUDINARY)
def test_zero_size_is_rejected(make_user):
    with pytest.raises(ValidationError):
        media_services.sign_upload(
            owner=make_user(), kind=MediaKind.IMAGE, mime="image/jpeg", size_bytes=0
        )


@override_settings(**CLOUDINARY)
def test_unknown_kind_is_rejected(make_user):
    with pytest.raises(ValidationError):
        media_services.sign_upload(
            owner=make_user(), kind="hologram", mime="image/jpeg", size_bytes=10
        )


@override_settings(**CLOUDINARY)
def test_upload_sign_endpoint(auth_client):
    response = auth_client.post(
        "/api/v1/uploads/sign",
        {"kind": "image", "mime": "image/png", "size_bytes": 4096, "width": 800, "height": 800},
        format="json",
    )

    assert response.status_code == 201
    body = response.json()
    assert body["provider"] == "cloudinary"
    assert body["asset_id"]
    assert body["fields"]["signature"]
    assert "api_secret" not in str(body).lower()
    assert MediaAsset.objects.filter(id=body["asset_id"]).exists()


def test_upload_sign_requires_authentication(api_client):
    response = api_client.post("/api/v1/uploads/sign", {"kind": "image"}, format="json")
    assert response.status_code == 403


def test_assets_are_scoped_to_the_owner(make_user):
    owner = make_user(email="owner@example.com")
    other = make_user(email="other@example.com")
    asset = image_asset(owner)

    with pytest.raises(ValidationError) as excinfo:
        media_services.assets_for_owner(owner=other, asset_ids=[str(asset.id)])
    assert "media" in excinfo.value.message_dict

    assert media_services.assets_for_owner(owner=owner, asset_ids=[str(asset.id)]) == [asset]


def test_public_url_uses_the_configured_provider(make_user):
    from apps.content.models import Content, ContentMedia

    owner = make_user()
    mehfil = Content.objects.none()  # keep the import used for typing clarity
    assert mehfil is not None

    with override_settings(**CLOUDINARY):
        asset = image_asset(owner)
        content = Content.objects.create(mehfil=make_mehfil_for(owner), kind="post")
        media = ContentMedia.objects.create(
            content=content,
            asset=asset,
            type="image",
            provider_key=asset.asset_key,
            mime=asset.mime,
            size_bytes=asset.size_bytes,
        )
        url = media_services.public_url(media)
    assert url == f"https://res.cloudinary.com/qalb-demo/image/upload/{asset.asset_key}"

    with override_settings(**S3):
        media.asset.provider = StorageProvider.S3
        media.asset.save(update_fields=["provider"])
        media.refresh_from_db()
        assert media_services.public_url(media) == f"https://cdn.example.com/{asset.asset_key}"


def make_mehfil_for(owner):
    from apps.mehfils.models import Mehfil

    return Mehfil.objects.create(owner=owner, handle="mediaowner", name="Media Owner")
