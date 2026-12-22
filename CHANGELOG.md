# Changelog

All notable changes to the QalbConverfy backend. Format: Keep a Changelog,
dates in ISO 8601 (UTC).

## [Unreleased] — M15

### M15 — auth flow fixes (409) and comments
- **Fixed** the `409 Conflict` on login: allauth's headless `LoginView` answers 409
  whenever the request already carries a session. The login page now redirects an
  authenticated visitor to `/home` before showing the form, and a 409 on submit
  simply continues to the feed instead of surfacing as an error.
- **Fixed** the missing step after signup: `/home` (and `/notifications`,
  `/settings`) now redirect to `/claim-handle` when the account has no Mehfil yet.
  The claim screen creates the Mehfil on first use (`POST /api/v1/mehfils`) and
  changes the handle afterwards (`POST /api/v1/mehfils/me/handle`).
- **Fixed** the claim screen sending PATCH to a POST-only endpoint (the 405 you
  saw), and it now shows the service's own sentence (e.g. "Verify your email
  address first.") instead of "Some fields are invalid.".
- **Added** comments in the UI: a composer on the post page plus a reply box under
  every comment (`POST /api/v1/content/{id}/comments` with optional `parent_id`),
  with the thread refreshing in place.
- **Verified end to end** with a verified user: Mehfil 201, post 201, publish 200,
  comment 201, comment list 200 (1 item), feed 200; and login-while-signed-in
  returns 409 as allauth intends.

## [M14.5]

### M14.5 — email verification fixed (sender + Brevo transport)
- **Fixed** the sender: `DEFAULT_FROM_EMAIL` is now
  `QalbConverfy <no-reply@em.qalbconverfy.zeaipc.in>`, hardcoded in
  `config/settings/base.py` instead of an environment variable. Brevo rejects
  unverified senders, and an env typo used to break verification silently.
- **Added** Brevo SMTP relay support: production picks `anymail` (REST) when
  `ANYMAIL_BREVO_API_KEY` is set, Django SMTP when `EMAIL_HOST_PASSWORD` is set,
  and the console backend (with a loud warning) otherwise.
- **Added** `manage.py send_test_email <address> [--dry-run]`, which prints the
  backend, sender and credentials *presence* (never the values) and then reports
  either `sent=1` or the provider's error message.
- **Added** `EMAIL_TIMEOUT` (15 s) and 3 tests for the sender, the command output
  and a real send through the locmem backend.

## [M14.4]

### M14.4 — in-app deployment diagnostics
- **Added** `/status`: a page that probes `/api/v1/csrf`, the public feed, the
  session endpoint and handle availability from the browser and prints the status,
  the body and the cookies JavaScript can see. It states the verdict in one line
  and maps each failure (`503 api_not_configured`, network error, 301 loop,
  `403 CSRF`) to the exact environment variable to fix.
- **Linked** it from the login page ("Login nahi ho raha?"), so diagnosing a
  production issue no longer needs the browser console.

## [M14.3]

### M14.3 — redirect loop fixed (ERR_TOO_MANY_REDIRECTS)
- **Replaced** the Next.js rewrites with `frontend/src/middleware.ts`, which
  proxies `/api/v1/*` and `/_allauth/*` itself and sets
  `x-forwarded-proto: https`, `x-forwarded-host` and `host`. A rewrite cannot set
  those, so Django answered 301 to the public host and the browser bounced
  forever.
- **Changed** the proxy target to be read at runtime, so changing
  `API_PROXY_TARGET` no longer needs a rebuild.
- **Changed** `SECURE_SSL_REDIRECT` in production to be env-controlled
  (default still `True`) as a belt-and-braces switch for proxied deployments.
- **Verified** against `config.settings.prod` with the redirect on:
  `/api/v1/feed/explore` 200 with no redirect followed, `/api/v1/csrf` 200 with
  the cookie, signup 200 `verification_sent`, session 401 when anonymous.

## [M14.2]

### M14.2 — login and signup fixed in production
- **Fixed** the production login/signup failure. The frontend was calling the
  Render host directly, so the browser made a cross-site request: no CORS
  headers, a third-party session cookie and a CSRF cookie JavaScript could not
  read. The client now always calls its own origin and Next.js proxies
  `/api/v1/*` and `/_allauth/*` to `API_PROXY_TARGET` (read at build time).
