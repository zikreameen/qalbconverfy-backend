"""Correct the Mehfil ID trigger on databases that already ran 0002.

``0002`` now creates the function with the right SQLSTATE, but a database that
migrated before the fix still holds the old body. ``CREATE OR REPLACE FUNCTION``
is idempotent, so this migration is safe on both fresh and already-migrated
databases; the trigger is recreated so it always points at the current function.
"""
from __future__ import annotations

from django.db import migrations

TABLE = "mehfils_mehfil"
TRIGGER_NAME = "mehfils_mehfil_id_immutable"
MESSAGE = "mehfil_id is immutable"

POSTGRES_FIX = f"""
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

POSTGRES_REVERT = f"""
CREATE OR REPLACE FUNCTION {TRIGGER_NAME}_fn() RETURNS trigger AS $$
BEGIN
    IF NEW.mehfil_id IS DISTINCT FROM OLD.mehfil_id THEN
        RAISE EXCEPTION '{MESSAGE}';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
"""


def apply_fix(apps, schema_editor):  # noqa: ANN001
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute(POSTGRES_FIX)


def revert_fix(apps, schema_editor):  # noqa: ANN001
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute(POSTGRES_REVERT)


class Migration(migrations.Migration):
    dependencies = [("mehfils", "0002_mehfil_id_immutable")]

    operations = [migrations.RunPython(apply_fix, revert_fix)]
