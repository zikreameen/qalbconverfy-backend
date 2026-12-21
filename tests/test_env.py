"""Environment helpers: parsing, casting and .env loading."""

from __future__ import annotations

import pytest

from config import env


def test_env_str_default_and_required(monkeypatch):
    monkeypatch.delenv("QALB_TEST_VALUE", raising=False)
    assert env.env_str("QALB_TEST_VALUE", "fallback") == "fallback"
    with pytest.raises(env.ImproperlyConfiguredError):
        env.env_str("QALB_TEST_VALUE", required=True)


def test_env_bool_variants(monkeypatch):
    for raw, expected in [
        ("1", True),
        ("true", True),
        ("YES", True),
        ("on", True),
        ("0", False),
        ("no", False),
        ("", False),
    ]:
        monkeypatch.setenv("QALB_TEST_FLAG", raw)
        assert env.env_bool("QALB_TEST_FLAG") is expected
    monkeypatch.delenv("QALB_TEST_FLAG")
    assert env.env_bool("QALB_TEST_FLAG", default=True) is True


def test_env_int_and_invalid_value(monkeypatch):
    monkeypatch.setenv("QALB_TEST_INT", "42")
    assert env.env_int("QALB_TEST_INT", 7) == 42
    monkeypatch.setenv("QALB_TEST_INT", "not-a-number")
    with pytest.raises(env.ImproperlyConfiguredError):
        env.env_int("QALB_TEST_INT", 7)


def test_env_list_trims_and_drops_empties(monkeypatch):
    monkeypatch.setenv("QALB_TEST_LIST", "a, b ,,c ")
    assert env.env_list("QALB_TEST_LIST") == ["a", "b", "c"]
    monkeypatch.delenv("QALB_TEST_LIST")
    assert env.env_list("QALB_TEST_LIST", ["x"]) == ["x"]


def test_load_dotenv_does_not_override_real_env(tmp_path, monkeypatch):
    dotenv = tmp_path / ".env"
    dotenv.write_text(
        "# comment\n\nDJANGO_SECRET_KEY=from-file\nQALB_NEW_KEY='quoted value'\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("DJANGO_SECRET_KEY", "from-environment")
    monkeypatch.delenv("QALB_NEW_KEY", raising=False)

    env.load_dotenv_if_present(dotenv)

    import os

    assert os.environ["DJANGO_SECRET_KEY"] == "from-environment"
    assert os.environ["QALB_NEW_KEY"] == "quoted value"


def test_load_dotenv_ignores_missing_file(tmp_path):
    env.load_dotenv_if_present(tmp_path / "nope.env")  # must not raise


def test_parse_postgres_url():
    config = env.parse_database_url("postgres://qalb:secret@db:5432/qalbconverfy?sslmode=require")
    assert config["ENGINE"] == "django.db.backends.postgresql"
    assert config["NAME"] == "qalbconverfy"
    assert config["USER"] == "qalb"
    assert config["PASSWORD"] == "secret"
    assert config["HOST"] == "db"
    assert config["PORT"] == "5432"
    assert config["OPTIONS"] == {"sslmode": "require"}


def test_parse_sqlite_urls():
    assert env.parse_database_url("sqlite:///:memory:")["NAME"] == ":memory:"
    assert env.parse_database_url("sqlite:///local.db")["NAME"] == "local.db"
    assert env.parse_database_url("sqlite:////var/lib/qalb.db")["NAME"] == "/var/lib/qalb.db"


def test_parse_unknown_scheme_is_rejected():
    with pytest.raises(env.ImproperlyConfiguredError):
        env.parse_database_url("mysql://user@host/db")
