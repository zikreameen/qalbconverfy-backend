"""Reserved handles and subdomain labels.

This file is deliberately a plain, reviewable list: add a word in a pull request
and it takes effect on deploy. ``apps.mehfils.blocked_words`` adds a pluggable
second layer for trust-and-safety lists that change more often.
"""

from __future__ import annotations

RESERVED_HANDLES: frozenset[str] = frozenset(
    {
        # Product and platform surfaces
        "admin",
        "administrator",
        "support",
        "help",
        "login",
        "logout",
        "signup",
        "register",
        "explore",
        "search",
        "settings",
        "messages",
        "notifications",
        "loops",
        "videos",
        "stories",
        "live",
        "studio",
        "api",
        "www",
        "mail",
        "static",
        "assets",
        "app",
        "cdn",
        "auth",
        "status",
        "docs",
        # Brand and company
        "zeaipc",
        "zikriyon",
        "zikriyonium",
        "qalbconverfy",
        "qalb",
        "mehfil",
        # Trust and safety
        "official",
        "security",
        "privacy",
        "terms",
        "about",
        "contact",
        "moderator",
        "staff",
        "team",
        "billing",
        "payments",
        "creator",
        # Technical placeholders
        "null",
        "undefined",
        "root",
        "system",
    }
)

# A subdomain label must not collide with infrastructure hosts.
RESERVED_SUBDOMAIN_LABELS: frozenset[str] = (
    frozenset(
        {"www", "api", "mail", "admin", "static", "assets", "app", "cdn", "auth", "status", "docs"}
    )
    | RESERVED_HANDLES
)


def is_reserved_handle(handle_key: str) -> bool:
    return handle_key in RESERVED_HANDLES


def is_reserved_subdomain_label(label: str) -> bool:
    return label in RESERVED_SUBDOMAIN_LABELS
