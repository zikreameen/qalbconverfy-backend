# Milestone report — M11 (Sarvam AI)

## Files

```
apps/integrations/apps.py
apps/integrations/sarvam/{client,services,api,urls}.py
apps/integrations/sarvam/tests/{test_client,test_api}.py
config/settings/base.py   SARVAM_* settings, "ai" rate limit, app registration
config/urls.py            AI routes
docs/{API.md (part 8), MILESTONE-M11.md}, CHANGELOG.md, README.md
```

## Real command output

```bash
uv run ruff check .                     # All checks passed!
uv run mypy apps config                 # Success: no issues found
uv run python manage.py makemigrations --check --dry-run   # No changes detected
uv run python manage.py spectacular --validate --fail-on-warn   # exit 0
uv run pytest                           # 615 passed, 6 skipped (SQLite)
TEST_DATABASE_URL=postgres://… CACHE_URL=redis://… uv run pytest   # 621 passed
```

## Assumptions

1. **Off by default.** `SARVAM_ENABLED=false` and an empty key are the safe
   defaults; the AI path can never block a publish.
2. **The key is server-side only**, read from the environment, never logged and
   never serialised (`/ai/status` reports caps, not the key).
3. **Cost caps are checked before the call**, so a runaway loop stops spending
   immediately rather than after the bill.
4. **Retries only for 429/5xx**, with exponential backoff plus jitter; 4xx fails
   fast because retrying a bad request cannot help.
5. **Translation is cached for 7 days** by a hash of (source, target, text).
6. **Moderation hints are advisory** and staff-only; no automatic takedown.
7. **The transport is injectable**, which is why the tests run without network.

## Self-review — security

| Risk | Mitigation |
| --- | --- |
| Key leaking to clients | no endpoint returns it; `repr` hides it; env-only |
| Key leaking to logs | never logged; failures log the error string only |
| Runaway spend | daily call cap + monthly character cap, checked pre-call |
| Prompt injection through content | the moderation prompt is fixed and the reply is advisory |
| Abuse of AI endpoints | 60 calls/hour/account via the Redis limiter |
| Vendor outage breaking the app | services swallow `SarvamError` and return `None` |

## Self-review — scalability

- No new database tables: the integration is stateless.
- Caching removes repeat spend on the same caption.
- Caps and counters live in Redis, shared by every worker.
- Requests are bounded (2000 chars translate, 1000 chars TTS).

## Known limitations

- Dubbing and document AI are not wired.
- Speech output is not stored.
- Caps are per cache backend; a multi-region setup needs the shared Redis it
  already has in production.
- No circuit breaker yet.
