"""Creation preconditions, handle changes, reservations and soft deletion."""

from __future__ import annotations

import datetime as dt

import pytest
from django.core.exceptions import ValidationError

from apps.accounts.constants import UserStatus
from apps.mehfils import services
from apps.mehfils.constants import MehfilStatus
from apps.mehfils.models import Mehfil, MehfilHandleHistory

pytestmark = pytest.mark.django_db


def test_owner_can_create_reports_every_check(make_user):
    user = make_user()
    checks = services.owner_can_create(user)
    assert set(checks) == {"email_verified", "account_active", "age_rules", "no_existing_mehfil"}
    assert all(check["ok"] for check in checks.values())


def test_unverified_email_blocks_creation(make_user):
    user = make_user(email="unverified@example.com", verified=False)
    assert services.can_create_mehfil(user) is False

    with pytest.raises(ValidationError) as excinfo:
        services.create_mehfil(owner=user, handle="arman", name="Arman")
    assert "email_verified" in str(excinfo.value)


def test_suspended_account_blocks_creation(make_user):
    user = make_user(status=UserStatus.SUSPENDED)
    with pytest.raises(ValidationError):
        services.create_mehfil(owner=user, handle="arman", name="Arman")


def test_minor_needs_parental_consent(make_user):
    from django.utils import timezone

    today = dt.date.today()
    minor = make_user(email="teen@example.com", date_of_birth=today.replace(year=today.year - 15))
    with pytest.raises(ValidationError):
        services.create_mehfil(owner=minor, handle="teen", name="Teen")

    minor.parental_consent_at = timezone.now()
    minor.save(update_fields=["parental_consent_at"])
    mehfil = services.create_mehfil(owner=minor, handle="teen", name="Teen")
    assert mehfil.handle_key == "teen"


def test_one_mehfil_per_account(make_mehfil, make_user):
    owner = make_user(email="owner@example.com")
    make_mehfil(owner=owner, handle="first")

    with pytest.raises(ValidationError) as excinfo:
        services.create_mehfil(owner=owner, handle="second", name="Second")
    assert "already has a Mehfil" in str(excinfo.value)


def test_links_are_validated(make_user):
    owner = make_user()
    with pytest.raises(ValidationError):
        services.create_mehfil(
            owner=owner,
            handle="arman",
            name="Arman",
            links=[{"label": f"L{i}", "url": f"https://example.com/{i}"} for i in range(6)],
        )
    with pytest.raises(ValidationError):
        services.create_mehfil(
            owner=owner, handle="arman", name="Arman", links=[{"url": "http://insecure.example"}]
        )
    with pytest.raises(ValidationError):
        services.create_mehfil(
            owner=owner,
            handle="arman",
            name="Arman",
            links=[{"url": "https://user:pass@example.com"}],
        )

    mehfil = services.create_mehfil(
        owner=owner,
        handle="arman",
        name="  Arman   Ansari  ",
        bio="b" * 300,
        links=[{"label": "Site", "url": "https://example.com"}],
    )
    assert mehfil.name == "Arman Ansari"
    assert mehfil.links == [{"label": "Site", "url": "https://example.com"}]


def test_media_urls_must_be_https(make_user):
    with pytest.raises(ValidationError):
        services.create_mehfil(
            owner=make_user(), handle="arman", name="Arman", avatar_url="http://cdn.example/a.png"
        )


def test_handle_change_limit_is_two_per_fourteen_days(make_mehfil):
    mehfil = make_mehfil(handle="arman")

    services.change_handle(mehfil=mehfil, new_handle="arman2")
    services.change_handle(mehfil=mehfil, new_handle="arman3")

    with pytest.raises(ValidationError) as excinfo:
        services.change_handle(mehfil=mehfil, new_handle="arman4")
    assert "2 times" in str(excinfo.value)
    assert MehfilHandleHistory.objects.filter(mehfil=mehfil).count() == 2


def test_old_handle_is_reserved_for_ninety_days(make_mehfil, make_user):
    mehfil = make_mehfil(handle="arman")
    services.change_handle(mehfil=mehfil, new_handle="arman2")

    history = MehfilHandleHistory.objects.get(mehfil=mehfil, handle_key="arman")
    # 90 days, allowing for the microsecond gap between the two timestamps.
    assert (history.reserved_until - history.changed_at).days in (89, 90)

    result = services.handle_availability("arman")
    assert result["available"] is False
    assert result["reason"] == "reserved_by_history"

    with pytest.raises(ValidationError):
        services.create_mehfil(
            owner=make_user(email="other@example.com"), handle="arman", name="Squatter"
        )


def test_same_owner_may_reclaim_its_own_old_handle(make_mehfil):
    mehfil = make_mehfil(handle="arman")
    services.change_handle(mehfil=mehfil, new_handle="arman2")

    assert services.handle_availability("arman", for_mehfil=mehfil)["available"] is True
    reclaimed = services.change_handle(mehfil=mehfil, new_handle="arman")
    assert reclaimed.handle_key == "arman"


def test_old_handle_answers_moved(make_mehfil):
    mehfil = make_mehfil(handle="arman")
    services.change_handle(mehfil=mehfil, new_handle="arman2")

    result = services.resolve_by_handle("arman")

    assert result is not None
    assert result["status"] == "moved"
    assert result["handle"] == "arman2"
    assert result["mehfil_id"] == mehfil.mehfil_id


def test_suspended_and_deleted_mehfils_are_invisible(make_mehfil):
    suspended = make_mehfil(handle="suspended", status=MehfilStatus.SUSPENDED)
    assert services.resolve_by_handle("suspended") is None
    assert services.resolve_by_mehfil_id(suspended.mehfil_id) is None


def test_soft_delete_anonymises_but_keeps_the_row(make_mehfil):
    mehfil = make_mehfil(
        handle="arman",
        bio="my bio",
        links=[{"label": "Site", "url": "https://example.com"}],
        is_monetized=True,
    )
    mehfil_id = mehfil.mehfil_id

    services.soft_delete_mehfil(mehfil=mehfil)

    mehfil.refresh_from_db()
    assert mehfil.status == "deleted"
    assert mehfil.name == "Deleted Mehfil"
    assert mehfil.bio == ""
    assert mehfil.links == []
    assert mehfil.is_monetized is False
    assert mehfil.mehfil_id == mehfil_id
    assert Mehfil.objects.filter(mehfil_id=mehfil_id).exists()
    assert services.resolve_by_mehfil_id(mehfil_id) is None


def test_update_mehfil_changes_only_given_fields(make_mehfil):
    mehfil = make_mehfil(handle="arman", name="Original", bio="bio")
    updated = services.update_mehfil(mehfil=mehfil, name="New Name")
    assert updated.name == "New Name"
    assert updated.bio == "bio"


def test_subdomain_toggle_is_owner_controlled(make_mehfil):
    mehfil = make_mehfil(is_monetized=True)
    services.set_subdomain_enabled(mehfil=mehfil, enabled=False)
    mehfil.refresh_from_db()
    assert mehfil.subdomain_enabled is False
    assert services.subdomain_eligibility(mehfil)["eligible"] is False
