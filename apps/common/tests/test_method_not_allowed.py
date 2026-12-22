"""405 responses name the method and the ones that work."""
from __future__ import annotations

import pytest
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db


def test_get_on_a_post_only_endpoint_explains_itself():
    response = APIClient().get("/api/v1/accounts/signup")

    assert response.status_code == 405
    body = response.json()
    assert body["error"]["code"] == "method_not_allowed"
    assert "GET" in body["error"]["message"]
    assert "POST" in body["error"]["message"]


def test_post_on_a_plain_django_view_is_rejected():
    # /api/v1/csrf is a plain Django view, so Django answers with its own 405
    # rather than the DRF envelope; the status is what callers depend on.
    response = APIClient().post("/api/v1/csrf", {}, format="json")

    assert response.status_code == 405
    assert "not allowed" in response.content.decode().lower()
