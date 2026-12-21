"""Re-create the Mehfil ID trigger after later schema changes.

SQLite cannot ALTER a table in place: Django rebuilds it (create new table, copy,
drop old), and a rebuild drops every trigger attached to the table. PostgreSQL
keeps triggers across ``ALTER TABLE ADD COLUMN``, so only SQLite is affected —
but the offline test run uses SQLite, and a silently missing immutability guard
is exactly the kind of thing that should never depend on the database vendor.

This migration re-creates the trigger on both vendors (idempotent on each) and
must be repeated after any future migration that rebuilds ``mehfils_mehfil``.
"""
from __future__ import annotations

from django.db import migrations

TABLE = "mehfils_mehfil"
TRIGGER_NAME = "mehfils_mehfil_id_immutable"
MESSAGE = "mehfil_id is immutable"

POSTGRES_UP = f"""
CREATE OR REPLACE FUNCTION {TRIGGER_NAME}_fn() RETURNS trigger AS $$
BEGIN
    IF NEW.mehfil_id IS DISTINCT FROM OLD.mehfil_id THEN
        RAISE EXCEPTION '{MESSAGE}' USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS {TRIGGER_NAME} ON {TABLE};

CREATE TRIGGER {TRIGGER_NAME}
    BEFORE UPDATE OF mehfil_id ON {TABLE}
    FOR EACH ROW EXECUTE FUNCTION {TRIGGER_NAME}_fn();
"""

POSTGRES_DOWN = f"DROP TRIGGER IF EXISTS {TRIGGER_NAME} ON {TABLE};"

SQLITE_UP = f"""
CREATE TRIGGER IF NOT EXISTS {TRIGGER_NAME}
BEFORE UPDATE OF mehfil_id ON {TABLE}
FOR EACH ROW
WHEN NEW.mehfil_id <> OLD.mehfil_id
BEGIN
    SELECT RAISE(ABORT, '{MESSAGE}');
END;
"""

SQLITE_DOWN = f"DROP TRIGGER IF EXISTS {TRIGGER_NAME};"


def _sql(connection, *, up: bool) -> str | None:  # noqa: ANN001
    vendor = connection.vendor
    if vendor == "postgresql":
        return POSTGRES_UP if up else POSTGRES_DOWN
    if vendor == "sqlite":
        return SQLITE_UP if up else SQLITE_DOWN
    return None


def recreate(apps, schema_editor):  # noqa: ANN001
    sql = _sql(schema_editor.connection, up=True)
    if sql:
        schema_editor.execute(sql)


def drop(apps, schema_editor):  # noqa: ANN001
    sql = _sql(schema_editor.connection, up=False)
    if sql:
        schema_editor.execute(sql)


class Migration(migrations.Migration):
    dependencies = [
        ("mehfils", "0003_mehfil_id_trigger_errcode"),
        ("mehfils", "0004_mehfil_followers_count_mehfil_following_count_and_more"),
    ]

    operations = [migrations.RunPython(recreate, drop)]
