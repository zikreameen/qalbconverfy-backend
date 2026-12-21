"""Read-side queries for mehfils."""

from __future__ import annotations

from apps.accounts.models import User
from apps.mehfils.constants import MehfilStatus
from apps.mehfils.models import Mehfil, MehfilHandleHistory


def mehfil_for_owner(owner: User) -> Mehfil | None:
    return (
        Mehfil.objects.filter(owner=owner)
        .exclude(status=MehfilStatus.DELETED)
        .order_by("-created_at")
        .first()
    )


def handle_history_for(mehfil: Mehfil):
    return MehfilHandleHistory.objects.filter(mehfil=mehfil)
