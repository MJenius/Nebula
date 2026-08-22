# Nebula Interview Guide

Use this guide to explain what the repository actually implements. Do not claim production users, measured latency, recommendation accuracy, or a verified catalog size.

## 30-second explanation

Nebula is a full-stack movie discovery application where users describe a mood or theme instead of matching keywords. A Next.js interface sends the description to FastAPI, SentenceTransformer converts it to a 384-dimensional embedding, and Pinecone finds semantically similar TMDB movies. Users can explore a similarity graph and persist accounts, watchlists, diary entries, follows, friend requests, and notifications in PostgreSQL. Redis makes repeated semantic requests cheaper and provides atomic abuse limits. The differentiator is combining vector retrieval with an interactive neighborhood graph and a production-style authentication/data boundary.

## 2-minute architecture explanation

Start at the browser. Next.js renders the catalog, command palette, account UI, and force-directed graph. All HTTP goes through `frontend/lib/api/client.js`; browser code never talks directly to PostgreSQL, Redis, or Pinecone.

FastAPI is a modular monolith. Routers own HTTP concerns, Pydantic schemas validate contracts, services implement use cases and transaction boundaries, and repositories issue PostgreSQL, Redis, or Pinecone operations. This keeps one deployable backend without mixing SQL/provider mechanics into route handlers.

PostgreSQL is the durable authority for identity, refresh sessions, watchlists, diaries, relationships, and notifications. Redis is disposable: it caches deterministic semantic responses and atomically increments fixed-window counters. Pinecone stores movie vectors/metadata in a versioned namespace. SentenceTransformer runs locally in the backend for query embeddings. Offline ingestion fetches TMDB data, normalizes and deduplicates it, embeds batches, and upserts stable TMDB IDs.

The security model uses Argon2id password hashes, short HS256 access JWTs, and rotating opaque refresh tokens in HttpOnly cookies. The operational model adds request IDs, safe error envelopes, structured request logs, metrics, liveness/readiness, Docker, Alembic, and CI with isolated PostgreSQL/Redis.

## 5-minute backend deep dive

### FastAPI structure

`backend/main.py` constructs the app and owns lifespan resources. It loads validated settings, creates the SQLAlchemy engine/pool, initializes Redis, SentenceTransformer and Pinecone boundaries, composes services, registers routers, and closes resources on shutdown. `backend/api/` translates HTTP to domain calls. `backend/services/` owns workflows and commits. `backend/repositories/` owns provider queries. This is dependency separation inside one process, not microservices.

### PostgreSQL

SQLAlchemy 2.x async models use PostgreSQL UUID, JSONB, expression indexes and partial indexes. Alembic has two revisions: the backend-owned schema and bounded movie snapshots. Constraints handle correctness that application pre-checks cannot guarantee under concurrency: lowercased unique identity, one watchlist row per user/movie, no self-relationship, valid ratings/status, and one pending friend request per unordered pair.

### Authentication

Registration hashes with Argon2id in a worker thread. Login performs generic credential failure and inserts a hashed refresh session. Access JWT verification pins the algorithm and requires subject, issued-at, expiry, issuer, audience and JTI. Refresh locks the stored token row, rotates to a new opaque token in the same family, and commits the replacement plus revocation atomically. Reusing a replaced token revokes the family.

### Redis

Semantic results use cache-aside. Keys hash canonical input plus model/catalog/algorithm versions. A Lua script performs `INCR`, first `EXPIRE`, and `TTL` atomically for fixed-window limiting. Redis fails open: loss increases compute and weakens throttling but does not corrupt authoritative data.

### Semantic search

A query is normalized, rate-limited, and checked in Redis. On miss, `EmbeddingService` runs the model off the event loop, `PineconeRepository` runs the synchronous SDK in a worker thread, metadata is mapped, and optional graph work also runs off-loop. Search errors become safe 503 responses. Pagination is a slice of a bounded Pinecone candidate set, not complete catalog pagination.

## 10–15 minute walkthrough

### A user searches for a movie vibe

1. The user enters a description in Next.js.
2. `engineApi.search` calls `POST /engine/search` through the central API client.
3. FastAPI/Pydantic validate the query.
4. The semantic dependency invokes the Redis fixed-window limiter using the socket client IP.
5. `SearchService` normalizes whitespace/case and builds a deterministic cache key containing query plus schema/model/dimension/catalog/index/algorithm versions.
6. A Redis hit returns before model/provider work.
7. On a miss, SentenceTransformer converts the text into a 384-dimensional vector in a worker thread.
8. Pinecone queries the configured catalog namespace with cosine similarity.
9. The service maps provider matches into stable response fields and caches the result.
10. Next.js displays ranked results. Selecting one calls `/engine/similar/{id}`.
11. Pinecone returns the seed and neighbors with vectors. `GraphService` creates cosine-similarity edges; central-node edges always remain connected.
12. `react-force-graph-2d` renders the interactive constellation.

