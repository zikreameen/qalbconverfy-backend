# Performance notes — M9 (feed, explore, search)

Measured on the sandbox's embedded **PostgreSQL 16.2** with 300 Mehfils, 4 000
published posts, 3 896 follow edges and 1 500 hashtag links, after `ANALYZE`.
These are plans from the real database, not estimates.

## 1. Following feed

```sql
SELECT id FROM content_content
WHERE mehfil_id = ANY(ARRAY[…200 authors…]::uuid[])
  AND status = 'published' AND deleted_at IS NULL
ORDER BY published_at DESC, id DESC
LIMIT 20;
```

```
Limit  (cost=7.55..138.14 rows=20) (actual time=0.437..0.440 rows=20)
  ->  Incremental Sort  (Sort Key: published_at DESC, id DESC; Presorted Key: published_at)
        ->  Index Scan using content_status_published on content_content
              Index Cond: (status = 'published')
              Filter: (deleted_at IS NULL AND mehfil_id = ANY (…))
              Rows Removed by Filter: 377
Execution Time: 0.491 ms
```

The index `content_status_published (status, published_at DESC)` lets Postgres
walk newest-first and stop after 20 rows; the author filter is applied on the
way. `Incremental Sort` costs one tiny sort only for ties on `published_at`.

## 2. Trending refresh

```sql
SELECT … FROM content_content
WHERE status = 'published' AND deleted_at IS NULL
  AND published_at >= now() - interval '7 days'
ORDER BY published_at DESC LIMIT 2000;
```

```
Limit  (cost=506.06..508.52 rows=985) (actual time=0.596..0.688 rows=977)
  ->  Sort  (Sort Method: quicksort  Memory: 93kB)
        ->  Bitmap Heap Scan on content_content
              Recheck Cond: (status = 'published' AND published_at >= now() - '7 days')
              ->  Bitmap Index Scan on content_status_published
Execution Time: 0.736 ms
```

The same index serves the window scan; 977 rows in ~0.7 ms means the five-minute
refresh is cheap even at this size.

## 3. Full-text search on captions

```sql
SELECT id FROM content_content
WHERE to_tsvector('simple', caption) @@ websearch_to_tsquery('simple','sukoon')
LIMIT 20;
```

Before the index existed:

```
Limit  (cost=0.00..1437.00 rows=20) (actual time=3.120..3.450 rows=20)
  ->  Seq Scan on content_content
        Filter: (to_tsvector('simple', caption) @@ '''sukoon'''::tsquery)
        Rows Removed by Filter: 123
Execution Time: 3.466 ms
```

After `content_caption_fts` (GIN on `to_tsvector('simple', caption)`):

```
Limit  (cost=12.92..84.53 rows=20) (actual time=0.143..0.150 rows=20)
  ->  Bitmap Heap Scan on content_content
        Recheck Cond: (to_tsvector('simple', caption) @@ '''sukoon'''::tsquery)
        ->  Bitmap Index Scan on content_caption_fts  (rows=499)
Execution Time: 0.166 ms
```

21× faster, and the gap grows with table size — which is the point of the index.

## 4. Mehfil lookup

```sql
SELECT handle FROM mehfils_mehfil WHERE handle ILIKE '%ishq%' OR name ILIKE '%ishq%' LIMIT 20;
```

```
Limit  (cost=0.00..30.50 rows=1) (actual time=0.168..0.168 rows=0)
  ->  Seq Scan on mehfils_mehfil
Execution Time: 0.168 ms
```

300 rows: a sequential scan is the correct plan. At scale this query switches to
the `pg_trgm` GIN indexes (`mehfils_handle_trgm`, `mehfils_name_trgm`) that
migration `discovery.0001` creates **when the contrib module is installed**.

## 5. Hashtag page

```sql
SELECT c.id FROM content_content c
JOIN content_contenthashtag ch ON ch.content_id = c.id
JOIN content_hashtag h ON h.id = ch.hashtag_id
WHERE h.key = 'sukoon' AND c.status = 'published'
ORDER BY c.published_at DESC LIMIT 20;
```

`content_contenthashtag` is unique on `(content, hashtag)` with an index on
`hashtag_id`, and `content_hashtag.key` is unique, so the join starts from one
row and walks the link table; the outer sort is bounded by the limit.

## Indexes chosen for M9

| Index | Serves |
| --- | --- |
| `content_status_published (status, published_at DESC)` | following feed, trending window |
| `content_caption_fts`, `content_title_fts` (GIN, `simple`) | search |
| `mehfils_handle_trgm`, `mehfils_name_trgm` (GIN, trigram) | Mehfil search (when `pg_trgm` exists) |
| `content_mehfil_created`, `content_mehfil_status` | profile content lists |
| `content_hashtag_unique`, `engagement_*_unique` | join and idempotency paths |

## Honest notes

- The embedded PostgreSQL build used for this measurement does **not** ship the
  `pg_trgm` contrib module. The migration therefore creates the full-text
  indexes unconditionally and the trigram indexes only when the extension is
  present (`discovery.pg_trgm_unavailable` is logged otherwise), and the search
  backend detects the extension at runtime and falls back to `ILIKE`. On the
  official `postgres:16` image (CI and production) `pg_trgm` is available.
- Numbers are single-run on a small machine; use them to compare plans, not as
  capacity planning figures.
- The feed caches only its first page (60 s); deeper pages always hit Postgres,
  which is why the index above matters more than the cache for long scrolls.
