"""Base settings shared by every environment.

Every secret and environment-specific value comes from an environment
variable; see ``.env.example``. ``DEBUG`` is false unless a dev/test settings
module explicitly turns it on.
"""

from __future__ import annotations

from pathlib import Path

from config.env import (
    INSECURE_DEV_SECRET,
    env_bool,
    env_int,
    env_list,
    env_str,
    parse_database_url,
)

BASE_DIR = Path(__file__).resolve().parent.parent.parent

# ---------------------------------------------------------------------------
# Core
# ---------------------------------------------------------------------------
SECRET_KEY = env_str("DJANGO_SECRET_KEY", INSECURE_DEV_SECRET)
DEBUG = env_bool("DJANGO_DEBUG", False)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", ["localhost", "127.0.0.1"])

PUBLIC_HOST = env_str("PUBLIC_HOST", "qalbconverfy.zeaipc.in")
PUBLIC_BASE_URL = env_str("PUBLIC_BASE_URL", f"https://{PUBLIC_HOST}")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third party
    "rest_framework",
    "drf_spectacular",
    "anymail",
    "allauth",
    "allauth.account",
    "allauth.headless",
    "allauth.mfa",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    # Local
    "apps.common",
    "apps.accounts",
    "apps.mehfils",
    "apps.media",
    "apps.content",
    "apps.social",
    "apps.engagement",
    "apps.discovery",
    "apps.notifications",
    "apps.moderation",
    "apps.integrations",
]

MIDDLEWARE = [
    "apps.common.middleware.RequestIDMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "apps.accounts.middleware.AuthRateLimitMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "apps.accounts.middleware.LoginSessionTouchMiddleware",
    "apps.common.middleware.AccessLogMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
DATABASES = {
    "default": parse_database_url(
        env_str("DATABASE_URL", "postgres://qalb:qalb@localhost:5432/qalbconverfy")
    )
}
DATABASES["default"].setdefault("ATOMIC_REQUESTS", False)
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------------------
# Cache / Redis
# ---------------------------------------------------------------------------
REDIS_URL = env_str("REDIS_URL", "redis://localhost:6379/0")
CACHE_URL = env_str("CACHE_URL", "redis://localhost:6379/1")
# A single free instance can run without Redis: set CACHE_URL=locmem and the
# per-process cache is used instead. Sessions still live in the database
# (cached_db), so logins survive a restart either way.
if CACHE_URL.startswith("locmem") or not CACHE_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "qalb-locmem",
            "KEY_PREFIX": "qalb",
            "TIMEOUT": 300,
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": CACHE_URL,
            "KEY_PREFIX": "qalb",
            "TIMEOUT": 300,
        }
    }
# Keys used by the rate limiter must never be evicted by unrelated traffic.
RATE_LIMIT_KEY_PREFIX = "qalb:rl"

# ---------------------------------------------------------------------------
# Auth / sessions
# ---------------------------------------------------------------------------
AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = [
    "allauth.account.auth_backends.AuthenticationBackend",
    "django.contrib.auth.backends.ModelBackend",
]

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.ScryptPasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
        "OPTIONS": {"user_attributes": ["email", "display_name"]},
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

SESSION_ENGINE = "django.contrib.sessions.backends.cached_db"
SESSION_COOKIE_NAME = "qalb_session"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SECURE = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_DOMAIN = None  # host-only cookie: never a wildcard domain
SESSION_COOKIE_PATH = "/"
SESSION_COOKIE_AGE = env_int("SESSION_COOKIE_AGE", 8 * 60 * 60)  # 8h idle expiry
SESSION_SAVE_EVERY_REQUEST = True  # sliding idle window
SESSION_EXPIRE_AT_BROWSER_CLOSE = False
SESSION_SERIALIZER = "django.contrib.sessions.serializers.JSONSerializer"

