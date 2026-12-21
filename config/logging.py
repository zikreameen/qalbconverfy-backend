"""Structured JSON logging.

Stdlib ``logging`` is the transport; ``structlog`` renders the payload. Every
record carries the request id bound by ``apps.common.middleware``. Emails,
tokens, OTPs and passwords are never logged: callers pass identifiers such as
``user_id`` only.
"""

from __future__ import annotations

import logging
import sys
from typing import Any

import structlog


def configure_structlog() -> None:
    """Configure structlog once per process. Idempotent."""
    if getattr(configure_structlog, "_configured", False):
        return
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.stdlib.add_log_level,
            structlog.stdlib.add_logger_name,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )
    configure_structlog._configured = True  # type: ignore[attr-defined]


def _shared_processors() -> list[Any]:
    return [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]


def build_formatter(*, json_logs: bool = True) -> logging.Formatter:
    """Return a stdlib formatter that renders through structlog.

    Used by ``LOGGING["formatters"]["structlog"]`` via the ``()`` factory key.
    """
    configure_structlog()
    renderer: Any = (
        structlog.processors.JSONRenderer()
        if json_logs
        else structlog.dev.ConsoleRenderer(colors=sys.stderr.isatty())
    )
    return structlog.stdlib.ProcessorFormatter(
        processor=renderer,
        foreign_pre_chain=_shared_processors(),
    )


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    return structlog.get_logger(name)