- **Added** `GET /api/v1/csrf` (`ensure_csrf_cookie`) so the browser receives
  `qalb_csrf` before its first POST; `api()` calls it once automatically.
- **Added** `GET /` returning a small service descriptor (probe friendly).
- **Fixed** the silent email failure: `config.settings.prod` now falls back to
  the console email backend when `ANYMAIL_BREVO_API_KEY` is missing and logs
  `email.brevo_key_missing`, so verification codes are visible in the service log
  instead of nowhere. Verification stays mandatory.
- **Added** a "Code dobara bhejo" button on the signup verification step
  (`POST /api/v1/accounts/verify-email/resend`).
- **Verified through the proxy**: `/api/v1/csrf` 200 and sets the cookie,
  `POST /api/v1/accounts/signup` 200 `verification_sent`, session 401 when
  anonymous, login 401 with the allauth flow list while unverified.

## [M14.1]

### M14.1 — Render boot fix and cache-proof brand assets
- **Fixed** the Render deploy failure (`Exited with status 127`): the platform
  passes the "Docker Command" string without a shell, so
  `sh -c "migrate && collectstatic && gunicorn"` was treated as one command name.
  The image now runs `scripts/start.sh` (migrations, collectstatic, gunicorn via
  `python -m gunicorn`) and that field must stay empty.
- **Fixed** the "old white-plate logo" that returning visitors still saw:
  `/brand/*` is cached `immutable, max-age=31536000`, so replacing a file at the
  same path never refreshes. The transparent assets now live at versioned paths
  (`logo-v2*.png`, `og-v2.png`) and every reference points at them.
- **Verified**: `scripts/start.sh` runs migrations and collectstatic cleanly, and
  the ASGI app under `config.settings.prod` answers `/healthz`, `/readyz` and
  `/api/v1/grievance` with 200 when the proxy sends `X-Forwarded-Proto: https`
  (Render does).

## [M14]

### M14 — unique handle claim + transparent brand mark
- **Added** `/claim-handle`: a YouTube-style onboarding screen that checks handle
  availability as you type (350 ms debounce against
  `GET /api/v1/mehfils/handle-availability`), explains every refusal reason
  (taken, reserved, blocked, invalid format, recently released), suggests
  available handles from your display name, and claims with
  `PATCH /api/v1/mehfils/me/handle`. Signup now lands here after email
  verification, and Settings links to it for later changes.
- **Replaced** the brand mark with the transparent logo: `logo.png`,
  `logo-512/400/256/64`, `app/icon.png`, `app/apple-icon.png` and a regenerated
  1200x630 social card on a light plate (crawlers composite on white).
- **Verified**: `/claim-handle` 200, `/settings` 200, all brand assets serve
  200 with the transparent mark.

## [M13.1]

### M13.1 — free-tier deployment support
- **Added** `docs/DEPLOY_FREE.md`: Neon Postgres + Render free web service (no
  blueprint, no paid plan) + optional Upstash Redis, with env vars, the start
  command and the free-tier limits written down.
- **Added** `manage.py run_periodic` and a token-protected `POST /internal/cron`
  so relay, trending and moderation-SLA jobs run without Celery; the endpoint
  answers 404 when `INTERNAL_CRON_TOKEN` is unset and compares in constant time.
- **Changed** gunicorn defaults to 2 workers x 4 threads (env-overridable) so a
  512 MB instance does not OOM on `max(2, cpu_count)` workers.
- **Changed** the cache to fall back to `LocMemCache` when `CACHE_URL` is empty
  or `locmem`, so the API can run with no Redis at all; sessions stay in the
  database either way.
- **Added** 6 tests for the command and the cron endpoint (404, 403, 200, 405).

## [M13]

### M13 — end-to-end enablement and responsive pass
- **Added** `render.yaml`: web (gunicorn/ASGI), Celery worker, Celery beat,
  PostgreSQL 16 and Redis, with `migrate` + `collectstatic` as the start command
  and `/healthz` as the health check.
- **Added** `docs/DEPLOY_BACKEND.md`: blueprint steps, env vars, the
  same-origin vs cross-origin cookie choice, verification curls and operations.
