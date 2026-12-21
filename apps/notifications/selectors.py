"""Notification reads."""

from __future__ import annotations

from apps.notifications.models import Notification
from apps.notifications.services import notifications_for

__all__ = ["none_queryset", "notification_for", "notifications_for"]


def notification_for(mehfil, notification_id):
    return (
        Notification.objects.select_related("actor", "content", "comment")
        .filter(id=notification_id, recipient=mehfil)
        .first()
    )


def none_queryset():
    return Notification.objects.none()
