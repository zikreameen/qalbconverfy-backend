from __future__ import annotations

import datetime as dt

import pytest
from django.contrib.auth.hashers import identify_hasher
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.constants import ConsentKind, SecurityEventType
from apps.accounts.models import ConsentRecord, LoginSession, SecurityEvent, User
from apps.accounts.utils import device_name_from_user_agent, hash_email, scrub_metadata

pytestmark = pytest.mark.django_db


def test_email_is_stored_lowercase_and_uuid_pk(make_user):
    user = make_user(email="  ArMaN@Example.COM ")
    assert user.email == "arman@example.com"
    assert isinstance(user.pk, __import__("uuid").UUID)
    assert user.role == "user"
    assert user.status == "active"


def test_email_uniqueness_is_case_insensitive(make_user):
    make_user(email="arman@example.com")
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user(
            email="ARMAN@example.com",
            password="Str0ng-Passphrase-42",
            display_name="Someone",
            date_of_birth=dt.date(1990, 1, 1),
        )


def test_get_by_natural_key_is_case_insensitive(make_user):
    user = make_user(email="arman@example.com")
    assert User.objects.get_by_natural_key("ARMAN@EXAMPLE.COM") == user


def test_argon2_is_the_preferred_hasher_in_production_settings():
    """Test settings swap in MD5 for speed; the shipped configuration must not."""
    import importlib

    base = importlib.import_module("config.settings.base")

    assert base.PASSWORD_HASHERS[0] == "django.contrib.auth.hashers.Argon2PasswordHasher"


def test_argon2_hashes_and_verifies_passwords():
    from django.contrib.auth.hashers import check_password, make_password

    encoded = make_password("Str0ng-Passphrase-42", hasher="argon2")
    assert identify_hasher(encoded).algorithm == "argon2"
    assert check_password("Str0ng-Passphrase-42", encoded) is True


def years_ago(years: int, *, days: int = 0) -> dt.date:
    today = dt.date.today()
    return today.replace(year=today.year - years) - dt.timedelta(days=days)


@pytest.mark.parametrize(
    ("date_of_birth", "expected_minor"),
    [
        (years_ago(12), True),
        (years_ago(13), True),
        (years_ago(17), True),
        (years_ago(18, days=1), False),
        (years_ago(20), False),
    ],
)
def test_minor_flag_boundaries(make_user, date_of_birth, expected_minor):
    user = make_user(
        email=f"minor{date_of_birth.isoformat()}@example.com", date_of_birth=date_of_birth
    )
    assert user.is_minor is expected_minor


def test_minor_without_parental_consent(make_user):
    user = make_user(
        email="teen@example.com", date_of_birth=dt.date.today() - dt.timedelta(days=365 * 15)
    )
    assert user.needs_parental_consent is True
    user.parental_consent_at = timezone.now()
    assert user.needs_parental_consent is False


def test_user_without_date_of_birth_needs_onboarding(make_user):
    user = make_user(email="google@example.com", date_of_birth=None, onboarded=False)
    assert user.age is None
    assert user.is_minor is False
    assert user.needs_onboarding is True


def test_deletion_due_at_uses_grace_period(make_user):
    user = make_user()
    assert user.deletion_due_at is None
    user.deletion_requested_at = timezone.now()
    assert (user.deletion_due_at - user.deletion_requested_at).days == 30


def test_login_session_defaults_and_uniqueness(user):
    session = LoginSession.objects.create(
        user=user, session_key="abc123", device_name="Chrome on Linux"
    )
    assert session.is_active is True
    with pytest.raises(IntegrityError), transaction.atomic():
        LoginSession.objects.create(user=user, session_key="abc123")


def test_security_event_scrubs_credential_keys(user):
    event = SecurityEvent.objects.create(
        user=user,
        type=SecurityEventType.LOGIN_FAILED,
        metadata={"password": "hunter2", "otp_code": "123456", "reason": "mismatch"},
    )
    assert event.metadata == {"reason": "mismatch"}


def test_scrub_metadata_keeps_safe_keys():
    assert scrub_metadata({"a": 1, "token_value": "x", "access_token": "y"}) == {"a": 1}
    assert scrub_metadata(None) == {}


def test_consent_record_is_unique_per_version(user):
    ConsentRecord.objects.create(user=user, kind=ConsentKind.TERMS, version="2026-01-01")
    with pytest.raises(IntegrityError), transaction.atomic():
        ConsentRecord.objects.create(user=user, kind=ConsentKind.TERMS, version="2026-01-01")
    # A new policy version is a new row, not an update.
    ConsentRecord.objects.create(user=user, kind=ConsentKind.TERMS, version="2026-06-01")
    assert ConsentRecord.objects.filter(user=user).count() == 2


def test_hash_email_is_stable_and_not_reversible():
    assert hash_email("Arman@Example.com") == hash_email("arman@example.com")
    assert "arman" not in hash_email("arman@example.com")


@pytest.mark.parametrize(
    ("user_agent", "expected"),
    [
        ("Mozilla/5.0 (Linux; Android 14) Chrome/120.0", "Chrome on Android"),
        ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0) Version/17.0 Safari/605.1", "Safari on iPhone"),
        ("Mozilla/5.0 (Windows NT 10.0) Firefox/121.0", "Firefox on Windows"),
        ("", "Unknown device"),
    ],
)
def test_device_name_from_user_agent(user_agent, expected):
    assert device_name_from_user_agent(user_agent) == expected


def test_user_str_prefers_display_name(make_user):
    user = make_user(display_name="Arman")
    assert str(user) == "Arman"
