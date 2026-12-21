"""Fixtures shared by every test package."""

from __future__ import annotations

import datetime as dt

import pytest
from allauth.account.models import EmailAddress
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.accounts.tests.helpers import STRONG_PASSWORD
from apps.mehfils.models import Mehfil

__all__ = ["STRONG_PASSWORD"]


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


@pytest.fixture
def make_user(db):
    def _make(
        email: str = "arman@example.com",
        *,
        password: str = STRONG_PASSWORD,
        verified: bool = True,
        display_name: str = "Arman Ansari",
        date_of_birth: dt.date | None = dt.date(1995, 5, 5),
        onboarded: bool = True,
        **extra,
    ) -> User:
        user = User.objects.create_user(
            email=email,
            password=password,
            display_name=display_name,
            date_of_birth=date_of_birth,
            onboarding_completed_at=timezone.now() if onboarded else None,
            **extra,
        )
        EmailAddress.objects.create(user=user, email=user.email, verified=verified, primary=True)
        return user

    return _make


@pytest.fixture
def user(make_user) -> User:
    return make_user()


@pytest.fixture
def anon_client() -> APIClient:
    """A client that is guaranteed NOT to be signed in.

    ``auth_client`` is built on the ``api_client`` fixture, so a test that asks
    for both would otherwise send authenticated requests with both.
    """
    return APIClient()


@pytest.fixture
def auth_client(api_client: APIClient, user: User) -> APIClient:
    api_client.force_login(user)
    return api_client


@pytest.fixture
def make_mehfil(db, make_user):
    """Create a Mehfil for a user (verified, adult, onboarded by default)."""

    def _make(
        owner: User | None = None,
        *,
        handle: str = "arman",
        name: str = "Arman's Mehfil",
        bio: str = "",
        is_monetized: bool = False,
        subdomain_enabled: bool = True,
        status: str = "active",
        **extra,
    ) -> Mehfil:
        if owner is None:
            owner = make_user(email=f"{handle}@example.com")
        mehfil = Mehfil.objects.create(
            owner=owner,
            handle=handle,
            name=name,
            bio=bio,
            is_monetized=is_monetized,
            subdomain_enabled=subdomain_enabled,
            status=status,
            **extra,
        )
        return mehfil

    return _make