- **Verified end-to-end locally**: Django (SQLite + Redis) and the built Next.js
  app running together — `/api/v1/feed/explore` returns the seeded post,
  `/explore` renders 6 cards, `/home` with a real session cookie renders the
  following feed and the story rail.
- **Fixed** the responsive gaps found in that pass: safe-area padding for the
  mobile nav, equal-width mobile nav items, wrapping quiet-hours controls,
  fluid post paddings, `70vh` media cap on phones, wrapping profile header and a
  smaller hero type scale on small screens.

## [M12.3]

### M12.3 — UI aligned to the QalbConverfy reference design
- **Reworked** the whole frontend onto the reference visual language, but
  consistent: `#f8fafc` page with blue/magenta radial washes, white cards at an
  18px radius with a 1px `#e2e8f0` border and a soft shadow.
- **Added** the brand gradient (azure `#1688ff` -> violet `#6447f5` -> magenta
  `#d52bbb`, taken from the logo) for primary buttons, active navigation and
  avatar rings; dark pill navigation (`brand-nav`) on desktop and mobile.
- **Added** `StoryRail` (gradient-ring stories from real story content) and
  `RightRail` (trending hashtags computed from explore data, plus an about card).
- **Rebuilt** `PostCard`: 40px avatar ring, `@handle` + time, hashtag/mention
  links, media with a dark letterbox, like/comment/share/save bar with optimistic
  toggles (`PostActions`), and a "Baatein dekho" footer link.
- **Rebuilt** the auth screens as a split card on the dark gradient
  (`auth-page` + `brand-visual`), with light inputs and a 4px focus ring.
- **Rebuilt** profile (cover + overlapping avatar + follower counts + tabs),
  notifications (tinted icon chips), settings, moderation queue and post detail.
- **Added** `/hashtag/[key]` so caption and rail hashtags resolve instead of 404.
- **Removed** the earlier ivory/marigold palette and the `arch-top` motif; one
  radius scale (12/16/18px) and one shadow scale now.

## [M12.2]

### M12.2 — dependency security fix (Vercel deploy unblocked)
- **Fixed** Vercel refusing the deployment with "Vulnerable version of Next.js
  detected" (CVE-2025-66478, CVSS 10.0 RCE in the React Server Components
  protocol). `next` 15.1.6 -> **15.5.31**, the patched release on the same major.
- **Fixed** the transitive PostCSS advisories (XSS via unescaped `</style>`,
  arbitrary file read via `sourceMappingURL`) by bumping the direct devDependency
  and adding an `overrides` entry: PostCSS **8.5.35**.
- **Added** `npm audit --audit-level=high` to the frontend CI job, so a vulnerable
  dependency now fails the build instead of reaching a deployment.
- **Verified**: `npm audit` reports **0 vulnerabilities**; `next build` compiles,
  and the production server serves `/`, `/login` and `/explore` with 200.

## [M12.1]

### M12.1 — brand and Vercel deployment
- **Added** the QalbConverfy logo (heart + play mark) as `frontend/public/brand/`
  (512/256/64), `app/icon.png`, `app/apple-icon.png` and a 1200x630 OpenGraph card.
- **Wired** the logo into the sidebar, the landing header and the hero card, with
  favicon, Apple touch icon, OpenGraph and Twitter metadata.
- **Added** `frontend/vercel.json` (Next.js framework, Mumbai `bom1` region,
  security headers, immutable caching for `/brand/*`) and
  `frontend/DEPLOYMENT.md` with the exact import steps.
- **Changed** the Next.js rewrites to be skipped when `NEXT_PUBLIC_API_BASE` is
  empty, so a preview deployment renders empty states instead of proxying to
  nowhere.

## [M12]

### M12 — frontend (Next.js)
- **Added** `frontend/`: Next.js 15 App Router + React 19 + Tailwind, TypeScript
  strict, 12 routes (landing, login, signup with email code, following feed with
  composer, explore, search, public profile, post detail, notifications,
  settings, staff moderation queue, 404).
- **Added** `src/lib/api.ts`: one cookie-based client with CSRF echo, typed
  content/notification/session shapes, and a server-side variant that forwards
  the visitor's cookies.
