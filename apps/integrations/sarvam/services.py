"""Sarvam-backed features with graceful degradation.

Every function returns ``None`` (and logs) when the integration is off or the
API is unavailable: a translation failing must never break publishing a post.
"""

from __future__ import annotations

import structlog
from django.conf import settings
from django.core.cache import cache

from apps.integrations.sarvam.client import (
    SarvamClient,
    SarvamError,
    SarvamNotConfiguredError,
    cache_key_for_translation,
    load_settings,
)

logger = structlog.get_logger(__name__)

_client: SarvamClient | None = None


def get_client() -> SarvamClient:
    global _client
    if _client is None:
        _client = SarvamClient()
    return _client


def reset_client() -> None:
    """Tests use this after changing settings."""
    global _client
    _client = None


def _enabled() -> bool:
    return bool(getattr(settings, "SARVAM_ENABLED", False)) and bool(
        getattr(settings, "SARVAM_API_KEY", "")
    )


def translate_text(
    *, text: str, target_language_code: str, source_language_code: str = "auto"
) -> str | None:
    """Translate with a 7-day cache; returns None when the feature is off."""
    cleaned = (text or "").strip()
    if not cleaned:
        return ""
    if not _enabled():
        return None

    key = cache_key_for_translation(cleaned, target_language_code, source_language_code)
    cached = cache.get(key)
    if cached is not None:
        return str(cached)

    try:
        translated = get_client().translate(
            text=cleaned,
            target_language_code=target_language_code,
            source_language_code=source_language_code,
        )
    except SarvamNotConfiguredError:
        return None
    except SarvamError as exc:
        logger.warning("sarvam.translate_failed", error=str(exc))
        return None

    cache.set(
        key, translated, timeout=getattr(settings, "SARVAM_TRANSLATION_CACHE_SECONDS", 604800)
    )
    return translated


def synthesize_speech(*, text: str, language_code: str, speaker: str = "meera") -> bytes | None:
    if not _enabled():
        return None
    try:
        return get_client().text_to_speech(
            text=text[:1000], language_code=language_code, speaker=speaker
        )
    except SarvamNotConfiguredError:
        return None
    except SarvamError as exc:
        logger.warning("sarvam.tts_failed", error=str(exc))
        return None


def transcribe_audio(*, audio_base64: str, language_code: str = "unknown") -> str | None:
    if not _enabled():
        return None
    try:
        return get_client().speech_to_text(audio_base64=audio_base64, language_code=language_code)
    except SarvamNotConfiguredError:
        return None
    except SarvamError as exc:
        logger.warning("sarvam.asr_failed", error=str(exc))
        return None


def moderation_hint(*, text: str) -> str | None:
    """A one-line policy hint for staff reviewing a report."""
    if not _enabled() or not (text or "").strip():
        return None
    try:
        return get_client().moderation_hint(text=text)
    except SarvamNotConfiguredError:
        return None
    except SarvamError as exc:
        logger.warning("sarvam.moderation_hint_failed", error=str(exc))
        return None


def status() -> dict:
    config = load_settings()
    return {
        "enabled": _enabled(),
        "configured": config.configured,
        "base_url": config.base_url,
        "daily_call_cap": config.daily_call_cap,
        "monthly_char_cap": config.monthly_char_cap,
    }