Mention two limits: cache misses can stampede, and graph construction is O(n²), but both operate on bounded sets today.

### A user logs in

1. Login sends an identifier and password over HTTPS.
2. The backend looks up lowercased email/username; an unknown user still verifies a dummy Argon2 hash.
3. Argon2id verifies the password off the async event loop.
4. A successful login inserts a refresh-session row containing only SHA-256 of a random opaque token.
5. The database commit happens before credentials are returned.
6. The access JWT is returned in JSON and stored only in module memory.
7. The refresh token is sent as an HttpOnly, path-scoped cookie.
8. On reload, Zustand enters `unknown → bootstrapping`, calls refresh, then `/api/auth/me`, and becomes authenticated or guest.
9. Simultaneous access-token 401s share one refresh promise and each original request retries at most once.

### A user writes application/social data

1. The access token is verified and the active user is loaded from PostgreSQL.
2. The route never accepts an owner ID from the request body; it uses the authenticated user.
3. Watchlist/diary repository queries include `user_id`, preventing IDOR.
4. Watchlist uniqueness makes repeated adds idempotent. Diary entries are independent viewing events.
5. Follow and friend-request creation add both domain and notification rows before one commit.
6. Friend transitions lock the row and authorize by actor: receiver accepts/rejects; sender cancels.
7. Notification reads and mutations include owner ID.
8. TanStack Query invalidates/refetches server state; Zustand does not duplicate authenticated collections.

## Authentication

### Argon2id, salts and password hashing

Argon2id is memory-hard and combines resistance properties of Argon2i/Argon2d. `argon2-cffi` generates a random salt for every password; identical passwords therefore produce different encoded hashes. The encoded database value includes algorithm/version, parameters, salt and derived hash—not the password. Memory/time cost makes offline guessing expensive. `PasswordService.needs_rehash` lets successful login upgrade old parameter sets.

A salt is public uniqueness, not a secret pepper. Nebula does not implement a pepper. SHA-256 is not used for passwords; it is used for refresh tokens because those tokens already contain 384 bits of random entropy.

### JWT claims

- `sub`: user UUID.
- `iat`: issued-at instant.
- `exp`: short expiration.
- `iss`: expected Nebula API issuer.
- `aud`: expected browser audience.
- `jti`: unique token ID.

`TokenService` pins HS256 and requires all claims. A JWT is signed, not encrypted, so claims must not contain secrets. Reloading the user catches deactivation after issuance.

### Access vs refresh

The access JWT is short-lived and stateless, reducing a database lookup for session state but making immediate revocation harder. The opaque refresh token is long-lived, server-tracked and rotatable. It is stored only as a digest and sent only in the cookie. This hybrid gives fast API authorization plus controllable long-lived sessions.

### Rotation, reuse and `SELECT FOR UPDATE`

Every refresh token is one-time-use. The row lock serializes concurrent presentations. Rotation inserts a successor, links and revokes the predecessor, then commits once. Presenting a predecessor that already has a replacement signals probable theft/replay and revokes every still-active row in that family. The consequence is intentionally conservative: a legitimate concurrent refresh can cause the family to be revoked rather than allow two successors.

### Cookie, XSS and CSRF

`HttpOnly` prevents JavaScript from reading the refresh token, reducing token theft during XSS; it does not prevent malicious scripts from sending same-origin requests. Keeping the access token in memory avoids persistent browser storage but XSS can still act as the user while active.

`SameSite=Lax` reduces cross-site cookie submission. The cookie path is `/api/auth`, and production requires `Secure=true`. A truly cross-site frontend would need `SameSite=None`, HTTPS, explicit CORS, and CSRF origin/token protection. CORS alone is not CSRF protection.

### Logout semantics

Logout revokes the presented refresh session and clears the cookie. Logout-all revokes all active refresh sessions for the user. Existing access JWTs remain valid until expiry; immediate access revocation would require a denylist or version check, which Nebula deliberately does not implement.

Code: `backend/security.py`, `backend/services/auth.py`, `backend/repositories/auth.py`, `backend/api/auth.py`.

## PostgreSQL

### Keys and constraints

UUID primary keys avoid exposing sequential identity and work across future writers. Follows naturally use a composite primary key because the relationship pair is the identity. Foreign keys prevent orphaned user-owned rows. Cascades remove owned data; notification actor uses `SET NULL` to preserve history.

