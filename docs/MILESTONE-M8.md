# Milestone report — M8 (engagement)

## Files

```
apps/engagement/{constants,models,services,selectors,tasks,admin}.py
apps/engagement/api/{serializers,views,urls}.py
apps/engagement/migrations/0001_initial.py
apps/engagement/tests/{helpers,test_likes,test_comments,test_saves,test_reposts,
                      test_views,test_api}.py
config/settings/base.py     apps.engagement, edit window, view dedupe, beat task,
                            engagement rate limit (600/hour/account)
config/urls.py              engagement routes
docs/API.md (part 5), CHANGELOG.md, README.md, docs/openapi.yml
```

## Real command output

```bash
uv run ruff check .                      # All checks passed!
uv run ruff format --check .             # clean
uv run mypy apps config                  # Success: no issues found in 153 source files
uv run bandit -c pyproject.toml -r apps config   # No issues identified
uv run python manage.py makemigrations --check --dry-run   # No changes detected
uv run python manage.py spectacular --validate --fail-on-warn   # exit 0, 53 paths
uv run pytest                            # 521 passed, 5 skipped (SQLite)
TEST_DATABASE_URL=postgres://… CACHE_URL=redis://… uv run pytest   # 525 passed
```

## Assumptions

1. **Counters are denormalised on `Content`** and written with `F()` inside the
   same transaction as the engagement row; every decrement goes through
   `Greatest(…, 0)` so a double-unlike cannot go negative.
2. **Replies are one level deep**, enforced in the service (a database constraint
   cannot express "parent must be top-level" without a trigger).
3. **Edits are allowed for 15 minutes** (`ENGAGEMENT_COMMENT_EDIT_WINDOW_MINUTES`),
   then refused with a 400 that names the window.
4. **Deletion is soft and scrubs the body.** The row stays so moderation and
   counters stay consistent; lists filter it out.
5. **The "no self-repost" rule is service-level** because a `CheckConstraint`
   cannot reference `content__mehfil` (Django rejects joined fields).
6. **Views are approximate by design**: Redis buffer + 24 h dedupe, flushed each
   minute. A crash between the database write and the cache delete over-counts
   rather than losing a view — stated in the service and the changelog.
7. **`PendingView` is only a work index**, not the counter; the count itself is
   the Redis key, so the flush task never scans the cache.
8. **The outbox is written, not consumed.** M10's relay reads
   `processed_at IS NULL`; nothing in M8 depends on it.

## Self-review — security

| Risk | Mitigation |
| --- | --- |
| Liking/saving content you cannot see | every action resolves the content through `selectors.content_detail(viewer_mehfil=…)` → 404 |
| Editing someone else's comment | author check in the service |
| Deleting someone else's comment | only the author or the content owner |
| Pinning by a stranger | content owner only, and only top-level comments |
| Reposting private or blocked content | visibility + block check before insert |
| Counter tampering | `F()` + `Greatest` floor, unique rows per (content, mehfil) |
| Spam | 600 engagement actions/hour/account via the Redis limiter |
| Comment flooding a thread | one level of replies, per-comment text cap, cursor lists |

## Self-review — scalability

- All counters are columns, so a feed render never aggregates likes or comments.
- Indexes: unique `(content, mehfil)` for likes/saves/reposts, unique
  `(comment, mehfil)` for comment likes, `(content, parent, created_at)` for
  threads, `(collection, -created_at)` for saved lists, `(processed_at,
  created_at)` for the outbox relay.
- Comment lists prefetch replies and authors (constant query count), and the
  viewer's like set is one query per page, not per comment.
- View writes never touch Postgres on the read path; the flush is a minute-long
  batch job that only touches rows with pending counts.
