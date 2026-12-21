"""Field-level validation shared by forms, serializers and services."""

from __future__ import annotations

import datetime as dt

from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils import timezone

DISPLAY_NAME_MIN = 2
DISPLAY_NAME_MAX = 60
MAX_AGE_YEARS = 120


def calculate_age(date_of_birth: dt.date, *, today: dt.date | None = None) -> int:
    reference = today or timezone.now().date()
    years = reference.year - date_of_birth.year
    if (reference.month, reference.day) < (date_of_birth.month, date_of_birth.day):
        years -= 1
    return years


def validate_display_name(value: str) -> str:
    cleaned = " ".join((value or "").split())
    if len(cleaned) < DISPLAY_NAME_MIN:
        raise ValidationError("Display name must be at least 2 characters.")
    if len(cleaned) > DISPLAY_NAME_MAX:
        raise ValidationError("Display name must be at most 60 characters.")
    if any(ord(ch) < 32 for ch in cleaned):
        raise ValidationError("Display name contains control characters.")
    return cleaned


def validate_date_of_birth(value: dt.date) -> dt.date:
    today = timezone.now().date()
    if value > today:
        raise ValidationError("Date of birth cannot be in the future.")
    age = calculate_age(value, today=today)
    if age > MAX_AGE_YEARS:
        raise ValidationError("Date of birth is not plausible.")
    if age < settings.MIN_AGE:
        raise ValidationError(
            f"You must be at least {settings.MIN_AGE} years old to use QalbConverfy."
        )
    return value


def is_minor(date_of_birth: dt.date, *, today: dt.date | None = None) -> bool:
    return calculate_age(date_of_birth, today=today) < settings.ADULT_AGE
