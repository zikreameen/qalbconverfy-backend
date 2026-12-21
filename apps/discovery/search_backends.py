"""Search backend seam.

The shipped implementation is PostgreSQL full text + ``pg_trgm``; a hosted
engine (Meilisearch / OpenSearch) can be dropped in by setting
``SEARCH_BACKEND`` to a dotted path. The stub below is deliberately not
implemented: it fails loudly instead of pretending to search.
"""

from __future__ import annotations

from typing import Protocol

from django.conf import settings
from django.db.models import Q, QuerySet
from django.utils.module_loading import import_string

from apps.content.models import Content
from apps.mehfils.models import Mehfil


class SearchBackend(Protocol):
    name: str

    def search_content(self, queryset: QuerySet[Content], query: str) -> QuerySet[Content]: ...

    def search_mehfils(self, queryset: QuerySet[Mehfil], query: str) -> QuerySet[Mehfil]: ...


class DatabaseSearchBackend:
    """PostgreSQL full text for captions, trigram-friendly lookups for Mehfils.

    On SQLite (the offline test run) the same API degrades to ``icontains`` so
    the endpoints behave identically; only the ranking differs.
    """

    name = "database"

    def __init__(self) -> None:
        from django.db import connection

        self.is_postgres = connection.vendor == "postgresql"
        self.has_trigram = self.is_postgres and self._trigram_installed()

    @staticmethod
    def _trigram_installed() -> bool:
        from django.db import connection

        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1 FROM pg_extension WHERE extname = 'pg_trgm'")
                return cursor.fetchone() is not None
        except Exception:
            return False

    def search_content(self, queryset: QuerySet[Content], query: str) -> QuerySet[Content]:
        text = (query or "").strip()
        if not text:
            return queryset.none()
        if not self.is_postgres:
            return queryset.filter(caption__icontains=text)

        from django.contrib.postgres.search import SearchQuery, SearchRank, SearchVector

        vector = SearchVector("caption", "title", config="simple")
        search_query = SearchQuery(text, config="simple", search_type="websearch")
        return (
            queryset.annotate(rank=SearchRank(vector, search_query))
            .filter(rank__gt=0.0)
            .order_by("-rank", "-published_at")
        )

    def search_mehfils(self, queryset: QuerySet[Mehfil], query: str) -> QuerySet[Mehfil]:
        text = (query or "").strip()
        if not text:
            return queryset.none()
        if not self.is_postgres or not self.has_trigram:
            return queryset.filter(Q(handle__icontains=text) | Q(name__icontains=text))

        from django.contrib.postgres.search import TrigramSimilarity

        return (
            queryset.annotate(
                similarity=TrigramSimilarity("handle", text) + TrigramSimilarity("name", text)
            )
            .filter(Q(handle__icontains=text) | Q(name__icontains=text) | Q(similarity__gt=0.2))
            .order_by("-similarity")
        )


class MeilisearchSearchBackend:
    """Swap point for a hosted engine — intentionally unimplemented."""

    name = "meilisearch"

    def __init__(self) -> None:
        raise NotImplementedError(
            "Meilisearch/OpenSearch is not implemented in M9. Keep "
            "SEARCH_BACKEND=apps.discovery.search_backends.DatabaseSearchBackend "
            "until the engine is provisioned."
        )

    def search_content(self, queryset: QuerySet[Content], query: str) -> QuerySet[Content]:
        raise NotImplementedError

    def search_mehfils(self, queryset: QuerySet[Mehfil], query: str) -> QuerySet[Mehfil]:
        raise NotImplementedError


def get_search_backend() -> SearchBackend:
    path = getattr(
        settings,
        "SEARCH_BACKEND",
        "apps.discovery.search_backends.DatabaseSearchBackend",
    )
    return import_string(path)()