CSRF_COOKIE_NAME = "qalb_csrf"
CSRF_COOKIE_HTTPONLY = False  # the SPA reads it to send X-CSRFToken
CSRF_COOKIE_SECURE = True
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_TRUSTED_ORIGINS = env_list(
    "DJANGO_CSRF_TRUSTED_ORIGINS",
    [PUBLIC_BASE_URL, "http://localhost:8000", "http://localhost:3000"],
)
CSRF_FAILURE_VIEW = "apps.common.errors.csrf_failure"

# ---------------------------------------------------------------------------
# Transport security
# ---------------------------------------------------------------------------
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
# The Next.js frontend (Vercel) proxies /api/v1/* and /_allauth/* to us, so the
# socket address is the proxy. Trust exactly one X-Forwarded-For hop by default.
TRUST_X_FORWARDED_FOR = env_bool("TRUST_X_FORWARDED_FOR", True)
TRUSTED_PROXY_COUNT = env_int("TRUSTED_PROXY_COUNT", 1)
SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", False)
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
SECURE_HSTS_SECONDS = 0
X_FRAME_OPTIONS = "DENY"

# ---------------------------------------------------------------------------
# i18n / tz  (storage in UTC; Asia/Kolkata only in the frontend)
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "en"
LANGUAGES = [("en", "English"), ("hi", "Hindi"), ("ur", "Urdu")]
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------------------
# Static / media
# ---------------------------------------------------------------------------
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = env_str("MEDIA_ROOT", str(BASE_DIR / "var" / "media"))
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}
DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024

# ---------------------------------------------------------------------------
# Email
# ---------------------------------------------------------------------------
EMAIL_BACKEND = env_str("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = env_str("EMAIL_HOST", "localhost")
EMAIL_PORT = env_int("EMAIL_PORT", 1025)
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
EMAIL_TIMEOUT = env_int("EMAIL_TIMEOUT", 15)
# Brevo SMTP relay credentials (production picks SMTP when a password is set).
EMAIL_HOST_USER = env_str("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env_str("EMAIL_HOST_PASSWORD", "")
EMAIL_TIMEOUT = 10
# The sender is fixed in code, not an env var: Brevo only accepts a verified
# sender, and a typo in a dashboard variable is invisible until a user cannot
# verify their account. Change it here if the domain ever moves.
DEFAULT_FROM_EMAIL = "QalbConverfy <no-reply@em.qalbconverfy.zeaipc.in>"
SERVER_EMAIL = env_str("SERVER_EMAIL", "errors@qalbconverfy.zeaipc.in")
ANYMAIL = {"BREVO_API_KEY": env_str("ANYMAIL_BREVO_API_KEY", "")}

# ---------------------------------------------------------------------------
# Django REST Framework
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
        "rest_framework.parsers.FormParser",
        "rest_framework.parsers.MultiPartParser",
    ],
    "DEFAULT_PAGINATION_CLASS": "apps.common.pagination.DefaultCursorPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "apps.common.errors.api_exception_handler",
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "120/hour",
        "user": "3000/hour",
        "public_read": "120/min",
    },
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
    "UNAUTHENTICATED_USER": "django.contrib.auth.models.AnonymousUser",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "QalbConverfy API",
    "DESCRIPTION": (
        "Backend API for QalbConverfy (ZEAIPC). Authentication is cookie based: "
        "sign in through the allauth headless endpoints under /_allauth/browser/v1/ "
        "and send the X-CSRFToken header on unsafe requests."
    ),
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "SCHEMA_PATH_PREFIX": "/api/v1",
    "SERVERS": [{"url": PUBLIC_BASE_URL, "description": "Production"}],
    "SORT_OPERATIONS": False,
    # Two apps have a "kind" field with different choices; name them explicitly
    # so the generated schema stays stable and readable.
    "ENUM_NAME_OVERRIDES": {
        "ContentKindEnum": "apps.content.constants.ContentKind.choices",
        "MediaKindEnum": "apps.media.constants.MediaKind.choices",
        "ContentVisibilityEnum": "apps.content.constants.Visibility.choices",
        "MehfilVisibilityEnum": "apps.mehfils.constants.MehfilVisibility.choices",
        "ContentStatusEnum": "apps.content.constants.ContentStatus.choices",
        "ContentLanguageEnum": "apps.content.constants.ContentLanguage.choices",
        "AssetStatusEnum": "apps.media.constants.AssetStatus.choices",
    },
}

