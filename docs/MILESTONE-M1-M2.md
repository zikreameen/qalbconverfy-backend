# Milestone report — M1 and M2

## File tree

```
qalbconverfy-backend/
├── .env.example
├── .github/workflows/ci.yml
├── .gitignore  .dockerignore  .pre-commit-config.yaml
├── Dockerfile  docker-compose.yml  gunicorn.conf.py
├── manage.py  pyproject.toml  conftest.py  README.md
├── config/
│   ├── __init__.py  celery.py  asgi.py  wsgi.py  urls.py
│   ├── env.py  logging.py
│   └── settings/{__init__,base,dev,prod,test}.py
├── apps/
│   ├── common/
│   │   ├── apps.py  middleware.py  health.py  errors.py
│   │   └── pagination.py  idempotency.py
│   └── accounts/
│       ├── apps.py  constants.py  models.py  validators.py  utils.py
│       ├── throttling.py  middleware.py  adapters.py  signals.py
│       ├── services.py  selectors.py  tasks.py  email.py  tokens.py  admin.py
│       ├── migrations/0001_initial.py
│       ├── api/{serializers.py, views.py, registration.py, urls.py}
│       └── tests/{test_models,test_registration,test_auth_flows,test_throttling,
│                 test_sessions,test_me_api,test_lifecycle,test_export,test_admin}.py
├── tests/{test_common.py, test_env.py, test_validation_and_errors.py}
└── docs/{API.md, MILESTONE-M1-M2.md}
```

## Commands

```bash
uv sync
cp .env.example .env
uv run python manage.py migrate
uv run python manage.py runserver          # http://localhost:8000
uv run pytest                              # 136 tests, 90.82 % coverage
uv run ruff check . && uv run ruff format --check .
uv run mypy apps config
uv run bandit -c pyproject.toml -r apps config
DJANGO_SETTINGS_MODULE=config.settings.prod DJANGO_SECRET_KEY=... \
  DJANGO_ALLOWED_HOSTS=qalbconverfy.zeaipc.in uv run python manage.py check --deploy
docker compose up --build
```

## Assumptions

1. allauth headless cannot carry date of birth / consent at signup (its inputs
   are not extensible via `ACCOUNT_FORMS`), so signup, email verification and
   Google onboarding are implemented in `apps/accounts/api/registration.py`
   using allauth's `EmailAddress` and login flow. Everything else is headless
   allauth.
2. `date_of_birth` is nullable only for the Google-signup → onboarding window;
   `onboarding_completed_at` gates product features, and an under-13 onboarding
   deletes the account.
3. `LoginSession` replaces allauth's usersessions app as the device-session
   source of truth (product-specific fields and endpoints).
4. Emails are stored lower-cased with a case-insensitive unique constraint.
5. Email delivery uses django-anymail/Brevo in production, console in dev,
   locmem in tests; the SMTP failure path never fails a signup.
6. `/_allauth/` is kept at allauth's default prefix; product endpoints live at
   `/api/v1/`.
7. mypy runs with django-stubs but without `strict` (DRF types `request.user`
   as `User | AnonymousUser`).

## Self-review — security

| Risk | Mitigation |
| --- | --- |
| User enumeration | Same answer for signup / reset / resend; the "account exists" mail goes to the address owner |
| Credential brute force | Redis limits per IP and per hashed account on every auth entry point; allauth's own limiter disabled |
| Session theft | HttpOnly + Secure + SameSite=Lax host-only cookies, 8 h idle expiry, server-side revocation on every device action |
| CSRF | Session auth + CSRF for all unsafe methods; JSON `csrf_failed` envelope |
| OTP brute force | 6 digits, 10 min, 5 attempts, hash-only storage, old codes invalidated on reissue |
| Privilege escalation | `role`, `status`, `is_monetized` never writable through `/me`; admin is staff-only with audit events |
| Data retention | 30-day grace period, anonymisation task scrubs email/name/DOB/sessions/consents/allauth rows |
| PII in logs | structlog binds `user_id` and `request_id` only; event metadata scrubbed by key pattern |
| Transport | HSTS (1 year, preload, subdomains), SSL redirect, `check --deploy` clean |
| Supply chain | ruff, mypy, bandit, pip-audit in CI; no `SECRET_KEY` defaults in prod |

Open items for M5: per-endpoint structured audit of admin querysets, CSP headers
for the SPA, and a formal threat model for the Mehfil subdomain surface.

## Self-review — scalability

- Cursor pagination on every list endpoint; indexes on every lookup path
  (`user`, `status`, `type`, `-created_at`, `session_key`).
- Device last-seen writes are one conditional UPDATE per minute per session,
  not one per request.
- Rate limiting lives in Redis, not the database, so auth floods never touch
  Postgres.
- Exports are Celery jobs writing to storage with signed, expiring URLs; the
  request path only creates a row.
- Public read endpoints are the M3 concern (Redis 60 s cache + ETag); the
  accounts surface is authenticated and uncached by design.
- `select_related`/`prefetch_related` are unnecessary in M2 (no list joins), and
  `assertNumQueries` tests land with M3's public API.
