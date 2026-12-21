"""Run the periodic work that Celery beat would normally schedule.

On a free single-service deployment there is no Celery worker or beat, so this
command (and the token-protected cron endpoint) runs the same jobs: the
notification relay, the trending refresh and the moderation SLA flags. Every job
is idempotent, so running it more often than scheduled is harmless.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand

from apps.discovery import services as discovery_services
from apps.moderation.services import flag_overdue_reports
from apps.notifications.services import purge_old_notifications, relay_outbox


class Command(BaseCommand):
    help = "Run relay + trending + moderation SLA jobs once (free-tier cron)."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--skip-trending", action="store_true", help="Only run the relay.")
        parser.add_argument("--purge", action="store_true", help="Also purge old notifications.")

    def handle(self, *args: Any, **options: Any) -> None:
        relayed = relay_outbox()
        overdue = flag_overdue_reports()
        self.stdout.write(f"notifications relayed: {relayed}")
        self.stdout.write(f"reports flagged overdue: {overdue}")

        if not options["skip_trending"]:
            refreshed = discovery_services.refresh_trending()
            self.stdout.write(f"trending rows refreshed: {refreshed}")

        if options["purge"]:
            purged = purge_old_notifications()
            self.stdout.write(f"old notifications purged: {purged}")
