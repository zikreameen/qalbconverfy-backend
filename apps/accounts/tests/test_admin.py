"""Staff admin: audit events and read-only safety."""

from __future__ import annotations

import pytest
from django.contrib.admin.sites import AdminSite
from django.test import RequestFactory

from apps.accounts.admin import SecurityEventAdmin, UserAdmin
from apps.accounts.constants import SecurityEventType, UserStatus
from apps.accounts.models import SecurityEvent, User

pytestmark = pytest.mark.django_db


@pytest.fixture
def staff(make_user) -> User:
    return make_user(email="staff@example.com", is_staff=True, role="admin")


def test_users_cannot_be_created_from_the_admin():
    model_admin = UserAdmin(User, AdminSite())
    assert model_admin.has_add_permission(RequestFactory().get("/admin/")) is False


def test_saving_a_user_in_the_admin_writes_an_audit_event(staff, user):
    model_admin = UserAdmin(User, AdminSite())
    model_admin.message_user = lambda *args, **kwargs: None  # type: ignore[method-assign]
    request = RequestFactory().post("/admin/accounts/user/")
    request.user = staff

    user.display_name = "Renamed By Staff"
    model_admin.save_model(request, user, form=None, change=True)

    event = SecurityEvent.objects.get(type=SecurityEventType.ADMIN_ACTION)
    assert event.metadata["model"] == "accounts.User"
    assert event.metadata["action"] == "change"
    assert event.metadata["actor_id"] == str(staff.pk)


def test_suspend_action_revokes_sessions_and_audits(staff, user):
    from apps.accounts.models import LoginSession

    LoginSession.objects.create(user=user, session_key="admin-revoke", device_name="Device")
    model_admin = UserAdmin(User, AdminSite())
    model_admin.message_user = lambda *args, **kwargs: None  # type: ignore[method-assign]
    request = RequestFactory().post("/admin/accounts/user/")
    request.user = staff

    model_admin.suspend_accounts(request, User.objects.filter(id=user.id))

    user.refresh_from_db()
    assert user.status == UserStatus.SUSPENDED
    assert LoginSession.objects.filter(user=user, revoked_at__isnull=True).count() == 0
    assert SecurityEvent.objects.filter(
        type=SecurityEventType.ADMIN_ACTION, metadata__action="suspend"
    ).exists()


def test_security_events_are_read_only():
    model_admin = SecurityEventAdmin(SecurityEvent, AdminSite())
    request = RequestFactory().get("/admin/")
    assert model_admin.has_add_permission(request) is False
    assert model_admin.has_change_permission(request) is False
    assert model_admin.has_delete_permission(request) is False
