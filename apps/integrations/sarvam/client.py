"""Minimal, dependency-free Sarvam API client.

Only the pieces QalbConverfy needs: translate, text-to-speech, speech-to-text
and a chat call used for moderation hints. The transport is injectable so tests
never touch the network, and the API key is never logged or returned.

Cost control is part of the client, not an afterthought: every call checks a
daily call cap and a monthly character cap kept in Redis, and raises
``SarvamBudgetExceededError`` before spending money.
"""

from __future__ import annotations

import base64
import hashlib
import json
import random
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Protocol

import structlog
from django.conf import settings
from django.core.cache import cache

logger = structlog.get_logger(__name__)

DEFAULT_BASE_URL = "https://api.sarvam.ai"
RETRY_STATUSES = {429, 500, 502, 503, 504}


class SarvamError(RuntimeError):
    """Any non-retryable failure from the API."""


class SarvamUnavailableError(SarvamError):
    """The API kept failing after the retries were spent."""


class SarvamNotConfiguredError(SarvamError):
    """No API key (or the integration is switched off)."""


class SarvamBudgetExceededError(SarvamError):
    """A local cost cap would be crossed by this call."""


class Transport(Protocol):
    def post_json(
        self, *, url: str, headers: dict[str, str], payload: dict, timeout: float
    ) -> tuple[int, dict[str, Any]]: ...


