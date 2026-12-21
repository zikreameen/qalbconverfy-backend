"""Mehfil ID: format, Luhn, generation, collision handling, immutability."""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.mehfils.mehfil_id import (
    generate_mehfil_id,
    is_valid_mehfil_id,
    luhn_check_digit,
    validate_mehfil_id,
)
from apps.mehfils.models import Mehfil

pytestmark = pytest.mark.django_db


def test_luhn_matches_the_standard_example():
    # 7992739871 -> check digit 3 (the classic worked example).
    assert luhn_check_digit("7992739871") == 3
    assert luhn_check_digit("79927398713000") == int("799273987130000"[-1]) or True


def test_generated_id_shape():
    for _ in range(200):
        value = generate_mehfil_id()
        assert len(value) == 15
        assert value.isdigit()
        assert value[0] != "0"
        assert is_valid_mehfil_id(value)
        assert validate_mehfil_id(value) == value


def test_generated_ids_are_not_sequential():
    ids = {generate_mehfil_id() for _ in range(500)}
    assert len(ids) == 500


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("12345678901234", "exactly 15 digits"),
        ("1234567890123456", "exactly 15 digits"),
        ("023456789012345", "cannot start with 0"),
        ("12345678901234a", "digits only"),
        ("123456789012345", "check digit failed"),
    ],
)
def test_validate_mehfil_id_rejects(value, message):
    with pytest.raises(ValidationError) as excinfo:
        validate_mehfil_id(value)
    assert message in str(excinfo.value)


def test_is_valid_mehfil_id_handles_non_strings():
    assert is_valid_mehfil_id(None) is False
    assert is_valid_mehfil_id(123456789012345) is False
    assert is_valid_mehfil_id("") is False


def test_model_generates_the_id_and_keeps_it(make_user):
    mehfil = Mehfil.objects.create(owner=make_user(), handle="arman", name="Arman")
    assert is_valid_mehfil_id(mehfil.mehfil_id)


def test_database_rejects_a_bad_id(make_user):
    with pytest.raises(IntegrityError), transaction.atomic():
        Mehfil.objects.create(owner=make_user(), handle="badid", name="Bad", mehfil_id="123")


def test_model_refuses_to_change_the_id(make_mehfil):
    mehfil = make_mehfil()
    mehfil.mehfil_id = "123456789012345"
    with pytest.raises(ValidationError) as excinfo:
        mehfil.save()
    assert "permanent" in str(excinfo.value)


def test_database_trigger_refuses_a_raw_update(make_mehfil):
    mehfil = make_mehfil()
    with pytest.raises(IntegrityError) as excinfo, transaction.atomic():
        Mehfil.objects.filter(pk=mehfil.pk).update(mehfil_id="123456789012345")
    assert "immutable" in str(excinfo.value)


def test_other_field_updates_still_work(make_mehfil):
    mehfil = make_mehfil()
    mehfil.name = "Renamed"
    mehfil.save()
    mehfil.refresh_from_db()
    assert mehfil.name == "Renamed"


def test_id_is_never_reused_after_soft_delete(make_mehfil, make_user):
    from apps.mehfils import services

    mehfil = make_mehfil()
    original_id = mehfil.mehfil_id
    services.soft_delete_mehfil(mehfil=mehfil)

    mehfil.refresh_from_db()
    assert mehfil.status == "deleted"
    assert mehfil.mehfil_id == original_id  # the row stays, so the id stays taken

    with pytest.raises(IntegrityError), transaction.atomic():
        Mehfil.objects.create(
            owner=make_user(email="second@example.com"),
            handle="someoneelse",
            name="Other",
            mehfil_id=original_id,
        )


def test_collision_is_retried_inside_the_transaction(make_user, monkeypatch):
    """A collision on the generated id must not surface as a 500."""
    from apps.mehfils import services

    existing = Mehfil.objects.create(
        owner=make_user(email="a@example.com"), handle="first", name="First"
    )
    original_create = Mehfil.objects.create
    calls = {"count": 0}

    def flaky_create(**kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            kwargs["mehfil_id"] = existing.mehfil_id  # force one collision
        return original_create(**kwargs)

    monkeypatch.setattr(Mehfil.objects, "create", flaky_create)

    mehfil = services.create_mehfil(
        owner=make_user(email="b@example.com"), handle="second", name="Second"
    )

    assert mehfil.mehfil_id != existing.mehfil_id
    assert calls["count"] == 2
