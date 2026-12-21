"""Health probes, request ids, the error envelope and CSRF handling."""

from __future__ import annotations

import json

import pytest
from django.test import Client

pytestmark = pytest.mark.django_db


def test_healthz_is_liveness_only(api_client):
    response = api_client.get("/healthz")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_readyz_checks_database_and_cache(api_client):
    response = api_client.get("/readyz")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["checks"] == {"database": "ok", "cache": "ok"}


def test_readyz_reports_a_broken_dependency(api_client, monkeypatch):
    from django.core.cache import cache

    def boom(*args, **kwargs):
        raise RuntimeError("redis down")

    monkeypatch.setattr(cache, "set", boom)

    response = api_client.get("/readyz")

    assert response.status_code == 503
    assert response.json()["checks"]["cache"].startswith("error:")
    assert response.json()["checks"]["database"] == "ok"


def test_request_id_is_generated_and_returned(api_client):
    response = api_client.get("/healthz")
    assert len(response["X-Request-ID"]) == 32


def test_supplied_request_id_is_echoed(api_client):
    response = api_client.get("/healthz", HTTP_X_REQUEST_ID="abc12345")
    assert response["X-Request-ID"] == "abc12345"


def test_malformed_request_id_is_replaced(api_client):
    response = api_client.get("/healthz", HTTP_X_REQUEST_ID="bad id!")
    assert response["X-Request-ID"] != "bad id!"
    assert len(response["X-Request-ID"]) == 32


def test_error_envelope_shape(api_client):
    response = api_client.get("/api/v1/me/export/00000000-0000-0000-0000-000000000000")

    assert response.status_code in (403, 404)
    error = response.json()["error"]
    assert set(error) == {"code", "message", "details", "request_id"}
    assert error["request_id"] == response["X-Request-ID"]


def test_csrf_failure_returns_json(user):
    client = Client(enforce_csrf_checks=True)
    client.force_login(user)  # CSRF is enforced for authenticated session requests

    response = client.post("/api/v1/me/deactivate")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf_failed"
    assert json.loads(response.content)["error"]["request_id"]