Unique indexes on `lower(email)` and `lower(username)` make identity case-insensitive. The watchlist unique constraint makes add idempotent. The friend-request partial expression index applies only to `pending` and sorts both IDs with `LEAST/GREATEST`, so A→B and B→A conflict while historical terminal rows remain possible.

### Index examples

- `(user_id, watched_at)` supports user diary ordering/filtering.
- `(user_id, created_at)` supports notification pages.
- Partial `(user_id, created_at) WHERE read_at IS NULL` keeps the unread index smaller.
- Reverse `following_id` index supports follower counts because the follow PK starts with `follower_id`.
- Refresh family/user/expiry indexes support revocation and cleanup patterns; token hash uniqueness supports exact lookup.

### Transactions and concurrency

Services commit one use case. If an exception leaves the context, the session dependency rolls back. Application pre-checks improve messages, but database constraints remain the race-safe authority. Registration catches `IntegrityError` after a competing insert. Friend transition and refresh use row locks. The default PostgreSQL isolation level plus explicit row/uniqueness locks is sufficient for these cases; Nebula does not claim serializable isolation globally.

### Pooling and async sessions

One async engine is constructed in lifespan with `pool_pre_ping`, configured size/overflow/timeout/recycle, and disposed at shutdown. `async_sessionmaker` uses `expire_on_commit=False`. Async sessions prevent database waits from blocking the event loop, but synchronous ML/provider calls still need `asyncio.to_thread`.

### Alembic

Models describe current metadata; Alembic revisions describe how to reach it. CI upgrades an isolated database to head and runs `alembic check` for drift. Production uses a one-shot migration step before workers. Migrations should be reviewed for compatibility and PostgreSQL backed up before destructive future changes.

Code: `backend/models/`, `backend/database.py`, `alembic/versions/`.

## Redis

Redis exists for disposable performance and shared abuse counters, not durable business state. Cache-aside means: compute key, read; on miss call model/Pinecone, then write with TTL. A TTL limits staleness and bounds old-version storage.

Key form is `nebula:<domain>:<schema-version>:<sha256(canonical-json)>`. The hashed payload includes all output-affecting inputs and catalog/model versions. Activation therefore cannot reuse results from a different vector space.

The rate limiter is a fixed window. Lua makes increment and initial expiry one atomic server-side operation; separate client calls could leave counters without expiry or race. Fixed windows allow a burst at a boundary, which is an accepted simplicity tradeoff.

Fail-open keeps search/login available during Redis failure. The downside is duplicated semantic compute and lost throttling. Readiness reports degraded, logs/metrics expose the condition, and PostgreSQL/security rules continue.

Code: `backend/repositories/cache.py`, `backend/dependencies.py`, `docs/caching-and-rate-limiting.md`.

## AI and vector search

SentenceTransformer maps semantically related text near each other in a dense vector space. Nebula configures `all-MiniLM-L6-v2`, producing 384 floats. It embeds ingestion text built from title, genres and overview, and embeds natural-language queries with the same model. Changing model or dimension requires a new compatible catalog.

Cosine similarity compares vector direction, reducing sensitivity to magnitude. Pinecone provides approximate nearest-neighbor retrieval and metadata filtering without loading every vector into the app. Semantic search can match meaning even when exact terms differ; keyword search is often better for exact titles/names. Nebula uses vector retrieval for mood/theme and PostgreSQL prefix lookup for usernames.

Tradeoffs: the compact MiniLM model is cheaper than larger encoders but may lose nuance; Pinecone is operationally convenient but adds provider cost/dependency; `pgvector` could simplify infrastructure but would move vector capacity/tuning into PostgreSQL. No offline relevance metric or measured accuracy is currently claimed.

Code: `backend/services/embedding.py`, `backend/services/search.py`, `backend/repositories/pinecone.py`.

## Graph

Movies are nodes. Edges represent pairwise cosine similarity among returned candidate vectors. Search threshold is 0.5, catalog threshold 0.65, and neighborhood threshold 0.75. Neighborhood edges involving the selected central movie are always retained; catalog isolates receive their strongest available edge. Loops use `i < j`, so edges are deterministic and never duplicated in reverse.

Computing an n×n similarity matrix plus pair iteration is O(n²) time/memory. It is reasonable for 25–500 bounded candidates, not millions. At larger sizes, use Pinecone neighbor lists or sparse k-nearest edges rather than pairwise catalog comparison.

Code: `backend/services/graph.py`, `frontend/components/NebulaGraph.js`.

## Ingestion

TMDB is fetched from popular, top-rated, now-playing and upcoming endpoints. Validation rejects missing/invalid IDs, missing titles, short overviews and invalid dates with explicit reasons. Normalization produces stable strings, sorted genre names, year/language/rating/popularity and version metadata. Deduplication groups by TMDB ID and chooses the richest deterministic record.

