# QalbConverfy backend

Backend for **QalbConverfy**, an Instagram + YouTube hybrid social platform by
ZEAIPC. Django 5.2 LTS + DRF + allauth headless, Postgres 16, Redis, Celery.

**Status:** M1-M12 are complete — skeleton, accounts, mehfils, OpenAPI/contract,
hardening, content, and the social graph (follows, requests, blocks, mutes,
Qalb Circles close friends, private Mehfils, visibility enforcement).
**591 tests pass on SQLite (6 skipped: 4 Redis-only, 1 SQLite concurrency,
1 PostgreSQL full-text) and 597 on PostgreSQL 16 + Redis 7**, coverage 91.3 %,
ruff/mypy/bandit/pip-audit clean, `makemigrations --check` and
`check --deploy` clean. All ten milestones are in; M5-style self-review notes
live in `docs/MILESTONE-*.md`.

---

## 1. Quick start

### With Docker (everything included)

```bash
cp .env.example .env            # optional: compose already sets dev values
docker compose up --build       # api, worker, beat, postgres, redis, mailpit
docker compose exec api python manage.py createsuperuser
```

- API: http://localhost:8000
- Mail (Mailpit UI): http://localhost:8025
- OpenAPI docs: http://localhost:8000/api/docs/

### Without Docker (uv + local Postgres/Redis)

```bash
uv sync                                   # installs deps incl. dev group
cp .env.example .env                      # then edit DATABASE_URL / CACHE_URL
uv run python manage.py migrate
uv run python manage.py runserver
uv run celery -A config worker -l info    # in a second shell
```

## 2. Everyday commands

```bash
uv run pytest                     # full suite + coverage gate (90 %)
uv run pytest -q --no-cov         # fast run
uv run ruff check . --fix         # lint
uv run ruff format .              # format
uv run mypy apps config           # types (django-stubs + DRF stubs)
uv run bandit -c pyproject.toml -r apps config
uv run python manage.py check --deploy --settings=config.settings.prod
uv run python manage.py spectacular --validate --fail-on-warn --file docs/openapi.yml
uv run python manage.py seed_demo --users 5                   # demo data (DEBUG only)
```

The test suite runs on SQLite by default so it works offline; CI sets
`TEST_DATABASE_URL` to a real Postgres 16 service.

## 3. Layout

```
config/                 settings (base/dev/prod/test), urls, asgi/wsgi, celery, logging, env helpers
apps/common/            request-id + access-log middleware, health probes, error envelope,
                        cursor pagination, Idempotency-Key decorator
apps/accounts/          user model, sessions, security events, consent, lifecycle, export,
                        allauth adapters + signals, Redis rate limiting, admin, tests
apps/mehfils/           Mehfil model, Luhn Mehfil IDs, handle rules + reservation,
                        subdomain eligibility, public API with cache + ETag, admin, tests
apps/media/             MediaAsset, Cloudinary signed + S3 presigned uploads,
                        POST /api/v1/uploads/sign, asset ownership checks
apps/content/           Content (post/loop/video/story/community), media rows,
                        hashtags + mentions (Unicode), playlists, scheduling,
                        visibility seam, API, admin, tests
apps/social/            Follow/Block/Mute/CloseFriend edges, follow requests,
                        counters + reconciliation, visibility rules (M7), API, tests
apps/engagement/        Likes, comments (threads, pin, edit window), saves +
                        collections, reposts, Redis view counting, outbox (M8)
apps/discovery/         Following feed, trending in a Redis sorted set, hashtag
                        pages, search (Postgres FTS + pg_trgm), k6 script (M9)
apps/notifications/     Outbox relay, preferences, quiet hours, digests, devices (M10)
apps/moderation/        Reports with a 3-hour SLA, actions, appeals, grievance (M10)
apps/integrations/      Sarvam client: translate, TTS, STT, moderation hint (M11)
frontend/               Next.js 15 app: landing, auth, feed, explore, profile,
                        post, notifications, settings, moderation (M12)
                        Vercel-ready: frontend/vercel.json + frontend/DEPLOYMENT.md
tests/                  cross-cutting tests (health, env parsing, error envelope)
.github/workflows/ci.yml  ruff, mypy, bandit, pip-audit, deploy checks, pytest, docker build
```

## 4. Settings and secrets

Settings are split into `base`, `dev`, `prod`, `test`. Every secret comes from
an environment variable (see `.env.example`); `config/env.py` does the parsing
and deliberately tiny `.env` loading.

