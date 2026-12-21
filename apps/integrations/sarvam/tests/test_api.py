"""AI endpoints."""

from __future__ import annotations

import base64

import pytest
from django.test import override_settings
from rest_framework.test import APIClient

from apps.integrations.sarvam import services
from apps.integrations.sarvam.tests.test_client import FakeTransport, client

pytestmark = pytest.mark.django_db


@pytest.fixture
def user_client(make_user):
    user = make_user(email="ai@example.com")
    api = APIClient()
    api.force_login(user)
    return api, user


@pytest.fixture
def fake_client(monkeypatch):
    transport = FakeTransport(
        [(200, {"translated_text": "अनुवाद", "audios": [base64.b64encode(b"ID3x").decode()]})]
    )
    monkeypatch.setattr(services, "get_client", lambda: client(transport))
    return transport


@override_settings(SARVAM_ENABLED=True, SARVAM_API_KEY="test-key")
def test_translate_endpoint(user_client, fake_client):
    api, _user = user_client

    response = api.post(
        "/api/v1/ai/translate",
        {"text": "hello", "target_language_code": "hi-IN"},
        format="json",
    )

    assert response.status_code == 200
    assert response.json()["translated_text"] == "अनुवाद"


@override_settings(SARVAM_ENABLED=True, SARVAM_API_KEY="test-key")
def test_translate_validation(user_client):
    api, _user = user_client
    assert api.post("/api/v1/ai/translate", {"text": ""}, format="json").status_code == 400
    long_text = "x" * 2001
    assert (
        api.post(
            "/api/v1/ai/translate",
            {"text": long_text, "target_language_code": "hi-IN"},
            format="json",
        ).status_code
        == 400
    )


@override_settings(SARVAM_ENABLED=False)
def test_translate_is_503_when_disabled(user_client):
    api, _user = user_client
    response = api.post(
        "/api/v1/ai/translate", {"text": "hello", "target_language_code": "hi-IN"}, format="json"
    )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "ai_not_configured"


@override_settings(SARVAM_ENABLED=True, SARVAM_API_KEY="test-key")
def test_speak_endpoint_returns_audio(user_client, fake_client):
    api, _user = user_client

    response = api.post(
        "/api/v1/ai/speak", {"text": "namaste", "language_code": "hi-IN"}, format="json"
    )

    assert response.status_code == 200
    assert response["Content-Type"] == "audio/mpeg"
    assert response.content == b"ID3x"


@override_settings(SARVAM_ENABLED=True, SARVAM_API_KEY="test-key")
def test_moderation_hint_is_staff_only(user_client, make_user):
    api, _user = user_client
    assert api.post("/api/v1/ai/moderate", {"text": "hi"}, format="json").status_code == 403

    staff = make_user(email="staffai@example.com", is_staff=True)
    staff_api = APIClient()
    staff_api.force_login(staff)
    # No key configured in this fixture, so the service returns None → 503.
    assert staff_api.post("/api/v1/ai/moderate", {"text": "hi"}, format="json").status_code == 503


@override_settings(SARVAM_ENABLED=False)
def test_status_is_staff_only_and_reports_configuration(user_client, make_user):
    api, _user = user_client
    assert api.get("/api/v1/ai/status").status_code == 403

    staff = make_user(email="staffstatus@example.com", is_staff=True)
    staff_api = APIClient()
    staff_api.force_login(staff)
    body = staff_api.get("/api/v1/ai/status").json()
    assert body["enabled"] is False
    assert "monthly_char_cap" in body
    assert "api_key" not in body
