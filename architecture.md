# Nebula Architecture

This is the canonical description of the implemented Nebula system. It describes current repository behavior, not proposed infrastructure.

## System context

```mermaid
flowchart LR
    Browser[Browser] --> Next[Next.js 16]
    Next --> API[FastAPI modular monolith]
    API --> PG[(PostgreSQL)]
    API --> Redis[(Redis)]
    API --> Pinecone[(Pinecone)]
    API --> Model[SentenceTransformer]
    TMDB[TMDB] --> Pipeline[Offline ingestion]
    Pipeline --> Model
    Pipeline --> Pinecone
```

FastAPI is the only browser-facing backend and the only writer of authenticated application data. PostgreSQL is authoritative for users and social/application state. Pinecone stores versioned movie vectors and search metadata. Redis stores disposable semantic responses and fixed-window rate-limit counters. SentenceTransformer runs in the backend process and converts text into vectors. TMDB is used only by the offline ingestion command.

The backend is a modular monolith: routers translate HTTP, services own use cases and commits, repositories issue storage/provider operations, Pydantic schemas define public contracts, and SQLAlchemy models plus Alembic define persistence.

## Frontend boundary

`frontend/lib/api/client.js` is the shared HTTP boundary. It owns `NEXT_PUBLIC_API_URL`, credentialed requests, in-memory bearer attachment, stable error parsing, and refresh coordination. Access JWTs are kept only in module memory. The refresh token is an HttpOnly cookie and cannot be read by JavaScript.

Zustand owns UI selections, graph state, the authentication lifecycle, and guest-only localStorage data. TanStack Query owns authenticated server state such as watchlists, diaries, relationships, and notification queries. Notifications poll every 45 seconds and refetch on window focus. Playwright verifies browser flows against deterministic FastAPI contract mocks; it is not a live PostgreSQL browser suite.

## PostgreSQL data model

- `users`: UUID primary key, case-insensitive unique email and username indexes, Argon2id hash, active flag, timestamps.
- `refresh_sessions`: UUID primary key, user FK, unique SHA-256 token digest, family ID, absolute expiry, revocation time, and replacement self-FK.
- `watchlists`: UUID primary key, user FK, movie display snapshot, and unique `(user_id, movie_id)`.
- `diary_entries`: UUID primary key, user FK, movie snapshot, rating/review/watch date/rewatch fields, a `0.5..5.0` rating check, and user/date index. Multiple rows for the same movie are valid.
- `follows`: composite `(follower_id, following_id)` primary key, reverse lookup index, and no-self check.
- `friend_requests`: UUID primary key, sender/receiver FKs, status check, actor indexes, and a partial unique index over the unordered user pair while status is `pending`.
- `notifications`: UUID primary key, owner FK, nullable actor FK, type, JSONB payload, read timestamp, chronological index, and partial unread index.

User-owned rows cascade when a user is deleted. Notification actors use `SET NULL` so historical notifications can remain. SQLAlchemy creates one async engine/pool in FastAPI lifespan. Request dependencies yield an `AsyncSession`, roll back exceptions, and close it. Services own explicit commit boundaries. Alembic is the only schema authority; workers never call `create_all` or run migrations on startup.

## Authentication flow

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as FastAPI
    participant P as PostgreSQL
    B->>A: POST /api/auth/login
    A->>P: Find user by lower(email or username)
    A->>A: Verify Argon2id hash in worker thread
    A->>P: Insert hashed refresh session and commit
    A-->>B: HS256 access JWT + HttpOnly refresh cookie
```

Registration validates input, hashes the password with Argon2id off the event loop, and relies on PostgreSQL case-insensitive uniqueness as the concurrency-safe authority. Login uses a dummy hash for unknown accounts to reduce identifier timing differences. Access JWTs contain `sub`, `iat`, `exp`, `iss`, `aud`, and `jti`; verification pins HS256 and requires every claim. Protected requests reload the active user rather than trusting mutable account state in the token.

## Refresh-token flow

The refresh token is a 384-bit opaque random value. Only its SHA-256 digest is stored because the token already has high entropy. The cookie defaults to `HttpOnly`, `SameSite=Lax`, and path `/api/auth`; production must enable `Secure`.

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as AuthService
    participant P as PostgreSQL
    B->>A: POST /api/auth/refresh with token A
    A->>P: SELECT token A FOR UPDATE
    A->>P: Insert token B in same family
    A->>P: Revoke A and link A to B
    A->>P: Commit once
    A-->>B: New access JWT and cookie B
```

