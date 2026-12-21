# Milestone report — M7 (social graph)

## Files

```
apps/social/{constants,models,services,selectors,visibility,tasks,admin}.py
apps/social/api/{serializers,views,urls}.py
apps/social/migrations/0001_initial.py
apps/social/tests/{test_models,test_services,test_api,test_visibility}.py
apps/mehfils/models.py                     + visibility, followers_count, following_count
apps/mehfils/migrations/0004_...           + those three fields
apps/mehfils/migrations/0005_restore_mehfil_id_trigger.py   trigger re-create (SQLite rebuild)
apps/mehfils/{services,api/serializers}.py visibility toggle + counts on the payload
apps/content/selectors.py                  hook now receives the full published set
config/settings/base.py                    apps.social, CONTENT_VISIBILITY_HOOK, follow limit, beat task
config/urls.py                             social routes
docs/API.md (part 4), CHANGELOG.md, README.md, docs/openapi.yml
```

## Real command output

```bash
uv run ruff check .                      # All checks passed!
uv run ruff format --check .             # clean
uv run mypy apps config                  # Success: no issues found in 133 source files
uv run bandit -c pyproject.toml -r apps config   # No issues identified
uv run python manage.py makemigrations --check --dry-run   # No changes detected
uv run python manage.py spectacular --validate --fail-on-warn   # exit 0, 40 paths
uv run pytest                            # 449 passed, 4 skipped (SQLite)
TEST_DATABASE_URL=postgres://… CACHE_URL=redis://… uv run pytest   # 453 passed
```

## Assumptions

1. **Follows are Mehfil-to-Mehfil.** A user without a Mehfil cannot follow
   anyone; the API answers 404 with "You do not have a Mehfil yet."
2. **`pending` only exists for private Mehfils.** Public Mehfils accept a follow
   immediately, so the request inbox stays small and meaningful.
3. **Approving a request grants `public` + `followers` content**, and the owner
   may still keep `close_friends` / `private` posts out of it.
4. **Qalb Circles does not require a follow.** The owner explicitly picked that
   Mehfil, so close-friend content is visible even without a follow edge.
5. **Blocking is symmetric for reads, asymmetric for the record**: one `Block`
   row, but both directions are hidden and all follow edges are removed.
6. **Counters are a cache, not the truth.** They move with `F()` on every change
   and are rebuilt hourly from the edges; a test corrupts them and proves the
   reconciliation repairs them.
7. **`FOLLOW_LIMIT` lives in code** (120/hour/account) next to the other
   limiter constants so it is reviewable in one place.
8. **Mute is stored now, enforced in M9** — hiding a profile's content would be
   wrong; feeds are where muting belongs.

## Self-review — security

| Risk | Mitigation |
| --- | --- |
| Following yourself / inflating counts | DB `CheckConstraint` on both edges + service guard |
| Duplicate follows under concurrency | unique pair constraint + `select_for_update` |
| Approving someone else's request | the view scopes the query to `followee=my Mehfil` |
| Private Mehfil leaking content | visibility hook gates public content on private profiles |
| Block bypass via cached lists | followers/following lists answer 404 when the profile is private |
| Spam follows | 120/hour/account via the Redis limiter |
| Counter drift after failures | hourly reconciliation from the edges |
| Enumeration of private followers | lists require owner or accepted follower |

## Self-review — scalability

- Counters are denormalised, so a profile read never aggregates the follow table.
- Indexes: `(followee, state)`, `(follower, state)`, unique `(follower, followee)`,
  block/mute/close pairs on both directions.
- Visibility is a single query with `__in` subqueries; no per-content lookups.
- Lists are cursor paginated (20/page).
- The reconciliation task runs hourly and only writes rows that are actually
  wrong, so a healthy graph costs one read pass.
