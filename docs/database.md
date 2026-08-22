# PostgreSQL foundation

PostgreSQL is the backend authority for Nebula's transactional user and social
state. Pinecone remains the movie-vector and search-metadata store; Redis remains
disposable cache/rate-limit infrastructure. The frontend accesses this state only through FastAPI.

## Schema

- `users`: identity, normalized unique email/username, password hash, active flag.
- `refresh_sessions`: hashed refresh-token state, rotation family, expiry,
  revocation, and replacement link. It stores no raw token.
- `watchlists`: one row per user/movie pair with a bounded display snapshot.
- `diary_entries`: multiple viewing events per user/movie, including rewatches.
  Watchlist and diary snapshots contain only title, poster path, and release year;
  Pinecone remains the catalog authority and arbitrary movie JSON is not stored.
- `follows`: directed user relationships.
- `friend_requests`: controlled state and one pending request per unordered pair.
- `notifications`: owner, optional actor, type, optional variable JSONB payload,
  read timestamp, and creation timestamp.

Email and username uniqueness is case-insensitive through unique `lower(...)`
indexes. Diary ratings are optional but, when present, must be between 0.5 and
5.0. Self-follows and self-friend-requests are database check violations.
Watchlist duplicates and duplicate/reversed pending friend requests are rejected
by PostgreSQL.

User-owned sessions, watchlists, diary entries, follows, friend requests, and
notifications cascade when a user is deleted. A deleted notification actor is
set to null so the owner's historical notification can remain.

## Index choices

- Unique lower-case user indexes support login/profile lookup and enforce
  normalized email and username identity.
- Refresh-session user/family indexes support session listing and family
  revocation; the unique token hash supports direct refresh lookup.
- The watchlist unique index also serves user-prefix queries.
- The diary user/watched index supports reverse-chronological diary pages.
- The follows primary key serves following-by-user; a separate reverse index
  serves followers-of-user.
- Friend requests have sender/receiver indexes plus a partial unique unordered
  pair index for pending requests. Status alone is not indexed because it has low
  selectivity.
- Notification indexes support chronological and unread inbox queries.

## Sessions and transactions

FastAPI lifespan creates at most one async SQLAlchemy engine and connection pool
when `DATABASE_URL` is configured, then disposes it during shutdown. Request
dependencies yield one `AsyncSession` and always close it. They roll back an
exception but never auto-commit.

Services will own transaction boundaries with explicit `session.begin()` blocks
or explicit commits. This keeps a multi-repository use case atomic and avoids
committing after every repository call.

PostgreSQL `TIMESTAMP WITH TIME ZONE` columns represent instants in UTC.
PostgreSQL generates creation/default timestamps with `now()`; SQLAlchemy sets
`updated_at` on ORM updates. Application code should pass timezone-aware UTC
values.

## Migrations

Alembic history is authoritative. Application startup never calls
`Base.metadata.create_all()`.

From the repository root:

```powershell
$env:DATABASE_URL = "postgresql+asyncpg://nebula:nebula_dev@localhost:5432/nebula"
alembic upgrade head
alembic downgrade base
alembic upgrade head
```

Start local PostgreSQL with:

```powershell
docker compose -f docker-compose.dev.yml up -d postgres
```

## Integration tests

Database tests require a separate disposable database and refuse an ambiguous
URL:

```powershell
docker compose -f docker-compose.dev.yml --profile test up -d postgres-test
$env:NEBULA_TEST_DATABASE_URL = "postgresql+asyncpg://nebula_test:nebula_test@localhost:5433/nebula_test"
pytest -q -m db backend/tests
```

Unit and semantic tests do not require PostgreSQL. The database suite migrates
the test database from base to head and returns it to base when finished.

## Migration deployment policy

Production applies `alembic upgrade head` as an explicit deployment job before application workers start. The Compose migrate profile provides this one-shot command. Workers never run migrations implicitly. See [operations.md](operations.md).
