# Nebula Architecture and Engineering Assessment

> **Historical baseline:** This audit describes the Supabase-first runtime as it
> existed on 11 August 2026. Its recommendation to retain Supabase has been
> superseded by [ADR 001](docs/adr/001-backend-owned-postgresql.md). The runtime
> remains Supabase-backed until the staged migration in that ADR is implemented.

> Repository audit: 11 August 2026
> Scope: all application code in `frontend/`, `backend/`, `scripts/`, `deployment/`, `.github/`, Docker configuration, and `supabase_schema.sql`. Status labels describe the current implementation, not intended future behavior.

## 1. Executive summary

Nebula is a full-stack semantic movie-discovery application. Its core use case is letting someone describe a movie *vibe*—for example, “philosophical space exploration”—and discover films by meaning rather than exact keywords.

The product has three main surfaces:

1. An animated landing page.
2. A catalog with grouped rows, semantic search, filters, sorting, infinite loading, and virtualization.
3. A “Semantic Cinema Engine” that renders related movies as an interactive constellation.

The runtime is a Next.js frontend plus FastAPI backend. FastAPI creates 384-dimensional embeddings with `sentence-transformers/all-MiniLM-L6-v2` and queries Pinecone. TMDB provides source metadata during offline ingestion and hosts posters at runtime. Supabase is the authoritative store for authentication, profiles, watchlists, diaries, follows, friend requests, notifications, and realtime updates. Redis is limited to disposable search-cache and rate-limit state.

This is an advanced prototype with production-oriented ingredients: dependency injection, async I/O, caching, RLS, non-root containers, health checks, CI jobs, query caching, virtualization, and error boundaries. User-data ownership is now explicit, but automated coverage is small, E2E tests are absent, the lint command is incompatible with Next.js 16, and configuration/deployment paths still disagree in places.

## 2. Purpose and use cases

### Problem being solved

Conventional movie search expects a known title, actor, or genre. Nebula embeds natural-language descriptions and ranks catalog entries by vector similarity. It supports exploratory discovery when a user knows the mood, theme, or narrative shape they want but not a title.

### Implemented journeys

| Journey | Status | How it works |
|---|---|---|
| Browse grouped movies | Implemented | Parallel `/api/search` calls build new-release, genre, and decade rows. |
| Search by title or vibe | Implemented | Queries are embedded locally and matched in Pinecone. |
| Explore a constellation | Implemented | `/engine/search` finds seeds; `/engine/similar/{id}` builds a neighborhood graph. |
| Filter/sort catalog | Implemented with gaps | Genre, decade, rating, year server-side; runtime/sorting client-side. |
| Large-list browsing | Implemented | TanStack Infinite Query, Intersection Observer, TanStack Virtual. |
| Guest watchlist/diary | Implemented | Zustand plus `localStorage`. |
| Account synchronization | Implemented through Supabase | Browser writes watchlist and diary rows under RLS. |
| Password/GitHub authentication | Implemented in UI | Supabase Auth. |
| User search/follows/requests | Basic implementation | Direct Supabase queries and mutations. |
| Realtime notifications | Implemented | SQL triggers create rows; Supabase Realtime delivers inserts. |
| Backend user-data API | Removed | User and social persistence belongs exclusively to Supabase. |

Primary users are casual viewers, film enthusiasts exploring thematic relationships, account holders tracking activity, social users discovering through profiles, and operators maintaining the vector catalog.

## 3. System context

```mermaid
flowchart LR
    U["User browser"] --> FE["Next.js 16 frontend"]
    FE --> API["FastAPI backend"]
    FE --> SB["Supabase Auth + Postgres + Realtime"]
    FE --> IMG["TMDB image CDN"]
    API --> ST["SentenceTransformer"]
    API --> PC["Pinecone index"]
    API --> REDIS["Redis"]
    INGEST["Offline ingestion"] --> TMDB["TMDB API"]
    INGEST --> ST
    INGEST --> PC
```

TMDB is not called during normal backend searches. Ingestion copies TMDB-derived metadata into Pinecone; runtime poster URLs point at `image.tmdb.org`.

## 4. Repository structure

