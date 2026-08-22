# Operations

## Deployment order

Production migrations are an explicit deployment step, never an application-worker startup side effect:

```bash
docker compose build backend
docker compose --profile migrate run --rm migrate
docker compose up -d backend frontend redis
```

Back up PostgreSQL before destructive future migrations. The current Alembic revisions are transactional and CI applies `upgrade head` before integration tests, then runs `alembic check`.

## Health

- `GET /health/live` proves the process can serve HTTP and has no external dependency checks.
- `GET /health/ready` performs bounded, cheap checks. PostgreSQL, the loaded embedding model, and Pinecone are required. Redis is optional because caching and limiting deliberately fail open; a Redis outage returns `redis: degraded` while the instance may remain ready.
- Docker health checks use liveness. An orchestrator or load balancer should use readiness when deciding whether to send application traffic.

Readiness responses expose only dependency names and `ok`, `unavailable`, or `degraded`; they never include provider errors, hosts, or credentials.

## Request IDs and errors

Nebula accepts `X-Request-ID` only when it is 1–64 characters of letters, digits, `.`, `_`, or `-`; otherwise it generates a UUID. The ID is returned in `X-Request-ID`, included in request logs, and included in public error envelopes.

Expected and unexpected failures use:

```json
{
  "error": {
    "code": "RESOURCE_NOT_FOUND",
    "message": "The requested resource was not found.",
    "request_id": "..."
  }
}
```

Unexpected exceptions are logged with their type and request ID, while clients receive a generic message. Request/response bodies, passwords, access tokens, refresh tokens, hashes, secrets, and connection URLs are not logged.

## Logs and metrics

HTTP middleware emits one compact JSON event with request ID, method, normalized route, status, and duration. Semantic operations record cache read/write, embedding, Pinecone, and graph timings.

`GET /metrics` exposes process-local Prometheus text for HTTP counts/latency sums, semantic operation timing, cache events, rate-limit rejections, and authentication failures. In multi-worker deployment, scrape each worker/process through the deployment platform and aggregate externally; the endpoint is intentionally not a distributed metrics system.

## Configuration policy

Backend configuration is centralized in `backend/config.py`. Browser-visible values are limited to `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_APP_NAME`, and `NEXT_PUBLIC_APP_TAGLINE`. JWT, PostgreSQL, Redis, Pinecone, and TMDB credentials must never use a `NEXT_PUBLIC_` prefix or be passed as frontend build arguments.