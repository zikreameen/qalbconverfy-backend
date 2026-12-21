"""PostgreSQL-only search indexes.

``pg_trgm`` powers fuzzy handle/name search; a GIN index on
``to_tsvector('simple', caption)`` matches what ``SearchVector(config="simple")``
builds at query time. SQLite (the offline test run) skips all of it — the search
backend falls back to ``icontains`` there.
"""
from __future__ import annotations

from django.db import migrations, transaction

# Full-text indexes need no extension and are always created.
UP_FTS = """
CREATE INDEX IF NOT EXISTS content_caption_fts
    ON content_content USING gin (to_tsvector('simple', caption));

CREATE INDEX IF NOT EXISTS content_title_fts
    ON content_content USING gin (to_tsvector('simple', title));
"""

# Trigram indexes need the pg_trgm contrib module. It ships with the official
# postgres images but not with every embedded build, so it is best-effort: the
# search backend detects the extension and falls back to ILIKE when missing.
UP_TRGM = """
CREATE INDEX IF NOT EXISTS mehfils_handle_trgm
    ON mehfils_mehfil USING gin (handle gin_trgm_ops);

CREATE INDEX IF NOT EXISTS mehfils_name_trgm
    ON mehfils_mehfil USING gin (name gin_trgm_ops);
"""

DOWN = """
DROP INDEX IF EXISTS content_caption_fts;
DROP INDEX IF EXISTS content_title_fts;
DROP INDEX IF EXISTS mehfils_handle_trgm;
DROP INDEX IF EXISTS mehfils_name_trgm;
"""


def create_indexes(apps, schema_editor):  # noqa: ANN001
    if schema_editor.connection.vendor != "postgresql":
        return
    schema_editor.execute(UP_FTS)
    try:
        # A savepoint keeps a failed extension install from poisoning the
        # migration transaction (PostgreSQL aborts the whole block otherwise).
        with transaction.atomic():
            schema_editor.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm;")
            schema_editor.execute(UP_TRGM)
    except Exception:  # noqa: BLE001 - contrib may be absent; FTS still works
        import structlog

        structlog.get_logger(__name__).warning("discovery.pg_trgm_unavailable")


def drop_indexes(apps, schema_editor):  # noqa: ANN001
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute(DOWN)


class Migration(migrations.Migration):
    dependencies = [("content", "0001_initial"), ("mehfils", "0005_restore_mehfil_id_trigger")]

    operations = [migrations.RunPython(create_indexes, drop_indexes)]
