# Caching and rate limiting

## Why Redis

Redis stores disposable semantic responses and atomic fixed-window counters. PostgreSQL remains the source of truth for users, sessions, watchlists, diary events, relationships, and notifications. Losing Redis can reduce performance or abuse protection, but cannot lose authoritative data.

## Cached routes

| Operations | Cache namespace | TTL | Reason |
| --- | --- | ---: | --- |
| `GET /api/search`, legacy `POST /search` | `search`, `legacy-search` | 900 seconds | Queries and filters repeat, while catalog changes should become visible reasonably quickly. |
| `POST /engine/search` | `engine-search` | 900 seconds | Avoid repeated embedding inference and Pinecone lookup. |
| `GET /engine/similar/{movie_id}` | `similar` | 3600 seconds | Neighborhoods are stable until vector/catalog changes. |
| `GET /movies`, `/graph`, `/browse` | `catalog` | 21600 seconds | Full catalog graph construction is expensive and relatively stable. |

Cache hits return before SentenceTransformer, Pinecone, and graph construction. Cache misses compute from primary services and write the result. Malformed entries are safe misses.

The following are intentionally uncached: `/api/auth/me`, profiles, watchlists, diaries, follows, friend-request state, refresh sessions, and notifications. These are private or mutable transactional records and PostgreSQL is authoritative.

## Key design and invalidation

Keys have the form:

```text
nebula:<domain>:<cache-schema-version>:<sha256(canonical-json)>
```

Canonical JSON sorts object keys. Key material includes every output-affecting request value plus the embedding model and dimension, catalog version, Pinecone index, algorithm version, graph threshold, result count, filters, and pagination where relevant. Queries are whitespace-normalized and case-folded.

Changing `CACHE_SCHEMA_VERSION`, `EMBEDDING_MODEL_NAME`, `CATALOG_VERSION`, `PINECONE_INDEX_NAME`, or `SEARCH_ALGORITHM_VERSION` creates a new namespace/key set. Old entries need no synchronous deletion; they expire through their TTL.

## Rate-limit policies

Redis executes `INCR`, first-write `EXPIRE`, and `TTL` in one Lua script, so concurrent requests cannot bypass the fixed-window counter.

| Scope | Identity | Default policy |
| --- | --- | ---: |
| Register | socket client IP | 5 per 3600 seconds |
| Login | socket client IP and separately normalized identifier | 10 per 300 seconds for each counter |
| Refresh | socket client IP | 30 per 60 seconds |
| Semantic endpoints | socket client IP | 30 per 60 seconds |
| Follow/friend-request creation | authenticated user ID + socket client IP | 30 per 60 seconds |

Exceeded requests return `429 Too Many Requests`, a generic `Rate limit exceeded` body, and `Retry-After`. Login limiting is identical for known and unknown identifiers, so it does not reveal account existence. Register and login are deliberately protected because Argon2id consumes CPU and memory by design; password hashing cost is not weakened.

Liveness, OpenAPI, public profiles, private reads, watchlist/diary operations, notification mutations, and friend-request transitions do not receive separate limits. Database constraints and authorization still enforce correctness.

## Client identity and proxies

Nebula uses `request.client.host`, the direct socket peer. It deliberately ignores `X-Forwarded-For` and similar headers because arbitrary clients can forge them. If deployed behind a trusted reverse proxy, configure the ASGI server's trusted proxy handling so `request.client` is rewritten only for explicitly trusted proxy addresses.

## Failure behavior

Cache reads and writes fail open: Redis errors are logged and semantic computation continues through SentenceTransformer and Pinecone. Rate limiting also fails open, including authentication endpoints. This favors availability and avoids an in-process counter that would be inconsistent across workers. The security tradeoff is a temporary loss of brute-force and spam throttling during a Redis outage; alerts and rapid Redis restoration are therefore important. PostgreSQL constraints, generic login errors, and authentication verification continue to operate.

Logs expose cache hit, miss, read failure, write success/failure, rate-limit rejection, and limiter failure hooks without logging raw identifiers, credentials, tokens, or Redis keys in responses.

## Cache stampede

There is no distributed single-flight lock at the current scale. Simultaneous identical cold misses may compute more than once, but results remain correct. Add a bounded lock only if production measurements show redundant semantic work is material; avoid lease/ownership machinery before that point.

## Testing

Unit tests use deterministic fake caches for keys, hit/miss paths, failures, policies, identities, reset behavior, and `429` responses. Tests marked `redis` require only `NEBULA_TEST_REDIS_URL` and validate real Redis TTL and Lua atomicity. The development Compose `redis-test` service exposes an isolated instance on port 6380.

## Operations

Metrics expose cache hit/miss counts, semantic dependency timings, and limiter rejections. Redis remains degraded rather than readiness-blocking. See [operations.md](operations.md).
