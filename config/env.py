"""Environment helpers.

All configuration is read from environment variables. Nothing in this module
imports Django settings, so it is safe to use from ``manage.py`` before Django
is initialised.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

# Not a credential: a sentinel that production settings refuse to start with.
INSECURE_DEV_SECRET = "insecure-dev-only-key-change-me-insecure-dev-only-key"  # noqa: S105  # nosec B105


class ImproperlyConfiguredError(RuntimeError):
    """Raised when a required environment variable is missing."""


def load_dotenv_if_present(path: str | os.PathLike[str] | None = None) -> None:
    """Load a ``.env`` file into ``os.environ`` without overriding real env vars.

    Deliberately tiny: supports ``KEY=VALUE``, ``#`` comments, blank lines and
    optional single/double quotes around the value.
    """
    env_path = Path(path or os.environ.get("DOTENV_PATH", ".env"))
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        os.environ.setdefault(key, value)


def env_str(name: str, default: str | None = None, *, required: bool = False) -> str:
    value = os.environ.get(name)
    if value is None or value == "":
        if required:
            raise ImproperlyConfiguredError(f"Environment variable {name} is required")
        return default or ""
    return value


def env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ImproperlyConfiguredError(f"Environment variable {name} must be an integer") from exc


def env_list(name: str, default: list[str] | None = None) -> list[str]:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return list(default or [])
    return [item.strip() for item in raw.split(",") if item.strip()]


def parse_database_url(url: str) -> dict[str, Any]:
    """Translate a ``postgres://`` / ``postgresql://`` / ``sqlite://`` URL into
    a Django ``DATABASES["default"]`` mapping.
    """
    parsed = urlparse(url)
    scheme = parsed.scheme.split("+")[0]
    if scheme == "sqlite":
        # dj-database-url convention: "sqlite:///rel.db" is relative to the
        # working directory, "sqlite:////abs/rel.db" is absolute.
        name = parsed.path or ":memory:"
        if name == "/:memory:":
            name = ":memory:"
        elif name.startswith("//") or (name.startswith("/") and name != "/:memory:"):
            name = name[1:]
        return {"ENGINE": "django.db.backends.sqlite3", "NAME": name or ":memory:"}
    if scheme in {"postgres", "postgresql"}:
        options: dict[str, Any] = {}
        query = parse_qs(parsed.query)
        if "sslmode" in query:
            options["sslmode"] = query["sslmode"][0]
        # `?host=/var/run/postgresql` addresses a Unix socket directory, which
        # psycopg accepts in HOST. Managed providers and docker-compose both use it.
        host = parsed.hostname or (query.get("host", [""])[0] or "")
        port = str(parsed.port or (query.get("port", [""])[0] or ""))
        return {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": unquote(parsed.path.lstrip("/")),
            "USER": unquote(parsed.username or ""),
            "PASSWORD": unquote(parsed.password or ""),
            "HOST": host,
            "PORT": port,
            "CONN_MAX_AGE": env_int("DB_CONN_MAX_AGE", 60),
            "OPTIONS": options,
        }
    raise ImproperlyConfiguredError(f"Unsupported database URL scheme: {parsed.scheme}")
