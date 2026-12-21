"""Handle rules: characters, length, casing, reserved and blocked words."""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError

from apps.mehfils import services
from apps.mehfils.handles import is_subdomain_safe, validate_handle
from apps.mehfils.models import Mehfil
from apps.mehfils.tests.helpers import BLOCKED_WORDS_PROVIDER_PATH

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    ("raw", "expected_key"),
    [
        ("Arman", "arman"),
        ("arman_ansari", "arman_ansari"),
        ("arman.ansari", "arman.ansari"),
        ("arman-ansari", "arman-ansari"),
        ("a1b", "a1b"),
        ("x" * 30, "x" * 30),
        ("  Arman  ", "arman"),
    ],
)
def test_valid_handles(raw, expected_key):
    display, key = validate_handle(raw)
    assert key == expected_key
    assert display == raw.strip()


@pytest.mark.parametrize(
    "raw",
    [
        "ab",  # too short
        "x" * 31,  # too long
        ".arman",  # starts with a special character
        "arman.",  # ends with a special character
        "-arman",
        "arman_",
        "ar..man",  # two specials in a row
        "ar._man",
        "ar--man",
        "arman!",  # forbidden character
        "arman ansari",  # space
        "armán",  # non-ASCII
        "अरमान",  # non-ASCII
        "123456789012345",  # 15 digits looks like a Mehfil ID
        "",
        "   ",
    ],
)
def test_invalid_handles(raw):
    with pytest.raises(ValidationError):
        validate_handle(raw)


def test_handle_key_is_case_insensitive_unique(make_mehfil, make_user):
    make_mehfil(handle="Arman")
    result = services.handle_availability("ARMAN")
    assert result["available"] is False
    assert result["reason"] == "taken"

    with pytest.raises(ValidationError):
        services.create_mehfil(owner=make_user(email="other@example.com"), handle="aRman", name="X")


def test_reserved_handles_are_rejected():
    for handle in ("admin", "support", "api", "www", "qalb", "mehfil", "official", "root"):
        result = services.handle_availability(handle)
        assert result["available"] is False
        assert result["reason"] == "reserved"


def test_blocked_word_provider_is_pluggable(settings):
    settings.MEHFIL_BLOCKED_WORDS_PROVIDER = BLOCKED_WORDS_PROVIDER_PATH
    result = services.handle_availability("forbiddenword")
    assert result["available"] is False
    assert result["reason"] == "blocked"

    # A handle that merely contains the word is blocked too.
    assert services.handle_availability("myforbiddenword")["reason"] == "blocked"


def test_availability_reports_invalid_format():
    result = services.handle_availability("ab")
    assert result["available"] is False
    assert result["reason"] == "invalid_format"
    assert result["handle_key"] is None


def test_free_handle_is_available():
    result = services.handle_availability("BrandNewHandle")
    assert result["available"] is True
    assert result["handle"] == "BrandNewHandle"
    assert result["handle_key"] == "brandnewhandle"


def test_display_casing_is_preserved_but_key_is_lowercase(make_mehfil):
    mehfil = make_mehfil(handle="ArMaN")
    assert mehfil.handle == "ArMaN"
    assert mehfil.handle_key == "arman"
    assert Mehfil.objects.filter(handle_key="arman").exists()


@pytest.mark.parametrize(
    ("handle_key", "expected"),
    [
        ("arman", True),
        ("arman-ansari", True),
        ("a", True),
        ("arman_ansari", False),
        ("arman.ansari", False),
        ("arman-", False),
        ("-arman", False),
    ],
)
def test_subdomain_safety(handle_key, expected):
    assert is_subdomain_safe(handle_key) is expected
