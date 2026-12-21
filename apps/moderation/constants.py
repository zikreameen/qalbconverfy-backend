"""Moderation vocabulary (aligned with the IT Rules, 2021)."""

from __future__ import annotations

from django.db import models


class TargetType(models.TextChoices):
    CONTENT = "content", "Content"
    COMMENT = "comment", "Comment"
    MEHFIL = "mehfil", "Mehfil"


class ReportReason(models.TextChoices):
    SPAM = "spam", "Spam"
    HARASSMENT = "harassment", "Harassment or bullying"
    HATE = "hate", "Hate speech"
    NUDITY = "nudity", "Nudity or sexual content"
    VIOLENCE = "violence", "Violence or threats"
    MISINFORMATION = "misinformation", "Misinformation"
    IMPERSONATION = "impersonation", "Impersonation"
    OTHER = "other", "Something else"


class ReportStatus(models.TextChoices):
    OPEN = "open", "Open"
    ACTIONED = "actioned", "Actioned"
    DISMISSED = "dismissed", "Dismissed"


class ActionType(models.TextChoices):
    NONE = "none", "No action"
    REMOVE_CONTENT = "remove_content", "Remove content"
    SUSPEND_MEHFIL = "suspend_mehfil", "Suspend Mehfil"
    WARN = "warn", "Warn"
    BAN_MEHFIL = "ban_mehfil", "Ban Mehfil"


class AppealStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    UPHELD = "upheld", "Upheld"
    OVERTURNED = "overturned", "Overturned"