`config.settings.prod` refuses to start with a missing, short or placeholder
`DJANGO_SECRET_KEY`, and `manage.py check --deploy` is clean under it (CI
enforces `--fail-level WARNING`).

Notable defaults:

| Area | Value |
| --- | --- |
| Session cookie | `qalb_session`, HttpOnly, Secure, SameSite=Lax, host-only, 8 h idle sliding window |
| CSRF | `qalb_csrf`, Secure, `X-CSRFToken` header, JSON 403 envelope |
| Password hashing | Argon2 first, minimum length 10, common/similarity/numeric validators |
| Time | stored in UTC; Asia/Kolkata only in the frontend |
| OTP | 6 digits, 10 minutes, 5 attempts (login codes, email verification) |
| Deletion | 30-day grace period, cancellable, then Celery anonymisation |

## 5. Accounts API (M2)

All product endpoints are under `/api/v1/`. Authentication endpoints are
allauth's headless API under `/_allauth/browser/v1/` (cookie based).

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/accounts/signup` | email + password + name + DOB + consent; sends a 6-digit code |
| POST | `/api/v1/accounts/verify-email` | exchange the code for a verified email |
| POST | `/api/v1/accounts/verify-email/resend` | send a new code (always the same answer) |
| POST | `/api/v1/accounts/onboarding` | completes a Google-created account |
| GET/PATCH | `/api/v1/me` | profile read/update (allow-list of fields) |
| POST | `/api/v1/me/deactivate` | reversible deactivation |
| POST | `/api/v1/me/delete-request` | start the 30-day grace period (202) |
| POST | `/api/v1/me/delete-cancel` | cancel it |
| POST | `/api/v1/me/export` | queue a data export (Idempotency-Key supported) |
| GET | `/api/v1/me/export/{id}` | export status + signed download URL |
| GET | `/api/v1/me/export/{id}/download?token=` | download the JSON file |
| GET | `/api/v1/me/sessions` | device sessions (cursor paginated) |
| DELETE | `/api/v1/me/sessions/{id}` | revoke one device |
| POST | `/api/v1/me/sessions/revoke-others` | revoke every other device |
| GET | `/api/v1/me/security-events` | own audit trail |

``docs/API.md` has request/response examples for the frontend team, and
`docs/openapi.yml` is the generated schema (CI validates it with
`spectacular --validate --fail-on-warn`).

Every error uses one envelope:

```json
{"error": {"code": "validation_error", "message": "Some fields are invalid.",
           "details": {"email": ["Enter a valid email address."]},
           "request_id": "9f2c..."}}
```

## 5b. Mehfil API (M3)

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| POST | `/api/v1/mehfils` | yes | create the caller's Mehfil (Idempotency-Key) |
| GET/PATCH | `/api/v1/mehfils/me` | yes | own Mehfil, or what is missing to create one |
| POST | `/api/v1/mehfils/me/handle` | yes | change handle (2 per 14 days, 90-day reservation) |
| POST | `/api/v1/mehfils/me/subdomain` | yes | owner toggle |
| GET | `/api/v1/mehfils/handle-availability?handle=` | no | availability + reason |
| GET | `/api/v1/mehfils/by-handle/{handle}` | no | public profile, `status: "moved"` for old handles |
| GET | `/api/v1/mehfils/{mehfil_id}` | no | public profile by 15-digit ID |

Mehfil ID: exactly 15 digits, first digit 1-9, Luhn check digit over the first
14, generated with `secrets`, unique in the database, immutable (model guard +
database trigger) and never reused because soft-deleted rows keep their ID.

Public reads are throttled (120/min/IP), cached in Redis for 60 s and answered
with an `ETag`; the payload is an allow-list with no email, date of birth,
internal UUID, role or moderation state.

## 5c. Uploads and content API (M6)

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| POST | `/api/v1/uploads/sign` | yes | signature / presigned URL for a direct upload |
| POST | `/api/v1/content` | yes | create a draft (Idempotency-Key) |
| GET | `/api/v1/content/{id}` | no | visibility-aware detail |
| GET | `/api/v1/mehfils/{mehfil_id}/content` | no | cursor list, newest first |
| GET | `/api/v1/content/drafts` | yes | your drafts |
| PATCH | `/api/v1/content/{id}/edit` | yes | caption, visibility, alt text, location, title, description |
| POST | `/api/v1/content/{id}/publish` | yes | draft → published (idempotent) |
| DELETE | `/api/v1/content/{id}/delete` | yes | soft delete |

