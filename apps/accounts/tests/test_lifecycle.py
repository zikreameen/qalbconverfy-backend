"""Deactivation, the deletion grace period and anonymisation."""

from __future__ import annotations

import datetime as dt

import pytest
from allauth.account.models import EmailAddress
from django.test import Client
from django.utils import timezone

from apps.accounts.constants import SecurityEventType, UserStatus
from apps.accounts.models import ConsentRecord, LoginSession, SecurityEvent, User
from apps.accounts.services import due_for_anonymization
from apps.accounts.tasks import anonymize_user, process_due_deletions
from apps.accounts.tests.helpers import STRONG_PASSWORD

pytestmark = pytest.mark.django_db

DEACTIVATE_URL = "/api/v1/me/deactivate"
DELETE_REQUEST_URL = "/api/v1/me/delete-request"
DELETE_CANCEL_URL = "/api/v1/me/delete-cancel"
LOGIN_URL = "/_allauth/browser/v1/auth/login"


def login(client: Client, user) -> None:
    response = client.post(
        LOGIN_URL,
        {"email": user.email, "password": STRONG_PASSWORD},
        content_type="application/json",
    )
    assert response.status_code == 200


def test_deactivate_is_reversible_by_signing_in_again(user):
    client = Client()
    login(client, user)

    response = client.post(DEACTIVATE_URL)

    assert response.status_code == 200
    user.refresh_from_db()
    assert user.status == UserStatus.DEACTIVATED
    assert LoginSession.objects.filter(user=user, revoked_at__isnull=True).count() == 0
    assert client.get("/api/v1/me").status_code == 403
    assert SecurityEvent.objects.filter(
        user=user, type=SecurityEventType.ACCOUNT_DEACTIVATED
    ).exists()

    again = Client()
    login(again, user)
    user.refresh_from_db()
    assert user.status == UserStatus.ACTIVE
    assert SecurityEvent.objects.filter(
        user=user, type=SecurityEventType.ACCOUNT_REACTIVATED
    ).exists()


def test_delete_request_starts_thirty_day_grace_period(user):
    client = Client()
    login(client, user)

    response = client.post(DELETE_REQUEST_URL)

    assert response.status_code == 202
    body = response.json()
    assert body["status"] == UserStatus.PENDING_DELETION
    assert body["grace_days"] == 30
    user.refresh_from_db()
    assert user.deletion_requested_at is not None
    assert user.deletion_due_at - user.deletion_requested_at == dt.timedelta(days=30)
    assert LoginSession.objects.filter(user=user, revoked_at__isnull=True).count() == 0


def test_delete_request_can_be_cancelled(user):
    client = Client()
    login(client, user)
    client.post(DELETE_REQUEST_URL)

    login(client, user)  # the grace period does not lock the account
    response = client.post(DELETE_CANCEL_URL)

    assert response.status_code == 200
    user.refresh_from_db()
    assert user.status == UserStatus.ACTIVE
    assert user.deletion_requested_at is None
    assert SecurityEvent.objects.filter(
        user=user, type=SecurityEventType.DELETION_CANCELLED
    ).exists()


def test_cancel_without_request_is_rejected(auth_client):
    response = auth_client.post(DELETE_CANCEL_URL)
    assert response.status_code == 400


def test_deactivate_is_rejected_while_deletion_is_pending(auth_client, user):
    user.status = UserStatus.PENDING_DELETION
    user.deletion_requested_at = timezone.now()
    user.save(update_fields=["status", "deletion_requested_at"])

    response = auth_client.post(DEACTIVATE_URL)

    assert response.status_code == 400


def test_due_for_anonymization_respects_the_grace_period(user):
    user.status = UserStatus.PENDING_DELETION
    user.deletion_requested_at = timezone.now() - dt.timedelta(days=29)
    user.save(update_fields=["status", "deletion_requested_at"])
    assert due_for_anonymization() == []

    user.deletion_requested_at = timezone.now() - dt.timedelta(days=31)
    user.save(update_fields=["deletion_requested_at"])
    assert [candidate.pk for candidate in due_for_anonymization()] == [user.pk]


def test_anonymization_removes_personal_data(user):
    LoginSession.objects.create(user=user, session_key="k1", device_name="Device")
    ConsentRecord.objects.create(user=user, kind="terms", version="2026-01-01")
    SecurityEvent.objects.create(
        user=user, type=SecurityEventType.LOGIN, ip_address="1.2.3.4", user_agent="UA"
    )
    original_email = user.email
    user.status = UserStatus.PENDING_DELETION
    user.deletion_requested_at = timezone.now() - dt.timedelta(days=31)
    user.save(update_fields=["status", "deletion_requested_at"])

    result = anonymize_user(str(user.id))

    assert result == "anonymized"
    user.refresh_from_db()
    assert user.email != original_email
    assert user.email.endswith("@deleted.invalid")
    assert user.display_name == "Deleted account"
    assert user.date_of_birth == dt.date(1900, 1, 1)
    assert user.anonymized_at is not None
    assert user.is_active is False
    assert user.has_usable_password() is False
    assert not LoginSession.objects.filter(user=user).exists()
    assert not ConsentRecord.objects.filter(user=user).exists()
    assert not EmailAddress.objects.filter(user=user).exists()
    assert SecurityEvent.objects.filter(user=user, ip_address="1.2.3.4").count() == 0


def test_anonymization_is_idempotent(user):
    user.status = UserStatus.PENDING_DELETION
    user.deletion_requested_at = timezone.now() - dt.timedelta(days=31)
    user.save(update_fields=["status", "deletion_requested_at"])

    anonymize_user(str(user.id))
    anonymize_user(str(user.id))

    assert User.objects.filter(id=user.id).count() == 1


def test_process_due_deletions_anonymizes_expired_accounts(user):
    user.status = UserStatus.PENDING_DELETION
    user.deletion_requested_at = timezone.now() - dt.timedelta(days=40)
    user.save(update_fields=["status", "deletion_requested_at"])

    assert process_due_deletions() == 1

    user.refresh_from_db()
    assert user.anonymized_at is not None