A reused revoked token with a replacement link causes all active sessions in that family to be revoked. Concurrent refreshes serialize on the locked row: one rotates; the other observes reuse and revokes the family. Logout revokes the presented session and clears the cookie. Logout-all revokes every active refresh session for the authenticated user. Existing access JWTs remain valid until their short expiry because no access-token denylist exists.

## Authorization and user-data flow

The current authenticated user ID comes only from the verified access token and active user lookup. Application repository queries include `user_id` when reading, updating, or deleting watchlist, diary, and notification resources. An entry belonging to another user therefore resolves as not found rather than exposing its existence.

Authenticated watchlist writes use PostgreSQL uniqueness for idempotency. Diary rows represent viewing events and are owner-scoped. Public profile and diary routes expose only public DTOs and active users. There is no implemented private-profile flag.

## Social transaction and notification flow

A follow transaction inserts both the directed relationship and a notification, then commits once. Sending a friend request inserts the request and notification in one transaction. The partial unordered-pair index prevents concurrent duplicate or reversed pending requests. Accept/reject is receiver-only; cancel is sender-only. Transitions lock the request row with `SELECT FOR UPDATE` and require `pending` state. Unauthorized actors receive not-found semantics.

Notifications are persisted in PostgreSQL. Every notification read, mark-read, mark-all, and delete query includes the authenticated owner ID. The frontend polls the list and unread count every 45 seconds; WebSocket/SSE delivery is not implemented.

## Semantic-search flow

```mermaid
flowchart LR
    Q[Validated query and filters] --> Limit[Redis rate limiter]
    Limit --> Key[Canonical versioned cache key]
    Key --> Hit{Cache hit?}
    Hit -->|yes| R[Return cached response]
    Hit -->|no| E[SentenceTransformer embedding]
    E --> P[Pinecone namespace query]
    P --> M[Map metadata and paginate]
    M --> G[Optional graph construction]
    G --> W[Write TTL cache]
    W --> R
```

The configured `all-MiniLM-L6-v2` model produces 384-dimensional vectors. Pinecone performs cosine-similarity nearest-neighbor search inside the configured `CATALOG_VERSION` namespace. Filters are translated to Pinecone metadata predicates for genre, rating, minimum year, and decade.

Browse pagination is bounded by a single `top_k=200` Pinecone result set and then sliced in memory. It is not cursor pagination over the entire catalog. Engine search uses the top 25 results; similar-movie lookup requests 31 neighbors. Provider/model failures become safe `503` responses without raw provider text.

Compatibility routes `/search`, `/movies`, `/graph`, and `/browse` remain in the API. The current frontend uses `/api/search` and `/engine/*`; compatibility routes should be removed only with an explicit API-breaking decision.

## Cache flow

Redis uses cache-aside. Keys hash canonical sorted JSON and include the cache schema, embedding model, embedding dimension, catalog namespace, Pinecone index, search algorithm, query/filter/pagination inputs, and graph thresholds where relevant. TTLs default to 15 minutes for search, one hour for similar movies, and six hours for catalog data.

Cache read/write errors are safe misses or skipped writes. There is no distributed single-flight lock, so simultaneous cold misses can duplicate semantic work while preserving correctness. Add stampede protection only if measurements show meaningful waste.

## Rate-limit flow

Redis runs `INCR`, first-write `EXPIRE`, and `TTL` in one Lua script, making the fixed-window counter atomic across API replicas sharing Redis. Scopes cover registration, login by IP and identifier, refresh, semantic operations, and follow/friend-request creation. Identity strings are SHA-256 hashed in keys. The backend trusts the direct socket peer, not arbitrary forwarded headers.

Rate limiting fails open if Redis is unavailable. This preserves availability but temporarily weakens brute-force and abuse protection; PostgreSQL constraints and authentication checks still apply.

## Graph flow

Pinecone returns candidate nodes and their vectors. `GraphService` computes a full cosine-similarity matrix and deterministic pairwise edges. Search, catalog, and neighborhood graphs use thresholds of `0.5`, `0.65`, and `0.75`. Neighborhood graphs always connect an edge involving the central node. Catalog graphs add a best-neighbor fallback for isolated nodes.

Construction is O(n²) in candidate count and memory. It is acceptable for the bounded sets currently requested (up to 500 catalog candidates), but should not be applied to an unbounded catalog.

## Ingestion flow