The model receives lists, not one movie per call. Pinecone upserts are also bounded batches. Transient exceptions retry with exponential delays up to the configured attempt count; invalid `TypeError`/`ValueError` data does not retry. Failures record ID, stage, exception type/reason and retryability without secrets.

The checkpoint is written through a temporary file then replaced. It records source progress, fetched/embedded/upserted counts, completed IDs and failures. Resume validates exact catalog/model/dimension/schema/index metadata, re-fetches source data, removes completed IDs, and idempotently upserts stable TMDB IDs.

A catalog version is a Pinecone namespace. Build a candidate namespace, validate dimension/nonzero count plus sample quality manually, deploy matching active configuration, and retain the prior namespace for rollback. Cache context includes catalog/model/dimension, so switching versions isolates cached results.

Code: `scripts/ingestion.py`, `scripts/bulk_ingest.py`, `docs/ingestion.md`.

## Testing

Unit tests cover security primitives, services, graph behavior, cache policy, provider mapping, request/error behavior and pure ingestion stages. PostgreSQL integration tests use real PostgreSQL 17 because SQLite cannot reproduce PostgreSQL UUID/JSONB, expression/partial indexes, row locks, cascades and concurrent uniqueness. Redis integration tests verify real TTL and atomic Lua behavior.

SentenceTransformer, Pinecone and TMDB use fakes/mocks in normal tests so CI needs no credentials or model download. Playwright exercises seven browser journeys against a deterministic FastAPI contract mock; call it browser E2E/contract testing, not live-stack database E2E. Coverage is a regression gate, not proof of quality; visual frontend coverage remains comparatively low.

Code: `backend/tests/`, `frontend/__tests__/`, `frontend/e2e/migration.spec.js`, `docs/testing.md`.

## CI/CD

On push or pull request to `main`/`dev`, independent backend, frontend and E2E jobs run. The backend provisions isolated PostgreSQL/Redis, installs the backend requirements, performs Ruff/Black/compile checks, upgrades Alembic, runs coverage, and checks migration drift. Frontend uses `npm ci`, audit, ESLint, Jest coverage and production build. E2E installs Chromium and stores reports only on failure. Docker builds wait for all three jobs, then build backend/frontend images and validate Compose.

`npm ci` removes ambiguity by installing exactly the lockfile graph into a clean tree and failing on manifest drift. Docker copies requirement manifests before source so source edits reuse expensive dependency layers. Production images run non-root. Schema migration is a separate deployment operation, preventing multiple workers from racing DDL.

Code: `.github/workflows/ci.yml`, Dockerfiles, Compose files.

## Observability

A request ID correlates the public response with logs. Nebula accepts only 1–64 safe characters or generates a UUID. HTTP logs include method, normalized route, status and duration, avoiding query/cardinality explosion and sensitive bodies.

Metrics cover HTTP counts/timing sums, semantic stage sum/count, cache events, auth failures and limiter rejects. They are process-local; scrape/aggregate each worker externally. Liveness only proves the process answers HTTP. Readiness requires PostgreSQL, embedding model and a nonempty Pinecone namespace; Redis may degrade. Stable errors give clients code/message/request ID and keep raw SQL/provider exceptions internal.

Code: `backend/main.py`, `backend/observability.py`, `backend/errors.py`, `backend/api/health.py`.

## Failure scenarios

1. **Redis unavailable:** reads become misses, writes skip, rate limiting fails open, readiness says degraded.
2. **PostgreSQL unavailable:** durable/auth operations fail; readiness returns 503 and traffic should stop.
3. **Pinecone unavailable:** semantic routes return safe 503; readiness fails.
4. **SentenceTransformer unavailable:** search service is not constructed; readiness fails.
5. **Invalid JWT:** signature/claims/user validation fails with stable 401.
6. **Expired access token:** API returns 401; frontend coordinates one refresh and retries once.
7. **Stolen refresh token:** first successful use rotates it; later reuse revokes the family.
8. **Concurrent refresh:** row locking serializes requests; the second detects reuse and revokes the family.
9. **Cache stampede:** identical cold misses may duplicate compute; correctness is unchanged. Add a bounded distributed lock only after measurement.
10. **Failed ingestion batch:** bounded retry, per-record safe failure output, completed-ID checkpoint, resumable rerun.

## Scaling

At one million users, begin with horizontal stateless API/frontend replicas behind a load balancer, shared managed PostgreSQL/Redis/Pinecone, tuned pools, and external metric aggregation. This does not require microservices.

At 100 million watchlist/diary rows, inspect query plans and index hit rates, move offset pages to cursor pagination, add read replicas for read-heavy public data, and partition only when table/index maintenance or pruning benefits justify it.

