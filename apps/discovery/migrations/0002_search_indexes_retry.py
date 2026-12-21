"""Ensure the full-text indexes exist.

``0001`` created them best-effort; on a PostgreSQL build without the
``pg_trgm`` contrib module the extension step raised and the whole block was
skipped, leaving no index at all. This migration creates the full-text indexes
unconditionally (they need no extension) and retries the trigram ones only when
the extension is present. Idempotent on both fresh and already-migrated
databases.
"""
from __future__ import annotations

from django.db import migrations, transaction

FTS = """
CREATE INDEX IF NOT EXISTS content_caption_fts
    ON content_content USING gin (to_tsvector('simple', caption));

CREATE INDEX IF NOT EXISTS content_title_fts
    ON content_content USING gin (to_tsvector('simple', title));
"""

TRGM = """
CREATE INDEX IF NOT EXISTS mehfils_handle_trgm
    ON mehfils_mehfil USING gin (handle gin_trgm_ops);

CREATE INDEX IF NOT EXISTS mehfils_name_trgm
    ON mehfils_mehfil USING gin (name gin_trgm_ops);
"""


def ensure_indexes(apps, schema_editor):  # noqa: ANN001
    if schema_editor.connection.vendor != "postgresql":
        return
    schema_editor.execute(FTS)
    try:
        with transaction.atomic():
            with schema_editor.connection.cursor() as cursor:
                cursor.execute("SELECT 1 FROM pg_extension WHERE extname = 'pg_trgm'")
                has_trgm = cursor.fetchone() is not None
            if has_trgm:
                schema_editor.execute(TRGM)
    except Exception:  # noqa: BLE001 - optional module; FTS already created
        import structlog

        structlog.get_logger(__name__).warning("discovery.trgm_skipped")


class Migration(migrations.Migration):
    dependencies = [("discovery", "0001_search_indexes")]

    operations = [migrations.RunPython(ensure_indexes, migrations.RunPython.noop)]