Per-kind rules: post 1-10 images/videos; loop one vertical video ≤ 180 s; video
one file ≤ 2 h with a title and optional chapters; story one image or video
≤ 60 s that expires after 24 h; community post is text plus an optional poll.
Hashtags and `@mentions` are parsed server-side and Unicode-aware (`#इश्क़`),
capped at 30 and 20.

Media never passes through Django: the client uploads to Cloudinary (signed) or
an S3-compatible bucket (presigned PUT) and only sends asset ids back, which the
server checks for ownership and limits.

## 5d. Social graph API (M7)

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| POST/DELETE | `/api/v1/mehfils/{mehfil_id}/follow` | yes | follow / unfollow (private → pending) |
| GET | `/api/v1/mehfils/{mehfil_id}/followers` | no | followers (privacy-aware) |
| GET | `/api/v1/mehfils/{mehfil_id}/following` | no | following (privacy-aware) |
| GET | `/api/v1/mehfils/{mehfil_id}/relationship` | no | your relationship to that Mehfil |
| GET | `/api/v1/me/follow-requests` | yes | pending requests |
| POST | `/api/v1/me/follow-requests/{id}/approve|reject` | yes | decide a request |
| POST/DELETE | `/api/v1/mehfils/{mehfil_id}/block` | yes | block / unblock |
| POST/DELETE | `/api/v1/mehfils/{mehfil_id}/mute` | yes | mute / unmute |
| POST/DELETE | `/api/v1/mehfils/{mehfil_id}/close-friend` | yes | Qalb Circles |
| GET | `/api/v1/me/close-friends` | yes | your Qalb Circles list |

Follows are between Mehfils, not users. A private Mehfil answers a follow with a
`pending` request; approving it grants public + followers-only content.
`followers_count` / `following_count` move with `F()` expressions and are
reconciled hourly by Celery. Follow actions are limited to 120/hour/account.
The full viewer × visibility matrix lives in `docs/API.md` part 4 and is proven
by `apps/social/tests/test_visibility.py`.

## 5c. Backend on free tiers

`docs/DEPLOY_FREE.md` is the zero-cost path: Neon Postgres + one Render **free**
web service (Docker, no blueprint, no workers) + optional Upstash Redis, with the
periodic jobs driven by a token-protected `POST /internal/cron`.

## 5d. Backend (Render blueprint, paid plans)

`render.yaml` provisions the API (gunicorn + ASGI), a Celery worker, Celery beat,
PostgreSQL 16 and Redis, with migrations and `collectstatic` running before the
server starts. Steps, env vars and the cross-origin cookie trade-off:
`docs/DEPLOY_BACKEND.md`.

## 5e. Frontend (Vercel)

The Next.js app lives in `frontend/` and is Vercel-ready: import the repo, set
**Root Directory = `frontend`**, deploy. Full steps, env vars and the
same-origin vs cross-origin cookie trade-off: `frontend/DEPLOYMENT.md`.

```bash
cd frontend && npm ci && npm run dev     # http://localhost:3000 against :8000
```

## 6. Security model (M2)

- **No enumeration.** Signup, login, password reset and resend answer the same
  way for known and unknown addresses; the "account exists" mail goes to the
  address owner only.
- **Rate limiting** in Redis, per IP *and* per account, for login, signup,
  OTP send/verify, password reset, email verification and social login
  (`AUTH_RATE_LIMITS`). Identifiers are hashed before they reach Redis.
  allauth's own limiter is disabled so there is a single source of truth.
- **Sessions.** `LoginSession` mirrors every Django session key with device,
  IP, user agent and last-seen (touched at most once a minute). Revoking a
  device destroys the Django session server-side.
- **Audit trail.** `SecurityEvent` records signup, login, failed login, logout,
  password change/reset, email change, email verification, MFA enabled/disabled,
  passkey added/removed, session revoked, lifecycle changes, exports and admin
  actions. Metadata is scrubbed of anything that looks like a credential.
- **Consent.** `ConsentRecord` stores the accepted terms/privacy versions with
  the IP; signup cannot complete without both.
- **Age.** Under 13 cannot register. 13-17 are flagged `is_minor` and need
  `parental_consent_at` before creating a Mehfil (enforced in M3).