For heavy semantic traffic, maximize cache hit rate, batch/limit inference, separate model-serving capacity only if CPU/GPU scaling differs materially from API scaling, and use Redis Cluster only after single-deployment memory/throughput is exhausted.

For multiple API replicas, Redis already supplies shared atomic counters and PostgreSQL supplies shared transactions. Metrics must aggregate per worker. No in-memory access/session state can become authoritative.

For a very large catalog, Pinecone continues approximate retrieval, but the O(n²) graph must stay over a bounded neighbor set. Ingestion may move to managed background/batch execution when runtime, retries or scheduling exceed an operator command. Event-driven systems become justified when independent consumers and durable asynchronous workflows actually exist.

## Tradeoffs

| Choice | Alternative | Why chosen | Downside |
| --- | --- | --- | --- |
| Backend-owned PostgreSQL | Supabase direct browser data | One authorization/transaction boundary and strong interview-visible backend ownership | More auth/database operations to own |
| Pinecone | pgvector | Managed vector retrieval and namespace isolation | External cost/dependency and split catalog/user stores |
| HS256 access JWT | Stateful server session | Cheap stateless authorization across replicas | No immediate access revocation; shared symmetric secret |
| Opaque rotating refresh tokens | Long-lived JWT | Server revocation, rotation and replay-family detection | Database write/lock on refresh |
| Redis cache | No cache | Avoid repeated embedding/Pinecone/graph work | Staleness, operational dependency, cold-miss stampede |
| Fixed-window Redis Lua | Token bucket/sliding window | Small atomic implementation | Boundary bursts and fail-open security tradeoff |
| Polling notifications | WebSocket/SSE | Simple, reliable with existing HTTP/TanStack Query | Up to 45-second delay and repeated reads |
| Modular monolith | Microservices | One deployable unit and transaction boundary at current scope | Some workloads cannot scale independently yet |
| Namespace catalog versions | Destructive overwrite | Candidate validation and instant config rollback | Old namespaces consume storage and require retirement |
| Contract-mocked Playwright | Live full-stack browser environment | Deterministic, fast flows without model/provider credentials | Does not prove browser-to-real-PostgreSQL wiring |
# Interview questions and answers

## Project overview

1. **What problem does Nebula solve?**  It supports movie discovery from moods, themes and narrative descriptions that exact keyword/title matching may miss, then turns retrieved neighbors into an explorable graph.
2. **What is the main technical differentiator?**  A versioned SentenceTransformer/Pinecone retrieval pipeline connected to an interactive pairwise similarity graph, while user/social state remains transactionally separate in PostgreSQL.
3. **Is Nebula a recommendation system?**  It is primarily semantic retrieval and graph exploration. It does not train on user behavior, rank with collaborative filtering, or claim personalized recommendation accuracy.
4. **Why a modular monolith?**  The domains need one deployment and frequent PostgreSQL transactions; separate modules provide clarity without distributed-system overhead that current scale does not justify.
5. **What data is authoritative where?**  PostgreSQL owns user/social/application state, Pinecone owns vector catalog data, Redis owns only disposable caches/counters, and localStorage owns guest drafts.

## Backend

6. **Why FastAPI?**  It provides async request handling, dependency injection, Pydantic/OpenAPI contracts and a simple lifespan model, fitting the Python ML and async database/provider boundaries.
7. **What do routers, services and repositories each do?**  Routers handle HTTP, services coordinate domain rules and transactions, repositories issue storage/provider operations. This prevents routes from becoming SQL-heavy and keeps services testable.
8. **Where are transaction boundaries?**  In application/auth/social services. Repositories do not commit, allowing a domain change and its notification to commit atomically.
9. **How are blocking operations handled?**  Password hashing, SentenceTransformer, synchronous Pinecone SDK calls and graph computation run through worker threads so they do not block the async event loop.
10. **What compatibility debt remains?**  Legacy semantic/catalog routes remain alongside current `/api/search` and `/engine/*`. They are kept to avoid an unapproved breaking change, but should have an explicit deprecation/removal decision.

## Database

