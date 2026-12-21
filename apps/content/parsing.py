"""Hashtag and @mention parsing from captions.

Instagram-style rules, made Unicode-aware so Hindi and Urdu tags work:

* a tag starts at ``#`` and continues while characters are letters, combining
  marks, digits or underscore. Python's ``\\w`` stops at combining marks, so
  ``#इश्क़`` (which contains U+093C DEVANAGARI SIGN NUKTA, category Mn) would be
  truncated by a naive ``\\w+``. We classify with ``unicodedata`` instead.
* the display form keeps the creator's spelling (NFC-normalised); the stored key
  is case-folded so ``#Ishq`` and ``#ishq`` are one hashtag.
* mentions use the handle alphabet (``A-Za-z0-9._-``) because handles are ASCII.
"""

from __future__ import annotations

import unicodedata

from django.conf import settings

TAG_PREFIXES = ("#", "＃")
MENTION_PREFIX = "@"
HANDLE_ALPHABET = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-")


def _is_tag_char(char: str) -> bool:
    """Letters, combining marks, digits and underscore."""
    if char == "_":
        return True
    return unicodedata.category(char)[0] in {"L", "M", "N"}


def normalize_tag(tag: str) -> str:
    return unicodedata.normalize("NFC", tag).casefold()


def extract_hashtags(caption: str) -> list[tuple[str, str]]:
    """Return ``(display, key)`` pairs, de-duplicated and capped."""
    if not caption:
        return []
    text = unicodedata.normalize("NFC", caption)
    results: list[tuple[str, str]] = []
    seen: set[str] = set()
    index = 0
    length = len(text)

    while index < length:
        char = text[index]
        if char not in TAG_PREFIXES:
            index += 1
            continue
        # A tag must not start in the middle of a word (e.g. an email address).
        if index > 0 and (_is_tag_char(text[index - 1]) or text[index - 1] == MENTION_PREFIX):
            index += 1
            continue
        cursor = index + 1
        start = cursor
        while cursor < length and _is_tag_char(text[cursor]):
            cursor += 1
        tag = text[start:cursor]
        index = cursor
        if not tag:
            continue
        key = normalize_tag(tag)
        if key in seen:
            continue
        seen.add(key)
        results.append((tag, key))
        if len(results) >= settings.CONTENT_MAX_HASHTAGS:
            break
    return results


def extract_mentions(caption: str) -> list[str]:
    """Return raw ``@handle`` tokens in order, de-duplicated and capped."""
    if not caption:
        return []
    text = unicodedata.normalize("NFC", caption)
    results: list[str] = []
    seen: set[str] = set()
    index = 0
    length = len(text)

    while index < length:
        if text[index] != MENTION_PREFIX:
            index += 1
            continue
        if index > 0 and text[index - 1] in HANDLE_ALPHABET:
            index += 1  # part of an email address such as user@example.com
            continue
        cursor = index + 1
        start = cursor
        while cursor < length and text[cursor] in HANDLE_ALPHABET:
            cursor += 1
        token = text[start:cursor].rstrip(".-_")
        index = max(cursor, index + 1)
        if not token:
            continue
        key = token.casefold()
        if key in seen:
            continue
        seen.add(key)
        results.append(token)
        if len(results) >= settings.CONTENT_MAX_MENTIONS:
            break
    return results
