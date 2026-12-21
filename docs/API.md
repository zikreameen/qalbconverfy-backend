# QalbConverfy API — frontend contract (M2: accounts)

Base URL: `https://qalbconverfy.zeaipc.in`
Product endpoints: `/api/v1/...` · Authentication endpoints: `/_allauth/browser/v1/...`
Machine-readable schema: `GET /api/schema/` (YAML) · browsable: `/api/docs/`

Authentication is **cookie based** (Django session). There are no bearer tokens
for the web client. Every unsafe request must send the CSRF token:

```
X-CSRFToken: <value of the qalb_csrf cookie>
Content-Type: application/json
```

Cookies: `qalb_session` (HttpOnly, Secure, SameSite=Lax, host-only) and
`qalb_csrf` (readable by JS, Secure, SameSite=Lax).

---

## 1. Error envelope

Every 4xx/5xx answer has the same body:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Some fields are invalid.",
    "details": {"email": ["Enter a valid email address."]},
    "request_id": "4b1f7d0c9a2e4b6f8c3d5e7a9b0c1d2e"
  }
}
```

| `code` | HTTP | Meaning |
| --- | --- | --- |
| `validation_error` | 400 | Field errors in `details` |
| `not_authenticated` | 403 | No session (session auth has no `WWW-Authenticate`) |
| `authentication_failed` | 401 | Bad credentials |
| `csrf_failed` | 403 | Missing/stale CSRF token — refetch `/api/v1/me` and retry |
| `permission_denied` | 403 | Signed in but not allowed |
| `not_found` | 404 | Missing resource (or not yours) |
| `conflict` / `idempotency_key_in_use` | 409 | Duplicate in-flight request |
| `rate_limited` | 429 | `details.retry_after` seconds, also in `Retry-After` |
| `underage` | 403 | Onboarding rejected: account deleted |
| `server_error` | 500 | Log `request_id` and report it |

Rate limits (per IP and per account, Redis):

| Endpoint | IP | Account |
| --- | --- | --- |
| login | 20 / 5 min | 5 / 5 min |
| login code verify / 2FA | 30 / 10 min | 10 / 10 min |
| signup | 10 / hour | — |
| password reset | 10 / hour | 5 / hour |
| email verification | 20 / 10 min | 10 / 10 min |
| OTP send / resend | 10 / hour | 5 / hour |

---

## 2. Registration (email + password)

### 2.1 Create the account

`POST /api/v1/accounts/signup`

```json
{
  "email": "arman@example.com",
  "password": "Str0ng-Passphrase-42",
  "display_name": "Arman Ansari",
  "date_of_birth": "1996-04-12",
  "locale": "en",
  "accept_terms": true,
  "accept_privacy": true
}
```

`200 OK` — identical for a new and an already-registered address:

```json
{"status": "verification_sent", "expires_in": 600}
```

Rules: password ≥ 10 chars and not common/similar to the email or name; DOB
must make the user ≥ 13; both consents are required (`details.consent` otherwise).

### 2.2 Verify the email

A 6-digit code is emailed. `POST /api/v1/accounts/verify-email`

```json
{"email": "arman@example.com", "code": "482913"}
```

`200 OK` → `{"status": "email_verified"}`

`400` with `details.code` for a wrong, expired (10 min) or exhausted (5 wrong
attempts) code — the message is identical for an unknown address.

Resend: `POST /api/v1/accounts/verify-email/resend` `{"email": "..."}` → always
`{"status": "verification_sent"}`.

### 2.3 Sign in

`POST /_allauth/browser/v1/auth/login`

```json
{"email": "arman@example.com", "password": "Str0ng-Passphrase-42"}
```

`200 OK`

```json
{
  "status": 200,
  "data": {
    "user": {
      "id": "5d895404-24c6-4db0-babd-de1cebd551f4",
      "display": "Arman Ansari",
      "email": "arman@example.com",
      "has_usable_password": true,
      "display_name": "Arman Ansari",
      "locale": "en",
      "status": "active",
      "role": "user",
      "is_minor": false
    },
    "methods": [{"method": "password", "at": 1797786095.49, "email": "arman@example.com"}]
  },
  "meta": {"is_authenticated": true}
}
```

Unverified email → `401` with a `login` flow; the API also mails a fresh code.

### 2.4 Other auth endpoints (allauth headless)

| Method | Path | Body |
| --- | --- | --- |
| POST | `/_allauth/browser/v1/auth/code/request` | `{"email": "..."}` → `401` + `login_by_code.is_pending` |
| POST | `/_allauth/browser/v1/auth/code/confirm` | `{"code": "482913"}` |
| POST | `/_allauth/browser/v1/auth/password/request` | `{"email": "..."}` (same answer for unknown addresses) |
| POST | `/_allauth/browser/v1/auth/password/reset` | `{"key": "<from email>", "password": "..."}` |
| GET | `/_allauth/browser/v1/auth/session` | — returns the current user or 401 |
| DELETE | `/_allauth/browser/v1/auth/session` | logout (answers 401 = "signed out") |
| POST | `/_allauth/browser/v1/account/password/change` | `{"current_password": "...", "new_password": "..."}` (signs you out) |
| GET/POST/PUT/DELETE | `/_allauth/browser/v1/account/email` | manage email addresses |
| GET/POST/DELETE | `/_allauth/browser/v1/account/authenticators` | TOTP, recovery codes, passkeys |
| POST | `/_allauth/browser/v1/auth/2fa/authenticate` | `{"code": "123456"}` |
| POST | `/_allauth/browser/v1/auth/provider/redirect` | `{"provider": "google", "callback_url": "..."}` |

MFA: `GET /account/authenticators` lists what is active; TOTP setup returns a QR
secret; recovery codes are shown once (10 codes); passkeys use WebAuthn.

---

## 3. Profile

### `GET /api/v1/me`

```json
{
  "id": "5d895404-24c6-4db0-babd-de1cebd551f4",
  "email": "arman@example.com",
  "display_name": "Arman Ansari",
  "date_of_birth": "1996-04-12",
  "locale": "en",
  "status": "active",
  "role": "user",
  "is_minor": false,
  "needs_parental_consent": false,
  "created_at": "2026-12-20T11:02:31.114Z",
  "updated_at": "2026-12-20T11:02:31.114Z",
  "deletion_requested_at": null,
  "deletion_due_at": null,
  "parental_consent_at": null
}
```

### `PATCH /api/v1/me`

```json
{"display_name": "Arman A.", "locale": "hi"}
```

Only `display_name` and `locale` are writable; other fields are ignored. Email
changes go through allauth's `account/email` endpoint (re-verification required).

### `POST /api/v1/accounts/onboarding` (Google signups only)

```json
{
  "display_name": "Arman Ansari",
  "date_of_birth": "1996-04-12",
  "locale": "en",
  "accept_terms": true,
  "accept_privacy": true
}
```

`200` returns the `Me` payload. `403` + `code: "underage"` when the date of birth
is under 13 — the account is deleted and the user must sign up again.

---

## 4. Account lifecycle

| Endpoint | Result |
| --- | --- |
| `POST /api/v1/me/deactivate` | `{"status": "deactivated"}`, all sessions ended. Signing in again reactivates. |
| `POST /api/v1/me/delete-request` | `202` `{"status": "pending_deletion", "deletion_due_at": "...", "grace_days": 30}`, all sessions ended |
| `POST /api/v1/me/delete-cancel` | `{"status": "active"}` (400 when nothing is pending) |

During the grace period the account still signs in, so the user can cancel.
After 30 days a Celery job anonymises the row (email, name, DOB, sessions,
consents, allauth addresses) and keeps the row for referential integrity.

---

## 5. Data export

`POST /api/v1/me/export` (max 3 per day, `Idempotency-Key` supported)

```http
POST /api/v1/me/export
Idempotency-Key: 8f14e45fceea167a5a36dedd4bea2543
```

`202 Accepted`

```json
{"id": "b0f1...", "status": "pending", "created_at": "...", "completed_at": null,
 "expires_at": null, "download_url": null}
