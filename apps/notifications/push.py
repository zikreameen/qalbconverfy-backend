"""Push delivery seam.

``LoggingPushProvider`` is the safe default (it logs and returns), so the relay
never fails because a push service is down. An FCM implementation is a drop-in
behind the same protocol; the stub below refuses loudly until credentials exist.
"""

from __future__ import annotations

from typing import Protocol

import structlog
from django.conf import settings
from django.utils.module_loading import import_string

logger = structlog.get_logger(__name__)


class PushProvider(Protocol):
    name: str

    def send(self, *, tokens: list[str], title: str, body: str, data: dict) -> int: ...


class LoggingPushProvider:
    name = "logging"

    def send(self, *, tokens: list[str], title: str, body: str, data: dict) -> int:
        logger.info(
            "notifications.push_skipped",
            provider=self.name,
            devices=len(tokens),
            title=title,
        )
        return 0


class FCMPushProvider:
    name = "fcm"

    def __init__(self) -> None:
        raise NotImplementedError(
            "FCM push is not wired yet: no service-account credentials in this "
            "deployment. Keep NOTIFICATIONS_PUSH_PROVIDER="
            "apps.notifications.push.LoggingPushProvider until FCM is provisioned."
        )

    def send(self, *, tokens: list[str], title: str, body: str, data: dict) -> int:
        raise NotImplementedError


def get_push_provider() -> PushProvider:
    path = getattr(
        settings,
        "NOTIFICATIONS_PUSH_PROVIDER",
        "apps.notifications.push.LoggingPushProvider",
    )
    return import_string(path)()