# ---------------------------------------------------------------------------
# allauth: headless accounts, MFA, Google
# ---------------------------------------------------------------------------
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*", "password2*"]
ACCOUNT_USER_MODEL_USERNAME_FIELD = None
ACCOUNT_EMAIL_VERIFICATION = "mandatory"
ACCOUNT_EMAIL_VERIFICATION_BY_CODE_ENABLED = True
# Product rule: 6-digit codes, no dashes, for every code we send.
NUMERIC_SIX_DIGIT_CODE = {"numeric": True, "length": 6, "dashed": False}
ACCOUNT_LOGIN_BY_CODE_FORMAT = NUMERIC_SIX_DIGIT_CODE
ACCOUNT_EMAIL_VERIFICATION_BY_CODE_FORMAT = NUMERIC_SIX_DIGIT_CODE
ACCOUNT_PASSWORD_RESET_BY_CODE_FORMAT = NUMERIC_SIX_DIGIT_CODE
ACCOUNT_EMAIL_VERIFICATION_BY_CODE_TIMEOUT = 600  # 10 minutes
ACCOUNT_EMAIL_VERIFICATION_BY_CODE_MAX_ATTEMPTS = 5
ACCOUNT_EMAIL_VERIFICATION_SUPPORTS_RESEND = True
ACCOUNT_LOGIN_BY_CODE_ENABLED = True
ACCOUNT_LOGIN_BY_CODE_TIMEOUT = 600
ACCOUNT_LOGIN_BY_CODE_MAX_ATTEMPTS = 5
ACCOUNT_PREVENT_ENUMERATION = True
ACCOUNT_UNIQUE_EMAIL = True
ACCOUNT_MAX_EMAIL_ADDRESSES = 3
ACCOUNT_PASSWORD_MIN_LENGTH = 10
ACCOUNT_LOGOUT_ON_PASSWORD_CHANGE = True
ACCOUNT_EMAIL_NOTIFICATIONS = True
ACCOUNT_EMAIL_SUBJECT_PREFIX = "[QalbConverfy] "
ACCOUNT_DEFAULT_HTTP_PROTOCOL = "https"
ACCOUNT_ADAPTER = "apps.accounts.adapters.AccountAdapter"
# NOTE: allauth's headless API uses its own input classes, so ACCOUNT_FORMS is
# not consulted for /_allauth/ requests. Registration with date of birth and
# consent is therefore implemented in apps/accounts/api/registration.py.
# allauth's own limiter is disabled: rate limiting is enforced by
# apps.accounts.throttling through Redis (per IP and per account).
ACCOUNT_RATE_LIMITS = {}

ALLAUTH_HEADLESS_ONLY = True
HEADLESS_ADAPTER = "apps.accounts.adapters.HeadlessAdapter"
HEADLESS_CLIENTS = ("browser",)
HEADLESS_FRONTEND_URLS = {
    "account_confirm_email": f"{PUBLIC_BASE_URL}/verify-email/{{key}}",
    "account_reset_password_from_key": f"{PUBLIC_BASE_URL}/reset-password/{{key}}",
    "socialaccount_login_error": f"{PUBLIC_BASE_URL}/auth/error",
}

