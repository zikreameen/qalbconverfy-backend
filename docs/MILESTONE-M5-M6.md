# Milestone report — M5 and M6

## M5 — hardening (files changed)

```
apps/mehfils/migrations/0002_mehfil_id_immutable.py   trigger raises SQLSTATE 23000
apps/mehfils/migrations/0003_mehfil_id_trigger_errcode.py  CREATE OR REPLACE for migrated DBs
apps/accounts/tests/test_adapters.py                  26 tests, 100 % on adapters.py
apps/accounts/adapters.py                             None-form fix found by the new tests
apps/accounts/utils.py                                client_ip via TRUSTED_PROXY_COUNT
apps/common/throttling.py                             DRF throttles keyed on the resolved IP
apps/mehfils/api/views.py                             public throttle uses that class
config/settings/{base,prod}.py                        TRUST_X_FORWARDED_FOR, TRUSTED_PROXY_COUNT
tests/test_client_ip.py                               15 proxy/IP tests
tests/test_throttle_redis.py                          4 real-Redis tests (skip without Redis)
docs/FRONTEND_PROXY.md                                Next.js proxy + CSRF + cookie contract
.github/workflows/ci.yml                              static, SQLite, PostgreSQL+Redis, Docker jobs
```

**Trigger fix.** `RAISE EXCEPTION '<msg>' USING ERRCODE = 'integrity_constraint_violation';`
makes psycopg raise `IntegrityError` (Django's constraint contract). Without the
ERRCODE a plain `RAISE EXCEPTION` is SQLSTATE `P0001`, which psycopg maps to
`ProgrammingError`, so the API answered 500 instead of a constraint error.
Editing `0002` is safe because the project is not deployed; a database that
already ran the old `0002` gets the corrected function from `0003`, which uses
`CREATE OR REPLACE FUNCTION` plus a trigger recreate (idempotent, Postgres-only,
no-op elsewhere).

## M6 — content (new apps)

```
apps/media/{constants,models,storage,services,api,urls,admin}.py
apps/content/{constants,parsing,validators,models,services,selectors,tasks}.py
apps/content/api/{serializers,views,urls}.py
apps/content/admin.py
apps/content/tests/{test_parsing,test_media,test_content_rules,test_content_api,
                   test_scheduling,test_playlist}.py
```

## Commands and real results

```bash
uv run ruff check .                    # All checks passed!
uv run ruff format --check .           # clean
uv run mypy apps config                # Success: no issues found in 115 source files
uv run bandit -c pyproject.toml -r apps config   # no findings
uv run python manage.py makemigrations --check --dry-run   # No changes detected
uv run python manage.py spectacular --validate --fail-on-warn  # exit 0, 30 paths
uv run pytest                          # 394 passed, 4 skipped (SQLite)
TEST_DATABASE_URL=postgres://… CACHE_URL=redis://… uv run pytest   # 398 passed
```

The PostgreSQL run used a real PostgreSQL 16 server; the Redis run used a real
`redis-server`. Both were executed for this milestone, and the trigger test
(`test_database_trigger_refuses_a_raw_update`) passes on PostgreSQL, which is
what M5-a was about.

## Assumptions

1. **Proxy hop count is configuration, not guesswork.** `TRUSTED_PROXY_COUNT`
   defaults to 1 (Vercel/Next.js). More hops than configured falls back to
   `REMOTE_ADDR`; fewer would trust attacker-controlled values, so the resolver
   never reads the left-most entry.
2. **Uploads are verified against recorded metadata**, not by calling the
   provider. A provider webhook can tighten this later without an API change.
3. **`ContentMedia.processing_state` defaults to `ready`** because direct-play
   assets need no transcode; the FFmpeg task is a deliberate stub.
4. **Community posts are text-only** (media belongs in a post), and only they
   carry a poll — matching the M6 brief.
5. **Stories expire by `expires_at` for reads and are soft-deleted by a task**
   so media can be reclaimed later without breaking the feed.
6. **Scheduling publishes at most once** because publishing is idempotent and
   the task only selects drafts whose `scheduled_at` has passed.
7. **Hashtag/mention parsing is a scanner, not a regex**, because Python's `\w`
   excludes combining marks (U+093C in `#इश्क़`).

## Self-review — security

| Risk | Mitigation |
| --- | --- |
| Uploading to another user's asset | `assets_for_owner` proves ownership; content create fails with `details.media` |
| Secret leakage from upload signing | only signatures/presigned URLs leave the server; tests assert the secret never appears |
| Oversized or wrong-type uploads | allow-list + byte limits at sign time, re-checked at attach time |
| Spoofed client IP to dodge limits | right-to-left XFF parsing with `TRUSTED_PROXY_COUNT`; 121st request still 429 |
| IDOR on content | every write resolves the content through `mehfil__owner=request.user` |
| Private content leak | detail/list go through `selectors.visible_content`; tests assert 404 for anonymous |
| S3 signature drift | SigV4 implemented explicitly, deterministic and unit-tested for structure |
| Abuse of captions | length caps, hashtag/mention caps, poll option caps, chapter ordering |
| Transcoding pretending to work | the task raises `NotImplementedError` instead of silently succeeding |

## Self-review — scalability

- Content list/detail use `select_related("mehfil")` + prefetches for
  `media__asset`, `hashtags__hashtag`, `mentions__mehfil`; a test asserts the
  query count does not grow with the number of items (it caught a real N+1).
- Indexes: `(mehfil, -created_at)`, `(mehfil, status)`, `(status, scheduled_at)`,
  `(kind, status)`, plus unique `(content, position)` and `(content, hashtag)`.
- Scheduling and story expiry are Celery beat tasks (60 s / 15 min), not request
  work; both are idempotent.
- Counters are denormalised columns written with `F()` expressions in M8, so the
  feed never aggregates likes at read time.
- Public content reads reuse the Redis cache/ETag machinery from M3.