```text
Nebula/
├── frontend/                 Next.js UI, Supabase client, Zustand state
├── backend/
│   ├── main.py              App factory and lifespan initialization
│   ├── config.py            Central environment-backed settings
│   ├── dependencies.py      FastAPI dependency wiring and rate limit
│   ├── api/                 Search, engine, and root routers
│   ├── services/            Search use cases, embeddings, graph math
│   ├── repositories/        Pinecone and Redis adapters
│   ├── schemas/             Request contracts
│   └── tests/               Deterministic backend tests
├── scripts/                 Ingestion, inspection, smoke utilities
├── deployment/              Windows and Unix Docker scripts
├── .github/workflows/ci.yml CI pipeline
├── supabase_schema.sql      User/social schema, RLS, triggers
└── docker-compose*.yml      Runtime orchestration
```


## 5. Runtime and configuration

### Local topology

- Next.js: `http://localhost:3000`
- FastAPI: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/docs`
- External/optional services: Pinecone, Supabase, Redis

The browse API client respects `NEXT_PUBLIC_API_URL`, defaulting to `127.0.0.1:8000`. Graph calls in `frontend/app/page.js` are hard-coded to that address, so API routing is not fully configurable.

### Environment-variable reality

| Variable | Actual use |
|---|---|
| `PINECONE_API_KEY` | Backend and ingestion. |
| `PINECONE_INDEX_NAME` | Selects the Pinecone index used by FastAPI and ingestion. |
| `EMBEDDING_MODEL_NAME`, `EMBEDDING_DIMENSION` | Select the runtime embedding model and vector dimension. |
| `TMDB_API_KEY` | Ingestion only. |
| `REDIS_URL`, `RATE_LIMIT_REQUESTS`, `RATE_LIMIT_WINDOW` | Backend semantic cache and rate limiting. |
| `CORS_ORIGINS` | Comma-separated browser origins accepted by FastAPI. |
| `NEXT_PUBLIC_API_URL` | `frontend/lib/api.js` only. |
| `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Frontend Supabase Auth/data client; documented and passed through Docker builds. |
| `NEXT_PUBLIC_BACKEND_URL`, name/tagline | Passed by Docker but not used by examined frontend code. |


## 6. Frontend architecture

### Rendering and composition

The frontend uses Next.js 16 App Router with React 18. There is one statically generated route, `/`. `app/page.js` is a client-side view controller selecting `LANDING`, `BROWSE`, or `GRAPH` from Zustand.

`app/layout.js` installs global CSS, TanStack Query, the global header, and metadata. The WebGL hero and force graph are dynamically loaded without SSR because they require browser APIs.

```mermaid
flowchart TD
    ROOT["RootLayout"] --> Q["QueryProvider"]
    Q --> H["GlobalHeader"]
    Q --> P["Home controller"]
    P -->|LANDING| HERO["Shader hero"]
    P -->|BROWSE| B["BrowseMovies"]
    P -->|GRAPH| G["NebulaGraph + EngineDrawer"]
    B --> C["MovieCard / MovieRow"]
    B --> D["MovieDetailPanel"]
    G --> D2["MovieDetailPanel"]
    H --> PANELS["Auth/Profile/Watchlist/Diary"]
```

### State ownership

Zustand owns active view, graph data, selections, engine stages, errors/loading, browse search/sort/runtime, Supabase identity, watchlist, diary, and ratings. TanStack Query owns browse server data. URL parameters own genre, decade, rating, and minimum year. This mixed state model works but makes shareable URLs and resets more complicated.

`EngineDrawer` communicates through custom DOM events (`engine-search` and `engine-clear-selection`) consumed by `Home`. This avoids prop chains but creates an implicit, untyped contract.

### Browse subsystem

`BrowseMovies`:

1. Runs nine parallel requests for grouped content when no filters are active.
2. Uses `useInfiniteQuery` with page size 40 for filtered results.
3. Applies runtime filters and sorting in the browser.
4. Triggers next-page fetch through an Intersection Observer sentinel.
5. Calculates responsive columns and virtualizes rows with TanStack Virtual.
6. Renders interactive `MovieCard` objects with TMDB posters, tilt/glare, ratings, watchlist, and graph navigation.

Limitations: only a 200-result Pinecone pool is paginated; runtime metadata is usually absent; exact equality against comma-separated genre metadata is unreliable; and the backend only recognizes five decade labels, so values like `1980s` are ignored.

