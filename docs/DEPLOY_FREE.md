# Deploying the backend on free tiers (no blueprint, no paid plans)

This path uses only free plans and **no `render.yaml`**. The API runs as one
Render *free web service*; Postgres comes from Neon and the cache is optional.

| Piece | Free option | Limit that matters |
| --- | --- | --- |
| API | Render **Free** web service (Docker) | 512 MB RAM, sleeps after 15 min idle, ~50 s cold start |
| Database | Neon **Free** Postgres 16 | 0.5 GB storage, auto-suspend when idle |
| Cache (optional) | Upstash Redis **Free** | 10k commands/day, 256 MB |
| Scheduler | cron-job.org or GitHub Actions schedule | pings the cron endpoint |

No Celery worker or beat: the free plan cannot run background workers, so the
same jobs run from `POST /internal/cron` (see step 5). Everything is idempotent.

## 1. Create the database (Neon)

1. neon.tech → sign up → **New project** → region **Singapore** (or the closest
   to your users) → Postgres 16.
2. Copy the **pooled** connection string. It looks like:
   `postgresql://user:pass@ep-xxx-pooler.ap-southeast-1.aws.neon.tech/neondb?sslmode=require`
3. Keep it; this is `DATABASE_URL`. The `?sslmode=require` part is required.

## 2. (Optional) Create the cache (Upstash)

Skipping this is fine: set `CACHE_URL=locmem` and the app uses an in-process
cache. You lose shared rate-limit counters and the view dedupe across restarts,
nothing else.

1. upstash.com → **Create database** → Redis → region **ap-southeast-1** → free.
2. Copy the **TLS** URL (`rediss://...`). That is `CACHE_URL`.

## 3. Create the web service (Render, no blueprint)

1. Render → **New → Web Service** → connect `zikreameen/qalbconverfy-backend`.
2. Settings:
   - **Language / Runtime:** Docker
   - **Dockerfile path:** `./Dockerfile`
   - **Instance type:** Free
   - **Region:** Singapore
   - **Health check path:** `/healthz`
3. **Start command: leave the "Docker Command" field EMPTY.** The image runs
   `scripts/start.sh`, which applies migrations, collects static files and then
   starts gunicorn. (A `sh -c "..."` value in that field fails with status 127,
   because Render passes the string without a shell.)

4. **Environment variables:**

   | Key | Value |
   | --- | --- |
   | `DJANGO_SETTINGS_MODULE` | `config.settings.prod` |
   | `DJANGO_SECRET_KEY` | long random string (Render can generate one) |
   | `DJANGO_ALLOWED_HOSTS` | `qalbconverfy-api.onrender.com` |
   | `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://<your-vercel-domain>` |
   | `DATABASE_URL` | the Neon pooled URL |
   | `CACHE_URL` | the Upstash `rediss://` URL, or `locmem` |
   | `WEB_CONCURRENCY` | `2` (keeps the 512 MB instance inside its budget) |
   | `GUNICORN_THREADS` | `4` |
   | `SESSION_COOKIE_SAMESITE` | `None` (only when the frontend is on another domain) |
   | `CSRF_COOKIE_SAMESITE` | `None` (same condition) |
   | `INTERNAL_CRON_TOKEN` | long random string (see step 5) |
   | `SARVAM_ENABLED` | `false` until you have a Sarvam key |

5. Deploy. First build takes 5-8 minutes on the free plan.

### 3b. Two more variables that login depends on

| Key | Value | Why |
| --- | --- | --- |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://qalbapitest.vercel.app` | without it, signup/login POSTs are rejected with a CSRF 403 |
| `ANYMAIL_BREVO_API_KEY` **or** `EMAIL_HOST_PASSWORD` | Brevo API key, or the SMTP key | sends the verification email |

The sender is **fixed in code** (`config/settings/base.py`):
`QalbConverfy <no-reply@em.qalbconverfy.zeaipc.in>` — that address must be a
verified sender in Brevo. It is deliberately not an environment variable: a typo
there silently breaks verification for every new user.

Two ways to send, picked automatically in `config/settings/prod.py`:

| You have | Set | Backend used |
| --- | --- | --- |
| Brevo API key | `ANYMAIL_BREVO_API_KEY` | `anymail` REST (no SMTP ports) |
| Brevo SMTP key | `EMAIL_HOST_PASSWORD` (+ `EMAIL_HOST=smtp-relay.brevo.com`, `EMAIL_PORT=587`, `EMAIL_HOST_USER=<brevo login>`, `EMAIL_USE_TLS=true`) | Django SMTP |
| neither | nothing | console: the code appears in the service log |

Check it from the Render shell:

