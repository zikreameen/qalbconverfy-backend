"""Cursor pagination: stable under inserts, cheap on large tables."""

from __future__ import annotations

from rest_framework.pagination import CursorPagination


class DefaultCursorPagination(CursorPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 50
    ordering = ("-created_at", "id")
    cursor_query_param = "cursor"


class SecurityEventCursorPagination(DefaultCursorPagination):
    ordering = ("-created_at", "id")


class LoginSessionCursorPagination(DefaultCursorPagination):
    ordering = ("-last_seen", "id")