```

Poll `GET /api/v1/me/export/{id}` until `status` is `ready`; `download_url` then
carries a signed token valid for 24 h:

```json
{"id": "b0f1...", "status": "ready", "completed_at": "...", "expires_at": "...",
 "download_url": "https://qalbconverfy.zeaipc.in/api/v1/me/export/b0f1.../download?token=..."}
```

`GET` that URL (no session needed — the token is the proof) returns
`application/json; attachment` with `export_version: 1`, the account record,
consents, login sessions and the last 500 security events. Passwords and tokens
are never included. Repeating the POST with the same `Idempotency-Key` replays
the first response with `Idempotency-Replayed: true`.

---

## 6. Device sessions

`GET /api/v1/me/sessions` (cursor paginated, 20 per page, `?page_size=` up to 50)

```json
{
  "next": "https://.../api/v1/me/sessions?cursor=cD0yMDI2LTEyLTIw",
  "previous": null,
  "results": [
    {
      "id": "0b6c...",
      "device_name": "Chrome on Android",
      "ip_address": "203.0.113.7",
      "user_agent": "Mozilla/5.0 ...",
      "created_at": "2026-12-20T11:02:31Z",
      "last_seen": "2026-12-20T11:30:02Z",
      "is_current": true
    }
  ]
}
```

`DELETE /api/v1/me/sessions/{id}` → `204` (revoking your own session signs you
out). `POST /api/v1/me/sessions/revoke-others` → `{"revoked": 2}`.

---

## 7. Security events

`GET /api/v1/me/security-events` (cursor paginated, newest first)

```json
{
  "results": [
    {"id": 42, "type": "login", "ip_address": "203.0.113.7",
     "user_agent": "Mozilla/5.0 ...", "metadata": {"session_id": "0b6c..."},
     "created_at": "2026-12-20T11:02:31Z"}
  ]
}
```

Types: `signup`, `login`, `login_failed`, `logout`, `password_change`,
`password_reset`, `email_change`, `email_verified`,
`email_verification_sent`, `mfa_enabled`, `mfa_disabled`, `passkey_added`,
`passkey_removed`, `session_revoked`, `account_deactivated`,
`account_reactivated`, `deletion_requested`, `deletion_cancelled`,
`onboarding_completed`, `account_anonymized`, `data_export_requested`,
`data_export_ready`, `admin_action`.

`metadata` never contains passwords, OTPs or tokens.

---

## 8. Health

`GET /healthz` → `{"status": "ok", "service": "qalbconverfy-api"}`
`GET /readyz` → `{"status": "ok", "checks": {"database": "ok", "cache": "ok"}}`,
`503` with the failing check when a dependency is down.

---

# Part 2 — Mehfils (M3)

A Mehfil is the public creator profile. One per account for now.

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| POST | `/api/v1/mehfils` | yes | create the caller's Mehfil (Idempotency-Key supported) |
| GET | `/api/v1/mehfils/me` | yes | own Mehfil + whether creation is possible |
| PATCH | `/api/v1/mehfils/me` | yes | name, bio, avatar, banner, links |
| POST | `/api/v1/mehfils/me/handle` | yes | change the handle (2 per 14 days) |
| POST | `/api/v1/mehfils/me/subdomain` | yes | owner toggle for the subdomain |
| GET | `/api/v1/mehfils/handle-availability?handle=` | no | is a handle free, and why not |
| GET | `/api/v1/mehfils/by-handle/{handle}` | no | public profile (also the "moved" answer) |
| GET | `/api/v1/mehfils/{mehfil_id}` | no | public profile by 15-digit ID |

Public endpoints are throttled at **120 requests/minute per IP**, cached in
Redis for 60 seconds and answered with an `ETag`; send `If-None-Match` to get a
`304 Not Modified`.

## 9. Create a Mehfil

`POST /api/v1/mehfils` (Idempotency-Key recommended)

```json
{
  "handle": "Arman",
  "name": "Arman's Mehfil",
  "bio": "Creator of things",
  "avatar_url": "https://cdn.example/avatar.png",
  "links": [{"label": "Website", "url": "https://example.com"}]
}
```

`201 Created`

```json
{
  "id": "6f1c...",
  "mehfil_id": "792395085504153",
  "handle": "Arman",
  "handle_key": "arman",
  "name": "Arman's Mehfil",
  "bio": "Creator of things",
  "avatar_url": "https://cdn.example/avatar.png",
  "banner_url": "",
  "links": [{"label": "Website", "url": "https://example.com"}],
  "status": "active",
  "is_monetized": false,
  "subdomain_enabled": true,
  "subdomain_url": null,
  "subdomain_eligibility": {
    "eligible": false,
    "subdomain_url": null,
    "failed": ["not_monetized"],
    "checks": {
      "is_monetized": {"ok": false, "reason": "Monetization is enabled by QalbConverfy staff."},
      "subdomain_enabled": {"ok": true, "reason": "Turn the subdomain on for this Mehfil."},
      "handle_is_subdomain_safe": {"ok": true, "reason": "Handles with an underscore or period cannot be a subdomain."},
      "label_not_reserved": {"ok": true, "reason": "This label is reserved for the platform."},
      "platform_subdomains_enabled": {"ok": true, "reason": "Subdomains are temporarily disabled by QalbConverfy."}
    }
  },
  "profile_url": "https://qalbconverfy.zeaipc.in/@Arman",
  "handle_changes_remaining": 2,
  "created_at": "2026-12-20T11:20:03Z",
  "updated_at": "2026-12-20T11:20:03Z"
}
```

Preconditions (all must hold, `400` with `details.checks` naming the failing one):
verified email, active account, 13-17 with parental consent on file, no Mehfil yet.

Handle rules: 3-30 characters, `A-Z a-z 0-9 . _ -`, must start and end with a
letter or digit, no two special characters in a row, ASCII only, not reserved,
not exactly 15 digits.

## 10. Own Mehfil

`GET /api/v1/mehfils/me` — before creating anything:

```json
{
  "mehfil": null,
  "can_create": false,
  "checks": {
    "email_verified": {"ok": false, "reason": "Verify your email address first."},
    "account_active": {"ok": true, "reason": "Your account is not active."},
    "age_rules": {"ok": true, "reason": "A parent or guardian must confirm consent before you create a Mehfil."},
    "no_existing_mehfil": {"ok": true, "reason": "This account already has a Mehfil."}
  }
}
```

`PATCH /api/v1/mehfils/me` accepts any subset of `name`, `bio`, `avatar_url`,
`banner_url`, `links` (max 5, https only, no credentials in URLs).

## 11. Handle change

`POST /api/v1/mehfils/me/handle` `{"handle": "arman2"}`

`200` returns the owner payload. Limits and behaviour:

- **2 changes per 14 days** (then `400` with `details.handle`).
- The old handle stays reserved to this Mehfil for **90 days**; nobody else can
  take it, and the same Mehfil may reclaim it immediately.
- Requests for an old handle are **not redirected**: the public API answers
  `200` with `status: "moved"`.

```json
{
  "status": "moved",
  "requested_handle": "arman",
  "handle": "arman2",
  "mehfil_id": "792395085504153",
  "profile_url": "https://qalbconverfy.zeaipc.in/@arman2"
}
```

## 12. Subdomain

`POST /api/v1/mehfils/me/subdomain` `{"enabled": true}`

A subdomain (`https://<handle_key>.qalbconverfy.zeaipc.in`) is served only when
**all** of these hold: staff enabled monetization, the owner left the toggle on,
the handle is DNS-safe (no `_` or `.`), the label is not reserved, and the
platform switch is on. `subdomain_eligibility` explains every condition.

