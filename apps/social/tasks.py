"""Periodic social maintenance."""

from __future__ import annotations

from celery import shared_task

from apps.social.services import reconcile_follow_counters


@shared_task
def reconcile_social_counters() -> int:
    """Recompute followers_count / following_count from the follow edges."""
    return reconcile_follow_counters()