### Semantic graph subsystem

A query goes to `/engine/search`; the top result is automatically selected; `/engine/similar/{id}` returns its local graph. `NebulaGraph` uses `react-force-graph-2d`, custom canvas poster painting, zoom/recenter, force physics, hover, selection, and central-node emphasis. Clicking a new node rebuilds the neighborhood. The detail panel derives up to six strongest linked neighbors.

### Authentication/social subsystem

The browser directly uses Supabase:

- `AuthModal`: password login/signup, profile upsert, GitHub OAuth.
- `GlobalHeader`: session subscriptions, data sync, notifications, realtime channel.
- `ProfileSearch`: username search plus diary statistics.
- `UserProfilePanel`: profile/logs/follow counts, follow/unfollow, friend request.
- Zustand actions: optimistic `localStorage` update plus Supabase mutation.

`localStorage` supports guests. After login, `syncStore()` replaces local watchlist/diary with server data; there is no explicit guest/account merge policy.

### UI technology

The UI combines Tailwind, extensive inline style objects, Framer Motion, Lucide, Radix Slot, a custom WebGL shader, and glass/gradient styling. It is visually rich, but files such as the hero (662 lines), browse view (670), engine drawer (595), header (378), and page controller are costly to test and maintain.

## 7. Backend architecture

### Initialization

`backend/main.py` now exposes a small `create_app()` factory and FastAPI lifespan. Importing the module creates route/configuration objects only; it does not import or instantiate SentenceTransformer or Pinecone. Lifespan lazily loads the configured embedding model and Pinecone index in worker threads, creates the Redis repository, constructs `SearchService`, stores dependencies on `app.state`, and closes Redis on shutdown.

Initialization failures are logged independently. Search routes return `503` when the model or Pinecone boundary is unavailable, while Redis remains optional and cache/rate limiting fail open. `Settings(testing=True)` skips all external initialization, and tests can override `get_search_service` directly.

```mermaid
flowchart LR
    ROUTER["FastAPI router"] --> DEP["Dependency provider"]
    DEP --> SERVICE["SearchService"]
    SERVICE --> EMBED["EmbeddingService"]
    SERVICE --> MOVIES["PineconeRepository"]
    SERVICE --> GRAPH["GraphService"]
    SERVICE --> CACHE["CacheRepository"]
    LIFE["FastAPI lifespan"] --> DEP
```

### API inventory

| Method/path | Purpose | Status |
|---|---|---|
| `GET /` | Basic service response | Implemented, but not a deep health check. |
| `GET /api/search` | Browse, filters, semantic search, pagination | Active frontend path. |
| `POST /search` | Graph-oriented semantic search | Legacy; cache/rate limited. |
| `GET /movies` | Up to 500 movies plus computed links | Implemented; expensive. |
| `GET /graph`, `GET /browse` | Aliases of `/movies` | Legacy. |
| `POST /engine/search` | Top 25 semantic seeds | Active graph path. |
| `GET /engine/similar/{movie_id}` | Seed neighborhood and edges | Active graph path. |
| `GET/POST /api/watchlist` | Removed | Supabase is the authoritative watchlist API. |
| `GET/POST /api/recommendations/state` | Removed | No active frontend caller or separate backend domain need. |

### Search algorithm

For a text query, `SearchService` asks `EmbeddingService` to encode the stripped text, converts NumPy values to floats, builds optional metadata filters, queries Pinecone, maps matches into movie DTOs, and slices the fetched pool for page/limit output. Browse-only requests use a constant non-zero 384-dimensional vector. That enables metadata filtering but does not provide meaningful catalog ordering.

### Graph construction

Graph routes request stored vectors and calculate pairwise cosine similarity with scikit-learn:

- `/search`: edges above `0.5`.
- `/movies`: edges above `0.65`, plus a best edge for orphans.
- `/engine/similar/{id}`: every central relationship plus neighbor pairs at or above `0.75`.

The algorithm is clear but quadratic. A 31-node engine neighborhood is reasonable; 500 nodes require about 125,000 pair comparisons and can generate a large response.

### Redis

The legacy `POST /search` path has:

