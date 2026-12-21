# Milestone report — M9 (feed, explore, search)

## Files

```
apps/discovery/{constants,redis_store,selectors,services,search_backends,tasks}.py
apps/discovery/api/{views,urls}.py
apps/discovery/migrations/{0001_search_indexes,0002_search_indexes_retry}.py
apps/discovery/tests/{test_feed,test_trending,test_search,test_hashtag}.py
apps/content/models.py              + index (status, -published_at)
apps/content/migrations/0002_…      + that index
apps/content/services.py            publish invalidates the author's feed page
config/settings/base.py             discovery app, search backend, feed cache, trending weights, beat task
config/urls.py                      discovery routes
docs/{API.md (part 6), PERFORMANCE.md, MILESTONE-M9.md}, loadtest/discovery.js, CHANGELOG.md, README.md
```

## Real command output

```bash
uv run ruff check .                      # All checks passed!
uv run ruff format --check .             # clean
uv run mypy apps config                  # Success: no issues found
uv run bandit -c pyproject.toml -r apps config   # No issues identified
uv run pip-audit --skip-editable         # No known vulnerabilities found
uv run python manage.py makemigrations --check --dry-run   # No changes detected
uv run python manage.py spectacular --validate --fail-on-warn   # exit 0
uv run python manage.py check --deploy   # System check identified no issues
uv run pytest                            # 551 passed, 6 skipped (SQLite)
TEST_DATABASE_URL=postgres://… CACHE_URL=redis://… uv run pytest   # 557 passed, coverage 91.87 %
```

## Assumptions

1. **Fan-out on read.** One indexed query over the follow edges per request; the
   selectors are shaped so a fan-out-on-write timeline can replace it without an
   API change.
2. **Only the first feed page is cached** (60 s) and only the author's own cache
   is dropped on publish; followers see new posts within the TTL.
3. **Trending is a Redis sorted set** rebuilt every five minutes over the last
   seven days (max 2 000 rows per refresh), with a database fallback when the
   set is empty.
4. **`PendingView`-style work indexes are avoided here**: the trending set is the
   work index itself.
5. **Search is PostgreSQL-first.** `pg_trgm` is optional: the migration creates
   the full-text indexes unconditionally and the trigram ones only when the
   extension exists; the backend detects it at runtime and falls back to
   `ILIKE`. SQLite uses `icontains`.
6. **Meilisearch/OpenSearch is an interface only** (`SEARCH_BACKEND`), and the
   stub raises `NotImplementedError` rather than returning empty results.
7. **Hashtag keys are case-folded** with the same normaliser the parser uses, so
   `#Ishq`, `ishq` and `ISHQ` are one page.

## Self-review — security

| Risk | Mitigation |
| --- | --- |
| Feed leaking private content | every queryset goes through the M7 visibility hook |
| Blocked/muted authors reappearing | `hidden_ids` is applied in the feed and in Mehfil search |
| Search exposing private profiles | only `active` + `public` Mehfils are searchable |
| Enumeration by search | short queries are refused; results are rate limited (120/min/IP) |
| Cache poisoning | keys are derived from the viewer's Mehfil id only, never from user input |
| Trending gaming | score weights are server-side settings, and only published, visible content is scored |

## Self-review — scalability

- `content_status_published (status, published_at DESC)` turns the feed and the
  trending window into index walks (see `docs/PERFORMANCE.md` for the plans).
- Full-text GIN indexes cut caption search from 3.5 ms to 0.17 ms at 4 000 rows
  and stay flat as the table grows.
- Feed page 1 comes from Redis; deeper pages are indexed scans bounded by the
  cursor.
- Trending refresh is a single 7-day scan every five minutes, independent of
  request traffic.
- Explore and hashtags reuse the public-read throttle (120/min/IP).

## Known limitations

- Fan-out on read will need replacing for very large follower counts.
- Trending covers the newest 2 000 posts of the last 7 days per refresh.
- `pg_trgm` trigram indexes are only created where the contrib module exists.
- Ranking is PostgreSQL-specific; SQLite search is a substring match.
- Explore has no cursor (top-N by score); add one when the list grows.
