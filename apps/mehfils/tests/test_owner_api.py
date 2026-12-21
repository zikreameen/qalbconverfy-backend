"""Owner endpoints: create, read, update, handle change, subdomain toggle."""

from __future__ import annotations

import datetime as dt

import pytest
from rest_framework.test import APIClient

from apps.mehfils.models import Mehfil

pytestmark = pytest.mark.django_db

CREATE_URL = "/api/v1/mehfils"
ME_URL = "/api/v1/mehfils/me"
HANDLE_URL = "/api/v1/mehfils/me/handle"
SUBDOMAIN_URL = "/api/v1/mehfils/me/subdomain"


def test_create_requires_authentication(api_client):
    response = api_client.post(CREATE_URL, {"handle": "arman", "name": "Arman"}, format="json")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "not_authenticated"


def test_create_returns_the_owner_payload(auth_client, user):
    response = auth_client.post(
        CREATE_URL,
        {
            "handle": "Arman",
            "name": "Arman's Mehfil",
            "bio": "Creator of things",
            "links": [{"label": "Site", "url": "https://example.com"}],
        },
        format="json",
    )

    assert response.status_code == 201
    body = response.json()
    assert body["handle"] == "Arman"
    assert body["handle_key"] == "arman"
    assert body["mehfil_id"].isdigit() and len(body["mehfil_id"]) == 15
    assert body["status"] == "active"
    assert body["is_monetized"] is False
    assert body["subdomain_eligibility"]["eligible"] is False
    assert body["handle_changes_remaining"] == 2
    assert body["links"] == [{"label": "Site", "url": "https://example.com"}]
    assert Mehfil.objects.filter(owner=user).count() == 1


def test_only_one_mehfil_per_account(auth_client, make_mehfil, user):
    make_mehfil(owner=user, handle="first")

    response = auth_client.post(CREATE_URL, {"handle": "second", "name": "Second"}, format="json")

    assert response.status_code == 400
    assert "already has a Mehfil" in str(response.json()["error"]["details"])


def test_unverified_email_cannot_create(make_user, api_client):
    user = make_user(email="unverified@example.com", verified=False)
    api_client.force_login(user)

    response = api_client.post(CREATE_URL, {"handle": "arman", "name": "Arman"}, format="json")

    assert response.status_code == 400
    details = response.json()["error"]["details"]
    assert details["checks"] == ["email_verified"]


def test_minor_without_consent_cannot_create(make_user, api_client):
    today = dt.date.today()
    user = make_user(email="teen@example.com", date_of_birth=today.replace(year=today.year - 15))
    api_client.force_login(user)

    response = api_client.post(CREATE_URL, {"handle": "teen", "name": "Teen"}, format="json")

    assert response.status_code == 400
    assert response.json()["error"]["details"]["checks"] == ["age_rules"]


def test_create_is_idempotent(auth_client):
    payload = {"handle": "arman", "name": "Arman"}
    headers = {"HTTP_IDEMPOTENCY_KEY": "mehfil-create-001"}

    first = auth_client.post(CREATE_URL, payload, format="json", **headers)
    second = auth_client.post(CREATE_URL, payload, format="json", **headers)

    assert first.status_code == second.status_code == 201
    assert second["Idempotency-Replayed"] == "true"
    assert first.json()["mehfil_id"] == second.json()["mehfil_id"]
    assert Mehfil.objects.count() == 1


def test_create_rejects_a_reserved_handle(auth_client):
    response = auth_client.post(CREATE_URL, {"handle": "admin", "name": "Fake"}, format="json")
    assert response.status_code == 400
    assert "reserved" in str(response.json()["error"]["details"]).lower()


def test_me_without_a_mehfil_explains_what_is_missing(auth_client):
    response = auth_client.get(ME_URL)

    assert response.status_code == 200
    body = response.json()
    assert body["mehfil"] is None
    assert body["can_create"] is True
    assert set(body["checks"]) == {
        "email_verified",
        "account_active",
        "age_rules",
        "no_existing_mehfil",
    }


def test_me_returns_the_mehfil(auth_client, make_mehfil, user):
    make_mehfil(owner=user, handle="arman")
    body = auth_client.get(ME_URL).json()
    assert body["mehfil"]["handle"] == "arman"
    assert body["can_create"] is False


def test_patch_updates_profile_fields(auth_client, make_mehfil, user):
    make_mehfil(owner=user, handle="arman", name="Old")

    response = auth_client.patch(
        ME_URL,
        {
            "name": "New Name",
            "bio": "New bio",
            "avatar_url": "https://cdn.example/a.png",
            "links": [{"label": "X", "url": "https://x.example"}],
        },
        format="json",
    )

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "New Name"
    assert body["avatar_url"] == "https://cdn.example/a.png"
    assert body["handle"] == "arman"  # untouched


def test_patch_rejects_bad_links(auth_client, make_mehfil, user):
    make_mehfil(owner=user, handle="arman")

    response = auth_client.patch(
        ME_URL, {"links": [{"url": "http://insecure.example"}]}, format="json"
    )

    assert response.status_code == 400
    assert "https" in str(response.json()["error"]["details"])


def test_patch_without_a_mehfil_is_404(auth_client):
    response = auth_client.patch(ME_URL, {"name": "X"}, format="json")
    assert response.status_code == 404


def test_handle_change_and_limit(auth_client, make_mehfil, user):
    make_mehfil(owner=user, handle="arman")

    first = auth_client.post(HANDLE_URL, {"handle": "arman2"}, format="json")
    second = auth_client.post(HANDLE_URL, {"handle": "arman3"}, format="json")
    third = auth_client.post(HANDLE_URL, {"handle": "arman4"}, format="json")

    assert first.status_code == second.status_code == 200
    assert first.json()["handle"] == "arman2"
    assert first.json()["handle_changes_remaining"] == 1
    assert third.status_code == 400
    assert "2 times" in str(third.json()["error"]["details"])


def test_handle_change_rejects_a_taken_handle(auth_client, make_mehfil, user, make_user):
    make_mehfil(owner=user, handle="arman")
    make_mehfil(owner=make_user(email="other@example.com"), handle="taken")

    response = auth_client.post(HANDLE_URL, {"handle": "taken"}, format="json")

    assert response.status_code == 400
    assert "taken" in str(response.json()["error"]["details"]).lower()


def test_subdomain_toggle_reflects_eligibility(auth_client, make_mehfil, user):
    make_mehfil(owner=user, handle="arman", is_monetized=True)

    off = auth_client.post(SUBDOMAIN_URL, {"enabled": False}, format="json")
    assert off.status_code == 200
    assert off.json()["subdomain_eligibility"]["eligible"] is False
    assert off.json()["subdomain_url"] is None

    on = auth_client.post(SUBDOMAIN_URL, {"enabled": True}, format="json")
    assert on.status_code == 200
    assert on.json()["subdomain_url"] == "https://arman.qalbconverfy.zeaipc.in"


def test_owner_cannot_set_monetization(make_mehfil, make_user):
    """``is_monetized`` is staff-only: it is not part of any owner payload."""
    user = make_user(email="owner2@example.com")
    make_mehfil(owner=user, handle="arman")
    client = APIClient()
    client.force_login(user)

    response = client.patch(ME_URL, {"is_monetized": True}, format="json")

    assert response.status_code == 200
    mehfil = Mehfil.objects.get(owner=user)
    assert mehfil.is_monetized is False
