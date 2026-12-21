"""Reports, moderation actions and appeals.

Every report carries an SLA deadline (``MODERATION_SLA_HOURS``, three hours by
default per the IT Rules) so the overdue queue is a plain indexed query rather
than a nightly report.
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.moderation.constants import (
    ActionType,
    AppealStatus,
    ReportReason,
    ReportStatus,
    TargetType,
)


class Report(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reporter = models.ForeignKey(
        "mehfils.Mehfil", on_delete=models.CASCADE, related_name="reports_filed"
    )
    target_type = models.CharField(max_length=16, choices=TargetType.choices, db_index=True)
    content = models.ForeignKey(
        "content.Content",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="reports",
    )
    comment = models.ForeignKey(
        "engagement.Comment",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="reports",
    )
    mehfil = models.ForeignKey(
        "mehfils.Mehfil",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="reports_against",
    )
    reason = models.CharField(max_length=32, choices=ReportReason.choices)
    details = models.CharField(max_length=1000, blank=True)
    status = models.CharField(
        max_length=16, choices=ReportStatus.choices, default=ReportStatus.OPEN, db_index=True
    )
    sla_due_at = models.DateTimeField(db_index=True)
    flagged_overdue_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reports_resolved",
    )
    resolution_note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=("status", "sla_due_at"), name="moderation_status_sla"),
            models.Index(fields=("reporter", "-created_at"), name="moderation_reporter"),
        ]

    def __str__(self) -> str:
        return f"report {self.id} ({self.reason}, {self.status})"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self.sla_due_at:
            hours = getattr(settings, "MODERATION_SLA_HOURS", 3)
            self.sla_due_at = timezone.now() + timedelta(hours=hours)
        super().save(*args, **kwargs)

    @property
    def is_open(self) -> bool:
        return self.status == ReportStatus.OPEN

    @property
    def is_overdue(self) -> bool:
        return self.is_open and self.sla_due_at <= timezone.now()

    @property
    def target_id_str(self) -> str:
        target = self.content_id or self.comment_id or self.mehfil_id
        return str(target)


class ModerationAction(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name="actions")
    action = models.CharField(max_length=32, choices=ActionType.choices)
    notes = models.CharField(max_length=1000, blank=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="moderation_actions",
    )
    snapshot = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self) -> str:
        return f"{self.action} on report {self.report_id}"


class Appeal(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name="appeals")
    appellant = models.ForeignKey(
        "mehfils.Mehfil", on_delete=models.CASCADE, related_name="appeals"
    )
    message = models.CharField(max_length=2000)
    status = models.CharField(
        max_length=16, choices=AppealStatus.choices, default=AppealStatus.PENDING, db_index=True
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="appeals_decided",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=("report", "appellant"), name="moderation_appeal_unique"
            ),
        ]

    def __str__(self) -> str:
        return f"appeal {self.id} ({self.status})"
