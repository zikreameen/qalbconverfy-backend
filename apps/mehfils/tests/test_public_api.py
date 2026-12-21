"""Public Mehfil endpoints: payload allow-list, "moved", subdomains, ETag, cache."""

from __future__ import annotations

import pytest
from django.core.cache import cache

from apps.mehfils import services
from apps.mehfils.models import Mehfil

pytestmark = pytest.mark.django_db

BY_HANDLE = "/api/v1/mehfils/by-handle/{handle}"
BY_ID = "/api/v1/mehfils/{mehfil_id}"

PUBLIC_FIELDS = {
    "status",
    "mehfil_id",
    "handle",
    "name",
    "bio",
    "avatar_url",
    "banner_url",
    "links",
    "visibility",
    "followers_count",
    "following_count",
    "is_monetized",
    "subdomain_url",
    "profile_url",
    "created_at",
}


def test_active_profile_payload(api_client, make_mehfil):
    mehfil = make_mehfil(handle="Arman", name="Arman's Mehfil", bio="Hi")

    response = api_client.get(BY_HANDLE.format(handle="arman"))

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "active"
    assert set(body) == PUBLIC_FIELDS
    assert body["handle"] == "Arman"
    assert body["mehfil_id"] == mehfil.mehfil_id
    assert body["profile_url"].endswith("/@Arman")
    assert body["subdomain_url"] is None  # not monetized yet


def test_public_payload_never_leaks_private_fields(api_client, make_mehfil):
    mehfil = make_mehfil(handle="arman", name="Arman")
    body = api_client.get(BY_HANDLE.format(handle="arman")).json()

    for forbidden in ("email", "id", "owner", "role", "status_internal", "date_of_birth"):
        assert forbidden not in body
    assert str(mehfil.owner_id) not in str(body)
    assert str(mehfil.id) not in str(body)


def test_lookup_is_case_insensitive(api_client, make_mehfil):
    make_mehfil(handle="ArMaN")
    assert api_client.get(BY_HANDLE.format(handle="arman")).status_code == 200
    assert api_client.get(BY_HANDLE.format(handle="ARMAN")).status_code == 200


def test_unknown_handle_is_404(api_client):
    assert api_client.get(BY_HANDLE.format(handle="nobodyhere")).status_code == 404


def test_suspended_mehfil_is_404(api_client, make_mehfil):
    make_mehfil(handle="suspended", status="suspended")
    assert api_client.get(BY_HANDLE.format(handle="suspended")).status_code == 404


def test_old_handle_answers_200_moved(api_client, make_mehfil):
    mehfil = make_mehfil(handle="arman")
    services.change_handle(mehfil=mehfil, new_handle="arman2")

    response = api_client.get(BY_HANDLE.format(handle="arman"))

    assert response.status_code == 200  # never a redirect
    body = response.json()
    assert body["status"] == "moved"
    assert body["handle"] == "arman2"
    assert body["requested_handle"] == "arman"
    assert body["mehfil_id"] == mehfil.mehfil_id


def test_lookup_by_mehfil_id(api_client, make_mehfil):
    mehfil = make_mehfil(handle="arman")

    response = api_client.get(BY_ID.format(mehfil_id=mehfil.mehfil_id))

    assert response.status_code == 200
    assert response.json()["handle"] == "arman"


def test_malformed_mehfil_id_is_404(api_client):
    assert api_client.get(BY_ID.format(mehfil_id="12345678901234")).status_code == 404
    assert api_client.get(BY_ID.format(mehfil_id="abcdefghijklmno")).status_code == 404


def test_monetized_mehfil_exposes_subdomain_url(api_client, make_mehfil):
    make_mehfil(handle="arman", is_monetized=True)
    body = api_client.get(BY_HANDLE.format(handle="arman")).json()
    assert body["subdomain_url"] == "https://arman.qalbconverfy.zeaipc.in"


def test_subdomain_host_serves_eligible_mehfil(api_client, make_mehfil):
    make_mehfil(handle="arman", is_monetized=True)

    response = api_client.get(
        "/api/v1/mehfils/by-handle/arman", HTTP_HOST="arman.qalbconverfy.zeaipc.in"
    )

    assert response.status_code == 200
    assert response.json()["status"] == "active"


def test_subdomain_host_refuses_ineligible_mehfil(api_client, make_mehfil):
    make_mehfil(handle="arman", is_monetized=False)

    response = api_client.get(
        "/api/v1/mehfils/by-handle/arman", HTTP_HOST="arman.qalbconverfy.zeaipc.in"
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "unavailable_subdomain"
    assert body["reason"] == "not_monetized"
    # The path profile still works.
    assert api_client.get(BY_HANDLE.format(handle="arman")).json()["status"] == "active"


def test_etag_and_304(api_client, make_mehfil):
    make_mehfil(handle="arman")

    first = api_client.get(BY_HANDLE.format(handle="arman"))
    etag = first["ETag"]
    assert first["Cache-Control"].startswith("public, max-age=")

    second = api_client.get(BY_HANDLE.format(handle="arman"), HTTP_IF_NONE_MATCH=etag)

    assert second.status_code == 304
    assert second["ETag"] == etag


def test_payload_is_cached_for_a_minute(api_client, make_mehfil):
    mehfil = make_mehfil(handle="arman", name="Original")
    api_client.get(BY_HANDLE.format(handle="arman"))

    # Bypass the service layer: the cache must still answer with the old value.
    Mehfil.objects.filter(pk=mehfil.pk).update(name="Changed Behind The Cache")
    assert api_client.get(BY_HANDLE.format(handle="arman")).json()["name"] == "Original"

    # A real update invalidates the cached payload.
    mehfil.refresh_from_db()
    services.update_mehfil(mehfil=mehfil, name="Changed Through The API")
    assert api_client.get(BY_HANDLE.format(handle="arman")).json()["name"] == (
        "Changed Through The API"
    )


def test_handle_change_invalidates_both_keys(api_client, make_mehfil):
    mehfil = make_mehfil(handle="arman")
    api_client.get(BY_HANDLE.format(handle="arman"))
    cache.set("mehfil:public:handle:arman", {"stale": True}, timeout=60)

    services.change_handle(mehfil=mehfil, new_handle="arman2")

    assert api_client.get(BY_HANDLE.format(handle="arman2")).json()["handle"] == "arman2"
    assert cache.get("mehfil:public:handle:arman") is None


def test_public_read_is_throttled(api_client):
    url = "/api/v1/mehfils/handle-availability?handle=someone"
    statuses = [api_client.get(url).status_code for _ in range(121)]

    assert statuses[0] == 200
    assert statuses[-1] == 429
    assert statuses.count(429) >= 1


def test_availability_endpoint_shape(api_client, make_mehfil):
    make_mehfil(handle="arman")

    taken = api_client.get("/api/v1/mehfils/handle-availability?handle=arman").json()
    free = api_client.get("/api/v1/mehfils/handle-availability?handle=brandnew").json()

    assert set(taken) == {"handle", "handle_key", "available", "reason", "detail"}
    assert taken["available"] is False
    assert taken["reason"] == "taken"
    assert free["available"] is True
    assert free["reason"] is None


def test_availability_requires_the_query_parameter(api_client):
    response = api_client.get("/api/v1/mehfils/handle-availability")
    assert response.status_code == 400
    assert "handle" in response.json()["error"]["details"]
