"""Send a test email and print exactly what the mailer is configured to do.

Run this on the deployed service (Render shell) when verification emails do not
arrive:

    python manage.py send_test_email you@example.com

It prints the backend, the sender and either "sent" or the provider's error
message, without ever printing credentials.
"""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Send one test email through the configured backend and report the result."

    def add_arguments(self, parser) -> None:
        parser.add_argument("recipient", help="Where to send the test message.")
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Only print the configuration, do not send.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        recipient = options["recipient"]
        backend = settings.EMAIL_BACKEND
        anymail_key = bool((getattr(settings, "ANYMAIL", {}) or {}).get("BREVO_API_KEY"))

        self.stdout.write(f"backend      : {backend}")
        self.stdout.write(f"from         : {settings.DEFAULT_FROM_EMAIL}")
        mail_host = getattr(settings, "EMAIL_HOST", "-")
        mail_port = getattr(settings, "EMAIL_PORT", "-")
        self.stdout.write(f"host         : {mail_host}:{mail_port}")
        self.stdout.write(f"tls          : {getattr(settings, 'EMAIL_USE_TLS', False)}")
        self.stdout.write(f"brevo api key: {'set' if anymail_key else 'not set'}")
        smtp_password = "set" if getattr(settings, "EMAIL_HOST_PASSWORD", "") else "not set"
        self.stdout.write(f"smtp password: {smtp_password}")

        if "console" in backend:
            self.stdout.write(
                self.style.WARNING(
                    "Console backend: nothing is delivered, the code appears in the "
                    "service log. Set ANYMAIL_BREVO_API_KEY or EMAIL_HOST_PASSWORD "
                    "to send real email."
                )
            )

        if options["dry_run"]:
            return

        try:
            sent = send_mail(
                subject="QalbConverfy test email",
                message=(
                    "Agar ye email aapko mil gayi hai to verification emails bhi ja rahi hongi."
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[recipient],
                fail_silently=False,
            )
        except Exception as exc:
            raise CommandError(f"sending failed: {type(exc).__name__}: {exc}") from exc

        self.stdout.write(self.style.SUCCESS(f"sent={sent} to {recipient}"))