class UrllibTransport:
    """Default transport: standard library only, explicit timeout."""

    def post_json(
        self, *, url: str, headers: dict[str, str], payload: dict, timeout: float
    ) -> tuple[int, dict[str, Any]]:
        request = urllib.request.Request(  # noqa: S310
            url,
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json", **headers},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310  # nosec B310
                body = response.read().decode()
                return response.status, json.loads(body or "{}")
        except urllib.error.HTTPError as exc:  # 4xx/5xx still carry a JSON body
            raw = exc.read().decode()
            try:
                parsed = json.loads(raw or "{}")
            except json.JSONDecodeError:
                parsed = {"detail": raw[:500]}
            return exc.code, parsed


@dataclass(frozen=True)
class SarvamSettings:
    api_key: str
    base_url: str
    timeout: float
    max_retries: int
    daily_call_cap: int
    monthly_char_cap: int

    @property
    def configured(self) -> bool:
        return bool(self.api_key)


def load_settings() -> SarvamSettings:
    return SarvamSettings(
        api_key=getattr(settings, "SARVAM_API_KEY", "") or "",
        base_url=getattr(settings, "SARVAM_BASE_URL", DEFAULT_BASE_URL).rstrip("/"),
        timeout=float(getattr(settings, "SARVAM_TIMEOUT_SECONDS", 20)),
        max_retries=int(getattr(settings, "SARVAM_MAX_RETRIES", 2)),
        daily_call_cap=int(getattr(settings, "SARVAM_DAILY_CALL_CAP", 5000)),
        monthly_char_cap=int(getattr(settings, "SARVAM_MONTHLY_CHAR_CAP", 5_000_000)),
    )


class SarvamClient:
    def __init__(
        self,
        *,
        config: SarvamSettings | None = None,
        transport: Transport | None = None,
    ) -> None:
        self.config = config or load_settings()
        self.transport = transport or UrllibTransport()

    # -- internals ---------------------------------------------------------
    def __repr__(self) -> str:  # never leak the key
        return (
            f"SarvamClient(base_url={self.config.base_url!r}, configured={self.config.configured})"
        )

    def _budget_keys(self) -> tuple[str, str]:
        today = time.strftime("%Y-%m-%d", time.gmtime())
        month = time.strftime("%Y-%m", time.gmtime())
        return f"sarvam:calls:{today}", f"sarvam:chars:{month}"

    def _check_budget(self, characters: int) -> None:
        calls_key, chars_key = self._budget_keys()
        calls = cache.get(calls_key) or 0
        chars = cache.get(chars_key) or 0
        if calls >= self.config.daily_call_cap:
            raise SarvamBudgetExceededError("Daily Sarvam call cap reached.")
        if chars + characters > self.config.monthly_char_cap:
            raise SarvamBudgetExceededError("Monthly Sarvam character cap would be crossed.")

    def _record_spend(self, characters: int) -> None:
        calls_key, chars_key = self._budget_keys()
        try:
            cache.incr(calls_key)
        except ValueError:
            cache.set(calls_key, 1, timeout=60 * 60 * 26)
        try:
            cache.incr(chars_key, characters)
        except ValueError:
            cache.set(chars_key, characters, timeout=60 * 60 * 24 * 32)

    def _post(self, path: str, payload: dict, *, characters: int) -> dict[str, Any]:
        if not self.config.configured:
            raise SarvamNotConfiguredError("SARVAM_API_KEY is not set.")
        self._check_budget(characters)

        url = f"{self.config.base_url}{path}"
        headers = {"api-subscription-key": self.config.api_key}
        attempt = 0
        last_status = None
        while attempt <= self.config.max_retries:
            status, body = self.transport.post_json(
                url=url, headers=headers, payload=payload, timeout=self.config.timeout
            )
            if status < 400:
                self._record_spend(characters)
                return body
            last_status = status
            if status not in RETRY_STATUSES:
                raise SarvamError(f"Sarvam rejected the request ({status}).")
            attempt += 1
            if attempt <= self.config.max_retries:
                backoff = min(0.5 * (2**attempt), 4.0) + random.uniform(0, 0.2)  # noqa: S311  # nosec B311
                logger.warning("sarvam.retrying", status=status, attempt=attempt)
                time.sleep(backoff)
        raise SarvamUnavailableError(f"Sarvam unavailable after retries (last {last_status}).")

    # -- public API --------------------------------------------------------
    def translate(
        self, *, text: str, target_language_code: str, source_language_code="auto"
    ) -> str:
        body = self._post(
            "/translate",
            {
                "input": text,
                "source_language_code": source_language_code,
                "target_language_code": target_language_code,
            },
            characters=len(text),
        )
        translated = body.get("translated_text") or body.get("translation") or ""
        return str(translated)

    def text_to_speech(self, *, text: str, language_code: str, speaker: str = "meera") -> bytes:
        body = self._post(
            "/text-to-speech",
            {"text": text, "target_language_code": language_code, "speaker": speaker},
            characters=len(text),
        )
        encoded = body.get("audios") or body.get("audio")
        if isinstance(encoded, list):
            encoded = encoded[0] if encoded else ""
        if not encoded:
            raise SarvamError("Sarvam returned no audio.")
        return base64.b64decode(encoded)

    def speech_to_text(self, *, audio_base64: str, language_code: str = "unknown") -> str:
        body = self._post(
            "/speech-to-text",
            {"file": audio_base64, "language_code": language_code, "model": "saarika:v2"},
            characters=0,
        )
        return str(body.get("transcript") or "")

    def moderation_hint(self, *, text: str) -> str:
        """Ask the chat model for a one-line policy hint (staff tool)."""
        body = self._post(
            "/v1/chat/completions",
            {
                "model": "sarvam-105b",
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "You are a content-policy assistant. Reply with one short line: "
                            "whether the text violates a reasonable community guideline and why."
                        ),
                    },
                    {"role": "user", "content": text[:4000]},
                ],
                "temperature": 0.0,
            },
            characters=len(text),
        )
        choices = body.get("choices") or []
        if not choices:
            return ""
        message = (choices[0] or {}).get("message") or {}
        return str(message.get("content") or "")


def cache_key_for_translation(text: str, target: str, source: str) -> str:
    digest = hashlib.sha256(f"{source}|{target}|{text}".encode()).hexdigest()[:32]
    return f"sarvam:translate:{digest}"
