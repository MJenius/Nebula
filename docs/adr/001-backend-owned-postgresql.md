# ADR 001: Backend-owned PostgreSQL and authentication

- Status: Accepted
- Date: 2026-08-12

## Context

Nebula currently has two application boundaries:

```text
Browser
  -> Supabase Auth, PostgreSQL, and RLS for user and social state

Browser
  -> FastAPI for public semantic search and movie graphs
```

The semantic backend already separates HTTP routers, search and graph services,
Pinecone access, SentenceTransformer inference, and Redis-backed ephemeral state.
The browser still authenticates with Supabase and directly reads and writes
profiles, watchlists, diary entries, follows, friend requests, and notifications.

Nebula is a portfolio/development application. The repository contains no
evidence of a production deployment, customer records, analytics, or important
real-user accounts. The checked-in Supabase schema and frontend flows demonstrate
development functionality, not a production data-migration requirement.

## Decision

Nebula will migrate transactional user and application state to a backend-owned
PostgreSQL database:

```text
Next.js
  -> FastAPI
      -> PostgreSQL: users, sessions, profiles, watchlists, diaries, and social state
      -> Redis: disposable cache and rate-limit state
      -> Pinecone: movie vectors and retrieval metadata
      -> SentenceTransformer: embedding inference
```

FastAPI will own the application API, authorization rules, SQLAlchemy data
access, Alembic migrations, and the access/refresh authentication lifecycle.
The browser will not directly write application data to a database. Supabase
will be removed after the replacement paths are implemented and verified.

This is an intentional architecture and learning choice. Supabase is valid
technology and the current Supabase Auth, PostgreSQL, RLS, and Realtime design is
reasonable for a product optimizing for managed infrastructure and delivery
speed. Nebula instead prioritizes explicit backend and database engineering that
can be understood, tested, and explained end to end.

## Why

- Establish one centralized API boundary for browser application data.
- Make relational schema, constraints, transactions, and migrations explicit.
- Exercise SQLAlchemy and Alembic through real application requirements.
- Keep authorization in backend use cases rather than client-supplied ownership.
- Own short-lived access tokens, refresh-session rotation, revocation, and logout.
- Give frontend features consistent application-data APIs and failure behavior.

## Alternatives considered

### 1. Keep Supabase

This is the smallest operational solution and retains managed authentication,
RLS, and Realtime. It was not selected because it leaves much of the backend
database, authorization, and session lifecycle outside Nebula's engineering
boundary.

### 2. Hybrid Supabase and FastAPI persistence

FastAPI could add PostgreSQL while the browser continued writing user data to
Supabase. This was rejected because two writable authorities create ambiguous
ownership, synchronization failures, inconsistent authorization, and a more
complex cutover. Temporary coexistence is allowed only while unused replacement
endpoints are built; application domains will not be dual-written.

### 3. Backend-owned PostgreSQL

This option was selected. It adds responsibility but gives Nebula one explicit
application boundary and makes database and authentication behavior testable in
the repository.

## Development-account migration policy

Existing Supabase development identities will not be cryptographically migrated.
Development users and test accounts will re-register after PostgreSQL cutover.
Application data is assumed disposable unless a pre-cutover inventory finds
important records outside the repository.

Before removal, the cutover milestone must check the active Supabase project and
record row counts. If that check reveals important real users or irreplaceable
data, the migration policy must be revisited before any destructive action.
Nebula will not build password-migration tooling without that requirement.

## Consequences

### Positive

- Deeper control over backend behavior and failure modes.
- One application boundary for transactional data.
- Explicit schema, transaction, migration, and authorization engineering.
- A custom authentication lifecycle that can be tested and explained.

### Negative

- Nebula assumes substantially more implementation and security responsibility.
- Password hashing, token/session rotation, revocation, and cookie security must
  be implemented correctly.
- The project owns database migrations, deployment, backup, and recovery concerns.
- Supabase RLS and Realtime behavior must be replaced or deliberately dropped.
- The migration requires a staged cutover with no long-lived dual-write period.

## Implementation boundaries

1. **Milestone 1:** PostgreSQL, SQLAlchemy, and Alembic foundation.
2. **Milestone 2:** Backend-owned authentication.
3. **Milestone 3:** Profiles, watchlists, and diaries.
4. **Milestone 4:** Social relationships and notifications.
5. **Milestone 5:** Frontend migration to FastAPI application APIs.
6. **Milestone 6:** Data cutover, if the pre-cutover inventory shows it is needed.
7. **Milestone 7:** Supabase removal.