When monetization is removed the subdomain answers
`{"status": "unavailable_subdomain", "reason": "not_monetized"}` while the path
profile (`/@handle`) keeps working.

## 13. Public profile

`GET /api/v1/mehfils/by-handle/arman`

```json
{
  "status": "active",
  "mehfil_id": "792395085504153",
  "handle": "Arman",
  "name": "Arman's Mehfil",
  "bio": "Creator of things",
  "avatar_url": "https://cdn.example/avatar.png",
  "banner_url": null,
  "links": [{"label": "Website", "url": "https://example.com"}],
  "is_monetized": false,
  "subdomain_url": null,
  "profile_url": "https://qalbconverfy.zeaipc.in/@Arman",
  "created_at": "2026-12-20T11:20:03Z"
}
```

This is the complete public field set: no email, no date of birth, no internal
UUID, no role, no moderation state. Lookup is case-insensitive; unknown,
suspended and deleted Mehfils answer `404`.

## 14. Handle availability

`GET /api/v1/mehfils/handle-availability?handle=arman`

```json
{
  "handle": "arman",
  "handle_key": "arman",
  "available": false,
  "reason": "taken",
  "detail": "This handle is already taken."
}
```

`reason` is one of `invalid_format`, `reserved`, `blocked`, `taken`,
`reserved_by_history`, or `null` when available.