- normalized lower-case query keys;
- SHA-256 hashing;
- `orjson` serialization;
- one-hour TTL;
- background writes;
- graceful cache misses when Redis is unavailable;
- a transactional, fail-open IP rate limit of 20 requests per minute.

The active `/api/search` and `/engine/*` paths do not use this cache or rate limiter, so the expensive production-facing endpoints are currently unprotected.

### Backend relational persistence

Removed in Engineering Milestone 1. The SQLAlchemy `User`, `MovieMetadata`, `Watchlist`, and `RecommendationState` models and their FastAPI routes had no active frontend callers, no migration history, and no PostgreSQL service in Compose. FastAPI now has no relational user-data store. Redis remains because it serves a separate, ephemeral infrastructure responsibility.

## 8. Data architecture

### Pinecone movie record

Each movie has a 384-value vector and metadata for title, poster, overview, TMDB rating, comma-separated genres, release date/year, language, and popularity. Embedding input combines title, genres, and overview, improving thematic matching over title-only vectors.

### Supabase schema

`supabase_schema.sql` defines:

- `profiles` linked to `auth.users`;
- `diary_entries` and `watchlist`, both storing movie snapshots in JSONB;
- `follows`;
- `friend_requests`;
- `notifications`.

RLS is enabled everywhere. Profiles and diaries are publicly readable, watchlists are private, follows are public, friend requests are visible to involved users, and notifications are private. Triggers auto-create a profile after signup and create notifications after follows or friend requests.

### Authoritative ownership

Supabase is the single source of truth for authenticated user and social data. The browser accesses it using Supabase Auth and RLS. `localStorage` is guest persistence and a browser cache only; after authentication, `syncStore` replaces cached account data with Supabase data.

```mermaid
flowchart LR
    FE["Next.js/Zustand"] --> SUPA["Supabase Auth + Postgres + RLS + Realtime"]
    FE --> LOCAL["localStorage: guest/cache only"]
    FE --> API["FastAPI semantic API"]
    API --> PC["Pinecone movie vectors"]
    API --> REDIS["Redis ephemeral state"]
```

No user or social entity is independently writable through FastAPI. A future backend-only relational domain should be introduced only with a distinct responsibility, schema, migration path, and ownership record.

### Milestone 1 decision record

**Problem.** Watchlists and recommendation state could be written through an incomplete SQLAlchemy path while the active product wrote profiles, watchlists, diaries, and social records directly to Supabase. The stores used different identifiers and schemas and had no synchronization mechanism.

**Decision.** Supabase owns all authenticated user/social data. FastAPI remains a stateless semantic-search/ML boundary. Pinecone owns movie vectors; Redis owns disposable cache and rate-limit state; `localStorage` supports guests and caches account state.

**Alternatives considered.** Backend-owned PostgreSQL would require moving every Supabase query behind authenticated FastAPI APIs and recreating RLS/realtime behavior. Synchronizing both databases would require conflict resolution, retryable events, reconciliation, and operational monitoring without solving a current product need.

**Tradeoff.** Direct Supabase access couples the frontend to its schema and RLS policies. In return, Nebula has one write path, fewer credentials and migrations, working realtime behavior, and a smaller failure surface. At larger scale, a backend facade can be introduced deliberately if domain rules outgrow RLS/client access.

**Failure behavior.** Supabase unavailability affects authenticated user/social operations but not public semantic search. Redis failure degrades caching/rate limiting without becoming a user-data consistency problem. Pinecone failure affects discovery but cannot corrupt user records.

**Verification.** Repository-wide caller searches found no consumer of the removed FastAPI routes. Backend tests assert that those paths are absent, and frontend behavior continues to use the Supabase client directly.

### Milestone 3 authentication-boundary decision

**Audit.** Every FastAPI route is a public semantic-search, movie-catalog, graph, or process-status operation. The frontend calls `/api/search`, `/engine/search`, and `/engine/similar/{movie_id}` without an `Authorization` header. Supabase sessions are used only by the Supabase client for Auth, RLS-protected user/social queries, and Realtime. There is no backend personalization or protected FastAPI resource.

**Decision.** FastAPI semantic endpoints remain intentionally public. No unused JWT/JWKS verifier or bearer dependency is installed, and the OpenAPI document advertises no authentication scheme. Requiring a token would add latency, key-rotation/network failure modes, and guest-access breakage without protecting user data.

