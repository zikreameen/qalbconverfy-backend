"""Transactional email for the accounts app.

Plain text, short, and with no sensitive value in the body except the code the
user needs. Templates are inline so the content is reviewable in one place.
"""

from __future__ import annotations

from django.conf import settings
from django.core.mail import send_mail

from apps.accounts.models import User


def send_verification_code_email(*, user: User, code: str) -> None:
    minutes = settings.ACCOUNT_EMAIL_VERIFICATION_BY_CODE_TIMEOUT // 60
    send_mail(
        subject="Your QalbConverfy verification code",
        message=(
            f"Hi {user.display_name},\n\n"
            f"Your QalbConverfy verification code is {code}.\n\n"
            f"It expires in {minutes} minutes and can be used once. "
            "If you did not create an account, you can ignore this email.\n\n"
            "-- QalbConverfy, ZEAIPC"
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )


def send_account_exists_email(*, user: User) -> None:
    """Sent to the address on file, never to the caller: keeps signup opaque."""
    send_mail(
        subject="Someone tried to sign up with your email",
        message=(
            "Hi,\n\n"
            "Someone tried to create a QalbConverfy account with this email address, "
            "but an account already exists.\n\n"
            "If that was you, sign in or reset your password. If it was not, you can "
            "ignore this message: nothing has changed on your account.\n\n"
            f"If you need help, contact {settings.SUPPORT_EMAIL}.\n\n"
            "-- QalbConverfy, ZEAIPC"
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=True,
    )


def send_deletion_scheduled_email(*, user: User, due_at) -> None:
    send_mail(
        subject="Your QalbConverfy account is scheduled for deletion",
        message=(
            "Hi,\n\n"
            f"Your account is scheduled for deletion on {due_at:%d %B %Y}. "
            "Sign in before then and cancel the request to keep your account.\n\n"
            "-- QalbConverfy, ZEAIPC"
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=True,
    )