11. **Why PostgreSQL instead of SQLite?**  Nebula depends on UUID/JSONB, expression and partial indexes, row locks, cascades and real concurrent uniqueness semantics that SQLite tests would not reproduce.
12. **How is email uniqueness case-insensitive?**  A unique PostgreSQL expression index on `lower(email)` is the race-safe authority; application normalization/pre-checks only improve messages.
13. **Why is the friend-request index partial?**  Only pending requests must be unique per unordered pair. Terminal historical requests can coexist, keeping the constraint aligned with the state machine.
14. **How does the unordered pair work?**  The index keys are `LEAST(sender_id, receiver_id)` and `GREATEST(...)`, so A→B and B→A map to the same pair.
15. **How is diary IDOR prevented?**  Get/update/delete queries filter by both entry UUID and authenticated `user_id`; another user's valid ID appears not found.
16. **Why explicit indexes if foreign keys exist?**  PostgreSQL does not automatically index referencing FK columns. Reverse relationship, notification ordering and session-family queries need deliberate indexes.
17. **How are cascades chosen?**  Owned records cascade on user deletion. Notification actor becomes null instead, preserving the owner's history without a dangling FK.
18. **How do migrations reach production?**  A one-shot deployment service runs `alembic upgrade head` before workers. Workers do not race schema changes at startup.

## Security

19. **Why Argon2id?**  It is memory-hard, making offline password guessing costly, and its random per-password salt prevents identical hashes for identical passwords.
20. **Why a dummy hash for unknown login identifiers?**  It makes unknown and wrong-password paths perform comparable expensive verification, reducing a simple account-enumeration timing signal.
21. **What does JWT verification check?**  HS256 signature with a server-pinned algorithm, required `sub/iat/exp/iss/aud/jti`, UUID subject parsing, and an active user reload.
22. **Why not put the access token in localStorage?**  Persistent storage makes token extraction persist across reloads. Memory limits persistence, though XSS can still act during the active page session.
23. **Why hash refresh tokens with SHA-256 instead of Argon2?**  Refresh tokens are already unguessable 384-bit random values. A fast digest supports indexed lookup without storing the bearer secret; password inputs need slow hashing because humans choose weak values.
24. **What does refresh replay detection accomplish?**  A reused rotated token indicates duplication/theft, so Nebula revokes its entire family and forces reauthentication.
25. **What does `SELECT FOR UPDATE` protect?**  It serializes refresh/transition operations on one row so two requests cannot independently observe and mutate the same pending state.
26. **What cannot logout revoke immediately?**  Already-issued stateless access JWTs. They expire after the short TTL because Nebula has no access denylist.
27. **How is CSRF handled?**  SameSite=Lax and path scoping reduce exposure for the same-site deployment. A cross-site SameSite=None deployment requires explicit origin/CSRF-token defenses before launch.
28. **How are secrets kept out of the browser?**  Only `NEXT_PUBLIC_*` values are frontend build/runtime inputs. Database/JWT/Redis/Pinecone/TMDB credentials stay in backend/deployment configuration.

## Redis

29. **Why cache-aside?**  The service can treat Redis loss as a miss, compute from the model/Pinecone, and write opportunistically without making cache state authoritative.
30. **What prevents cache contamination after model activation?**  Model name, dimension, catalog namespace, index and algorithm versions are part of the canonical hashed key payload.
31. **Why Lua for rate limiting?**  It atomically increments, sets first expiry and reads TTL in Redis. Multiple network commands could race or leave immortal counters.
32. **What are fixed-window weaknesses?**  Requests can burst at adjacent window boundaries, and policy is less smooth than token bucket/sliding window. The smaller implementation is adequate for current abuse protection.
33. **Why fail open?**  Availability was chosen over making Redis a hard dependency. The explicit downside is temporarily lost throttling and increased semantic work.
34. **What happens during a cache stampede?**  Multiple identical misses may compute concurrently. Results remain correct; add distributed single-flight only when metrics show material redundant work.

## ML and vector search

35. **What does the 384-dimensional vector mean?**  It is a learned dense representation from MiniLM; individual dimensions are not human-labelled features, but relative geometry captures semantic relationships.
36. **Why must ingestion and query use the same model?**  Vectors from different models/dimensions do not share a meaningful coordinate space, so similarity between them is invalid.
37. **What does Pinecone return?**  Approximate nearest matches with IDs, scores, metadata and optionally vectors, restricted to the configured namespace and metadata filter.
38. **Semantic versus keyword search?**  Semantic retrieval can match concepts without shared words; keyword search is more precise for exact titles/names. Nebula's main movie discovery is semantic, while user lookup is textual prefix search.
39. **What are metadata filters?**  Structured Pinecone predicates for genre/rating/year/decade applied alongside vector similarity, narrowing candidates without encoding every constraint into text.
40. **What relevance evaluation exists?**  Only manual candidate smoke/quality comparison and functional tests. The project does not claim measured precision, recall, NDCG or user-study accuracy.
41. **Why Pinecone instead of pgvector?**  Pinecone gives managed vector indexing and namespace isolation. pgvector could consolidate storage, but would make PostgreSQL carry/tune vector workload; the current choice accepts an external dependency.
42. **What pagination limitation exists?**  Browse fetches at most 200 nearest candidates and slices them by page. It does not traverse the complete catalog or provide a stable cursor.