```bash
python manage.py send_test_email you@example.com          # sends one email
python manage.py send_test_email you@example.com --dry-run  # config only
```

Verification is **mandatory**, so with no mailer configured nobody can log in. Without
the key the backend now falls back to the console email backend and logs
`email.brevo_key_missing` — the 6-digit code then appears in the Render log, which
is enough to test end to end. For real users, set the Brevo key (or point
`EMAIL_BACKEND`/`EMAIL_HOST` at your SMTP provider).

## 4. Point the frontend at it

Vercel → Settings → Environment Variables:

```
NEXT_PUBLIC_API_BASE = https://qalbconverfy-api.onrender.com
NEXT_PUBLIC_SITE_URL = https://<your-vercel-domain>
```

Redeploy the frontend. Because the two hosts differ, the API needs
`SESSION_COOKIE_SAMESITE=None`, `CSRF_COOKIE_SAMESITE=None` and
`DJANGO_CSRF_TRUSTED_ORIGINS=https://<your-vercel-domain>`, otherwise login and
signup fail with a CSRF error.

## 5. Schedule the background jobs (free)

1. Generate a token: `openssl rand -hex 32` → set it as `INTERNAL_CRON_TOKEN`.
2. On cron-job.org (free) or a GitHub Actions schedule, POST every 5 minutes:

   ```bash
   curl -X POST https://<api-host>/internal/cron \
        -H "X-Cron-Token: $INTERNAL_CRON_TOKEN"
   ```

   Response: `{"ok": true, "output": ["notifications relayed: 0", "reports flagged overdue: 0", "trending rows refreshed: 12"]}`

   With `INTERNAL_CRON_TOKEN` unset the endpoint answers **404**, so it is
   invisible on deployments that do not need it.

3. Optional: add `--purge` to the schedule once a day by running
   `python manage.py run_periodic --purge` from the Render shell instead.

## 6. Verify

```bash
curl https://<api-host>/healthz            # {"status": "ok"}
curl https://<api-host>/readyz             # database + cache reachable
curl "https://<api-host>/api/v1/feed/explore?limit=1"
```

Then open the Vercel site: `/explore` should show real posts once someone has
published, `/signup` should create an account, `/home` should show the feed.

## 7. What the free tier cannot do (be honest about it)

- **Cold starts**: the service sleeps after 15 minutes of no traffic; the first
  request then takes ~50 s. A free pinger hitting `/healthz` every 10 minutes
  keeps it warm (this counts against your free instance hours).
- **No Celery**: notifications, trending and the moderation SLA only advance
  when the cron endpoint is called. With a 5-minute ping that is fine.
- **512 MB RAM**: two gunicorn workers with 4 threads each is the ceiling. Raise
  `WEB_CONCURRENCY` only on a paid instance.
- **No media storage**: uploads need Cloudinary/S3 credentials (`MEDIA_*` env
  vars). Without them the media endpoints return configuration errors.
- **Neon free storage (0.5 GB)** fills quickly with media rows and view counts;
  prune with `python manage.py run_periodic --purge` and Neon's SQL editor.
- **No free custom domain on Render** beyond the `onrender.com` subdomain.

### If the browser shows ERR_TOO_MANY_REDIRECTS

That is a redirect loop between the frontend proxy and Django's
`SECURE_SSL_REDIRECT`. Two ways to stop it:

1. Use the middleware proxy in `frontend/src/middleware.ts` (already in the repo);
   it sends `x-forwarded-proto: https`, so Django answers 200 instead of a 301.
2. Belt and braces: set `SECURE_SSL_REDIRECT=false` on Render. TLS still
   terminates at the platform edge, so nothing is served in the clear.

Never point `API_PROXY_TARGET` at the frontend's own domain — that is an
immediate loop.

### If the deploy still exits with status 127

The log line `sh: 1: python manage.py migrate ... : not found` means the service
still has the old **Docker Command / Start Command** value saved in the Render
dashboard. Render runs that field **without a shell**, so the whole string is
treated as one command name. The repository image is correct; the dashboard
override is what fails.

Fix, in this order:

1. **Settings → Docker Command (Start Command) → clear it → Save → Manual Deploy.**
   The image already runs `scripts/start.sh` (migrate, collectstatic, gunicorn).
2. If the field refuses to stay empty, put a single path with **no spaces and no
   quotes**: `/app/scripts/start.sh` — Render can execute that directly.
3. Still stuck? Delete the service and create a new **Web Service** from the same
   repo; a fresh service leaves that field empty.

After a correct deploy the log shows:

```
==> applying migrations
==> collecting static files
==> starting gunicorn on :10000
==> Your service is live
```
