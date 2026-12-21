"""Free-tier scheduler: the periodic command and its token-protected endpoint."""

from __future__ import annotations

from io import StringIO

import pytest
from django.core.management import call_command
from django.test import override_settings
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db


def test_periodic_command_runs_and_reports_counts():
    output = StringIO()

    call_command("run_periodic", stdout=output, skip_trending=True)

    text = output.getvalue()
    assert "notifications relayed:" in text
    assert "reports flagged overdue:" in text


def test_periodic_command_can_purge():
    output = StringIO()

    call_command("run_periodic", stdout=output, skip_trending=True, purge=True)

    assert "old notifications purged:" in output.getvalue()


@override_settings(INTERNAL_CRON_TOKEN="")
def test_cron_endpoint_is_invisible_without_a_token():
    response = APIClient().post("/internal/cron")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


@override_settings(INTERNAL_CRON_TOKEN="s3cret-token-value")
def test_cron_endpoint_rejects_a_wrong_token():
    response = APIClient().post("/internal/cron", HTTP_X_CRON_TOKEN="wrong")

    assert response.status_code == 403


@override_settings(INTERNAL_CRON_TOKEN="s3cret-token-value")
def test_cron_endpoint_runs_the_jobs_with_the_right_token():
    response = APIClient().post("/internal/cron", HTTP_X_CRON_TOKEN="s3cret-token-value")

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert any("notifications relayed" in line for line in body["output"])


@override_settings(INTERNAL_CRON_TOKEN="s3cret-token-value")
def test_cron_endpoint_only_accepts_post():
    response = APIClient().get("/internal/cron", HTTP_X_CRON_TOKEN="s3cret-token-value")

    assert response.status_code == 405