**Current flow.** Supabase Auth authenticates account holders. Supabase evaluates `auth.uid()` inside RLS policies to authorize row access. FastAPI receives neither the Supabase access token nor a user identity.

**Activation rule.** Add a typed `AuthenticatedUser` dependency and standards-based Supabase JWT verification only when a FastAPI route first accesses user-specific data, performs personalized computation, or calls another protected resource. At that point the verifier must validate signature, expiration, issuer, audience when configured, and subject; cache JWKS with rotation support; return stable `401` responses for authentication failures; and leave route/domain authorization as a separate `403` decision.

**Verification.** Tests assert that all seven semantic/catalog paths accept requests without credentials and ignore a malformed bearer header, and that OpenAPI contains no security scheme. This prevents accidental authentication from breaking guest discovery.

## 9. Ingestion and operational scripts

`scripts/ingest.py` seeds roughly 100 popular films. `scripts/bulk_ingest.py` is the main path:

1. Fetch up to 10,000 unique movies from TMDB popular, top-rated, now-playing, and upcoming lists.
2. Deduplicate by TMDB ID and reject missing/short overviews.
3. Normalize genres and release year.
4. Batch-encode text with SentenceTransformer.
5. Create the Pinecone serverless index if absent.
6. Upsert batches of 100 with retries/backoff.

Other scripts inspect Pinecone, inspect a known query, smoke-test APIs, and validate workflow YAML. Strengths are batching, retry, deduplication, and rate awareness. Gaps are duplicated constants, hard-coded model/index/region, bare exceptions in the older script, no resume checkpoint, no catalog versioning, and no data-quality report.

## 10. End-to-end flows

### Semantic browse/search

```mermaid
sequenceDiagram
    participant U as User
    participant F as Next.js
    participant A as FastAPI
    participant M as SentenceTransformer
    participant P as Pinecone
    U->>F: Enter vibe or filter
    F->>A: GET /api/search
    alt Query exists
        A->>M: encode(query)
        M-->>A: 384-value vector
    else Browse
        A->>A: constant browse vector
    end
    A->>P: query + metadata filter
    P-->>A: matches + metadata
    A-->>F: paginated movies
    F-->>U: rows or virtualized grid
```

### Constellation exploration

```mermaid
sequenceDiagram
    participant U as User
    participant F as Next.js
    participant A as FastAPI
    participant P as Pinecone
    U->>F: Submit engine query
    F->>A: POST /engine/search
    A->>P: top 25 semantic search
    P-->>A: candidates
    A-->>F: ranked results
    F->>A: GET /engine/similar/topId
    A->>P: fetch seed and 31 neighbors
    A->>A: pairwise cosine graph
    A-->>F: nodes, links, centralNodeId
    F-->>U: force-directed constellation
```

### Personal data

```mermaid
sequenceDiagram
    participant U as User
    participant F as Next.js/Zustand
    participant S as Supabase
    participant L as localStorage
    U->>F: Sign in
    F->>S: Supabase Auth
    S-->>F: session
    F->>S: profile/watchlist/diary
    S-->>F: account data
    F->>L: cache account state
    U->>F: Save or log movie
    F->>L: optimistic update
    F->>S: RLS-protected mutation
```

## 11. Testing and quality status

### Tests that exist

Backend tests now cover the app factory and route inventory, test-mode and mocked production lifespan, dependency injection, rate-limit outcomes, metadata filters, pagination/mapping, cache hits, missing movies, embedding conversion, Pinecone argument mapping, and all three graph algorithms. Frontend tests contain one `StarRating` suite with two cases.

Playwright is configured for Chromium, parallel execution, retries, traces, and failure screenshots, but `frontend/e2e/` does not exist. Therefore no E2E tests are implemented.

### Evidence from this audit

