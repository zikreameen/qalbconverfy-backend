"""Reports, the three-hour SLA, resolution actions and appeals."""

from __future__ import annotations

import datetime as dt

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.content.constants import ContentStatus
from apps.engagement.tests.helpers import published_post
from apps.moderation import services
from apps.moderation.constants import (
    ActionType,
    AppealStatus,
    ReportReason,
    ReportStatus,
    TargetType,
)
from apps.moderation.models import ModerationAction, Report
from apps.moderation.services import flag_overdue_reports
from apps.moderation.tasks import flag_overdue_reports as flag_overdue_task

pytestmark = pytest.mark.django_db


@pytest.fixture
def world(make_mehfil, make_user):
    author_user = make_user(email="author@example.com")
    author = make_mehfil(owner=author_user, handle="modauthor")
    reporter = make_mehfil(owner=make_user(email="reporter@example.com"), handle="modreporter")
    staff = make_user(email="staff@example.com", is_staff=True)
    return {"author": author, "author_user": author_user, "reporter": reporter, "staff": staff}


def test_report_gets_a_three_hour_sla(world):
    report = services.create_report(
        reporter=world["reporter"],
        target_type=TargetType.MEHFIL,
        reason=ReportReason.SPAM,
        mehfil_id=world["author"].pk,
    )

    delta = report.sla_due_at - report.created_at
    assert abs(delta - dt.timedelta(hours=3)) < dt.timedelta(seconds=5)
    assert report.status == ReportStatus.OPEN


def test_duplicate_open_reports_are_collapsed(world):
    first = services.create_report(
        reporter=world["reporter"],
        target_type=TargetType.MEHFIL,
        reason=ReportReason.SPAM,
        mehfil_id=world["author"].pk,
    )
    second = services.create_report(
        reporter=world["reporter"],
        target_type=TargetType.MEHFIL,
        reason=ReportReason.HATE,
        mehfil_id=world["author"].pk,
    )

    assert first.pk == second.pk
    assert Report.objects.count() == 1


def test_unknown_target_is_refused(world):
    with pytest.raises(ValidationError):
        services.create_report(
            reporter=world["reporter"],
            target_type=TargetType.MEHFIL,
            reason=ReportReason.SPAM,
            mehfil_id="00000000-0000-0000-0000-000000000000",
        )


def test_you_cannot_report_yourself(world):
    with pytest.raises(ValidationError):
        services.create_report(
            reporter=world["reporter"],
            target_type=TargetType.MEHFIL,
            reason=ReportReason.SPAM,
            mehfil_id=world["reporter"].pk,
        )


def test_overdue_queue_and_flag_task(world):
    report = services.create_report(
        reporter=world["reporter"],
        target_type=TargetType.MEHFIL,
        reason=ReportReason.SPAM,
        mehfil_id=world["author"].pk,
    )
    later = timezone.now() + dt.timedelta(hours=4)

    assert list(services.overdue_reports(later)) == [report]
    assert flag_overdue_reports(later) == 1
    report.refresh_from_db()
    assert report.flagged_overdue_at is not None
    assert flag_overdue_reports(later) == 0  # idempotent
    assert flag_overdue_task() == 0  # the Celery entry point runs the same check


def test_resolve_removes_content(world):
    post = published_post(world["author"], world["author_user"], caption="bad post")
    report = services.create_report(
        reporter=world["reporter"],
        target_type=TargetType.CONTENT,
        reason=ReportReason.HARASSMENT,
        content_id=post.pk,
    )

    resolved = services.resolve_report(
        report=report,
        action=ActionType.REMOVE_CONTENT,
        notes="clear violation",
        actor=world["staff"],
    )

    post.refresh_from_db()
    resolved.refresh_from_db()
    assert post.status == ContentStatus.REMOVED
    assert resolved.status == ReportStatus.ACTIONED
    assert resolved.resolved_by_id == world["staff"].pk
    assert ModerationAction.objects.filter(report=report, action=ActionType.REMOVE_CONTENT).exists()


