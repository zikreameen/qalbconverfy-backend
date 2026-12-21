"""Notification relay, preferences, quiet hours and delivery."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from typing import Any

import structlog
from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from apps.engagement.models import OutboxEvent
from apps.mehfils.models import Mehfil
from apps.notifications.constants import OUTBOX_TO_NOTIFICATION, DigestFrequency
from apps.notifications.models import Notification, NotificationPreference, PushDevice
from apps.notifications.push import get_push_provider

logger = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# Preferences
# ---------------------------------------------------------------------------
def get_preference(mehfil: Mehfil) -> NotificationPreference:
    preference, _created = NotificationPreference.objects.get_or_create(mehfil=mehfil)
    return preference


def is_quiet_now(preference: NotificationPreference, now=None) -> bool:
    start, end = preference.quiet_hours_start, preference.quiet_hours_end
    if start is None or end is None:
        return False
    moment = (now or timezone.now()).time()
    if start <= end:
        return start <= moment < end
    return moment >= start or moment < end  # window wraps midnight


def update_preference(mehfil: Mehfil, data: dict[str, Any]) -> NotificationPreference:
    preference = get_preference(mehfil)
    for field in ("inapp", "email", "push"):
        if field in data and data[field] is not None:
            setattr(preference, field, bool(data[field]))
    if data.get("digest"):
        preference.digest = data["digest"]
    if "quiet_hours_start" in data:
        preference.quiet_hours_start = data["quiet_hours_start"]
    if "quiet_hours_end" in data:
        preference.quiet_hours_end = data["quiet_hours_end"]
    preference.save()
    return preference


# ---------------------------------------------------------------------------
# Devices
# ---------------------------------------------------------------------------
def register_device(*, mehfil: Mehfil, token: str, platform: str) -> PushDevice:
    device, created = PushDevice.objects.get_or_create(
        token=token, defaults={"mehfil": mehfil, "platform": platform}
    )
    if not created:
        device.mehfil = mehfil
        device.platform = platform
        device.save(update_fields=["mehfil", "platform", "last_seen_at"])
    return device


def unregister_device(*, mehfil: Mehfil, token: str) -> bool:
    deleted, _ = PushDevice.objects.filter(mehfil=mehfil, token=token).delete()
    return bool(deleted)


# ---------------------------------------------------------------------------
# Relay
# ---------------------------------------------------------------------------
def _recipients_for(event: OutboxEvent) -> list[Mehfil]:
    recipients: list[Mehfil] = []
    if event.content_id is not None and event.content is not None:
        recipients.append(event.content.mehfil)
    parent_id = (event.payload or {}).get("parent_comment_id")
    if parent_id:
        from apps.engagement.models import Comment

        parent = Comment.objects.select_related("author").filter(id=parent_id).first()
        if parent is not None:
            recipients.append(parent.author)
    target_mehfil_id = (event.payload or {}).get("target_mehfil_id")
    if target_mehfil_id:
        target = Mehfil.objects.filter(pk=target_mehfil_id).first()
        if target is not None:
            recipients.append(target)
    unique: list[Mehfil] = []
    seen: set = set()
    for mehfil in recipients:
        if mehfil.pk in seen:
            continue
        seen.add(mehfil.pk)
        unique.append(mehfil)
    return unique


def _create_notification(
    *, event: OutboxEvent, recipient: Mehfil, notification_type: str
) -> Notification | None:
    if event.actor_id is not None and event.actor_id == recipient.pk:
        return None  # never notify yourself
    dedupe_key = f"{event.type}:{event.pk}:{recipient.pk}"
    notification, created = Notification.objects.get_or_create(
        dedupe_key=dedupe_key,
        defaults={
            "recipient": recipient,
            "actor": event.actor,
            "type": notification_type,
            "content": event.content,
            "comment": event.comment,
            "payload": event.payload or {},
        },
    )
    return notification if created else None


def _deliver(notification: Notification) -> None:
    preference = get_preference(notification.recipient)
    if preference.digest != DigestFrequency.IMMEDIATE:
        return  # the digest task picks it up
    if is_quiet_now(preference):
        logger.info("notifications.quiet_hours", recipient=str(notification.recipient_id))
        return

    if preference.email:
        try:
            send_mail(
                subject="New activity on QalbConverfy",
                message=f"You have a new {notification.type} notification.",
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[notification.recipient.owner.email],
                fail_silently=True,
            )
        except Exception:
            logger.warning("notifications.email_failed", notification=str(notification.id))

    if preference.push:
        tokens = list(
            PushDevice.objects.filter(mehfil=notification.recipient).values_list(
                "token", flat=True
            )[:50]
        )
        if tokens:
            try:
                get_push_provider().send(
                    tokens=tokens,
                    title="QalbConverfy",
                    body=f"New {notification.type}",
                    data={"notification_id": str(notification.id)},
                )
            except NotImplementedError:
                logger.warning("notifications.push_provider_missing")
            except Exception:
                logger.warning("notifications.push_failed", notification=str(notification.id))


def relay_outbox(limit: int | None = None) -> int:
    """Turn pending outbox events into notifications. Idempotent."""
    batch = limit or settings.NOTIFICATIONS_RELAY_BATCH
    created = 0
    events = (
        OutboxEvent.objects.filter(processed_at__isnull=True)
        .select_related("content", "comment", "actor")
        .order_by("created_at")[:batch]
    )
    for event in events:
        notification_type = OUTBOX_TO_NOTIFICATION.get(event.type)
        with transaction.atomic():
            if notification_type is not None:
                for recipient in _recipients_for(event):
                    preference = get_preference(recipient)
                    if not preference.inapp:
                        continue
                    notification = _create_notification(
                        event=event, recipient=recipient, notification_type=notification_type
                    )
                    if notification is not None:
                        created += 1
                        _deliver(notification)
            event.processed_at = timezone.now()
            event.save(update_fields=["processed_at"])
    if created:
        logger.info("notifications.relayed", notifications=created)
    return created


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------
def mark_read(*, notification: Notification, mehfil: Mehfil) -> Notification:
    if notification.recipient_id != mehfil.pk:
        raise PermissionError("This notification is not yours.")
    if notification.read_at is None:
        notification.read_at = timezone.now()
        notification.save(update_fields=["read_at"])
    return notification


def mark_all_read(*, mehfil: Mehfil) -> int:
    return Notification.objects.filter(recipient=mehfil, read_at__isnull=True).update(
        read_at=timezone.now()
    )


def unread_count(mehfil: Mehfil) -> int:
    return Notification.objects.filter(recipient=mehfil, read_at__isnull=True).count()


def notifications_for(mehfil: Mehfil, *, unread_only: bool = False):
    queryset = Notification.objects.filter(recipient=mehfil).select_related(
        "actor", "content", "comment"
    )
    if unread_only:
        queryset = queryset.filter(read_at__isnull=True)
    return queryset


def purge_old_notifications(days: int | None = None) -> int:
    cutoff = timezone.now() - timedelta(days=days or settings.NOTIFICATIONS_RETENTION_DAYS)
    deleted, _ = Notification.objects.filter(created_at__lt=cutoff).delete()
    return deleted


def send_digest(*, frequency: str = DigestFrequency.DAILY, now=None) -> int:
    """One email per Mehfil listing unread notifications for a digest period."""
    moment = now or timezone.now()
    sent = 0
    preferences = NotificationPreference.objects.filter(digest=frequency).select_related(
        "mehfil__owner"
    )
    for preference in preferences:
        unread = Notification.objects.filter(
            recipient=preference.mehfil, read_at__isnull=True
        ).order_by("-created_at")[:50]
        if not unread:
            continue
        lines = [f"- {item.type}" for item in unread]
        try:
            send_mail(
                subject=f"Your {frequency} QalbConverfy digest",
                message="\n".join(lines),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[preference.mehfil.owner.email],
                fail_silently=True,
            )
            sent += 1
        except Exception:
            logger.warning("notifications.digest_failed", mehfil=str(preference.mehfil_id))
    logger.info("notifications.digest_sent", frequency=frequency, mehfils=sent, at=moment)
    return sent


def quiet_window(*, start: time | None, end: time | None) -> tuple[datetime, datetime] | None:
    """Helper for tests and admin display: today's quiet window."""
    if start is None or end is None:
        return None
    today = timezone.now().date()
    return (
        timezone.make_aware(datetime.combine(today, start)),
        timezone.make_aware(datetime.combine(today, end)),
    )