| Check | Result |
|---|---|
| Frontend production build | Next.js compilation passed; the local sandbox then rejected a worker `spawn` with `EPERM`, so the full build is inconclusive. |
| Frontend lint | **Failed**: `npm run lint` uses removed `next lint` behavior in Next.js 16. |
| Frontend Jest | **Passed:** 2 tests. |
| Backend pytest | **Passed:** 26 deterministic tests, including 8 authentication-boundary regressions. |
| Live browse API | Previously verified `200` with movie results. |
| Live semantic API | Previously verified `200` with movie results. |
| Browser console after backend fix | Previously verified without application errors. |
| Python quality | **Passed:** Black check, Ruff, compileall, and `git diff --check`. |
| Backend Docker image | Timed out after 244 seconds while building the heavyweight ML dependency layer; no completed image result. |


### Coverage gaps

Coverage now exercises the extracted backend boundaries, but it does not yet cover Pinecone/embedding failure translation at every route, live Redis behavior, Supabase sync/auth/RLS/social flows, infinite scroll/virtualization, ingestion retry/transform logic, accessibility, responsive layouts, or landing-to-graph journeys.

## 12. Software engineering practices

### Followed well

- Clear top-level separation of frontend, backend, scripts, and deployment.
- Environment configuration and a checked-in example without real secrets.
- FastAPI dependency injection for the application service and optional Redis rate limiting.
- Async I/O and `asyncio.to_thread()` around blocking ML/vector/math work.
- Graceful Redis degradation and background cache writes.
- Stable hashed cache keys with TTL.
- Supabase RLS and database-side notification/profile triggers.
- TanStack Query caching plus infinite query and list virtualization.
- Graph error boundary and visible UI error/loading states.
- Non-root Docker users, multi-stage frontend image, and health checks.
- CI stages for lint, tests, and Docker builds.
- Ingestion batching, retries, deduplication, and TMDB-rate awareness.
- Helpful comments/docstrings around non-obvious algorithms.

### Partially followed

- **Modularity:** backend responsibilities are separated; several frontend components remain 300–670 lines.
- **Configuration:** environment variables exist, but hard-coded URLs/index names bypass them.
- **Testing:** frameworks and CI jobs exist, but coverage and runner reliability are weak.
- **Compatibility:** legacy endpoints remain without a deprecation/removal policy.
- **Observability:** logs exist, but there are no structured logs, request IDs, metrics, or tracing.
- **Error handling:** exceptions are caught, but raw backend error strings are returned and several Supabase mutation errors are ignored.
- **Security:** Supabase RLS protects active user-data access. FastAPI exposes no authenticated user-data routes; any future identity-aware route must validate Supabase JWTs before release.

### Missing/needs attention

- No generated/typed frontend API contract.
- No TypeScript or runtime validation at API boundaries.
- No automated dependency/security scan.
- No E2E tests.
- No backup/recovery, catalog reindex, or rollback documentation.
- No full readiness endpoint checking model, Pinecone, and Redis.
- No production CORS/origin configuration.
- No accessibility test baseline.

## 13. Risks and prioritized improvements

### P0 — correctness and security

3. **Centralize API configuration.** Replace hard-coded Axios URLs with the shared API base/client.
4. **Fix catalog filters.** Represent genres in a filterable Pinecone format and support every UI decade.
5. **Stop exposing raw exception details.** Log internals and return stable public error codes/messages.
6. **Add real readiness.** Root health currently succeeds even if dependencies are unavailable.

### P1 — maintainability and delivery confidence

2. Split `BrowseMovies`, `EngineDrawer`, shader hero, header, and page controller by responsibility.
3. Replace custom DOM events with callbacks or explicit Zustand engine actions.
4. Add TypeScript or runtime schemas such as Zod for API/Supabase payloads.
5. Replace `next lint` with ESLint CLI configuration for Next.js 16.
7. Unit-test filter construction, mapping, graph construction, store actions, and errors.
8. Add Playwright flows: landing, browse, semantic query, graph selection, guest watchlist, auth failure.
10. Use CI service containers or test doubles for integration tests.

### P2 — performance, completeness, operations

1. Cache/rate-limit active `/api/search` and `/engine/*` routes.
2. Replace constant-vector browsing with a catalog query or explicit ordering strategy.
3. Avoid dense 500-node graph responses; return local neighborhoods or approximate edges.
4. Debounce/cancel profile and movie searches to prevent stale responses.
5. Define guest-to-account merge behavior.
6. Complete friend acceptance/rejection and notification lifecycle.
7. Add ingestion checkpoints, versions/namespaces, dead-letter output, and quality metrics.
8. Add structured logs, request IDs, latency/error metrics, and monitoring.
9. Create production configuration profiles for CORS, API routing, and Supabase.
10. Align README/dependencies with the actual SentenceTransformer implementation.

