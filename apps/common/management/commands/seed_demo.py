"""Seed a local database with demo accounts and Mehfils.

Idempotent: running it twice updates nothing and creates nothing twice.
Refuses to run with production settings unless ``--force`` is passed.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from allauth.account.models import EmailAddress
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.services import record_consents
from apps.mehfils import services
from apps.mehfils.models import Mehfil

# Demo-only credential for local/staging seed data, never a real account.
DEMO_PASSWORD = "Qalb-Demo-Passphrase-42"  # noqa: S105  # nosec B105
HANDLES = ("meera", "arjun", "zoya", "kabir", "naina", "ishaan", "sara", "dev")


class Command(BaseCommand):
    help = "Create demo accounts (verified) and Mehfils for local development."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--users", type=int, default=5, help="How many demo creators to create."
        )
        parser.add_argument(
            "--password", default=DEMO_PASSWORD, help="Password for every demo account."
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Allow seeding when DEBUG is off (never do this on production data).",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if not settings.DEBUG and not options["force"]:
            raise CommandError(
                "Refusing to seed with DEBUG=False. Re-run with --force only on a "
                "disposable database."
            )

        count = max(1, min(int(options["users"]), len(HANDLES)))
        password = options["password"]
        created_users = 0
        created_mehfils = 0

        for index in range(count):
            handle = HANDLES[index]
            email = f"{handle}@demo.qalbconverfy.test"
            with transaction.atomic():
                user, user_created = User.objects.get_or_create(
                    email=email,
                    defaults={
                        "display_name": handle.title(),
                        "date_of_birth": dt.date(1995, 1, 1) + dt.timedelta(days=index * 97),
                        "locale": "en",
                        "onboarding_completed_at": timezone.now(),
                    },
                )
                if user_created:
                    user.set_password(password)
                    user.save(update_fields=["password"])
                    created_users += 1
                EmailAddress.objects.update_or_create(
                    user=user, email=user.email, defaults={"verified": True, "primary": True}
                )
                record_consents(user=user)

                if services.mehfil_for_owner(user) is None:
                    mehfil = services.create_mehfil(
                        owner=user,
                        handle=handle,
                        name=f"{handle.title()}'s Mehfil",
                        bio=f"Demo creator profile for {handle.title()}.",
                        avatar_url=f"https://cdn.qalbconverfy.test/avatars/{handle}.png",
                        links=[{"label": "Website", "url": f"https://{handle}.example.com"}],
                    )
                    created_mehfils += 1
                    # A couple of monetized creators so subdomain behaviour is visible.
                    if index % 2 == 0:
                        services.set_monetization(mehfil=mehfil, is_monetized=True)

        self.stdout.write(
            self.style.SUCCESS(
                f"Seed complete: {created_users} new user(s), {created_mehfils} new Mehfil(s). "
                f"Password for every demo account: {password}"
            )
        )
        sample = (
            Mehfil.objects.filter(owner__email__endswith="@demo.qalbconverfy.test")
            .order_by("created_at")
            .first()
        )
        example_handle = sample.handle if sample is not None else HANDLES[0]
        self.stdout.write(f"Public profile example: {settings.PUBLIC_BASE_URL}/@{example_handle}")