def test_resolve_dismisses_and_suspends(world):
    report = services.create_report(
        reporter=world["reporter"],
        target_type=TargetType.MEHFIL,
        reason=ReportReason.SPAM,
        mehfil_id=world["author"].pk,
    )
    services.resolve_report(
        report=report, action=ActionType.NONE, notes="not a violation", actor=world["staff"]
    )
    report.refresh_from_db()
    assert report.status == ReportStatus.DISMISSED

    second = services.create_report(
        reporter=world["reporter"],
        target_type=TargetType.MEHFIL,
        reason=ReportReason.HATE,
        mehfil_id=world["author"].pk,
    )
    services.resolve_report(
        report=second, action=ActionType.SUSPEND_MEHFIL, notes="hate", actor=world["staff"]
    )
    world["author"].refresh_from_db()
    assert world["author"].status == "suspended"


def test_resolving_twice_is_refused(world):
    report = services.create_report(
        reporter=world["reporter"],
        target_type=TargetType.MEHFIL,
        reason=ReportReason.SPAM,
        mehfil_id=world["author"].pk,
    )
    services.resolve_report(report=report, action=ActionType.NONE, notes="x", actor=world["staff"])

    with pytest.raises(ValidationError):
        services.resolve_report(
            report=report, action=ActionType.NONE, notes="y", actor=world["staff"]
        )


def test_appeal_rules(world):
    post = published_post(world["author"], world["author_user"], caption="appeal me")
    report = services.create_report(
        reporter=world["reporter"],
        target_type=TargetType.CONTENT,
        reason=ReportReason.SPAM,
        content_id=post.pk,
    )
    with pytest.raises(ValidationError):  # still open
        services.create_appeal(
            report=report, appellant=world["author"], message="please review this"
        )

    services.resolve_report(
        report=report, action=ActionType.REMOVE_CONTENT, notes="spam", actor=world["staff"]
    )
    with pytest.raises(ValidationError):  # too short
        services.create_appeal(report=report, appellant=world["author"], message="no")
    with pytest.raises(ValidationError):  # not the affected Mehfil
        services.create_appeal(
            report=report, appellant=world["reporter"], message="not my content here"
        )

    appeal = services.create_appeal(
        report=report, appellant=world["author"], message="this was my own photo, please restore"
    )
    assert appeal.status == AppealStatus.PENDING


def test_overturned_appeal_restores_content(world):
    post = published_post(world["author"], world["author_user"], caption="restore me")
    report = services.create_report(
        reporter=world["reporter"],
        target_type=TargetType.CONTENT,
        reason=ReportReason.SPAM,
        content_id=post.pk,
    )
    services.resolve_report(
        report=report, action=ActionType.REMOVE_CONTENT, notes="spam", actor=world["staff"]
    )
    appeal = services.create_appeal(
        report=report, appellant=world["author"], message="this is my original work"
    )

    services.decide_appeal(appeal=appeal, status=AppealStatus.OVERTURNED, actor=world["staff"])

    post.refresh_from_db()
    report.refresh_from_db()
    appeal.refresh_from_db()
    assert post.status == ContentStatus.PUBLISHED
    assert post.deleted_at is None
    assert report.status == ReportStatus.DISMISSED
    assert appeal.decided_at is not None


def test_stats(world):
    services.create_report(
        reporter=world["reporter"],
        target_type=TargetType.MEHFIL,
        reason=ReportReason.SPAM,
        mehfil_id=world["author"].pk,
    )
    stats = services.report_stats()
    assert stats["open"] == 1
    assert stats["pending_appeals"] == 0


def test_reports_by_reporter(world):
    services.create_report(
        reporter=world["reporter"],
        target_type=TargetType.MEHFIL,
        reason=ReportReason.SPAM,
        mehfil_id=world["author"].pk,
    )
    assert services.reports_by(world["reporter"]).count() == 1
    assert services.reports_by(world["author"]).count() == 0
