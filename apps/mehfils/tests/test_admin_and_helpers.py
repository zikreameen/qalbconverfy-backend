"""Admin actions, model helpers, validators and cache utilities."""

from __future__ import annotations

import pytest
from django.contrib.admin.sites import AdminSite
from django.core.exceptions import ValidationError
from django.test import RequestFactory

from apps.accounts.constants import SecurityEventType
from apps.accounts.models import SecurityEvent
from apps.common.public_cache import etag_for, invalidate, public_handle_key, public_id_key
from apps.mehfils import selectors, services
from apps.mehfils.admin import MehfilAdmin, MehfilHandleHistoryAdmin
from apps.mehfils.models import Mehfil, MehfilHandleHistory
from apps.mehfils.validators import (
    validate_bio,
    validate_links,
    validate_media_url,
    validate_name,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def staff(make_user):
    return make_user(email="staff@example.com", is_staff=True, role="admin")


@pytest.fixture
def admin_instance(staff):
    model_admin = MehfilAdmin(Mehfil, AdminSite())
    model_admin.message_user = lambda *args, **kwargs: None  # type: ignore[method-assign]
    request = RequestFactory().post("/admin/mehfils/mehfil/")
    request.user = staff
    return model_admin, request


def test_grant_and_revoke_monetization(admin_instance, make_mehfil):
    model_admin, request = admin_instance
    mehfil = make_mehfil(handle="arman")

    model_admin.grant_monetization(request, Mehfil.objects.filter(pk=mehfil.pk))
    mehfil.refresh_from_db()
    assert mehfil.is_monetized is True
    assert SecurityEvent.objects.filter(
        type=SecurityEventType.ADMIN_ACTION, metadata__action="monetize"
    ).exists()

    model_admin.revoke_monetization(request, Mehfil.objects.filter(pk=mehfil.pk))
    mehfil.refresh_from_db()
    assert mehfil.is_monetized is False


def test_suspend_and_activate_actions(admin_instance, make_mehfil):
    model_admin, request = admin_instance
    mehfil = make_mehfil(handle="arman")

    model_admin.suspend_mehfils(request, Mehfil.objects.filter(pk=mehfil.pk))
    mehfil.refresh_from_db()
    assert mehfil.status == "suspended"

    model_admin.activate_mehfils(request, Mehfil.objects.filter(pk=mehfil.pk))
    mehfil.refresh_from_db()
    assert mehfil.status == "active"


def test_soft_delete_action_anonymises(admin_instance, make_mehfil):
    model_admin, request = admin_instance
    mehfil = make_mehfil(handle="arman", name="Real Name")

    model_admin.soft_delete_mehfils(request, Mehfil.objects.filter(pk=mehfil.pk))

    mehfil.refresh_from_db()
    assert mehfil.status == "deleted"
    assert mehfil.name == "Deleted Mehfil"


def test_profile_link_column(admin_instance, make_mehfil):
    model_admin, _request = admin_instance
    mehfil = make_mehfil(handle="arman")
    html = model_admin.profile_link(mehfil)
    assert mehfil.profile_url in html
    assert model_admin.profile_link(Mehfil()).strip() == "-"


def test_handle_history_admin_is_read_only():
    model_admin = MehfilHandleHistoryAdmin(MehfilHandleHistory, AdminSite())
    request = RequestFactory().get("/admin/")
    assert model_admin.has_add_permission(request) is False
    assert model_admin.has_change_permission(request) is False


def test_model_strings_and_flags(make_mehfil):
    mehfil = make_mehfil(handle="Arman")
    assert str(mehfil) == f"@Arman ({mehfil.mehfil_id})"
    assert mehfil.is_active is True
    assert mehfil.owner_id_str == str(mehfil.owner_id)
    assert mehfil.profile_url.endswith("/@Arman")

    history = MehfilHandleHistory.objects.create(
        mehfil=mehfil, handle="old", handle_key="old", reserved_until=mehfil.created_at
    )
    assert "released" in str(history)


def test_clean_rejects_an_invalid_handle(make_mehfil):
    mehfil = make_mehfil(handle="arman")
    mehfil.handle = "bad handle!"
    with pytest.raises(ValidationError):
        mehfil.clean()


@pytest.mark.parametrize("value", ["", "   ", "x" * 61])
def test_invalid_names(value):
    with pytest.raises(ValidationError):
        validate_name(value)


def test_valid_name_is_collapsed():
    assert validate_name("  Arman   Ansari ") == "Arman Ansari"


def test_bio_length_limit():
    assert validate_bio("b" * 300) == "b" * 300
    with pytest.raises(ValidationError):
        validate_bio("b" * 301)


def test_media_url_rules():
    assert validate_media_url("", field="avatar_url") == ""
    assert validate_media_url("https://cdn.example/a.png", field="avatar_url").startswith(
        "https://"
    )
    with pytest.raises(ValidationError):
        validate_media_url("http://cdn.example/a.png", field="avatar_url")
    with pytest.raises(ValidationError):
        validate_media_url("https://cdn.example/" + "a" * 500, field="avatar_url")


def test_links_must_be_a_list():
    with pytest.raises(ValidationError):
        validate_links({"url": "https://example.com"})
    with pytest.raises(ValidationError):
        validate_links(["https://example.com"])
    assert validate_links(None) == []


def test_link_duplicates_and_labels():
    with pytest.raises(ValidationError):
        validate_links(
            [
                {"label": "A", "url": "https://example.com"},
                {"label": "B", "url": "https://example.com"},
            ]
        )
    with pytest.raises(ValidationError):
        validate_links([{"label": "x" * 41, "url": "https://example.com"}])
    with pytest.raises(ValidationError):
        validate_links([{"label": "A", "url": "https://localhost"}])
    with pytest.raises(ValidationError):
        validate_links([{"label": "A"}])


def test_owner_lookup_helpers(make_mehfil, make_user):
    user = make_user(email="lookup@example.com")
    assert services.mehfil_for_owner(user) is None
    assert services.handle_key_for_owner(user) is None

    mehfil = make_mehfil(owner=user, handle="Lookup")
    assert services.mehfil_for_owner(user) == mehfil
    assert services.handle_key_for_owner(user) == "lookup"
    assert selectors.mehfil_for_owner(user) == mehfil
    assert services.safe_handle_key("Lookup") == "lookup"
    assert services.safe_handle_key("no good!") is None


def test_change_count_helper(make_mehfil):
    mehfil = make_mehfil(handle="arman")
    assert services.change_count_in_window(mehfil) == 0
    services.change_handle(mehfil=mehfil, new_handle="arman2")
    assert services.change_count_in_window(mehfil) == 1
    assert selectors.handle_history_for(mehfil).count() == 1


def test_public_cache_helpers():
    from django.core.cache import cache

    payload = {"a": 1}
    first = etag_for(payload)
    assert first == etag_for({"a": 1})
    assert first.startswith('W/"')

    cache.set(public_handle_key("arman"), payload, timeout=60)
    cache.set(public_id_key("123"), payload, timeout=60)
    invalidate(public_handle_key("arman"), public_id_key("123"), "")
    assert cache.get(public_handle_key("arman")) is None
    assert cache.get(public_id_key("123")) is None
