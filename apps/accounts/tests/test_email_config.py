"""Sender identity and the mailer diagnostic command."""

from __future__ import annotations

from io import StringIO

import pytest
from django.conf import settings
from django.core import mail
from django.core.management import call_command

pytestmark = pytest.mark.django_db


def test_the_sender_is_the_verified_brevo_address():
    # Fixed in code on purpose: Brevo rejects unverified senders and an env typo
    # would silently break verification for every new user.
    assert settings.DEFAULT_FROM_EMAIL == "QalbConverfy <no-reply@em.qalbconverfy.zeaipc.in>"
    # Error mail keeps its own sender (errors@) so bounces stay separate.
    assert "@" in settings.SERVER_EMAIL


def test_test_email_command_prints_the_configuration():
    output = StringIO()

    call_command("send_test_email", "someone@example.com", dry_run=True, stdout=output)

    text = output.getvalue()
    assert "no-reply@em.qalbconverfy.zeaipc.in" in text
    assert "backend" in text
    assert "brevo api key" in text


def test_test_email_command_sends_through_the_configured_backend():
    output = StringIO()

    call_command("send_test_email", "someone@example.com", stdout=output)

    assert len(mail.outbox) == 1
    assert mail.outbox[0].from_email == settings.DEFAULT_FROM_EMAIL
    assert mail.outbox[0].to == ["someone@example.com"]
    assert "sent=1" in output.getvalue()
