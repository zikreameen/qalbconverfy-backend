"""QalbConverfy backend package.

The Celery application is imported here so that ``@shared_task`` binds to the
project app (and therefore to the ``CELERY_*`` Django settings) instead of a
default app pointed at amqp://localhost.
"""

from __future__ import annotations

from config.celery import app as celery_app

__all__ = ("celery_app",)
