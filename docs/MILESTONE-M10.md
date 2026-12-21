# Milestone report — M10 (notifications + moderation)

## Files

```
apps/notifications/{constants,models,services,selectors,tasks,push,admin}.py
apps/notifications/api/{serializers,views,urls}.py
apps/notifications/tests/{test_relay,test_api}.py
apps/moderation/{constants,models,services,tasks,admin}.py
apps/moderation/api/{serializers,views,urls,permissions}.py
apps/moderation/tests/{test_reports,test_api}.py
apps/social/services.py     follow / follow-accepted emit outbox events
apps/content/services.py    mentions emit outbox events
config/settings/base.py     apps, SLA hours, grievance officer, beat tasks
docs/{API.md (part 7), MILESTONE-M10.md}, CHANGELOG.md, README.md
```

## Real command output

```bash
uv run ruff check .                     # All checks passed!
uv run mypy apps config                 # Success: no issues found in 200 source files
uv run bandit -c pyproject.toml -r apps config   # No issues identified
uv run python manage.py makemigrations --check --dry-run   # No changes detected
uv run pytest                           # 591 passed, 6 skipped (SQLite)
TEST_DATABASE_URL=postgres://… CACHE_URL=redis://… uv run pytest   # 597 passed
```

## Assumptions

1. **The relay is the only writer of notifications.** It reads
   `OutboxEvent.processed_at IS NULL`, so nothing else has to know about
   notifications and a retry is safe.
2. **Self-actions never notify** — checked by actor id, not by content.
3. **Quiet hours suppress delivery, not the row**: the inbox still shows it.
4. **Digest is a channel decision, not a new queue**: `daily|weekly` skips
   immediate email and the digest task sends one summary.
5. **The SLA clock starts at report creation** and is stored per row, so the
   overdue queue is `status='open' AND sla_due_at <= now()` on an index.
6. **Only the affected Mehfil can appeal** (content owner or reported profile);
   the reporter cannot, because they can file again.
7. **Resolution actions are audited twice**: a `ModerationAction` row with a
   content snapshot for humans, and a `SecurityEvent` for the security trail.
8. **Push is an interface**: the shipped provider logs; FCM raises until
   credentials exist, so a missing integration is loud, not silent.

## Self-review — security

| Risk | Mitigation |
| --- | --- |
| Reading someone else's inbox | every query is scoped to the caller's Mehfil; wrong id → 404 |
| Staff endpoints exposed | `IsStaffUser` permission on queue, overdue, resolve, appeal |
| Reporter abusing the queue | duplicate open reports collapse into one |
| Moderator acting without a trail | action row + security event + admin audit mixin |
| Notification spam | one row per event per recipient via `dedupe_key` |
| Appeal by an unrelated Mehfil | ownership check against the report target |
| Quiet-hours bypass | single `is_quiet_now` used by both email and push |

## Self-review — scalability

- Inbox is cursor paginated with `(recipient, -created_at)` and
  `(recipient, read_at)` indexes; unread count is an index-only count.
- Relay processes 200 events per run (configurable) and marks each processed in
  the same transaction as the notification it created.
- Overdue queue and stats are two indexed queries, not table scans.
- Old notifications are purged after 90 days by a daily task.
- Devices are capped per delivery batch (50 tokens) so one Mehfil cannot slow a
  fan-out.

## Known limitations

- Push delivery is logged only until FCM credentials are provisioned.
- Digest emails are plain text lists.
- Blocking does not delete existing notifications.
- The 15-day appeal window is advertised, not enforced.
