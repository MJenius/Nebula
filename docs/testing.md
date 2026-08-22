# Testing

Nebula separates deterministic verification by boundary:

- Unit/contract tests: service logic, graph construction, cache keys/failures, limiter policies, security primitives, request/error behavior, and pure ingestion stages. They use fakes and require no live external services.
- PostgreSQL integration (`pytest -m db`): real PostgreSQL 17 constraints, migrations, transactions, concurrency, authentication, authorization, profiles, watchlists, diaries, and social behavior. SQLite is not substituted because its locking, constraints, types, and concurrency differ.
- Redis integration (`pytest -m redis`): real Redis TTL and atomic Lua counter behavior.
- Playwright E2E: deterministic browser flows against a FastAPI contract mock. These are browser/application tests, not live PostgreSQL full-stack tests.

Normal CI provisions isolated PostgreSQL and Redis service containers. It never uses production services, live Pinecone/TMDB, or downloads a SentenceTransformer model for tests.

## Coverage policy

Backend coverage uses branch coverage over `backend/`, excludes test files from the denominator, and fails below 75%. The final measured baseline is 80.73% across 126 backend tests.

Frontend coverage collects all `components`, `lib`, and `store` JavaScript. The whole-source report is intentionally low because large visual components are primarily covered through Playwright rather than shallow unit tests. Jest enforces a presentation-layer floor plus stronger `lib/api` and store thresholds. Coverage is a regression signal, not the only merge gate.

## Local commands

```bash
docker compose -f docker-compose.dev.yml --profile test up -d postgres-test redis-test
$env:NEBULA_TEST_DATABASE_URL = "postgresql+asyncpg://nebula_test:nebula_test@127.0.0.1:5433/nebula_test"
$env:NEBULA_TEST_REDIS_URL = "redis://127.0.0.1:6380/0"
pytest --cov -q

cd frontend
npm test -- --coverage --runInBand
npm run e2e
```

Generated coverage and Playwright artifacts are ignored. Remove disposable services after testing with `docker compose -f docker-compose.dev.yml --profile test rm -sf postgres-test redis-test`.