---

# Part 3 — Uploads and content (M6)

## 15. Upload flow (two steps)

Direct-to-cloud: the browser uploads to Cloudinary or S3 with a signature from
this API. No secret ever reaches the client.

### 15.1 Ask for a signature

`POST /api/v1/uploads/sign`

```json
{"kind": "video", "mime": "video/mp4", "size_bytes": 5242880,
 "width": 1080, "height": 1920, "duration_ms": 45000}
```

`201 Created`

```json
{
  "asset_id": "9f2c1b7e-5a4d-4c3e-9a11-0d2b7c6f8e10",
  "provider": "cloudinary",
  "upload_url": "https://api.cloudinary.com/v1_1/qalb-demo/video/upload",
  "method": "POST",
  "fields": {"folder": "qalbconverfy", "public_id": "<uuid>/<hex>",
             "timestamp": "1797786095", "api_key": "123456789", "signature": "…"},
  "asset_key": "<uuid>/<hex>",
  "expires_at": "2026-12-21T13:30:00+00:00"
}
```

With `MEDIA_STORAGE_PROVIDER=s3` the answer is a presigned `PUT` instead:
`upload_url` already carries `X-Amz-Signature`, and `fields` holds the headers
to send (`Content-Type`).

Limits (rejected with `400` and `details`): mime must be in the allow-list for
the kind, size must be ≤ 10 MB (image), 512 MB (video) or 64 MB (audio).

