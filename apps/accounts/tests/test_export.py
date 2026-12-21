"""Data export: async job, signed download link, limits and idempotency."""

from __future__ import annotations

import datetime as dt
import json

import pytest
from django.utils import timezone
from freezegun import freeze_time

from apps.accounts.constants import ExportStatus, SecurityEventType
from apps.accounts.models import DataExport, SecurityEvent
from apps.accounts.tasks import export_user_data

pytestmark = pytest.mark.django_db

EXPORT_URL = "/api/v1/me/export"


@pytest.fixture
def export(auth_client, user, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        response = auth_client.post(EXPORT_URL)
    assert response.status_code == 202
    return DataExport.objects.get(id=response.json()["id"])


def test_export_is_queued_and_becomes_ready(export, user):
    assert export.status == ExportStatus.READY
    assert export.file_name.endswith(".json")
    assert export.completed_at is not None
    assert export.expires_at > timezone.now()
    assert SecurityEvent.objects.filter(
        user=user, type=SecurityEventType.DATA_EXPORT_REQUESTED
    ).exists()
    assert SecurityEvent.objects.filter(
        user=user, type=SecurityEventType.DATA_EXPORT_READY
    ).exists()


def test_export_detail_exposes_a_signed_download_url(auth_client, export):
    response = auth_client.get(f"{EXPORT_URL}/{export.id}")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == ExportStatus.READY
    assert body["download_url"].startswith("https://")
    assert "token=" in body["download_url"]


def test_download_returns_the_json_file(api_client, auth_client, export, user):
    detail = auth_client.get(f"{EXPORT_URL}/{export.id}").json()
    token = detail["download_url"].split("token=")[-1]

    response = api_client.get(f"{EXPORT_URL}/{export.id}/download?token={token}")

    assert response.status_code == 200
    assert response["Content-Type"] == "application/json"
    assert "attachment" in response["Content-Disposition"]
    payload = json.loads(b"".join(response.streaming_content).decode())
    assert payload["account"]["email"] == user.email
    assert payload["export_version"] == 1
    assert "password" not in json.dumps(payload)


def test_download_rejects_a_tampered_token(api_client, auth_client, export):
    detail = auth_client.get(f"{EXPORT_URL}/{export.id}").json()
    token = detail["download_url"].split("token=")[-1]

    response = api_client.get(f"{EXPORT_URL}/{export.id}/download?token={token[:-2]}xx")

    assert response.status_code == 404


def test_download_link_expires(api_client, auth_client, export):
    detail = auth_client.get(f"{EXPORT_URL}/{export.id}").json()
    token = detail["download_url"].split("token=")[-1]

    with freeze_time(timezone.now() + dt.timedelta(days=2)):
        response = api_client.get(f"{EXPORT_URL}/{export.id}/download?token={token}")

    assert response.status_code == 404


def test_download_requires_the_matching_export_id(api_client, auth_client, export, user):
    detail = auth_client.get(f"{EXPORT_URL}/{export.id}").json()
    token = detail["download_url"].split("token=")[-1]
    other = DataExport.objects.create(user=user, status=ExportStatus.READY, file_name="x.json")

    response = api_client.get(f"{EXPORT_URL}/{other.id}/download?token={token}")

    assert response.status_code == 404


def test_export_detail_is_scoped_to_the_owner(auth_client, make_user, user):
    other_user = make_user(email="other@example.com")
    foreign = DataExport.objects.create(user=other_user, status=ExportStatus.READY)

    response = auth_client.get(f"{EXPORT_URL}/{foreign.id}")

    assert response.status_code == 404


def test_exports_are_limited_to_three_per_day(auth_client, django_capture_on_commit_callbacks):
    statuses = []
    for _ in range(4):
        with django_capture_on_commit_callbacks(execute=True):
            statuses.append(auth_client.post(EXPORT_URL).status_code)

    assert statuses == [202, 202, 202, 429]


def test_idempotency_key_replays_the_first_response(
    auth_client, django_capture_on_commit_callbacks
):
    headers = {"HTTP_IDEMPOTENCY_KEY": "export-key-123456"}
    with django_capture_on_commit_callbacks(execute=True):
        first = auth_client.post(EXPORT_URL, **headers)
    with django_capture_on_commit_callbacks(execute=True):
        second = auth_client.post(EXPORT_URL, **headers)

    assert first.status_code == 202
    assert second.status_code == 202
    assert second["Idempotency-Replayed"] == "true"
    assert first.json()["id"] == second.json()["id"]
    assert DataExport.objects.count() == 1


def test_invalid_idempotency_key_is_rejected(auth_client):
    response = auth_client.post(EXPORT_URL, HTTP_IDEMPOTENCY_KEY="short")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_idempotency_key"


def test_task_is_safe_to_run_twice(export):
    assert export_user_data(str(export.id)) == "already_ready"


def test_task_handles_missing_export():
    assert export_user_data("00000000-0000-0000-0000-000000000000") == "missing"


def test_expired_export_files_are_purged(export):
    from apps.accounts.tasks import process_due_deletions

    DataExport.objects.filter(id=export.id).update(
        expires_at=timezone.now() - dt.timedelta(hours=1)
    )

    process_due_deletions()

    export.refresh_from_db()
    assert export.status == ExportStatus.EXPIRED
    assert export.file_name == ""


def test_failed_export_is_marked_failed(export, monkeypatch):
    from apps.accounts import tasks

    DataExport.objects.filter(id=export.id).update(status=ExportStatus.PENDING, file_name="")
    export.refresh_from_db()

    def boom(user):
        raise RuntimeError("cannot build payload")

    monkeypatch.setattr(tasks, "build_export_payload", boom)

    with pytest.raises(RuntimeError):
        export_user_data(str(export.id))

    export.refresh_from_db()
    assert export.status == ExportStatus.FAILED
    assert export.error == "RuntimeError"


def test_anonymize_task_handles_a_missing_user():
    from apps.accounts.tasks import anonymize_user

    assert anonymize_user("00000000-0000-0000-0000-000000000000") == "missing"
