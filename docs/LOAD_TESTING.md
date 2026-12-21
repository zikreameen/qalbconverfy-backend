# Load-test notes

Targets below are the acceptance bar for the M1-M4 surface. They are not
promises about production hardware: measure on the same class of instance you
will deploy on, and re-run after every schema or cache change.

## 1. What to measure

| Endpoint | Scenario | Target (p95) | Throughput |
| --- | --- | --- | --- |
| `GET /api/v1/mehfils/by-handle/{handle}` | warm cache, 1 handle | < 25 ms | 2 000 rps |
| `GET /api/v1/mehfils/{mehfil_id}` | warm cache | < 25 ms | 2 000 rps |
| `GET /api/v1/mehfils/by-handle/{handle}` | cold cache, unique handles | < 60 ms | 800 rps |
| `GET /api/v1/mehfils/handle-availability` | no cache, one query | < 40 ms | 800 rps |
| `GET /api/v1/me` | authenticated | < 40 ms | 1 000 rps |
| `GET /api/v1/me/sessions` | authenticated, cursor page | < 60 ms | 600 rps |
| `POST /_allauth/browser/v1/auth/login` | mixed success/failure | < 150 ms | 200 rps |
| `POST /api/v1/accounts/signup` | new emails | < 200 ms | 100 rps |

Error budget: < 0.1 % 5xx at the target throughput. `429` is expected and
correct for the auth endpoints — count them separately from errors.

## 2. k6 script (public read path)

```js
// k6 run -e BASE=https://staging.qalbconverfy.zeaipc.in loadtest/public.js
import http from 'k6/http';
import { check } from 'k6';

const BASE = __ENV.BASE;
const HANDLES = ['meera', 'arjun', 'zoya', 'kabir', 'naina'];

export const options = {
  scenarios: {
    warm_public: {
      executor: 'constant-arrival-rate',
      rate: 500,
      timeUnit: '1s',
      duration: '3m',
      preAllocatedVUs: 200,
      maxVUs: 600,
    },
  },
  thresholds: {
    http_req_failed: ['rate<0.001'],
    http_req_duration: ['p(95)<60'],
  },
};

export default function () {
  const handle = HANDLES[Math.floor(Math.random() * HANDLES.length)];
  const res = http.get(`${BASE}/api/v1/mehfils/by-handle/${handle}`, {
    headers: { 'If-None-Match': '' },
  });
  check(res, {
    'status is 200 or 304': (r) => r.status === 200 || r.status === 304,
    'has cache header': (r) => !!r.headers['Cache-Control'],
  });
}
```

Run a cold-cache pass by flushing Redis first (`redis-cli FLUSHDB` on the cache
database) and generating unique handles per iteration.

## 3. Auth path

Auth endpoints are deliberately rate limited (login: 20/min per IP, 5/min per
account). Load-test them with many distinct source IPs and accounts, otherwise
you are measuring the limiter, not the login path. Expect `429` and assert:

- `429` responses carry `Retry-After` and `error.details.retry_after`;
- no `5xx` from a rate-limited burst;
- Postgres connection count stays flat (limits live in Redis).

## 4. Watching the system while it runs

```bash
docker compose exec postgres psql -U qalb -d qalbconverfy \
  -c "select count(*), state from pg_stat_activity group by state;"
docker compose exec redis redis-cli info stats | grep -E "instantaneous_ops|keyspace"
docker compose exec api python manage.py shell -c \
  "from django.db import connection; print(len(connection.queries))"
```

- `pg_stat_activity` should sit well under the pool limit (default 100).
- `keyspace_hits / (keyspace_hits + keyspace_misses)` for the cache database
  should stay above 0.9 for the public endpoints.
- `request.completed` log lines carry `duration_ms`; watch the p95 there too.

## 5. Known scaling notes

- Public payloads are cached 60 s in Redis and invalidated on every write that
  changes them, so a handle change costs one cache miss, not a stampede.
- Device last-seen writes are conditional UPDATEs at most once a minute per
  session; a flood of authenticated requests does not flood Postgres.
- Export jobs run on Celery workers, never in the request path.
- Postgres: `mehfils_mehfil(handle_key)` and `(mehfil_id)` are unique indexes, so
  public lookups are index-only; the history table is indexed by
  `(handle_key, reserved_until)` for the availability check.
- If you need more public read throughput, raise
  `MEHFIL_PUBLIC_CACHE_SECONDS` before adding replicas.
