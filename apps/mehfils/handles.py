"""Handle validation.

Display handle keeps the creator's casing; ``handle_key`` is the lowercase form
used for every lookup and uniqueness check, so ``@Arman`` and ``@arman`` are the
same Mehfil.
"""

from __future__ import annotations

import re
import unicodedata

from django.core.exceptions import ValidationError

HANDLE_MIN_LENGTH = 3
HANDLE_MAX_LENGTH = 30
SPECIAL_CHARACTERS = "._-"
_SPECIALS = re.escape(SPECIAL_CHARACTERS)

HANDLE_PATTERN = re.compile(rf"^[A-Za-z0-9](?:[A-Za-z0-9{_SPECIALS}]*[A-Za-z0-9])$")
REPEATED_SPECIAL_PATTERN = re.compile(rf"[{_SPECIALS}]{{2,}}")
HANDLE_KEY_PATTERN = re.compile(r"^[a-z0-9](?:[a-z0-9._-]*[a-z0-9])$")

# A handle that is exactly 15 digits would be indistinguishable from a Mehfil ID.
_MEHFIL_ID_LOOKALIKE = re.compile(r"^\d{15}$")


def normalize_handle(raw: str) -> str:
    """Unicode-normalise, trim, and refuse anything non-ASCII."""
    text = unicodedata.normalize("NFC", (raw or "").strip())
    if not text:
        raise ValidationError("A handle is required.")
    if not text.isascii():
        raise ValidationError(
            "Handles may only use ASCII letters, digits, dot, underscore and hyphen."
        )
    return text


def validate_handle(raw: str) -> tuple[str, str]:
    """Return ``(display_handle, handle_key)`` or raise ``ValidationError``."""
    handle = normalize_handle(raw)
    if not (HANDLE_MIN_LENGTH <= len(handle) <= HANDLE_MAX_LENGTH):
        raise ValidationError("A handle must be between 3 and 30 characters.")
    if not HANDLE_PATTERN.match(handle):
        raise ValidationError(
            "A handle must start and end with a letter or digit and may only "
            "contain letters, digits, dot, underscore and hyphen."
        )
    if REPEATED_SPECIAL_PATTERN.search(handle):
        raise ValidationError("A handle cannot contain two special characters in a row.")
    if _MEHFIL_ID_LOOKALIKE.match(handle):
        raise ValidationError("A handle cannot be 15 digits long.")

    handle_key = handle.lower()
    if not HANDLE_KEY_PATTERN.match(handle_key):
        raise ValidationError("A handle must start and end with a letter or digit.")
    return handle, handle_key


def handle_key_of(raw: str) -> str:
    return validate_handle(raw)[1]


def is_subdomain_safe(handle_key: str) -> bool:
    """DNS label rules: lowercase alphanumerics and single hyphens, 1-63 chars."""
    if not handle_key or len(handle_key) > 63:
        return False
    return bool(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", handle_key))