## 14. Recommended target architecture

The shortest coherent target keeps Supabase as the user/social system because the frontend and RLS already use it, while FastAPI remains the semantic-search boundary.

```mermaid
flowchart LR
    FE["Next.js frontend"] --> API["FastAPI semantic API"]
    FE --> SUPA["Supabase Auth + social/user data"]
    API --> PC["Pinecone catalog"]
    API --> MODEL["Embedding model"]
    API --> CACHE["Redis cache/rate limit"]
    PIPE["Versioned ingestion job"] --> TMDB["TMDB"]
    PIPE --> PC
```

Under this target:

- keep the completed Supabase ownership boundary: no FastAPI user/social persistence;
- verify Supabase identity in FastAPI only where personalization is required;
- route all frontend semantic traffic through one typed/configurable client;
- keep lifespan-managed model/index/cache initialization and add readiness health checks;
- test pure filter/mapping/graph helpers without external services.

The opposite decision—backend-owned PostgreSQL—is valid if direct Supabase access is removed and complete authenticated APIs are built. Keeping both independently is the unsafe option.

## 15. Deployment assessment

### What exists

- Production and development Compose files.
- Backend/frontend Dockerfiles.
- Health checks and service ordering.
- Windows and Unix deployment helpers.
- GitHub Actions lint, backend-test, frontend-test, and Docker-build jobs.

### Mismatches to resolve

- Compose can pass an empty Redis URL. Configuration must treat an empty value as absent.
- Frontend Docker accepts `NEXT_PUBLIC_BACKEND_URL`, browse code uses `NEXT_PUBLIC_API_URL`, and graph code is hard-coded.
- CI frontend lint fails under Next.js 16.
- CI uses `npm install`; `npm ci` would enforce the lockfile.
- Backend CI provides a Redis URL without starting Redis; tests must use fakes unless a service container is added.

## 16. Current maturity

Nebula is best described as an advanced prototype or portfolio-grade beta:

| Dimension | Assessment |
|---|---|
| Product concept | Clear and differentiated. |
| Semantic search | Implemented and operational. |
| Graph experience | Implemented and visually sophisticated. |
| Personal/social functionality | Mostly implemented through Supabase, with incomplete edges. |
| Scalability | Selected techniques exist, not end-to-end. |
| Security | Auth boundary is explicit: Supabase Auth + RLS protect user data; FastAPI has no identity-requiring route. RLS policy tests remain needed. |
| Automated verification | Deterministic backend unit/integration coverage exists; frontend and E2E coverage remain limited. |
| Deployment | Scaffolded but internally inconsistent. |
| Maintainability | Backend boundaries and persistence ownership are explicit; large frontend components remain. |

## 17. Suggested delivery plan

1. **Completed — persistence ownership:** Supabase is authoritative; duplicate FastAPI/SQLAlchemy user persistence is removed.
2. **Completed — FastAPI architecture:** routers, services, repositories, centralized settings, and lifespan-managed infrastructure are implemented.
3. **Completed — authentication boundary:** public semantic routes remain public; Supabase Auth + RLS protect active user data; JWT verification is deferred until a real FastAPI identity requirement exists.
4. **Resilience, quality, and operations:** add readiness, stable errors, active-route caching/rate limits; repair CI, expand deterministic/E2E coverage, and harden versioned ingestion. repair CI, expand deterministic tests/E2E coverage, and harden versioned ingestion.

## 18. Final assessment

Nebula successfully demonstrates semantic movie discovery through both a conventional catalog and an interactive relationship graph. Next.js, FastAPI, SentenceTransformer, Pinecone, and Supabase are sensible choices for that goal.

User-data consolidation and the backend architecture refactor are complete. The authentication boundary is now explicit and tested; JWT verification is correctly deferred until FastAPI gains an identity-aware route. The next engineering step is active-route caching/rate limits, readiness, stable errors, and a reliable CI test pipeline. Those changes would turn a strong prototype into a maintainable application foundation.
