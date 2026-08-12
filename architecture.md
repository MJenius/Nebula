# Nebula Architecture

Nebula is a Next.js application backed by one FastAPI boundary. FastAPI owns account, social, and semantic APIs; PostgreSQL is the sole durable user-data store. Redis is disposable cache/rate-limit infrastructure, Pinecone stores movie vectors, and SentenceTransformer creates embeddings.

```mermaid
flowchart LR
    Browser[Next.js browser] --> Client[Central API client]
    Client --> API[FastAPI]
    API --> PG[(PostgreSQL)]
    API --> Redis[(Redis)]
    API --> Pinecone[(Pinecone)]
    API --> Model[SentenceTransformer]
```

## Frontend boundaries

- `frontend/lib/api/client.js` owns the single public base URL (`NEXT_PUBLIC_API_URL`), credentials mode, bearer attachment, safe errors, and coordinated refresh.
- Access JWTs exist only in module memory. The refresh token is a backend-issued HttpOnly cookie and is never read by JavaScript.
- Startup performs one refresh followed by `/api/auth/me`; the UI remains in `unknown`/`bootstrapping` state until the result is known.
- Authenticated watchlist and diary state lives in TanStack Query. Zustand owns navigation/selection/graph UI, auth lifecycle, and guest-only local state.
- Notifications refetch every 45 seconds and on window focus. SSE is a possible future latency optimization.

## Data ownership

PostgreSQL owns users, refresh sessions, profiles, watchlists, diary events, follows, friend requests, and notifications. Multiple diary entries for one movie are valid rewatch events. Public discovery routes remain usable without a JWT. Protected routes authenticate through FastAPI and authorize against the current user.

Guest watchlists and diary entries remain in localStorage. After login, watchlist movies are unioned into the server idempotently. Diary import requires explicit confirmation. Successful imports are removed locally; failed or declined entries remain recoverable.

## Authentication and security

Passwords are Argon2id hashes. Access tokens are short lived; refresh tokens rotate and replay revokes the token family. Concurrent `401` responses share one refresh promise and retry once. Logout revokes the current refresh session, clears the cookie, clears the memory token, and resets client auth state. CORS permits the configured frontend origins with credentials. Password authentication is the only current browser flow; future OAuth must terminate in FastAPI and issue the same first-party session.

## Persistence and migrations

SQLAlchemy 2.x models and repositories access PostgreSQL. Alembic is the schema authority. Application services contain domain behavior and API routers translate it to typed HTTP contracts. There is no alternate runtime database or browser-to-database write path.

## Operations

The frontend exposes only `NEXT_PUBLIC_API_URL` plus presentation variables. Database, JWT, Redis, Pinecone, and TMDB secrets remain server-side. Docker Compose runs Next.js, FastAPI, and PostgreSQL; Redis and Pinecone are configured services. See `docs/adr/001-backend-owned-postgresql.md` for the historical migration decision.