- **Added** an Indian-language-first UI: English/Hindi/Urdu dictionary, RTL for
  Urdu, Nastaliq font stack, and a warm ink/ivory/marigold palette with a jaali
  motif instead of a generic dashboard look.
- **Added** a CI job (`Frontend (Next.js)`) running `npm ci`, `tsc --noEmit` and
  `next build`.
- **Verified** locally: `npm run build` produces 12 routes (105 kB shared JS) and
  `npm run start` serves `/` and `/login` with 200.

### Known limitations (M12)
- No chat UI (backend has no WebSocket layer yet).
- Composer posts text/community content only; media upload UI is next.
- No component tests; CI gates on typecheck + build.
- Fonts use system stacks (no network font fetch at build time).

## [M11]

### M11 — Sarvam AI integration
- **Added** `apps/integrations/sarvam`: a dependency-free client (stdlib
  transport, injectable for tests) for translate, text-to-speech,
  speech-to-text and a chat call used for moderation hints.
- **Added** cost control inside the client: daily call cap, monthly character
  cap, retries only on 429/5xx with backoff and jitter, and a 7-day translation
  cache keyed by a hash of (source, target, text).
- **Added** endpoints `POST /ai/translate`, `POST /ai/speak` (audio/mpeg),
  `POST /ai/moderate` (staff), `GET /ai/status` (staff, never the key).
- **Added** graceful degradation: with the integration off or the key missing,
  services return `None`, endpoints answer `503 ai_not_configured`, and nothing
  in publishing depends on the AI path.
- **Added** 24 tests with a fake transport: retries, caps, cache hits, key never
  in `repr`, audio decoding, staff-only endpoints.

### Known limitations (M11)
- Only translate, TTS, STT and a chat hint are wired; dubbing and document AI
  stay in Sarvam's own studio until a product flow needs them.
- Speech output is streamed straight to the caller, not stored.
- Caps are per process cache, so a multi-region deployment should move them to a
  shared Redis (already the production cache).
- No circuit breaker yet: a Sarvam outage costs one timeout per request.

## [M10]

### M10 — notifications and moderation
- **Added** `apps/notifications`: `Notification`, `NotificationPreference`
  (channels, quiet hours, digest), `PushDevice`, and a relay that turns M8
  outbox rows into notifications every 30 s (idempotent, self-actions skipped,
  dedupe keys).
- **Added** quiet hours (windows that may wrap midnight), immediate/daily/weekly
  digest, email via the existing mailer, and a push provider seam
  (`LoggingPushProvider` shipped, `FCMPushProvider` raises until provisioned).
- **Added** endpoints: inbox (cursor), unread filter, mark one/all read,
  unread count, preferences, device register/remove.
- **Added** `apps/moderation`: `Report` with a 3-hour SLA (`MODERATION_SLA_HOURS`),
  `ModerationAction` with content snapshots, `Appeal`, plus staff queue, overdue
  queue, resolve, appeal decisions and a public grievance-officer endpoint.
- **Added** `flag_overdue_reports` (10 min) that stamps `flagged_overdue_at`
  once, admin actions for urgent takedown, and audit events for every decision.
- **Wired** follow and mention events into the outbox so they notify too.
- **Added** 40 tests (relay, preferences, quiet hours, digest, SLA, overdue,
  resolution actions, appeals, staff permissions, grievance).

### Known limitations (M10)
- Push delivery is a logged no-op until FCM credentials exist; the interface and
  device registry are ready.
- Digest emails are plain lists of notification types, not a designed template.
- Blocking does not retroactively delete existing notifications.
- Appeal window is reported as 15 days in the grievance payload; the enforcement
  of that window is a product decision still open.

## [M9]

### M9 — feed, explore, search
- **Added** `apps/discovery`: following feed (fan-out on read), trending score
  in a Redis sorted set with a database fallback, hashtag pages, and search.
- **Added** `GET /api/v1/feed/following`, `/feed/explore`,
  `/hashtags/{key}/content`, `/search`.
- **Added** `apps.discovery.redis_store`: `ZADD`/`ZREVRANGE` on Redis, with an
  equivalent sorted-list implementation when the cache is not Redis (tests).
- **Added** `apps.discovery.search_backends`: PostgreSQL full text +
  `pg_trgm` shipped, Meilisearch/OpenSearch as an explicit, unimplemented
  interface (`SEARCH_BACKEND` selects it).
