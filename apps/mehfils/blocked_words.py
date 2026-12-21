"""Pluggable blocked-word hook for handles.

The static set below is intentionally small and neutral: it exists so the
mechanism is testable and reviewable. The live list is supplied by trust and
safety through ``settings.MEHFIL_BLOCKED_WORDS_PROVIDER`` — a dotted path to a
callable returning an iterable of lowercase words. That callable may read a
database table, a Redis set or a vendor API without changing this app.
"""

from __future__ import annotations

from collections.abc import Iterable

from django.conf import settings
from django.utils.module_loading import import_string

STATIC_BLOCKED_WORDS: frozenset[str] = frozenset({"scam", "spam", "phishing", "fakeaccount"})


def _provider_words() -> Iterable[str]:
    path = getattr(settings, "MEHFIL_BLOCKED_WORDS_PROVIDER", "") or ""
    if not path:
        return ()
    return import_string(path)()


def blocked_words() -> frozenset[str]:
    """Static list plus whatever the configured provider returns."""
    return frozenset(STATIC_BLOCKED_WORDS) | {
        str(word).strip().lower() for word in _provider_words() if str(word).strip()
    }


def is_blocked_handle(handle_key: str) -> bool:
    """True when the handle equals or contains a blocked word."""
    words = blocked_words()
    if handle_key in words:
        return True
    return any(word in handle_key for word in words)