MFA_SUPPORTED_TYPES = ["totp", "recovery_codes", "webauthn"]
MFA_TOTP_ISSUER = "QalbConverfy"
MFA_TOTP_DIGITS = 6
MFA_TOTP_PERIOD = 30
MFA_RECOVERY_CODE_COUNT = 10
MFA_PASSKEY_LOGIN_ENABLED = True
MFA_PASSKEY_SIGNUP_ENABLED = False
MFA_REAUTHENTICATION_REQUIRED = True

SOCIALACCOUNT_AUTO_SIGNUP = False  # DOB + consent are collected before an account exists
SOCIALACCOUNT_EMAIL_AUTHENTICATION = True
SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = False
SOCIALACCOUNT_QUERY_EMAIL = True
SOCIALACCOUNT_STORE_TOKENS = False
SOCIALACCOUNT_ADAPTER = "apps.accounts.adapters.SocialAccountAdapter"
SOCIALACCOUNT_PROVIDERS = {
    "google": {
        "APPS": [
            {
                "client_id": env_str("GOOGLE_CLIENT_ID", ""),
                "secret": env_str("GOOGLE_CLIENT_SECRET", ""),
                "key": "",
            }
        ],
        "SCOPE": ["profile", "email"],
        "AUTH_PARAMS": {"access_type": "online", "prompt": "select_account"},
        "OAUTH_PKCE_ENABLED": True,
        "VERIFIED_EMAIL": True,
    }
}

# ---------------------------------------------------------------------------
# Celery
# ---------------------------------------------------------------------------
CELERY_BROKER_URL = env_str("CELERY_BROKER_URL", "redis://localhost:6379/2")
CELERY_RESULT_BACKEND = env_str("CELERY_RESULT_BACKEND", "redis://localhost:6379/3")
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TIMEZONE = "UTC"
CELERY_TASK_TIME_LIMIT = 300
CELERY_TASK_SOFT_TIME_LIMIT = 240
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_TASK_ALWAYS_EAGER = False
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_BEAT_SCHEDULE = {
    "accounts-process-due-deletions": {
        "task": "apps.accounts.tasks.process_due_deletions",
        "schedule": 3600.0,
    },
    "content-publish-scheduled": {
        "task": "apps.content.tasks.publish_scheduled_content",
        "schedule": 60.0,
    },
    "content-expire-stories": {
        "task": "apps.content.tasks.expire_stories",
        "schedule": 900.0,
    },
    "social-reconcile-counters": {
        "task": "apps.social.tasks.reconcile_social_counters",
        "schedule": 3600.0,
    },
    "engagement-flush-views": {
        "task": "apps.engagement.tasks.flush_view_counts",
        "schedule": 60.0,
    },
    "discovery-refresh-trending": {
        "task": "apps.discovery.tasks.refresh_trending",
        "schedule": 300.0,
    },
    "notifications-relay-outbox": {
        "task": "apps.notifications.tasks.relay_outbox_events",
        "schedule": 30.0,
    },
    "notifications-purge-old": {
        "task": "apps.notifications.tasks.purge_old_notifications",
        "schedule": 86400.0,
    },
    "moderation-flag-overdue": {
        "task": "apps.moderation.tasks.flag_overdue_reports",
        "schedule": 600.0,
    },
}

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
LOG_LEVEL = env_str("LOG_LEVEL", "INFO")
LOG_JSON = env_bool("LOG_JSON", True)
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "structlog": {
            "()": "config.logging.build_formatter",
            "json_logs": LOG_JSON,
        }
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "structlog",
            "stream": "ext://sys.stdout",
        }
    },
    "root": {"handlers": ["console"], "level": LOG_LEVEL},
    "loggers": {
        "django.request": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        "django.security": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        "allauth": {"handlers": ["console"], "level": "WARNING", "propagate": False},
    },
}

# ---------------------------------------------------------------------------
# Sentry (only when a DSN is configured)
# ---------------------------------------------------------------------------
SENTRY_DSN = env_str("SENTRY_DSN", "")
SENTRY_ENVIRONMENT = env_str("SENTRY_ENVIRONMENT", "production")
SENTRY_TRACES_SAMPLE_RATE = env_int("SENTRY_TRACES_SAMPLE_RATE", 0)