### 15.2 Upload, then reference the asset

Upload the file to `upload_url` with `fields`, then create content with the
`asset_id`s. The server verifies each asset exists, belongs to you and still
respects the limits before attaching it.

## 16. Create content

`POST /api/v1/content` (Idempotency-Key supported)

```json
{
  "kind": "post",
  "visibility": "public",
  "caption": "मेरा #इश्क़ @zoya",
  "language": "hi",
  "media": ["9f2c1b7e-5a4d-4c3e-9a11-0d2b7c6f8e10"],
  "scheduled_at": null
}
```

`201 Created` (owner view)

```json
{
  "id": "6a1d…", "mehfil": {"mehfil_id": "792395085504153", "handle": "Arman", "name": "Arman's Mehfil"},
  "kind": "post", "caption": "मेरा #इश्क़ @zoya", "language": "hi",
  "media": [{"position": 0, "type": "image", "url": "https://res.cloudinary.com/…",
             "mime": "image/jpeg", "width": 1080, "height": 1080,
             "duration_ms": null, "processing_state": "ready", "thumbnail_url": null}],
  "hashtags": ["इश्क़"], "mentions": ["zoya"],
  "like_count": 0, "comment_count": 0, "save_count": 0, "repost_count": 0, "view_count": 0,
  "status": "draft", "visibility": "public", "scheduled_at": null,
  "published_at": null, "expires_at": null, "created_at": "2026-12-21T13:20:00Z"
}
```

Per-kind rules (`400` with `details.<field>`):

| kind | media | extra |
| --- | --- | --- |
| `post` | 1-10 images/videos | carousel; no audio |
| `loop` | exactly 1 vertical video | ≤ 180 s, `height ≥ width` |
| `video` | exactly 1 video | ≤ 2 h, `title` required (≤ 100), `description` ≤ 5000, optional `chapters` (`title`, `start_ms`, ascending) |
| `story` | exactly 1 image or video | video ≤ 60 s, cannot be scheduled, expires 24 h after publish |
| `community` | none | `caption` text required, optional `poll` `{question, options[2..4]}` |

Caption ≤ 2200 characters. Hashtags and `@mentions` are parsed server-side
(Unicode-aware: `#इश्क़`, `#محبت`), capped at 30 and 20, and stored normalised.

