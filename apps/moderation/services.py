"""Reporting, resolution, appeals and the overdue queue."""

from __future__ import annotations

from typing import Any

import structlog
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.accounts.constants import SecurityEventType
from apps.accounts.services import record_security_event
from apps.content.constants import ContentStatus
from apps.moderation.constants import (
    ActionType,
    AppealStatus,
    ReportStatus,
    TargetType,
)
from apps.moderation.models import Appeal, ModerationAction, Report

logger = structlog.get_logger(__name__)


def _target_exists(*, target_type: str, content_id=None, comment_id=None, mehfil_id=None) -> bool:
    if target_type == TargetType.CONTENT:
        from apps.content.models import Content

        return Content.objects.filter(id=content_id).exists()
    if target_type == TargetType.COMMENT:
        from apps.engagement.models import Comment

        return Comment.objects.filter(id=comment_id).exists()
    if target_type == TargetType.MEHFIL:
        from apps.mehfils.models import Mehfil

        return Mehfil.objects.filter(pk=mehfil_id).exists()
    return False


def create_report(
    *,
    reporter,
    target_type: str,
    reason: str,
    details: str = "",
    content_id=None,
    comment_id=None,
    mehfil_id=None,
    request=None,
) -> Report:
    if not _target_exists(
        target_type=target_type,
        content_id=content_id,
        comment_id=comment_id,
        mehfil_id=mehfil_id,
    ):
        raise ValidationError({"target_id": ["That item does not exist."]})

    if target_type == TargetType.MEHFIL and mehfil_id == reporter.pk:
        raise ValidationError({"target_id": ["You cannot report your own Mehfil."]})

    duplicate = Report.objects.filter(
        reporter=reporter,
        target_type=target_type,
        status=ReportStatus.OPEN,
        content_id=content_id,
        comment_id=comment_id,
        mehfil_id=mehfil_id,
    ).first()
    if duplicate is not None:
        return duplicate

    report = Report.objects.create(
        reporter=reporter,
        target_type=target_type,
        reason=reason,
        details=(details or "")[:1000],
        content_id=content_id,
        comment_id=comment_id,
        mehfil_id=mehfil_id,
    )
    record_security_event(
        event_type=SecurityEventType.ADMIN_ACTION,
        user=reporter.owner,
        request=request,
        metadata={
            "moderation_action": "report_created",
            "reason": reason,
            "target_type": target_type,
        },
    )
    logger.info("moderation.report_created", report_id=str(report.id), reason=reason)
    return report


def _apply_action(report: Report, action: str) -> dict[str, Any]:
    snapshot: dict[str, Any] = {}
    if action == ActionType.REMOVE_CONTENT and report.content_id:
        from apps.content.models import Content

        content = Content.objects.get(pk=report.content_id)
        snapshot = {"caption": content.caption[:200], "mehfil_id": str(content.mehfil_id)}
        Content.objects.filter(pk=content.pk).update(
            status=ContentStatus.REMOVED, deleted_at=timezone.now()
        )
    elif action in {ActionType.SUSPEND_MEHFIL, ActionType.BAN_MEHFIL} and report.mehfil_id:
        from apps.mehfils.models import Mehfil

        Mehfil.objects.filter(pk=report.mehfil_id).update(status="suspended")
        snapshot = {"mehfil_id": str(report.mehfil_id)}
    return snapshot


def resolve_report(
    *,
    report: Report,
    action: str,
    notes: str,
    actor,
    request=None,
) -> Report:
    if action not in ActionType.values:
        raise ValidationError({"action": ["Unknown action."]})
    if not report.is_open:
        raise ValidationError({"detail": ["This report is already resolved."]})

    with transaction.atomic():
        snapshot = _apply_action(report, action)
        ModerationAction.objects.create(
            report=report,
            action=action,
            notes=(notes or "")[:1000],
            actor=actor,
            snapshot=snapshot,
        )
        report.status = (
            ReportStatus.ACTIONED if action != ActionType.NONE else ReportStatus.DISMISSED
        )
        report.resolved_at = timezone.now()
        report.resolved_by = actor
        report.resolution_note = (notes or "")[:500]
        report.save(update_fields=["status", "resolved_at", "resolved_by", "resolution_note"])

    record_security_event(
        event_type=SecurityEventType.ADMIN_ACTION,
        user=actor,
        request=request,
        metadata={
            "moderation_action": "report_resolved",
            "action": action,
            "report_id": str(report.id),
        },
    )
    logger.info("moderation.report_resolved", report_id=str(report.id), action=action)
    return report


