"""allauth headless flows: login, OTP, reset, logout, MFA events."""

from __future__ import annotations

import re

import pytest
from allauth.mfa.models import Authenticator
from django.core import mail
from django.test import Client

from apps.accounts.constants import SecurityEventType
from apps.accounts.models import LoginSession, SecurityEvent
from apps.accounts.tests.helpers import STRONG_PASSWORD

pytestmark = pytest.mark.django_db

LOGIN_URL = "/_allauth/browser/v1/auth/login"
SESSION_URL = "/_allauth/browser/v1/auth/session"
CODE_REQUEST_URL = "/_allauth/browser/v1/auth/code/request"
CODE_CONFIRM_URL = "/_allauth/browser/v1/auth/code/confirm"
RESET_REQUEST_URL = "/_allauth/browser/v1/auth/password/request"
PASSWORD_CHANGE_URL = "/_allauth/browser/v1/account/password/change"


def test_login_succeeds_and_records_session_and_event(user):
    client = Client()

    response = client.post(
        LOGIN_URL,
        {"email": user.email, "password": STRONG_PASSWORD},
        content_type="application/json",
    )

    assert response.status_code == 200
    assert response.json()["meta"]["is_authenticated"] is True
    session = LoginSession.objects.get(user=user)
    assert session.revoked_at is None
    assert session.device_name  # derived from the (missing) user agent
    assert SecurityEvent.objects.filter(user=user, type=SecurityEventType.LOGIN).exists()


def test_login_requires_verified_email(make_user):
    unverified = make_user(email="unverified@example.com", verified=False)
    client = Client()

    response = client.post(
        LOGIN_URL,
        {"email": unverified.email, "password": STRONG_PASSWORD},
        content_type="application/json",
    )

    assert response.status_code != 200
    assert not LoginSession.objects.filter(user=unverified).exists()


def test_failed_login_is_recorded_and_does_not_reveal_account(user):
    client = Client()

    wrong_password = client.post(
        LOGIN_URL,
        {"email": user.email, "password": "Wrong-Passphrase-11"},
        content_type="application/json",
    )
    unknown_user = client.post(
        LOGIN_URL,
        {"email": "ghost@example.com", "password": "Wrong-Passphrase-11"},
        content_type="application/json",
    )

    assert wrong_password.status_code == unknown_user.status_code == 400
    assert wrong_password.json()["errors"] == unknown_user.json()["errors"]
    failed = SecurityEvent.objects.filter(type=SecurityEventType.LOGIN_FAILED)
    assert failed.count() >= 1
    assert "password" not in str(failed.first().metadata)


def test_login_by_email_code(user):
    client = Client()

    requested = client.post(
        CODE_REQUEST_URL, {"email": user.email}, content_type="application/json"
    )
    # 401 + a pending login_by_code flow is allauth's "code sent" answer.
    assert requested.status_code == 401
    assert requested.json()["data"]["flows"][1]["is_pending"] is True
    code = re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)
    assert len(code) == 6

    confirmed = client.post(CODE_CONFIRM_URL, {"code": code}, content_type="application/json")

    assert confirmed.status_code == 200
    assert confirmed.json()["meta"]["is_authenticated"] is True
    assert LoginSession.objects.filter(user=user).exists()


def test_password_reset_request_is_enumeration_safe(user):
    client = Client()

    known = client.post(RESET_REQUEST_URL, {"email": user.email}, content_type="application/json")
    unknown = client.post(
        RESET_REQUEST_URL, {"email": "ghost@example.com"}, content_type="application/json"
    )

    assert known.status_code == unknown.status_code == 200
    assert known.json() == unknown.json()


def test_logout_revokes_the_device_session(user):
    client = Client()
    client.post(
        LOGIN_URL,
        {"email": user.email, "password": STRONG_PASSWORD},
        content_type="application/json",
    )
    assert LoginSession.objects.filter(user=user, revoked_at__isnull=True).count() == 1

    response = client.delete(SESSION_URL)

    # allauth answers with the new authentication state: 401 == "you are signed out".
    assert response.status_code in (200, 401)
    assert response.json()["meta"]["is_authenticated"] is False
    assert LoginSession.objects.filter(user=user, revoked_at__isnull=True).count() == 0
    assert SecurityEvent.objects.filter(user=user, type=SecurityEventType.LOGOUT).exists()


def test_password_change_records_event(user):
    client = Client()
    client.post(
        LOGIN_URL,
        {"email": user.email, "password": STRONG_PASSWORD},
        content_type="application/json",
    )

    response = client.post(
        PASSWORD_CHANGE_URL,
        {"current_password": STRONG_PASSWORD, "new_password": "Brand-New-Passphrase-77"},
        content_type="application/json",
    )

    # ACCOUNT_LOGOUT_ON_PASSWORD_CHANGE ends the session, so the answer is 401.
    assert response.status_code in (200, 401)
    user.refresh_from_db()
    assert user.check_password("Brand-New-Passphrase-77")
    assert SecurityEvent.objects.filter(user=user, type=SecurityEventType.PASSWORD_CHANGE).exists()


@pytest.mark.parametrize(
    ("authenticator_type", "created_event", "deleted_event"),
    [
        ("totp", SecurityEventType.MFA_ENABLED, SecurityEventType.MFA_DISABLED),
        ("webauthn", SecurityEventType.PASSKEY_ADDED, SecurityEventType.PASSKEY_REMOVED),
    ],
)
def test_mfa_authenticator_events(user, authenticator_type, created_event, deleted_event):
    authenticator = Authenticator.objects.create(
        user=user, type=authenticator_type, data={"secret": "x" * 32}
    )
    assert SecurityEvent.objects.filter(user=user, type=created_event).exists()

    authenticator.delete()
    assert SecurityEvent.objects.filter(user=user, type=deleted_event).exists()


def test_recovery_codes_do_not_emit_mfa_events(user):
    codes = Authenticator.objects.create(user=user, type="recovery_codes", data={})
    assert not SecurityEvent.objects.filter(
        user=user, type__in=[SecurityEventType.MFA_ENABLED, SecurityEventType.MFA_DISABLED]
    ).exists()
    codes.delete()
