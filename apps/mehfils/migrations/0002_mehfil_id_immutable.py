"""Database-level protection for the immutable Mehfil ID.

The model refuses changes in ``save()``; this trigger makes the guarantee hold
even for a raw SQL update or a future code path that forgets to go through the
model. Postgres gets a plpgsql function, SQLite (used by the offline test run)
gets an equivalent trigger.

The Postgres branch raises with ``ERRCODE = 'integrity_constraint_violation'``
(SQLSTATE 23000) so psycopg raises ``IntegrityError`` — Django's contract for a
constraint violation. Without the ERRCODE, psycopg classifies a plain
``RAISE EXCEPTION`` as ``ProgrammingError`` (SQLSTATE P0001) and the API would
answer 500 instead of a constraint error. A database migrated before this fix
gets the corrected function from ``0003_mehfil_id_trigger_errcode``.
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

POSTGRES_DOWN = f"""
DROP TRIGGER IF EXISTS {TRIGGER_NAME} ON {TABLE};
DROP FUNCTION IF EXISTS {TRIGGER_NAME}_fn();
"""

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


def _statements(connection, *, up: bool) -> str | None:  # noqa: ANN001
    vendor = connection.vendor
    if vendor == "postgresql":
        return POSTGRES_UP if up else POSTGRES_DOWN
    if vendor == "sqlite":
        return SQLITE_UP if up else SQLITE_DOWN
    return None


def create_trigger(apps, schema_editor):  # noqa: ANN001
    sql = _statements(schema_editor.connection, up=True)
    if sql:
        schema_editor.execute(sql)


def drop_trigger(apps, schema_editor):  # noqa: ANN001
    sql = _statements(schema_editor.connection, up=False)
    if sql:
        schema_editor.execute(sql)


class Migration(migrations.Migration):
    dependencies = [("mehfils", "0001_initial")]

    operations = [migrations.RunPython(create_trigger, drop_trigger)]