- **Added** migration `discovery.0001_search_indexes`: `pg_trgm` extension, GIN
  indexes on `to_tsvector('simple', caption|title)` and trigram indexes on
  `mehfils.handle` / `mehfils.name` (PostgreSQL only; SQLite skips).
- **Added** first-page feed cache (60 s) invalidated when the author publishes.
- **Added** `docs/PERFORMANCE.md` (real `EXPLAIN` output and index rationale)
  and `loadtest/discovery.js` (k6).
- **Added** 30 tests across feed, trending, search and hashtags.

### Known limitations (M9)
- Fan-out is on read; a Mehfil with a very large follower base will need the
  fan-out-on-write timeline the selectors are already shaped for.
- Only the first feed page is cached, and only the author's own cache is
  invalidated on publish (followers see new posts within 60 s by TTL).
- Trending covers the last 7 days and the newest 2000 published posts per
  refresh; older content is reachable through profiles, hashtags and search.
- Search ranking is PostgreSQL-only; on SQLite it is a substring match, which is
  why the ranking test is skipped there.
- Meilisearch/OpenSearch is an interface, not an implementation.

## [M8]

### M8 — engagement
- **Added** `apps/engagement`: `Like`, `Comment` (one level of replies, pin,
  15-minute edit window, soft delete), `CommentLike`, `Collection` + `Save`,
  `Repost`, `OutboxEvent`, `PendingView`.
- **Added** endpoints: like/unlike, likers, comment create/list/edit/delete/pin,
  comment like, save/unsave, collections, repost/unrepost, view counting,
  saved list.
- **Added** Redis-backed view counting with a 24 h dedupe per Mehfil or
  anonymous fingerprint, flushed into `Content.view_count` by a Celery beat
  task every minute (`apps.engagement.tasks.flush_view_counts`).
- **Added** the transactional outbox: every engagement action writes an
  `OutboxEvent` in the same transaction, ready for the M10 notification relay.
- **Fixed**: the first `Repost` constraint referenced `content__mehfil` — Django
  forbids joined fields in `CheckConstraint`, which broke every migration run.
  The rule now lives in the service with a test, and the model documents why.
- **Fixed**: the comment non-empty `CheckConstraint` blocked soft deletion; it is
  now conditional (`deleted_at IS NOT NULL OR text != ''`).
- **Added** 72 tests, including a real concurrency test (skipped on SQLite,
  runs on PostgreSQL) proving two simultaneous likes produce one row.

### Known limitations (M8)
- View counts are approximate by design: a crash between the database write and
  the cache delete can over-count (documented in the service), never under-count.
- `flush_view_counts` walks `PendingView` rows one by one; fine for thousands of
  active posts, batch it if a post goes viral.
- Outbox rows are written but not consumed until M10.
- Comment pagination is cursor based on top-level comments; a thread with very
  many replies returns all of them (capped later if needed).

## [M7]

### M7 — social graph
- **Added** `apps/social`: `Follow` (accepted/pending), `Block`, `Mute`,
  `CloseFriend` (Qalb Circles), with unique-pair and no-self-follow constraints.
- **Added** `Mehfil.visibility` (public/private) and denormalised
  `followers_count` / `following_count`, moved with `F()` expressions and
  reconciled hourly by `apps.social.tasks.reconcile_social_counters`.
- **Added** endpoints: follow/unfollow, followers/following lists,
  relationship, follow requests (list/approve/reject), block/unblock,
  mute/unmute, close-friend add/remove, my close friends.
- **Added** the M7 visibility implementation behind
  `CONTENT_VISIBILITY_HOOK` (`apps/social/visibility.py`): followers,
  close-friends, private Mehfils and blocks now decide what content is readable.
- **Fixed** `apps.content.selectors.visible_content` so the hook receives the
  whole published set; it previously pre-filtered to public-or-own, which made
  followers-only posts unreachable.
- **Fixed** the Mehfil ID trigger disappearing on SQLite: Django rebuilds tables
  for `ALTER TABLE`, which drops triggers, so `0005_restore_mehfil_id_trigger`
  re-creates it on both vendors. Repeat that migration after any future rebuild.
