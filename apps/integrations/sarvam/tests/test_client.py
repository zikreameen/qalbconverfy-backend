"""Sarvam client: retries, budget caps, caching and failure mapping."""

from __future__ import annotations

import base64

import pytest
from django.core.cache import cache
from django.test import override_settings

from apps.integrations.sarvam import services
from apps.integrations.sarvam.client import (
    SarvamBudgetExceededError,
    SarvamClient,
    SarvamError,
    SarvamNotConfiguredError,
    SarvamSettings,
    SarvamUnavailableError,
    cache_key_for_translation,
    load_settings,
)

pytestmark = pytest.mark.django_db


class FakeTransport:
    def __init__(self, responses: list[tuple[int, dict]] | None = None) -> None:
        self.responses = list(responses or [(200, {"translated_text": "अनुवाद"})])
        self.calls: list[dict] = []

    def post_json(self, *, url, headers, payload, timeout):
        self.calls.append({"url": url, "headers": headers, "payload": payload})
        if len(self.responses) > 1:
            return self.responses.pop(0)
        return self.responses[0]


def client(transport, **overrides) -> SarvamClient:
    config = SarvamSettings(
        api_key=overrides.get("api_key", "test-key"),
        base_url="https://api.test",
        timeout=5.0,
        max_retries=overrides.get("max_retries", 2),
        daily_call_cap=overrides.get("daily_call_cap", 100),
        monthly_char_cap=overrides.get("monthly_char_cap", 10_000),
    )
    return SarvamClient(config=config, transport=transport)


def test_translate_returns_text_and_sends_the_key():
    transport = FakeTransport([(200, {"translated_text": "अनुवाद"})])

    result = client(transport).translate(text="hello", target_language_code="hi-IN")

    assert result == "अनुवाद"
    assert transport.calls[0]["headers"]["api-subscription-key"] == "test-key"
    assert transport.calls[0]["payload"]["target_language_code"] == "hi-IN"


def test_retries_on_server_errors_then_succeeds():
    transport = FakeTransport([(503, {}), (502, {}), (200, {"translated_text": "ठीक"})])

    result = client(transport).translate(text="ok", target_language_code="hi-IN")

    assert result == "ठीक"
    assert len(transport.calls) == 3


def test_non_retryable_error_is_raised():
    transport = FakeTransport([(401, {"detail": "bad key"})])
    with pytest.raises(SarvamError):
        client(transport).translate(text="x", target_language_code="hi-IN")


def test_exhausted_retries_raise_unavailable():
    transport = FakeTransport([(503, {}), (503, {}), (503, {})])
    with pytest.raises(SarvamUnavailableError):
        client(transport, max_retries=2).translate(text="x", target_language_code="hi-IN")


def test_missing_key_is_reported():
    with pytest.raises(SarvamNotConfiguredError):
        client(FakeTransport(), api_key="").translate(text="x", target_language_code="hi-IN")


def test_daily_call_cap_stops_spending():
    transport = FakeTransport([(200, {"translated_text": "ok"})])
    sarvam = client(transport, daily_call_cap=0)

    with pytest.raises(SarvamBudgetExceededError):
        sarvam.translate(text="x", target_language_code="hi-IN")
    assert transport.calls == []


def test_monthly_character_cap_stops_spending():
    transport = FakeTransport([(200, {"translated_text": "ok"})])
    sarvam = client(transport, monthly_char_cap=5)

    with pytest.raises(SarvamBudgetExceededError):
        sarvam.translate(text="a much longer text", target_language_code="hi-IN")


def test_successful_calls_are_counted():
    transport = FakeTransport([(200, {"translated_text": "ok"})])
    client(transport).translate(text="abc", target_language_code="hi-IN")

    import time

    today = time.strftime("%Y-%m-%d", time.gmtime())
    month = time.strftime("%Y-%m", time.gmtime())
    assert cache.get(f"sarvam:calls:{today}") == 1
    assert cache.get(f"sarvam:chars:{month}") == 3


def test_text_to_speech_decodes_audio():
    encoded = base64.b64encode(b"ID3fake-audio").decode()
    transport = FakeTransport([(200, {"audios": [encoded]})])

    audio = client(transport).text_to_speech(text="namaste", language_code="hi-IN")

    assert audio == b"ID3fake-audio"


def test_text_to_speech_without_audio_is_an_error():
    transport = FakeTransport([(200, {})])
    with pytest.raises(SarvamError):
        client(transport).text_to_speech(text="x", language_code="hi-IN")


def test_speech_to_text_returns_transcript():
    transport = FakeTransport([(200, {"transcript": "मेरा नाम अरमान है"})])

    text = client(transport).speech_to_text(audio_base64="AAAA", language_code="hi-IN")

    assert text == "मेरा नाम अरमान है"


def test_moderation_hint_returns_the_first_message():
    transport = FakeTransport(
        [(200, {"choices": [{"message": {"content": "Likely harassment."}}]})]
    )

    hint = client(transport).moderation_hint(text="you will regret this")

    assert hint == "Likely harassment."


def test_repr_never_contains_the_key():
    sarvam = client(FakeTransport(), api_key="super-secret")
    assert "super-secret" not in repr(sarvam)


def test_load_settings_reads_django_settings(settings):
    settings.SARVAM_API_KEY = "abc"
    settings.SARVAM_BASE_URL = "https://api.sarvam.ai/"
    config = load_settings()
    assert config.configured is True
    assert config.base_url == "https://api.sarvam.ai"


# ---------------------------------------------------------------------------
# services layer (graceful degradation + caching)
# ---------------------------------------------------------------------------
@pytest.fixture
def fake_client(monkeypatch):
    transport = FakeTransport([(200, {"translated_text": "अनुवाद"})])
    sarvam = client(transport)
    monkeypatch.setattr(services, "get_client", lambda: sarvam)
    services.reset_client()
    return transport


@override_settings(SARVAM_ENABLED=True, SARVAM_API_KEY="test-key")
def test_translate_text_caches_the_result(fake_client):
    first = services.translate_text(text="hello", target_language_code="hi-IN")
    second = services.translate_text(text="hello", target_language_code="hi-IN")

    assert first == second == "अनुवाद"
    assert len(fake_client.calls) == 1
    key = cache_key_for_translation("hello", "hi-IN", "auto")
    assert cache.get(key) == "अनुवाद"


@override_settings(SARVAM_ENABLED=True, SARVAM_API_KEY="test-key")
def test_translate_text_returns_none_when_the_api_fails(monkeypatch):
    transport = FakeTransport([(401, {})])
    monkeypatch.setattr(services, "get_client", lambda: client(transport))

    assert services.translate_text(text="x", target_language_code="hi-IN") is None


@override_settings(SARVAM_ENABLED=False)
def test_disabled_integration_is_a_noop():
    assert services.translate_text(text="x", target_language_code="hi-IN") is None
    assert services.synthesize_speech(text="x", language_code="hi-IN") is None
    assert services.moderation_hint(text="x") is None
    assert services.status()["enabled"] is False


@override_settings(SARVAM_ENABLED=True, SARVAM_API_KEY="test-key")
def test_empty_text_short_circuits(fake_client):
    assert services.translate_text(text="   ", target_language_code="hi-IN") == ""
    assert fake_client.calls == []
