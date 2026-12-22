"""Production settings. ``manage.py check --deploy`` must be clean here."""

from __future__ import annotations

from django.core.exceptions import ImproperlyConfigured

from config.env import INSECURE_DEV_SECRET, env_int, env_list, env_str

from .base import *  # noqa: F403

DEBUG = False

SECRET_KEY = env_str("DJANGO_SECRET_KEY", required=True)
if SECRET_KEY == INSECURE_DEV_SECRET or len(SECRET_KEY) < 50:
    raise ImproperlyConfigured(
        "DJANGO_SECRET_KEY must be a unique value of at least 50 characters in production"
    )

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS")
if not ALLOWED_HOSTS:
    raise ImproperlyConfigured("DJANGO_ALLOWED_HOSTS must be set in production")

CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS", [PUBLIC_BASE_URL])  # noqa: F405

# --- Transport security -----------------------------------------------------
# TLS terminates at the platform edge. Keep the redirect on, but allow it to be
# switched off: if a proxy forwards requests without `X-Forwarded-Proto: https`,
# Django would redirect to the *public* host, the proxy would forward again, and
# the browser sees ERR_TOO_MANY_REDIRECTS.
SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", True)  # noqa: F405
SECURE_HSTS_SECONDS = env_int("SECURE_HSTS_SECONDS", 31536000)
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"

# --- Static files -----------------------------------------------------------
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

# --- Email ------------------------------------------------------------------
# Brevo needs a key. Without one, signup verification would silently fail and
# nobody could log in (verification is mandatory), so fall back to the console
# backend and say so loudly: the 6-digit code then appears in the service logs.
import structlog as _structlog  # noqa: E402

_email_log = _structlog.get_logger(__name__)

if ANYMAIL.get("BREVO_API_KEY"):  # noqa: F405
    # Brevo REST API (anymail). Preferred: no SMTP ports to unblock.
    EMAIL_BACKEND = "anymail.backends.brevo.EmailBackend"
elif EMAIL_HOST_PASSWORD:  # noqa: F405 - from base import *
    # Brevo SMTP relay. Only the password is mandatory: with the default host we
    # point at Brevo so a single variable is enough to turn email on.
    if EMAIL_HOST == "localhost":  # noqa: F405
        EMAIL_HOST = "smtp-relay.brevo.com"  # noqa: F405
        EMAIL_PORT = 587  # noqa: F405
    EMAIL_USE_TLS = True  # noqa: F405
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    _email_log.info("email.backend_selected", backend="smtp", host=EMAIL_HOST)  # noqa: F405
else:
    EMAIL_BACKEND = env_str("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
    _email_log.warning(
        "email.not_configured",
        detail=(
            "Neither ANYMAIL_BREVO_API_KEY nor EMAIL_HOST_PASSWORD is set: "
            "verification codes are printed to the service log instead of mailed. "
            f"Sender is {DEFAULT_FROM_EMAIL}."  # noqa: F405
        ),
    )

# --- Logging / errors -------------------------------------------------------
LOG_JSON = True
LOGGING["loggers"]["django.request"]["level"] = "ERROR"  # noqa: F405

ADMINS = [("ZEAIPC Operations", env_str("OPS_EMAIL", "ops@zeaipc.in"))]

# --- Sentry -----------------------------------------------------------------
if SENTRY_DSN:  # noqa: F405
    import sentry_sdk
    from sentry_sdk.integrations.celery import CeleryIntegration
    from sentry_sdk.integrations.django import DjangoIntegration
    from sentry_sdk.integrations.redis import RedisIntegration

    sentry_sdk.init(
        dsn=SENTRY_DSN,  # noqa: F405
        environment=SENTRY_ENVIRONMENT,  # noqa: F405
        integrations=[DjangoIntegration(), CeleryIntegration(), RedisIntegration()],
        traces_sample_rate=SENTRY_TRACES_SAMPLE_RATE / 100,  # noqa: F405
        send_default_pii=False,
        release=env_str("SENTRY_RELEASE", "") or None,
    )

# Behind the Vercel/Next.js proxy: the Host header is the public host, and the
# client address comes from TRUSTED_PROXY_COUNT hops of X-Forwarded-For.
USE_X_FORWARDED_HOST = False
