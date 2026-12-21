"""ASGI entrypoint (gunicorn uvicorn workers, Channels-ready)."""

from __future__ import annotations

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")

# The Django ASGI application must be built before Channels routing is imported
# so the app registry is populated. Channels routing is added in M3.
application = get_asgi_application()
