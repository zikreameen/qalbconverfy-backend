"""The /me endpoints: field allow-list, updates, and auth requirements."""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.django_db

ME_URL = "/api/v1/me"

EXPECTED_FIELDS = {
    "id",
    "email",
    "display_name",
    "date_of_birth",
    "locale",
    "status",
    "role",
    "is_minor",
    "needs_parental_consent",
    "created_at",
    "updated_at",
    "deletion_requested_at",
    "deletion_due_at",
    "parental_consent_at",
}


def test_me_returns_exactly_the_allowed_fields(auth_client, user):
    response = auth_client.get(ME_URL)

    assert response.status_code == 200
    assert set(response.json()) == EXPECTED_FIELDS
    body = response.json()
    assert body["email"] == user.email
    assert body["id"] == str(user.id)
    for forbidden in ("password", "is_staff", "is_superuser", "groups", "user_permissions"):
        assert forbidden not in body


def test_me_requires_authentication(api_client):
    response = api_client.get(ME_URL)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "not_authenticated"


def test_patch_display_name_and_locale(auth_client, user):
    response = auth_client.patch(
        ME_URL, {"display_name": "  Arman   Ansari  ", "locale": "hi"}, format="json"
    )

    assert response.status_code == 200
    user.refresh_from_db()
    assert user.display_name == "Arman Ansari"
    assert user.locale == "hi"
    assert response.json()["display_name"] == "Arman Ansari"


def test_patch_rejects_unsupported_locale(auth_client):
    response = auth_client.patch(ME_URL, {"locale": "fr"}, format="json")
    assert response.status_code == 400
    assert "locale" in response.json()["error"]["details"]


def test_patch_ignores_protected_fields(auth_client, user):
    response = auth_client.patch(
        ME_URL, {"role": "admin", "status": "active", "email": "new@example.com"}, format="json"
    )

    assert response.status_code == 200
    user.refresh_from_db()
    assert user.role == "user"
    assert user.email == "arman@example.com"


def test_patch_rejects_too_long_display_name(auth_client):
    response = auth_client.patch(ME_URL, {"display_name": "x" * 61}, format="json")
    assert response.status_code == 400


def test_me_rejects_unsupported_method(auth_client):
    response = auth_client.delete(ME_URL)
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"