# ---------------------------------------------------------------------------
# Product configuration
# ---------------------------------------------------------------------------
MIN_AGE = 13
ADULT_AGE = 18
ACCOUNT_DELETION_GRACE_DAYS = env_int("ACCOUNT_DELETION_GRACE_DAYS", 30)
EXPORT_LINK_TTL_SECONDS = env_int("EXPORT_LINK_TTL_SECONDS", 24 * 60 * 60)
EXPORT_FILE_TTL_SECONDS = env_int("EXPORT_FILE_TTL_SECONDS", 7 * 24 * 60 * 60)
TERMS_VERSION = env_str("TERMS_VERSION", "2026-01-01")
PRIVACY_VERSION = env_str("PRIVACY_VERSION", "2026-01-01")
GRIEVANCE_OFFICER_NAME = env_str("GRIEVANCE_OFFICER_NAME", "Grievance Officer, ZEAIPC")
GRIEVANCE_OFFICER_EMAIL = env_str("GRIEVANCE_OFFICER_EMAIL", "grievance@zeaipc.in")
GRIEVANCE_OFFICER_ADDRESS = env_str("GRIEVANCE_OFFICER_ADDRESS", "ZEAIPC, India")

# --- Uploads and media storage (M6) ----------------------------------------
MEDIA_STORAGE_PROVIDER = env_str("MEDIA_STORAGE_PROVIDER", "cloudinary")
UPLOAD_SIGNATURE_TTL_SECONDS = env_int("UPLOAD_SIGNATURE_TTL_SECONDS", 600)

CLOUDINARY_CLOUD_NAME = env_str("CLOUDINARY_CLOUD_NAME", "")
CLOUDINARY_API_KEY = env_str("CLOUDINARY_API_KEY", "")
CLOUDINARY_API_SECRET = env_str("CLOUDINARY_API_SECRET", "")
CLOUDINARY_UPLOAD_FOLDER = env_str("CLOUDINARY_UPLOAD_FOLDER", "qalbconverfy")

S3_ENDPOINT_URL = env_str("S3_ENDPOINT_URL", "")
S3_BUCKET = env_str("S3_BUCKET", "")
S3_REGION = env_str("S3_REGION", "auto")
S3_ACCESS_KEY_ID = env_str("S3_ACCESS_KEY_ID", "")
S3_SECRET_ACCESS_KEY = env_str("S3_SECRET_ACCESS_KEY", "")
S3_PUBLIC_BASE_URL = env_str("S3_PUBLIC_BASE_URL", "")

# Upload limits (bytes). Enforced at sign time and again on content create.
MEDIA_IMAGE_MAX_BYTES = env_int("MEDIA_IMAGE_MAX_BYTES", 10 * 1024 * 1024)
MEDIA_VIDEO_MAX_BYTES = env_int("MEDIA_VIDEO_MAX_BYTES", 512 * 1024 * 1024)
MEDIA_AUDIO_MAX_BYTES = env_int("MEDIA_AUDIO_MAX_BYTES", 64 * 1024 * 1024)