## 17. Read content

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/api/v1/content/{id}` | visibility aware; owner gets lifecycle fields |
| GET | `/api/v1/mehfils/{mehfil_id}/content` | cursor pagination, newest first |
| GET | `/api/v1/content/drafts` | your drafts (auth) |
| PATCH | `/api/v1/content/{id}/edit` | `caption`, `visibility`, `alt_text`, `location`, `title`, `description` |
| POST | `/api/v1/content/{id}/publish` | draft → published (idempotent) |
| DELETE | `/api/v1/content/{id}/delete` | soft delete, `204` |

Visibility in M6: `public` is readable by anyone, `private` by its owner only,
and `followers` / `close_friends` are stored but not yet granted to other
viewers — the M7 social graph plugs into `CONTENT_VISIBILITY_HOOK` without any
change to these endpoints. Unknown, unpublished, expired (stories after 24 h)
and deleted content all answer `404`.

Scheduled content stays `draft` until a Celery beat task publishes it at
`scheduled_at` (idempotent, one minute cadence).

## 18. Playlists

Playlists are modelled (`Playlist`, `PlaylistItem`) and validated in the
service layer: videos and loops from the same Mehfil, published only, once each.
HTTP endpoints for playlists are part of the M7/M8 work; the model and rules
exist now so content creation cannot create invalid playlists.

---

# Part 4 — Social graph (M7)

A follow is between two Mehfils (public identities), never between user rows.

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| POST | `/api/v1/mehfils/{mehfil_id}/follow` | yes | follow (or request, if the target is private) |
| DELETE | `/api/v1/mehfils/{mehfil_id}/follow` | yes | unfollow |
| GET | `/api/v1/mehfils/{mehfil_id}/followers` | no | followers (privacy-aware) |
| GET | `/api/v1/mehfils/{mehfil_id}/following` | no | following (privacy-aware) |
| GET | `/api/v1/mehfils/{mehfil_id}/relationship` | no | your relationship to that Mehfil |
| GET | `/api/v1/me/follow-requests` | yes | pending requests for your Mehfil |
| POST | `/api/v1/me/follow-requests/{id}/approve` | yes | accept a request |
| POST | `/api/v1/me/follow-requests/{id}/reject` | yes | reject a request |
| POST/DELETE | `/api/v1/mehfils/{mehfil_id}/block` | yes | block / unblock |
| POST/DELETE | `/api/v1/mehfils/{mehfil_id}/mute` | yes | mute / unmute |
| POST/DELETE | `/api/v1/mehfils/{mehfil_id}/close-friend` | yes | Qalb Circles add / remove |
| GET | `/api/v1/me/close-friends` | yes | your Qalb Circles list |

`POST /follow` answers `201` when the edge was created and `200` when it already
existed (idempotent), with `{"state": "accepted"|"pending", "created": bool}`.
Following a **private** Mehfil creates a `pending` request; nothing is granted
until the owner approves. Follow actions are rate limited to 120 per hour per
account.

Blocking removes every follow edge in both directions, clears close-friend and
mute rows between the pair, and hides content both ways. Muting hides a Mehfil
from feeds (M9) but does not hide its profile content.

## 19. Visibility matrix (M7)

`GET /api/v1/mehfils/me` and `PATCH /api/v1/mehfils/me` now accept
`visibility: "public" | "private"`. Public profiles expose
`followers_count`, `following_count` and `visibility`.

What a viewer sees, proven by `apps/social/tests/test_visibility.py`:

| Viewer | `public` | `followers` | `close_friends` | `private` |
| --- | --- | --- | --- | --- |
| owner | yes | yes | yes | yes |
| accepted follower | yes | yes | no | no |
| close friend (also following) | yes | yes | yes | no |
| close friend (not following) | yes | no | yes | no |
| pending requester | yes | no | no | no |
| stranger | yes | no | no | no |
| blocked (either direction) | no | no | no | no |
| anonymous | yes | no | no | no |

On a **private** Mehfil the same table applies, except `public` content is also
hidden from strangers and anonymous viewers: only the owner and accepted
followers see it. Followers and following lists of a private Mehfil answer
`404` to anyone who is not the owner or an accepted follower.

---

# Part 5 — Engagement (M8)

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| POST/DELETE | `/api/v1/content/{id}/like` | yes | like / unlike |
| GET | `/api/v1/content/{id}/likes` | no | who liked it (first 50) |
| POST | `/api/v1/content/{id}/comments` | yes | comment or reply (`parent_id`) |
| GET | `/api/v1/content/{id}/comments/list` | no | top-level comments with their replies |
| PATCH | `/api/v1/comments/{id}/edit` | yes | edit within 15 minutes |
| DELETE | `/api/v1/comments/{id}/delete` | yes | author or content owner, soft delete |
| POST | `/api/v1/comments/{id}/pin/pin` · `/pin/unpin` | yes | content owner only |
| POST/DELETE | `/api/v1/comments/{id}/like` | yes | comment like / unlike |
| POST/DELETE | `/api/v1/content/{id}/save` | yes | save into a collection |
| POST/DELETE | `/api/v1/content/{id}/repost` | yes | repost / undo |
| POST | `/api/v1/content/{id}/view` | no | count a view (deduped 24 h) |
| GET | `/api/v1/me/saved` | yes | your saved items, newest first |
| GET/POST | `/api/v1/me/collections` | yes | list / create collections |

## 20. Likes and counters

`POST /api/v1/content/{id}/like` → `{"liked": true, "like_count": 12}`

Idempotent: liking twice keeps one row and one increment. Every counter
(`like_count`, `comment_count`, `save_count`, `repost_count`, `view_count`)
moves inside the same transaction as the row that changed, with `F()` and a
`Greatest(…, 0)` floor, so a double-unlike cannot push a counter negative.

## 21. Comments

```json
{"text": "wah, kya baat hai", "parent_id": null}
```

`201 Created` returns the comment with `author`, `pinned`, `like_count`,
`edited_at`, `is_liked` and (for top-level) `replies`.

Rules: text ≤ 2200 characters; **one level of replies only** (replying to a
reply is a `400`); edits allowed for 15 minutes (`edited_at` is set); the author
or the content owner may delete (soft delete scrubs the body and decrements the
counter); only the content owner may pin, and pinning one comment unpins the
previous one; replies cannot be pinned.

## 22. Saves and collections

`POST /api/v1/content/{id}/save` (optional `{"collection_id": "..."}`) →
`{"saved": true, "save_count": 3, "collection_id": "..."}`

The first save creates the **All saved** collection automatically. Saving again
into another collection moves the item instead of duplicating it. Collection
names are unique per Mehfil and 1-60 characters.

`GET /api/v1/me/saved` returns `{saved_at, collection, content}` per item, cursor
paginated.

## 23. Reposts

`POST /api/v1/content/{id}/repost` → `{"reposted": true, "repost_count": 1}`

You cannot repost your own content, blocked pairs are refused, and the content
must be published and visible to you. One repost per Mehfil per content.

## 24. Views

`POST /api/v1/content/{id}/view` → `{"counted": true, "view_count": 41}`

Counting is Redis-backed: one view per signed-in Mehfil, or per anonymous
fingerprint (IP + user agent hash), per 24 hours. A Celery beat task flushes the
buffers into `Content.view_count` every minute; a repeated flush is a no-op.

## 25. Outbox

Every like, comment, reply, save and repost writes an `OutboxEvent` row in the
same transaction as the change. The notification relay that consumes
`processed_at IS NULL` is M10; nothing else reads the table yet.

---

# Part 6 — Feed, explore and search (M9)

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/api/v1/feed/following` | yes | newest-first feed from Mehfils you follow + your own |
| GET | `/api/v1/feed/explore` | no | trending, score ordered (`limit` 1-50) |
| GET | `/api/v1/hashtags/{key}/content` | no | one hashtag's content |
| GET | `/api/v1/search?q=&type=content\|mehfils\|all` | no | search captions and Mehfils |