## Concurrency and graph

43. **Where does Nebula rely on database concurrency controls?**  Registration/watchlist/friend uniqueness constraints, refresh row locks, friend-transition locks and atomic multi-row commits.
44. **What happens with two identical watchlist inserts?**  One wins the unique `(user_id, movie_id)` constraint; the other catches `IntegrityError`, rolls back and returns the existing row.
45. **What is graph complexity?**  Building the similarity matrix and testing pairs is O(n²) time/memory. Candidate counts are deliberately bounded.
46. **How are isolated catalog nodes handled?**  After threshold edges, each isolated node receives its strongest available neighbor edge, with a small fallback value if needed.
47. **Are graph edges deterministic?**  Yes for fixed ordered IDs/vectors: pairs are visited once with `i < j`, fixed thresholds apply, and no random layout decision changes backend edge membership.

## Testing

48. **How is Nebula tested?**  Unit/contract tests, real PostgreSQL and Redis integration tests, API integration, Jest/RTL behavior tests and deterministic Playwright browser flows.
49. **How are Pinecone/TMDB/model tests deterministic?**  Fakes implement the small repository/model boundaries. Normal CI never calls live services or downloads a model.
50. **Why a real Redis test?**  A fake cannot prove Redis Lua atomicity, `INCR`/`EXPIRE` behavior or actual TTL semantics.
51. **What does Playwright prove and not prove?**  It proves frontend browser flows and FastAPI contract expectations. It does not prove the browser reaches a real FastAPI/PostgreSQL/Pinecone stack.
52. **Why not chase 100% coverage?**  Coverage measures execution, not assertion quality. The project gates a meaningful backend baseline and critical frontend API/store modules while using browser tests for visual workflows.

## CI/CD

53. **What happens on a pull request?**  Backend, frontend and Playwright jobs run independently; after all pass, Docker images build and Compose files validate.
54. **Why `npm ci` instead of `npm install`?**  It installs the lockfile exactly into a clean tree and fails on manifest drift, producing more reproducible CI and Docker builds.
55. **How is test infrastructure isolated?**  GitHub Actions starts PostgreSQL 17 and Redis 7 service containers with test-only credentials; tests refuse unsafe database URLs.
56. **Why build Docker images in CI?**  Passing source tests does not prove Docker context, standalone Next output, native dependencies, ownership or startup command are valid.
57. **How do layers help the ML image?**  Dependency manifests install before source copy, so most code edits reuse the expensive SentenceTransformer/PyTorch layer.
58. **Has hosted CI passed?**  Not established by local validation. Workflow syntax and every constituent local command can pass while a hosted runner still reveals environmental differences.

## System design and scaling

59. **Why is Redis optional but PostgreSQL/Pinecone required for readiness?**  Redis only changes performance/protection. PostgreSQL is required for durable product responsibilities, and Pinecone plus the model are required for semantic discovery.
60. **How would you support multiple API replicas?**  Keep them stateless behind a load balancer, share PostgreSQL/Redis/Pinecone, tune pools, trust proxy headers only from known proxies, and scrape metrics from every process.
61. **When would read replicas help?**  When measured public-profile/diary/notification reads saturate the primary and acceptable replica lag is defined; writes and strongly consistent session flows stay on primary.
62. **When would cursor pagination help?**  When large/mutating feeds make offset scans expensive or inconsistent. Use the current ordered timestamp/UUID tuples as cursors.
63. **When would partitioning help?**  When very large time-oriented diary/notification tables suffer maintenance/index/pruning problems that indexes alone cannot solve.
64. **When would Redis Cluster help?**  Only after a single managed Redis deployment hits measured memory, throughput or availability limits; it adds operational and multi-key constraints.
65. **When would background workers be justified?**  When ingestion or other tasks must be scheduled, survive operator disconnects, provide durable retry ownership, or consume capacity independently from HTTP.
66. **When would event-driven systems be justified?**  When several independent consumers need durable asynchronous facts or synchronous transactions cause measured coupling—not merely to decorate the architecture.
67. **Would you split microservices at one million users?**  Not automatically. First scale the modular monolith horizontally and identify a domain with genuinely different ownership, scaling or failure isolation requirements.
68. **How would you scale the graph?**  Keep Pinecone retrieval bounded and construct sparse k-nearest edges from provider neighbors rather than all-pairs comparison over a large catalog.

# What you must learn before using Nebula on a resume

## Must know deeply