# --- Content (M6) -----------------------------------------------------------
CONTENT_CAPTION_MAX = env_int("CONTENT_CAPTION_MAX", 2200)
CONTENT_MAX_HASHTAGS = env_int("CONTENT_MAX_HASHTAGS", 30)
CONTENT_MAX_MENTIONS = env_int("CONTENT_MAX_MENTIONS", 20)
CONTENT_POST_MAX_MEDIA = env_int("CONTENT_POST_MAX_MEDIA", 10)
CONTENT_LOOP_MAX_DURATION_SECONDS = env_int("CONTENT_LOOP_MAX_DURATION_SECONDS", 180)
CONTENT_VIDEO_MAX_DURATION_SECONDS = env_int("CONTENT_VIDEO_MAX_DURATION_SECONDS", 7200)
CONTENT_VIDEO_TITLE_MAX = env_int("CONTENT_VIDEO_TITLE_MAX", 100)
CONTENT_VIDEO_DESCRIPTION_MAX = env_int("CONTENT_VIDEO_DESCRIPTION_MAX", 5000)
CONTENT_STORY_MAX_DURATION_SECONDS = env_int("CONTENT_STORY_MAX_DURATION_SECONDS", 60)
CONTENT_STORY_TTL_HOURS = env_int("CONTENT_STORY_TTL_HOURS", 24)
CONTENT_ALLOWED_IMAGE_MIMES = env_list(
    "CONTENT_ALLOWED_IMAGE_MIMES",
    ["image/jpeg", "image/png", "image/webp", "image/avif", "image/gif"],
)
CONTENT_ALLOWED_VIDEO_MIMES = env_list(
    "CONTENT_ALLOWED_VIDEO_MIMES", ["video/mp4", "video/quicktime", "video/webm"]
)
CONTENT_ALLOWED_AUDIO_MIMES = env_list(
    "CONTENT_ALLOWED_AUDIO_MIMES", ["audio/mpeg", "audio/mp4", "audio/aac", "audio/wav"]
)
# M7 implementation of the content visibility seam (followers, close friends,
# private Mehfils, blocks). Set it empty to fall back to public-only reads.
# --- Sarvam AI (M11) -------------------------------------------------------
# Off by default: without a key every AI feature degrades to a no-op instead of
# failing a request, and the cost caps below still apply.
INTERNAL_CRON_TOKEN = env_str("INTERNAL_CRON_TOKEN", "")
SARVAM_ENABLED = env_bool("SARVAM_ENABLED", False)
SARVAM_API_KEY = env_str("SARVAM_API_KEY", "")
SARVAM_BASE_URL = env_str("SARVAM_BASE_URL", "https://api.sarvam.ai")
SARVAM_TIMEOUT_SECONDS = env_int("SARVAM_TIMEOUT_SECONDS", 20)
SARVAM_MAX_RETRIES = env_int("SARVAM_MAX_RETRIES", 2)
SARVAM_DAILY_CALL_CAP = env_int("SARVAM_DAILY_CALL_CAP", 5000)
SARVAM_MONTHLY_CHAR_CAP = env_int("SARVAM_MONTHLY_CHAR_CAP", 5_000_000)
SARVAM_TRANSLATION_CACHE_SECONDS = env_int("SARVAM_TRANSLATION_CACHE_SECONDS", 604800)

# --- Notifications and moderation (M10) ------------------------------------
NOTIFICATIONS_PUSH_PROVIDER = env_str(
    "NOTIFICATIONS_PUSH_PROVIDER", "apps.notifications.push.LoggingPushProvider"
)
NOTIFICATIONS_RELAY_BATCH = env_int("NOTIFICATIONS_RELAY_BATCH", 200)
NOTIFICATIONS_RETENTION_DAYS = env_int("NOTIFICATIONS_RETENTION_DAYS", 90)
MODERATION_SLA_HOURS = env_int("MODERATION_SLA_HOURS", 3)
GRIEVANCE_OFFICER_NAME = env_str("GRIEVANCE_OFFICER_NAME", "Arman Ansari")
GRIEVANCE_OFFICER_EMAIL = env_str("GRIEVANCE_OFFICER_EMAIL", "grievance@qalbconverfy.zeaipc.in")
GRIEVANCE_OFFICER_PHONE = env_str("GRIEVANCE_OFFICER_PHONE", "")
GRIEVANCE_OFFICER_ADDRESS = env_str("GRIEVANCE_OFFICER_ADDRESS", "ZEAIPC, India")

