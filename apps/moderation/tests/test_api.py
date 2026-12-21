"""Moderation endpoints, staff permissions and the grievance page."""

from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from apps.engagement.tests.helpers import published_post
from apps.moderation.constants import ActionType, ReportStatus, TargetType
from apps.moderation.models import Report

pytestmark = pytest.mark.django_db


@pytest.fixture
def world(make_mehfil, make_user):
    author_user = make_user(email="author@example.com")
    author = make_mehfil(owner=author_user, handle="apimod")
    reporter = make_mehfil(owner=make_user(email="reporter@example.com"), handle="apireporter")
    staff = make_user(email="staff@example.com", is_staff=True)
    reporter_client = APIClient()
    reporter_client.force_login(reporter.owner)
    staff_client = APIClient()
    staff_client.force_login(staff)
    return {
        "author": author,
        "author_user": author_user,
        "reporter": reporter,
        "staff": staff,
        "reporter_client": reporter_client,
        "staff_client": staff_client,
    }


def test_report_create_and_my_reports(world):
    post = published_post(world["author"], world["author_user"], caption="reportable")

    created = world["reporter_client"].post(
        "/api/v1/reports",
        {
            "target_type": "content",
            "target_id": str(post.pk),
            "reason": "spam",
            "details": "looks like spam",
        },
        format="json",
    )

    assert created.status_code == 201
    assert created.json()["status"] == "open"
    listing = world["reporter_client"].get("/api/v1/me/reports")
    assert len(listing.json()["results"]) == 1


def test_report_requires_authentication(anon_client):
    response = anon_client.post(
        "/api/v1/reports",
        {
            "target_type": "content",
            "target_id": "00000000-0000-0000-0000-000000000000",
            "reason": "spam",
        },
        format="json",
    )
    assert response.status_code == 403


def test_staff_queue_is_protected(world):
    assert world["reporter_client"].get("/api/v1/moderation/queue").status_code == 403
    assert world["staff_client"].get("/api/v1/moderation/queue").status_code == 200


def test_staff_can_resolve_and_see_overdue(world):
    post = published_post(world["author"], world["author_user"], caption="bad")
    created = (
        world["reporter_client"]
        .post(
            "/api/v1/reports",
            {"target_type": "content", "target_id": str(post.pk), "reason": "harassment"},
            format="json",
        )
        .json()
    )

    resolved = world["staff_client"].post(
        f"/api/v1/moderation/reports/{created['id']}/resolve",
        {"action": ActionType.REMOVE_CONTENT, "notes": "violation"},
        format="json",
    )

    assert resolved.status_code == 200
    assert resolved.json()["status"] == ReportStatus.ACTIONED
    post.refresh_from_db()
    assert post.status == "removed"

    overdue = world["staff_client"].get("/api/v1/moderation/overdue")
    assert overdue.status_code == 200
    assert "stats" in overdue.json()


def test_appeal_endpoint(world):
    post = published_post(world["author"], world["author_user"], caption="appeal api")
    created = (
        world["reporter_client"]
        .post(
            "/api/v1/reports",
            {"target_type": "content", "target_id": str(post.pk), "reason": "spam"},
            format="json",
        )
        .json()
    )
    world["staff_client"].post(
        f"/api/v1/moderation/reports/{created['id']}/resolve",
        {"action": ActionType.REMOVE_CONTENT, "notes": "spam"},
        format="json",
    )

    author_client = APIClient()
    author_client.force_login(world["author_user"])
    appeal = author_client.post(
        f"/api/v1/reports/{created['id']}/appeal",
        {"message": "this is my original photo, please restore it"},
        format="json",
    )

    assert appeal.status_code == 201
    assert appeal.json()["status"] == "pending"

    decided = world["staff_client"].post(
        f"/api/v1/moderation/appeals/{appeal.json()['id']}/decide",
        {"status": "overturned"},
        format="json",
    )
    assert decided.status_code == 200
    post.refresh_from_db()
    assert post.status == "published"


def test_grievance_endpoint_is_public(anon_client, settings):
    response = anon_client.get("/api/v1/grievance")

    assert response.status_code == 200
    body = response.json()
    assert body["officer_email"]
    assert body["sla_hours"] == settings.MODERATION_SLA_HOURS


def test_report_validation_errors(world):
    response = world["reporter_client"].post(
        "/api/v1/reports",
        {
            "target_type": TargetType.CONTENT,
            "target_id": "00000000-0000-0000-0000-000000000000",
            "reason": "spam",
        },
        format="json",
    )
    assert response.status_code == 400
    assert Report.objects.count() == 0
