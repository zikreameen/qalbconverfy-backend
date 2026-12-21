"""Test helpers for the mehfils suite."""

from __future__ import annotations


def blocked_words_provider() -> set[str]:
    """Used as ``MEHFIL_BLOCKED_WORDS_PROVIDER`` in tests."""
    return {"forbiddenword"}


BLOCKED_WORDS_PROVIDER_PATH = "apps.mehfils.tests.helpers.blocked_words_provider"