## 26. Following feed

`GET /api/v1/feed/following` (cursor paginated, 20 per page)

```json
{"next": "https://…/api/v1/feed/following?cursor=cD0yMDI2…", "previous": null,
 "results": [{"id": "6a1d…", "mehfil": {"handle": "Arman"}, "caption": "…"}]}
```

Membership: content from Mehfils you follow with an **accepted** follow, plus
your own. Muted and blocked Mehfils are removed. Visibility still applies, so a
followers-only post is visible and a private Mehfil you do not follow is not.

The **first page** is cached in Redis for 60 seconds (`FEED_CACHE_SECONDS`) and
is dropped the moment you publish, so your own new post appears immediately;
other people's new posts can take up to a minute to appear. Pages after the
first are never cached, so the cursor always walks live data.

Fan-out is **on read** in M9: one indexed query over the follow edges. That is
the right shape until a single Mehfil's follower count makes the query too wide;
then the same selector can be swapped for a fan-out-on-write timeline without
changing the API.

## 27. Explore / trending

`GET /api/v1/feed/explore?limit=20`

Score per post:

```
score = (1·likes + 2·comments + 3·saves + 4·reposts + 0.1·views) / (age_hours + 2)^1.5
```

Scores live in a Redis sorted set (`discovery:trending`), rebuilt every five
minutes by `apps.discovery.tasks.refresh_trending` over the last 7 days of
published content. If the set is empty (cold start, Redis restart) the endpoint
falls back to the database ordered by likes and views, so explore is never
blank. Only content the viewer may read is returned.

## 28. Hashtags

`GET /api/v1/hashtags/{key}/content` — `key` is case-folded, so `Ishq`, `ishq`
and `#ishq` are the same page. Unicode tags work (`/hashtags/इश्क़/content`).
Private and unpublished content never appears.

## 29. Search

`GET /api/v1/search?q=sukoon&type=all`

```json
{"query": "sukoon", "content": [ … ], "mehfils": [ {"handle": "…"} ]}
```

- PostgreSQL: full-text search over caption and title
  (`to_tsvector('simple', …)` + GIN index), and `pg_trgm` similarity for Mehfil
  handles and names, so a typo still finds the creator.
- SQLite (offline test run): `icontains` with the same API.
- A query shorter than 2 characters returns an empty result with an
  explanation instead of scanning the table.
- Private Mehfils, private content, blocked pairs and removed items are excluded.
- `SEARCH_BACKEND` is the swap point: `DatabaseSearchBackend` ships today;
  `MeilisearchSearchBackend` exists as an interface and raises
  `NotImplementedError` on purpose until an engine is provisioned.

---

