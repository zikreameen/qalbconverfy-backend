"""Subdomain eligibility: every condition and its failure reason."""

from __future__ import annotations

import pytest

from apps.mehfils import services
from apps.mehfils.models import Mehfil

pytestmark = pytest.mark.django_db


def test_fully_eligible_mehfil_gets_a_url(make_mehfil):
    mehfil = make_mehfil(handle="arman", is_monetized=True, subdomain_enabled=True)

    result = services.subdomain_eligibility(mehfil)

    assert result["eligible"] is True
    assert result["failed"] == []
    assert result["subdomain_url"] == "https://arman.qalbconverfy.zeaipc.in"
    assert set(result["checks"]) == {
        "is_monetized",
        "subdomain_enabled",
        "handle_is_subdomain_safe",
        "label_not_reserved",
        "platform_subdomains_enabled",
    }


@pytest.mark.parametrize(
    ("is_monetized", "subdomain_enabled", "handle", "expected_failure"),
    [
        (False, True, "arman", "not_monetized"),
        (True, False, "arman", "disabled_by_owner"),
        (True, True, "arman_ansari", "handle_not_subdomain_safe"),
        (True, True, "arman.ansari", "handle_not_subdomain_safe"),
        (False, False, "arman_ansari", "not_monetized"),
    ],
)
def test_ineligible_combinations(
    make_mehfil, is_monetized, subdomain_enabled, handle, expected_failure
):
    mehfil = make_mehfil(
        handle=handle, is_monetized=is_monetized, subdomain_enabled=subdomain_enabled
    )

    result = services.subdomain_eligibility(mehfil)

    assert result["eligible"] is False
    assert result["subdomain_url"] is None
    assert expected_failure in result["failed"]
    # Every failing condition is explained, not just the first one.
    failing_checks = [name for name, check in result["checks"].items() if not check["ok"]]
    assert len(failing_checks) == len(result["failed"])
    for check in result["checks"].values():
        if not check["ok"]:
            assert check["reason"]


def test_reserved_label_is_never_eligible(make_mehfil):
    mehfil = make_mehfil(handle="arman", is_monetized=True)
    # Simulate legacy data: a reserved label must still be refused.
    Mehfil.objects.filter(pk=mehfil.pk).update(handle_key="cdn")
    mehfil.refresh_from_db()

    result = services.subdomain_eligibility(mehfil)

    assert result["eligible"] is False
    assert "reserved_label" in result["failed"]


def test_platform_switch_disables_every_subdomain(make_mehfil, settings):
    mehfil = make_mehfil(handle="arman", is_monetized=True)
    settings.MEHFIL_SUBDOMAIN_ENABLED = False

    result = services.subdomain_eligibility(mehfil)

    assert result["eligible"] is False
    assert "platform_disabled" in result["failed"]


def test_missing_mehfil_explains_itself():
    result = services.subdomain_eligibility(None)

    assert result["eligible"] is False
    assert result["subdomain_url"] is None
    assert result["failed"] == ["no_mehfil"]


def test_revoking_monetization_stops_the_subdomain_but_not_the_path_profile(make_mehfil):
    mehfil = make_mehfil(handle="arman", is_monetized=True)
    assert services.subdomain_eligibility(mehfil)["eligible"] is True

    services.set_monetization(mehfil=mehfil, is_monetized=False)

    assert services.subdomain_eligibility(mehfil)["eligible"] is False
    # The path profile keeps working.
    assert services.resolve_by_handle("arman")["status"] == "active"
    assert services.resolve_by_handle("arman", subdomain_lookup=True)["status"] == (
        "unavailable_subdomain"
    )


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("arman.qalbconverfy.zeaipc.in", "arman"),
        ("ARMAN.QALBCONVERFY.ZEAIPC.IN", "arman"),
        ("arman.qalbconverfy.zeaipc.in:8000", "arman"),
        ("qalbconverfy.zeaipc.in", None),
        ("www.qalbconverfy.zeaipc.in", "www"),
        ("a.b.qalbconverfy.zeaipc.in", None),
        ("example.com", None),
        ("", None),
    ],
)
def test_subdomain_label_parsing(host, expected):
    assert services.subdomain_label_from_host(host) == expected