- **Added** 56 tests (models, services, endpoints, table-driven visibility
  matrix), follow rate limiting (120/hour/account).

### Known limitations (M7)
- Follower/following lists are cursor paginated but not cached; fine at current
  sizes, revisit with Redis if a Mehfil crosses ~100k followers.
- Mute affects nothing yet — feeds arrive in M9.
- Blocking does not retroactively delete notifications; M10 will filter them.

## [M5 and M6]

### M5 — hardening
- **Fixed**: the PostgreSQL `mehfil_id` immutability trigger now raises with
  `ERRCODE = 'integrity_constraint_violation'` (SQLSTATE 23000), so psycopg
  raises `IntegrityError` instead of `ProgrammingError`. `0003` applies the
  corrected function to databases that already ran `0002`.
- **Added**: `apps/accounts/tests/test_adapters.py` — 26 tests, 100 % line
  coverage of `apps/accounts/adapters.py` (was 47 %). Fixing them surfaced a
  real bug: `AccountAdapter.save_user` crashed when allauth passed no form.
- **Added**: `TRUST_X_FORWARDED_FOR` and `TRUSTED_PROXY_COUNT`; the client IP is
  now taken from the right-hand side of `X-Forwarded-For`, so a spoofed
  left-most value cannot reset a rate-limit bucket. Used by the auth limiter,
  DRF throttles (`apps.common.throttling`), `SecurityEvent`, `LoginSession` and
  `ConsentRecord`.
- **Added**: `docs/FRONTEND_PROXY.md` (Next.js rewrites, env, CSRF flow, cookie
  rules) and `tests/test_throttle_redis.py` (real-Redis throttle tests, skipped
  without a reachable Redis).
- **Changed**: CI is now four jobs — static quality, SQLite tests, PostgreSQL 16
  + Redis 7 tests, and a Docker build — and runs `makemigrations --check` and
  `spectacular --validate`.

### M6 — content
- **Added** `apps/media`: `MediaAsset`, provider abstraction
  (`apps/media/storage.py`) with Cloudinary signed uploads and S3-compatible
  presigned PUT (SigV4, no boto3), `POST /api/v1/uploads/sign`.
- **Added** `apps/content`: `Content` (post, loop, video, story, community),
  `ContentMedia`, `Hashtag`/`ContentHashtag`, `ContentMention`, `Playlist`/
  `PlaylistItem`; per-kind validation; Unicode-aware hashtag and mention
  parsing; scheduling and story expiry tasks; `transcode_media` stub.
- **Added** content API: create (idempotent), detail, list by Mehfil (cursor),
  update, publish, soft delete, drafts.
- **Added** 118 tests across media and content, including `assertNumQueries`
  style checks that caught a real N+1 on media assets.

### Known limitations
- **Video transcoding / HLS is not implemented.** `apps.content.tasks.transcode_media`
  raises `NotImplementedError` on purpose; `ContentMedia.processing_state` and
  `renditions` exist for the future pipeline.
- **Upload verification is metadata-based.** The API proves the asset row
  belongs to the caller and respects the limits recorded at sign time; it does
  not HEAD the object on the provider (no webhook yet).
- **Visibility beyond `public`/`private` is modelled but not enforced for other
  viewers** — followers and close-friends rules land with the M7 social graph
  through `CONTENT_VISIBILITY_HOOK`.
- **S3 signing is unit-tested for structure and determinism**, not against a
  live bucket.
- **Playlists have no HTTP endpoints yet.**
- **`followers_count` / `following_count` reconciliation** and the engagement
  counters (M8) are not built; the `Content` counter columns exist and default
  to 0.
- **Moderation, notifications, feeds, search** are M7-M10.

## [M1–M4] — foundation
- M1: split settings, Docker/compose, CI, health probes, structured logging.
- M2: email-first accounts, allauth headless (password, login-by-code, reset,
  TOTP, recovery codes, passkeys, Google), device sessions, security events,
  consent, 30-day deletion with anonymisation, data export.
- M3: Mehfils — Luhn 15-digit immutable IDs, handle rules with 90-day
  reservation, subdomain eligibility, cached public API with ETag.
- M4: OpenAPI schema, `docs/API.md`, `seed_demo` command, load-test notes.