# Part 7 — Notifications and moderation (M10)

## 30. Notifications

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/api/v1/me/notifications?unread=true` | yes | cursor paginated inbox |
| POST | `/api/v1/me/notifications/{id}/read` | yes | mark one read |
| POST | `/api/v1/me/notifications/read-all` | yes | mark everything read |
| GET | `/api/v1/me/notifications/unread-count` | yes | `{"unread": 3}` |
| GET/PATCH | `/api/v1/me/notification-preferences` | yes | channels, quiet hours, digest |
| POST/DELETE | `/api/v1/me/push-devices[/{token}]` | yes | register / remove a device |

Notifications are produced by a **relay** that reads the M8 outbox
(`OutboxEvent.processed_at IS NULL`) every 30 seconds: like, comment, reply,
save, repost, mention, follow, follow request. Rules:

- never notify yourself;
- one row per event per recipient (`dedupe_key`), so a retried relay is safe;
- `inapp=false` suppresses the row entirely;
- email and push respect the preference and **quiet hours** (a window that may
  wrap midnight) — the row is still created, delivery waits for the digest;
- `digest: daily|weekly` defers email to the digest task instead of sending
  immediately.

Push is behind a provider interface: `LoggingPushProvider` ships (logs and
returns), `FCMPushProvider` raises `NotImplementedError` until credentials exist,
selected by `NOTIFICATIONS_PUSH_PROVIDER`.

## 31. Reporting and the 3-hour SLA

`POST /api/v1/reports`

```json
{"target_type": "content", "target_id": "6a1d…", "reason": "harassment",
 "details": "threatening messages in the caption"}
```

`201 Created` with `status: "open"` and `sla_due_at` = now + **3 hours**
(`MODERATION_SLA_HOURS`, the IT Rules deadline). Filing the same open report
twice returns the first one instead of duplicating it.

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/api/v1/me/reports` | yes | reports you filed and their outcome |
| POST | `/api/v1/reports/{id}/appeal` | yes | appeal a decision (affected Mehfil only) |
| GET | `/api/v1/moderation/queue` | staff | open reports, soonest SLA first |
| GET | `/api/v1/moderation/overdue` | staff | past-SLA reports + live stats |
| POST | `/api/v1/moderation/reports/{id}/resolve` | staff | `remove_content`, `suspend_mehfil`, `ban_mehfil`, `warn`, `none` |
| POST | `/api/v1/moderation/appeals/{id}/decide` | staff | `upheld` or `overturned` |
| GET | `/api/v1/grievance` | public | grievance officer + SLA (IT Rules) |

Resolution writes a `ModerationAction` row with a content snapshot, applies the
action (`remove_content` sets the post to `removed`; `suspend_mehfil` suspends
the profile) and records an audit event. `overturned` appeals restore the content
and dismiss the report. `flag_overdue_reports` runs every 10 minutes and stamps
`flagged_overdue_at` once, so the overdue queue is a single indexed query.

---

# Part 8 — Sarvam AI features (M11)

Off by default. With `SARVAM_ENABLED=false` or no `SARVAM_API_KEY`, every
endpoint answers `503` with `error.code = "ai_not_configured"` and publishing
never breaks.

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| POST | `/api/v1/ai/translate` | yes | Zubaan Bridge: caption translation |
| POST | `/api/v1/ai/speak` | yes | Bulbul TTS, returns `audio/mpeg` |
| POST | `/api/v1/ai/moderate` | staff | one-line policy hint for a report |
| GET | `/api/v1/ai/status` | staff | enabled/configured + caps (never the key) |

```json
POST /api/v1/ai/translate
{"text": "dil se likha hai", "target_language_code": "ur-IN", "source_language_code": "hi-IN"}

200 {"translated_text": "دل سے لکھا ہے", "target_language_code": "ur-IN", "source_language_code": "hi-IN"}
```

Cost control is inside the client: a **daily call cap** and a **monthly character
cap** live in Redis and are checked *before* the request, so a runaway loop stops
before it spends money. Retries happen only for 429/5xx with exponential backoff
and jitter; a 4xx fails immediately. Translations are cached for 7 days by a hash
of (source, target, text), so repeat captions cost nothing. The API key is read
from the environment, never logged, and `repr(client)` hides it.

`POST /api/v1/ai/speak` returns the audio bytes directly (`Cache-Control:
private, max-age=600`); upload them to your media bucket if you need a permanent
URL. `POST /api/v1/ai/moderate` is staff-only and is a *hint* for a human
moderator, never an automatic takedown.