# --- Discovery (M9) --------------------------------------------------------
SEARCH_BACKEND = env_str("SEARCH_BACKEND", "apps.discovery.search_backends.DatabaseSearchBackend")
FEED_PAGE_SIZE = env_int("FEED_PAGE_SIZE", 20)
FEED_CACHE_SECONDS = env_int("FEED_CACHE_SECONDS", 60)
TRENDING_REFRESH_LIMIT = env_int("TRENDING_REFRESH_LIMIT", 2000)
TRENDING_MAX_AGE_DAYS = env_int("TRENDING_MAX_AGE_DAYS", 7)
TRENDING_GRAVITY = 1.5
TRENDING_WEIGHTS = {
    "like": 1.0,
    "comment": 2.0,
    "save": 3.0,
    "repost": 4.0,
    "view": 0.1,
}
ENGAGEMENT_COMMENT_EDIT_WINDOW_MINUTES = env_int("ENGAGEMENT_COMMENT_EDIT_WINDOW_MINUTES", 15)
ENGAGEMENT_VIEW_DEDUPE_SECONDS = env_int("ENGAGEMENT_VIEW_DEDUPE_SECONDS", 86400)
ENGAGEMENT_VIEW_FLUSH_SECONDS = env_int("ENGAGEMENT_VIEW_FLUSH_SECONDS", 60)
CONTENT_VISIBILITY_HOOK = env_str(
    "CONTENT_VISIBILITY_HOOK", "apps.social.visibility.filter_visible_content"
)

# --- Mehfil (public creator profile) ---------------------------------------
MEHFIL_MAX_LINKS = env_int("MEHFIL_MAX_LINKS", 5)
MEHFIL_HANDLE_CHANGE_LIMIT = env_int("MEHFIL_HANDLE_CHANGE_LIMIT", 2)
MEHFIL_HANDLE_CHANGE_WINDOW_DAYS = env_int("MEHFIL_HANDLE_CHANGE_WINDOW_DAYS", 14)
MEHFIL_HANDLE_RESERVATION_DAYS = env_int("MEHFIL_HANDLE_RESERVATION_DAYS", 90)
MEHFIL_PUBLIC_CACHE_SECONDS = env_int("MEHFIL_PUBLIC_CACHE_SECONDS", 60)
MEHFIL_SUBDOMAIN_ENABLED = env_bool("MEHFIL_SUBDOMAIN_ENABLED", True)
# Dotted path to a callable returning an iterable of blocked lowercase words.
MEHFIL_BLOCKED_WORDS_PROVIDER = env_str("MEHFIL_BLOCKED_WORDS_PROVIDER", "")
SUPPORT_EMAIL = env_str("SUPPORT_EMAIL", "support@qalbconverfy.zeaipc.in")

# Rate limits enforced by apps.accounts.middleware.AuthRateLimitMiddleware.
# Values are (max_requests, window_seconds) per scope and per dimension.
AUTH_RATE_LIMITS = {
    "login": {"ip": (20, 300), "account": (5, 300)},
    "login_code_verify": {"ip": (30, 600), "account": (10, 600)},
    "signup": {"ip": (10, 3600)},
    "password_reset": {"ip": (10, 3600), "account": (5, 3600)},
    "email_verify": {"ip": (20, 600), "account": (10, 600)},
    "otp_send": {"ip": (10, 3600), "account": (5, 3600)},
    "social_login": {"ip": (30, 600)},
    "follow": {"account": (120, 3600)},
    "engagement": {"account": (600, 3600)},
    "ai": {"account": (60, 3600)},
}
AUTH_RATE_LIMIT_EXEMPT_IPS = env_list("AUTH_RATE_LIMIT_EXEMPT_IPS", [])

# ---------------------------------------------------------------------------
# Observability helpers
# ---------------------------------------------------------------------------
REQUEST_ID_HEADER = "HTTP_X_REQUEST_ID"
REQUEST_ID_RESPONSE_HEADER = "X-Request-ID"
