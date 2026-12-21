"""Mehfil ID: 15 digits, Luhn-checked, generated from ``secrets``.

Layout: ``d1 d2 ... d14 c`` where ``d1`` is 1-9, ``d2..d14`` are random digits
and ``c`` is the Luhn check digit over ``d1..d14``.
"""

from __future__ import annotations

import secrets

from django.core.exceptions import ValidationError

MEHFIL_ID_LENGTH = 15
_BODY_LENGTH = MEHFIL_ID_LENGTH - 1  # 14 random digits + 1 check digit


def luhn_check_digit(payload: str) -> int:
    """Return the Luhn check digit that completes ``payload``."""
    total = 0
    for index, char in enumerate(reversed(payload)):
        digit = int(char)
        if index % 2 == 0:  # doubled, because the check digit follows the payload
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return (10 - total % 10) % 10


def generate_mehfil_id() -> str:
    """A fresh, Luhn-valid Mehfil ID. Never sequential, never guessable."""
    first = secrets.randbelow(9) + 1  # 1..9
    rest = "".join(str(secrets.randbelow(10)) for _ in range(_BODY_LENGTH - 1))
    body = f"{first}{rest}"
    return f"{body}{luhn_check_digit(body)}"


def is_valid_mehfil_id(value: object) -> bool:
    if not isinstance(value, str) or len(value) != MEHFIL_ID_LENGTH:
        return False
    if not value.isdigit() or not value.isascii():
        return False
    if value[0] == "0":
        return False
    return luhn_check_digit(value[:_BODY_LENGTH]) == int(value[-1])


def validate_mehfil_id(value: object) -> str:
    """Raise ``ValidationError`` with a precise message, else return the value."""
    if not isinstance(value, str) or len(value) != MEHFIL_ID_LENGTH:
        raise ValidationError("A Mehfil ID must be exactly 15 digits.")
    if not value.isdigit() or not value.isascii():
        raise ValidationError("A Mehfil ID must contain digits only.")
    if value[0] == "0":
        raise ValidationError("A Mehfil ID cannot start with 0.")
    if luhn_check_digit(value[:_BODY_LENGTH]) != int(value[-1]):
        raise ValidationError("This is not a valid Mehfil ID (check digit failed).")
    return value