- [ ] **Request lifecycle and layering** → `backend/main.py`, `backend/api/`, `backend/services/`, `backend/repositories/`. Be able to trace one search and one authenticated mutation.
- [ ] **Argon2id, salt, dummy verification and rehashing** → `backend/security.py`, `backend/services/auth.py`.
- [ ] **JWT signing versus encryption; claims and verification** → `TokenService` in `backend/security.py`.
- [ ] **Access/refresh separation and browser storage** → `backend/api/auth.py`, `frontend/lib/api/client.js`.
- [ ] **Refresh rotation, family revocation and replay** → `AuthService.refresh`.
- [ ] **`SELECT FOR UPDATE` concurrency** → `AuthRepository.refresh_session_for_update`, `SocialRepository.friend_request_for_update`.
- [ ] **Cookie flags, XSS and CSRF limitations** → `backend/api/auth.py`, `docs/authentication.md`.
- [ ] **Owner-scoped authorization/IDOR** → application/social repositories and integration tests.
- [ ] **PostgreSQL PK/FK/unique/check/cascade design** → `backend/models/`, migration `20260812_0001`.
- [ ] **Expression and partial indexes** → lowercased users, pending friend pair, unread notifications.
- [ ] **Service-owned transactions and race-safe constraints** → auth/application/social services.
- [ ] **Async SQLAlchemy engine, pool and session lifecycle** → `backend/database.py`.
- [ ] **Redis cache-aside, canonical keys, TTL and versioning** → `CacheRepository`, `SearchService._cache_context`.
- [ ] **Redis fixed-window Lua and fail-open tradeoff** → `RATE_LIMIT_SCRIPT`, `enforce_rate_limit`.
- [ ] **SentenceTransformer embeddings and cosine similarity** → embedding/graph services.
- [ ] **Pinecone query, namespace and metadata filtering** → `PineconeRepository`, `build_metadata_filter`.
- [ ] **Graph thresholds and O(n²) ceiling** → `GraphService`.
- [ ] **Ingestion normalization, batching, retry, checkpoint and idempotency** → `scripts/ingestion.py`.
- [ ] **Catalog activation/rollback and cache isolation** → `CATALOG_VERSION`, `docs/ingestion.md`.
- [ ] **Unit vs real integration vs contract-mocked E2E** → `docs/testing.md` and test directories.
- [ ] **Liveness/readiness and dependency policy** → `backend/api/health.py`.
- [ ] **Request IDs, stable errors and safe logs** → `backend/main.py`, `backend/errors.py`, `backend/observability.py`.

## Should know

- [ ] **Alembic upgrade/check/deployment sequencing** → `alembic/`, Compose `migrate`, CI workflow.
- [ ] **TanStack Query versus Zustand ownership** → `frontend/lib/api/hooks.js`, `frontend/store/useAppStore.js`.
- [ ] **Coordinated 401 refresh and exactly-one retry** → `frontend/lib/api/client.js` and its Jest tests.
- [ ] **Guest migration preservation/consent** → `frontend/lib/api/guest.js`.
- [ ] **Notification polling tradeoff** → `frontend/components/GlobalHeader.js`.
- [ ] **Pinecone candidate/pagination limits** → `SearchService.browse`.
- [ ] **Docker cache/non-root/standalone build** → both Dockerfiles.
- [ ] **CI dependency/service/job flow** → `.github/workflows/ci.yml`.
- [ ] **Prometheus text model and per-process metric limitation** → `backend/observability.py`.
- [ ] **Connection pool tuning and replica implications** → settings/database docs.
- [ ] **Exact unimplemented security features** → password reset, email verification, cross-site CSRF, key rotation, immediate access revocation.

## Nice to know

- [ ] **Approximate nearest-neighbor indexing concepts** and why Pinecone retrieval is not an exhaustive cosine scan.
- [ ] **NDCG, precision@k and offline relevance datasets** as future ways to evaluate semantic quality; Nebula does not currently measure them.
- [ ] **Cursor pagination using `(timestamp, UUID)`** for large feeds.
- [ ] **PostgreSQL read replicas and partitioning trigger conditions**.
- [ ] **Redis Cluster tradeoffs and distributed cache stampede locks**.
- [ ] **When model serving or ingestion should become a separate worker/service** based on measured resource isolation.
- [ ] **Trusted reverse-proxy configuration** so client IP rate limiting remains correct behind a load balancer.

## Final self-test

Before an interview, explain without notes:

1. One semantic request from browser to vector response and graph.
2. One login plus refresh/replay scenario, including row locks and cookie flags.
3. One friend request under concurrent reversed submissions and why PostgreSQL wins.
4. One Redis outage and why the system remains correct but less protected.
5. One catalog v2 deployment and rollback without contaminating v1 caches.
6. Exactly what Playwright proves and what it does not.
7. Three honest limitations: bounded search pagination, O(n²) graph, and no measured relevance/production scale.