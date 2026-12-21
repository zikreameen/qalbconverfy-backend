"""Hashtag and mention parsing, including Devanagari and Arabic script."""

from __future__ import annotations

import pytest
from django.test import override_settings

from apps.content.parsing import extract_hashtags, extract_mentions, normalize_tag

pytestmark = pytest.mark.django_db


def keys(caption: str) -> list[str]:
    return [key for _display, key in extract_hashtags(caption)]


def test_ascii_hashtags():
    assert keys("hello #Ishq and #LOVE") == ["ishq", "love"]


def test_hindi_hashtag_keeps_combining_marks():
    """#इश्क़ contains U+093C (Mn); a naive \\w+ would truncate it."""
    pairs = extract_hashtags("मेरा #इश्क़ बहुत गहरा है")
    assert pairs == [("इश्क़", "इश्क़")]
    assert len(pairs[0][0]) == 5


def test_urdu_hashtag():
    pairs = extract_hashtags("یہ #محبت ہے")
    assert pairs[0][0] == "محبت"


def test_duplicates_are_collapsed_case_insensitively():
    assert keys("#Ishq #ishq #ISHQ") == ["ishq"]


def test_hashtag_stops_at_punctuation():
    assert keys("#love! and #peace, #joy.") == ["love", "peace", "joy"]


def test_email_is_not_a_hashtag_or_mention():
    caption = "write to arman@example.com or visit example.com#anchor"
    assert keys(caption) == []
    assert extract_mentions(caption) == []


def test_underscore_and_digits_are_part_of_the_tag():
    assert keys("#2026_goals") == ["2026_goals"]


def test_hashtag_cap_is_enforced():
    caption = " ".join(f"#tag{index}" for index in range(40))
    assert len(extract_hashtags(caption)) == 30


def test_mentions_are_parsed_in_order():
    assert extract_mentions("thanks @Arman and @zoya.ansari!") == ["Arman", "zoya.ansari"]


def test_mention_cap_is_enforced():
    caption = " ".join(f"@user{index}" for index in range(30))
    assert len(extract_mentions(caption)) == 20


def test_mention_trailing_punctuation_is_trimmed():
    assert extract_mentions("hi @arman.") == ["arman"]
    assert extract_mentions("hi @arman_") == ["arman"]


def test_normalize_tag_uses_nfc_and_casefold():
    assert normalize_tag("İshq") == "i̇shq"  # Turkish dotted capital folds to i + combining dot
    assert normalize_tag("#Ishq".lstrip("#")) == "ishq"


@override_settings(CONTENT_MAX_HASHTAGS=3, CONTENT_MAX_MENTIONS=2)
def test_caps_come_from_settings():
    assert len(extract_hashtags("#a #b #c #d")) == 3
    assert len(extract_mentions("@a @b @c")) == 2


def test_empty_caption():
    assert extract_hashtags("") == []
    assert extract_mentions("") == []
