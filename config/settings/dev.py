"""Local development settings (never used in production)."""

from __future__ import annotations

from config.env import env_bool, env_str

from .base import *  # noqa: F403
from .base import REST_FRAMEWORK

DEBUG = True
SECRET_KEY = env_str("DJANGO_SECRET_KEY", "dev-only-insecure-secret-key-not-for-production")
ALLOWED_HOSTS = env_list(  # noqa: F405
    "DJANGO_ALLOWED_HOSTS",
    # 0.0.0.0 is the docker-compose service host name, not a public binding.
    ["localhost", "127.0.0.1", "0.0.0.0", "[::1]", "testserver"],  # noqa: S104  # nosec B104
)

# Cookies are not Secure over plain http://localhost.
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
SECURE_SSL_REDIRECT = False

EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

REST_FRAMEWORK = {
    **REST_FRAMEWORK,
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ],
}

INTERNAL_IPS = ["127.0.0.1"]
LOG_JSON = env_bool("LOG_JSON", False)

if env_bool("CELERY_TASK_ALWAYS_EAGER", False):
    CELERY_TASK_ALWAYS_EAGER = True
