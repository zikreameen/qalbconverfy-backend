"""Notification rows, per-Mehfil preferences and push devices."""

from __future__ import annotations

import uuid
from typing import Any

from django.db import models

from apps.notifications.constants import DigestFrequency, PushPlatform


class NotificationQuerySet(models.QuerySet["Notification"]):
    def unread(self) -> NotificationQuerySet:
        return self.filter(read_at__isnull=True)

    def for_recipient(self, mehfil) -> NotificationQuerySet:
        return self.filter(recipient=mehfil)


class Notification(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    recipient = models.ForeignKey(
        "mehfils.Mehfil", on_delete=models.CASCADE, related_name="notifications"
    )
    actor = models.ForeignKey(
        "mehfils.Mehfil",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="acted_notifications",
    )
    type = models.CharField(max_length=32, db_index=True)
    content = models.ForeignKey(
        "content.Content",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="notifications",
    )
    comment = models.ForeignKey(
        "engagement.Comment",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="notifications",
    )
    payload = models.JSONField(default=dict, blank=True)
    # One row per real-world event: the relay can be retried safely.
    dedupe_key = models.CharField(max_length=160, unique=True, null=True, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    objects = NotificationQuerySet.as_manager()

    class Meta:
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=("recipient", "-created_at"), name="notif_recipient_created"),
            models.Index(fields=("recipient", "read_at"), name="notif_recipient_read"),
        ]

    def __str__(self) -> str:
        return f"{self.type} -> {self.recipient_id}"

    @property
    def is_read(self) -> bool:
        return self.read_at is not None


class NotificationPreference(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    mehfil = models.OneToOneField(
        "mehfils.Mehfil", on_delete=models.CASCADE, related_name="notification_preference"
    )
    inapp = models.BooleanField(default=True)
    email = models.BooleanField(default=False)
    push = models.BooleanField(default=True)
    quiet_hours_start = models.TimeField(null=True, blank=True)
    quiet_hours_end = models.TimeField(null=True, blank=True)
    digest = models.CharField(
        max_length=16, choices=DigestFrequency.choices, default=DigestFrequency.IMMEDIATE
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "notification preference"

    def __str__(self) -> str:
        return f"preferences for {self.mehfil_id}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        both = self.quiet_hours_start is not None and self.quiet_hours_end is not None
        if not both:
            self.quiet_hours_start = None
            self.quiet_hours_end = None
        super().save(*args, **kwargs)


class PushDevice(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    mehfil = models.ForeignKey(
        "mehfils.Mehfil", on_delete=models.CASCADE, related_name="push_devices"
    )
    token = models.CharField(max_length=255, unique=True)
    platform = models.CharField(
        max_length=16, choices=PushPlatform.choices, default=PushPlatform.ANDROID
    )
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-last_seen_at",)

    def __str__(self) -> str:
        return f"{self.platform} device for {self.mehfil_id}"