- **Admin** is staff-only, read-only for audit tables, and writes an
  `admin_action` event for every mutation.

## 7. Deliberate deviations (read this)

1. **Signup, email verification and Google onboarding are our own endpoints.**
   allauth's headless signup input only carries the fields in
   `ACCOUNT_SIGNUP_FIELDS` (email/password) and its input classes are not
   extensible through `ACCOUNT_FORMS`, so it cannot collect a date of birth or
   a consent record — and QalbConverfy must refuse under-13 signups at
   registration time. `apps/accounts/api/registration.py` implements those three
   endpoints on top of allauth's `EmailAddress` model and login flow, with the
   product's 6-digit/10-minute/5-attempt code rules (`EmailVerificationCode`,
   hash-only storage). Everything else (login, login-by-code, password reset,
   password change, TOTP, recovery codes, passkeys, Google) is allauth headless.
2. **`date_of_birth` is nullable at the database level** only for the seconds
   between a Google signup and the onboarding call, and for anonymised rows.
   `onboarding_completed_at` gates product features until it is set; an
   under-13 onboarding attempt deletes the account.
3. **allauth's usersessions app is not installed.** `LoginSession` is the single
   source of truth for device sessions so the product's own fields (device name,
   IP, user agent) and endpoints are authoritative.
4. **mypy is configured with django-stubs but not `strict`.** DRF types
   `request.user` as `User | AnonymousUser`; every view narrows it through
   `permission_classes` and the `current_user()` helper. `check_untyped_defs`
   stays on.
5. **A deleted Mehfil keeps its handle.** Only the Mehfil ID is specified as
   never-reused, but re-issuing a handle from a deleted profile would let a new
   account inherit the old audience; it stays reserved until staff release it.
6. **Subdomain requests are served by the same public view.** When the `Host`
   is `<label>.qalbconverfy.zeaipc.in` the view applies the subdomain rules and
   answers `status: "unavailable_subdomain"` when the Mehfil is not eligible,
   so there is one cache entry per mode and no redirect.
7. **Video transcoding/HLS is not implemented.** `apps.content.tasks.transcode_media`
   raises `NotImplementedError`; `ContentMedia.processing_state` and `renditions`
   are the seam for the FFmpeg pipeline.
8. **Upload verification is metadata-based.** The API proves the asset belongs
   to the caller and respects the limits recorded at sign time; it does not HEAD
   the object on the provider (no upload webhook yet).
9. **Followers/close-friends visibility is modelled but not yet granted.** M6
   serves `public` and `private`; M7 registers `CONTENT_VISIBILITY_HOOK` and the
   same selectors start enforcing the social graph.
10. **Playlists have models and rules but no HTTP endpoints yet** (M7/M8).
11. **Mute does not hide profile content yet** — it only records the edge; the
    feed that honours it arrives in M9.
12. **Blocks do not retroactively delete notifications** (M10 will filter them).
13. **allauth headless answers 401 on logout and password change.** That is its
   "you are now signed out" representation (`meta.is_authenticated: false`), not
   an error.

## 8. Operations

- `GET /healthz` liveness (no dependencies), `GET /readyz` DB + Redis readiness
  with per-check detail and 503 on failure.
- Structured JSON logs (structlog) with `request_id` on every line and in the
  `X-Request-ID` response header. Emails, tokens, OTPs and passwords are never
  logged.
- Celery beat runs `apps.accounts.tasks.process_due_deletions` hourly: anonymises
  accounts whose grace period expired and purges expired export files.
- Sentry is initialised only when `SENTRY_DSN` is set, with `send_default_pii=False`.
- `python manage.py seed_demo --users 5` creates verified demo creators and
  Mehfils (idempotent; refuses to run with `DEBUG=False` unless `--force`).
- Load-test plan and k6 script sketch: `docs/LOAD_TESTING.md`.
- Behind the Next.js/Vercel proxy: `docs/FRONTEND_PROXY.md` (rewrites, env,
  CSRF flow, cookie rules, `TRUSTED_PROXY_COUNT`).
- Change history and known limitations: `CHANGELOG.md`.

## 9. Compliance hooks

`GRIEVANCE_OFFICER_NAME`, `GRIEVANCE_OFFICER_EMAIL`, `GRIEVANCE_OFFICER_ADDRESS`
and `SUPPORT_EMAIL` are settings, ready for the grievance page and the takedown
flow that lands with content moderation.
