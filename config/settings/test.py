"""Test settings: deterministic, no external services required."""

from __future__ import annotations

import tempfile

from config.env import env_str, parse_database_url

from .base import *  # noqa: F403

DEBUG = False
SECRET_KEY = "test-secret-key-not-used-anywhere-else-0123456789abcdefghijklmnop"  # nosec B105

ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1", ".qalbconverfy.zeaipc.in"]

# CI sets TEST_DATABASE_URL to the Postgres service; locally SQLite keeps the
# suite runnable without a database server.
DATABASES = {"default": parse_database_url(env_str("TEST_DATABASE_URL", "sqlite:///:memory:"))}
DATABASES["default"]["TEST"] = {"NAME": "test_qalbconverfy"}

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "qalb-tests",
        "KEY_PREFIX": "qalb",
    }
}

# Fast hashers: Argon2 is exercised by a dedicated test that checks the hasher id.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
    "django.contrib.auth.hashers.Argon2PasswordHasher",
]

EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
MEDIA_ROOT = tempfile.mkdtemp(prefix="qalb-test-media-")

CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_BROKER_URL = "memory://"
CELERY_RESULT_BACKEND = "cache+memory://"

SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_SSL_REDIRECT = False
LOG_LEVEL = "CRITICAL"
LOG_JSON = False

# Keep rate limits tight and explicit so tests are readable.
AUTH_RATE_LIMITS = {
    "login": {"ip": (20, 300), "account": (5, 300)},
    "login_code_verify": {"ip": (30, 600), "account": (10, 600)},
    "signup": {"ip": (10, 3600)},
    "password_reset": {"ip": (10, 3600), "account": (5, 3600)},
    "email_verify": {"ip": (20, 600), "account": (10, 600)},
    "otp_send": {"ip": (10, 3600), "account": (5, 3600)},
    "social_login": {"ip": (30, 600)},
}