def open_reports():
    return Report.objects.filter(status=ReportStatus.OPEN).select_related(
        "reporter", "content", "comment", "mehfil"
    )


def overdue_reports(now=None):
    moment = now or timezone.now()
    return open_reports().filter(sla_due_at__lte=moment).order_by("sla_due_at")


def flag_overdue_reports(now=None) -> int:
    moment = now or timezone.now()
    flagged = 0
    for report in overdue_reports(moment).filter(flagged_overdue_at__isnull=True):
        report.flagged_overdue_at = moment
        report.save(update_fields=["flagged_overdue_at"])
        flagged += 1
    if flagged:
        logger.warning("moderation.reports_overdue", count=flagged)
    return flagged


def report_stats(now=None) -> dict[str, int]:
    moment = now or timezone.now()
    return {
        "open": open_reports().count(),
        "overdue": overdue_reports(moment).count(),
        "pending_appeals": Appeal.objects.filter(status=AppealStatus.PENDING).count(),
    }


def create_appeal(*, report: Report, appellant, message: str) -> Appeal:
    if report.status == ReportStatus.OPEN:
        raise ValidationError({"detail": ["This report has not been decided yet."]})
    # Only the affected Mehfil may appeal: the content owner or the reported
    # profile. The reporter has no standing here (they can file a new report).
    is_content_owner = bool(
        report.content_id and report.content and report.content.mehfil_id == appellant.pk
    )
    is_target_mehfil = bool(report.mehfil_id and report.mehfil_id == appellant.pk)
    if not (is_content_owner or is_target_mehfil):
        raise ValidationError({"detail": ["Only the affected Mehfil can appeal."]})
    cleaned = (message or "").strip()
    if len(cleaned) < 10:
        raise ValidationError({"message": ["Please explain the appeal in at least 10 characters."]})
    appeal, _created = Appeal.objects.get_or_create(
        report=report, appellant=appellant, defaults={"message": cleaned[:2000]}
    )
    return appeal


def decide_appeal(*, appeal: Appeal, status: str, actor, request=None) -> Appeal:
    if status not in {AppealStatus.UPHELD, AppealStatus.OVERTURNED}:
        raise ValidationError({"status": ["Use upheld or overturned."]})
    if appeal.status != AppealStatus.PENDING:
        raise ValidationError({"detail": ["This appeal is already decided."]})

    with transaction.atomic():
        appeal.status = status
        appeal.decided_at = timezone.now()
        appeal.decided_by = actor
        appeal.save(update_fields=["status", "decided_at", "decided_by"])

        if status == AppealStatus.OVERTURNED:
            report = appeal.report
            if report.content_id:
                from apps.content.models import Content

                Content.objects.filter(pk=report.content_id).update(
                    status=ContentStatus.PUBLISHED, deleted_at=None
                )
            if report.mehfil_id:
                from apps.mehfils.models import Mehfil

                Mehfil.objects.filter(pk=report.mehfil_id).update(status="active")
            report.status = ReportStatus.DISMISSED
            report.save(update_fields=["status"])

    logger.info("moderation.appeal_decided", appeal_id=str(appeal.id), status=status)
    return appeal


def reports_by(mehfil, *, only_open: bool = False):
    queryset = Report.objects.filter(Q(reporter=mehfil)).select_related(
        "content", "comment", "mehfil"
    )
    if only_open:
        queryset = queryset.filter(status=ReportStatus.OPEN)
    return queryset.order_by("-created_at")