```mermaid
flowchart LR
    T[TMDB pages] --> V[Validate]
    V --> N[Normalize]
    N --> D[Deduplicate by TMDB ID]
    D --> E[Batch embed]
    E --> U[Bounded Pinecone upsert]
    U --> C[Atomic checkpoint]
    C --> Q[Failure and quality reports]
```

`scripts/bulk_ingest.py` is the canonical command; `scripts/ingestion.py` contains pure stages. It fetches popular, top-rated, now-playing, and upcoming TMDB pages; validates IDs, titles, overviews, and dates; normalizes deterministic metadata; and selects the richest duplicate record. SentenceTransformer and Pinecone operations use configurable batches and bounded exponential backoff. A model batch returning the wrong number of vectors is rejected instead of silently dropping records.

Checkpoints record version metadata, source progress, counts, completed IDs, and failed IDs. Resume validates catalog, model, dimension, schema, and index compatibility, re-fetches source pages, and skips completed stable IDs. Pinecone upserts use stable TMDB IDs, making retries idempotent.

Each catalog version is a Pinecone namespace. A candidate is built without deleting the active namespace, checked for index dimension and nonzero vector count, then activated by deploying matching `CATALOG_VERSION`, model, and dimension configuration. Cache keys include those values. Rollback restores the previous configuration while the previous namespace remains available. Live TMDB/Pinecone validation is deliberately outside normal CI.

## Operations

Every request gets a bounded incoming or generated `X-Request-ID`. Middleware emits a structured JSON event with method, normalized route, status, request ID, and duration. Public failures use a stable `{error: {code, message, request_id}}` envelope; unexpected exception details remain internal.

`/metrics` exposes process-local Prometheus text for HTTP counts/timing sums, semantic stage timing, cache events, authentication failures, and rate-limit rejections. Multiple workers require external scraping/aggregation.

`/health/live` is dependency-free process liveness. `/health/ready` requires PostgreSQL, a loaded embedding model, and a nonempty active Pinecone namespace. Redis is reported as degraded but does not block readiness because cache and rate limiting intentionally fail open.

## CI/CD flow

```mermaid
flowchart LR
    PR[Push or pull request] --> B[Backend checks]
    PR --> F[Frontend checks]
    PR --> E[Playwright contract E2E]
    B --> D[Docker builds and Compose validation]
    F --> D
    E --> D
```

The backend job provisions isolated PostgreSQL 17 and Redis 7, runs Ruff/Black/compile checks, applies Alembic, executes branch-enabled coverage, and checks model/migration parity. The frontend job uses `npm ci`, dependency audit, ESLint, Jest coverage, and a Next.js production build. Playwright installs Chromium and uploads only failure reports. Docker delivery builds non-root backend/frontend images and validates both Compose files. Production migration is an explicit one-shot service before workers start.

## Failure scenarios

| Failure | Current behavior |
| --- | --- |
| Redis unavailable | Cache miss/write skip and limiter fail-open; readiness says degraded. |
| PostgreSQL unavailable | Auth/user/social operations fail and readiness returns 503. |
| Pinecone unavailable or namespace empty | Semantic requests fail safely; readiness returns 503. |
| Embedding model unavailable | Search service is not constructed; readiness returns 503. |
| Invalid/expired JWT | Protected request returns stable 401; frontend attempts one coordinated refresh. |
| Refresh replay | Entire refresh-token family is revoked. |
| Concurrent refresh | Row lock serializes rotation; replay handling prevents two usable successors. |
| Cold-cache burst | Duplicate computation is possible; responses remain correct. |
| Failed ingestion batch | Bounded retries, safe failure records, checkpointed completed IDs, resumable rerun. |
| Unexpected server exception | Internal stack trace keyed by request ID; generic public 500. |

## Scaling considerations

The current architecture is intentionally a modular monolith. Before splitting services, scale stateless FastAPI/Next.js replicas behind a load balancer, share PostgreSQL/Redis/Pinecone, scrape each worker, and tune connection pools.

At measured limits: use cursor pagination for large mutable feeds; PostgreSQL read replicas for read-heavy public profiles; partition large diary/notification tables when indexes and maintenance become limiting; Redis Cluster only when memory/throughput exceeds one deployment; managed batch workers when ingestion duration/retry ownership outgrows an operator command; and approximate/k-nearest graph construction when bounded O(n²) graph work becomes material. Event-driven delivery or separate services are justified only when independent scaling, ownership, or failure isolation becomes a demonstrated requirement.