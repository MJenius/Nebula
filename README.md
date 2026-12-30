# Nebula

### **The Semantic Cinema Engine.**
> "Describe the vibe. Discover the film."

Nebula is a full-stack movie discovery platform that moves beyond keyword matching. It uses **384-dimensional SentenceTransformer embeddings** and **Pinecone vector search** to understand themes, moods, and narrative similarity across a versioned TMDB catalog.

---

## Screenshots

<p align="center">
  <img src="https://github.com/user-attachments/assets/17b3b261-85f6-44fb-9eb8-3ba334a74f86" alt="Nebula Hero" width="100%">
</p>

<p align="center">
  <img src="https://github.com/user-attachments/assets/82a95aa9-921c-49c7-a7cf-a619dafc2c20" alt="The Nebula Graph" width="49%">
  <img src="https://github.com/user-attachments/assets/a8bf8de3-2f0f-4fde-80b0-c9db49ae71a0" alt="Semantic Browser" width="49%">
</p>
<p align="center"><em>2D Constellation Graph (Left) | Semantic Browser (Right)</em></p>

---

## Core Features

### 1. The Launch Engine

A **Connected Papers-style** 2D constellation graph for nonlinear movie discovery.

- **Semantic Discovery**: Describe a vibe such as *"Interstellar, but more philosophical"* to retrieve thematically related films.
- **Dynamic Neighborhoods**: Build 30+ movie neighborhoods on demand from Pinecone nearest-neighbor results.
- **Similarity Graphs**: Compute pairwise cosine-similarity edges with nearest-neighbor fallback logic to keep graphs connected.
- **Interactive Exploration**: Click any node to rebuild the graph around that movie, or hover to inspect details without leaving the constellation.
- **Force-Directed Physics**: Explore poster nodes that attract, repel, zoom, and recenter in real time.

### 2. Semantic Browser

A responsive catalog for structured and natural-language discovery.

- **Semantic Search**: Search by title, mood, theme, or narrative description.
- **Advanced Filters**: Filter by genre, decade, rating, and release year; sort loaded results by popularity, rating, or date.
- **High-Volume Rendering**: Infinite loading, query caching, and virtualized grids keep large result sets responsive.
- **Interactive Posters**: 3D tilt, glare, ratings, watchlist actions, and direct graph navigation.
- **Command Palette**: Quickly search the catalog and launch a selected movie into the discovery engine.

### 3. Accounts and Social Discovery

- **Secure Authentication**: Backend-owned registration and login with Argon2id password hashing, short-lived JWT access tokens, and rotating HttpOnly refresh cookies.
- **Session Security**: Refresh-token family tracking, reuse detection, logout, and logout-all support.
- **Profiles and Activity**: Persist profiles, watchlists, diary entries, ratings, reviews, and rewatches in PostgreSQL.
- **Guest Migration**: Merge guest watchlists after login and explicitly import guest diary history.
- **Social Features**: Search users, follow profiles, manage friend requests, browse public diaries, and receive persisted notifications.

### 4. Search Infrastructure

- **Redis Caching**: Versioned caches cover browse, semantic search, catalog, and similar-movie queries with configurable TTLs and graceful degradation.
- **Operational Readiness**: Request IDs, safe error envelopes, structured request logs, Prometheus-format metrics, and separate live/ready probes support diagnosis and deployment.
- **Abuse Protection**: Redis-backed scoped limits protect semantic search, authentication, and social-write routes.
- **Async Execution**: FastAPI offloads embedding, Pinecone, and graph computation so blocking workloads do not stall the event loop.
- **Layered Backend**: API routers delegate to services and repositories; resources are managed through FastAPI lifespan.

---

## Tech Stack

- **Frontend**: `Next.js 16`, `React`, `TanStack Query`, `Zustand`, `Framer Motion`, `react-force-graph-2d`.
- **Backend**: `FastAPI`, `Pydantic`, async service/repository architecture.
- **AI/ML/Vector**: `SentenceTransformers`, `scikit-learn`, `Pinecone`.
- **Data**: `PostgreSQL`, `SQLAlchemy 2.0`, `Alembic`, `Redis`.
- **Security**: `JWT`, `Argon2id`, rotating refresh sessions, HttpOnly cookies.
- **Testing**: `Pytest`, `Jest`, React Testing Library, `Playwright`.
- **DevOps**: `Docker`, `Docker Compose`, `GitHub Actions`.
- **Data Source**: [The Movie Database (TMDB)](https://www.themoviedb.org/).

---

## Architecture

```text
Next.js
   |
Central API Client
   |
FastAPI Routers
   |
Services
   +-- Authentication / Application / Social
   +-- Search / Embedding / Graph
   |
Repositories
   +-- PostgreSQL
   +-- Redis
   +-- Pinecone
```

FastAPI is the single backend boundary for authentication, account data, social features, and semantic discovery. PostgreSQL stores durable user and social data, Pinecone stores searchable movie vectors and metadata, Redis stores disposable cache entries and rate-limit counters, and browser storage is used only for guest data.

The frontend uses one API client. TanStack Query owns server state, while Zustand owns UI, graph selections, authentication lifecycle, and guest-only state.

See [architecture.md](architecture.md) for the detailed system assessment and the API documents in [`docs/`](docs/).

---

## Getting Started

### Prerequisites

- **Node.js**: `v20.19.0` or higher
- **Python**: `3.12` or higher
- **Docker**: Required for the local PostgreSQL and Redis workflow
- **Pinecone API key**: Vector search
- **TMDB API key**: Catalog ingestion
- **JWT secret**: At least 32 random characters

### 1. Environment Configuration

```bash
git clone https://github.com/rajeev8008/Nebula.git
cd Nebula
cp .env.example .env
```

Configure `PINECONE_API_KEY`, `PINECONE_INDEX_NAME`, `DATABASE_URL`, `REDIS_URL`, `JWT_SECRET`, and `TMDB_API_KEY`. The frontend only needs `NEXT_PUBLIC_API_URL`; backend secrets must never use a `NEXT_PUBLIC_` prefix.

---

### 2. How to Run

#### Option A: Docker Compose

```bash
docker compose up --build
```

- **Frontend**: [http://localhost:3000](http://localhost:3000)
- **Backend API**: [http://localhost:8000](http://localhost:8000)
- **API Docs**: [http://localhost:8000/docs](http://localhost:8000/docs)

#### Option B: Manual Development

Start PostgreSQL and Redis, then apply migrations:

```bash
docker compose -f docker-compose.dev.yml up -d postgres redis
alembic upgrade head
```

Install and run the backend:

```bash
python -m venv .venv
# Windows: .\.venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r backend/requirements.txt
uvicorn backend.main:app --reload --port 8000
```

Install and run the frontend in a second terminal:

```bash
cd frontend
npm ci
npm run dev
```

---

### 3. Data Ingestion

The resumable bulk pipeline validates and deduplicates TMDB movies, generates configurable embedding batches, and writes bounded Pinecone batches into a versioned catalog namespace.

```bash
python scripts/bulk_ingest.py
```

Use `python scripts/check_pinecone.py` for a credentialed live smoke check. See [`docs/ingestion.md`](docs/ingestion.md) for checkpoint resume, candidate activation, and rollback.

---

## Verification

```bash
pytest
ruff check backend scripts
black --check backend scripts
python -m compileall backend scripts
alembic check

cd frontend
npm test -- --runInBand
npm run lint
npm run build
npm run e2e
```

GitHub Actions runs backend linting/tests, frontend linting/tests, and Docker image-build verification for pushes and pull requests to `main`.

---


### Incremental TypeScript and live authentication coverage

The central HTTP client, endpoint wrappers and backend-aligned API contracts use strict TypeScript.
Run `npm run typecheck` inside `frontend/`; the existing React components and stores remain JavaScript pending migration. The API CI gate is deliberately scoped to this migrated boundary. Non-authentication response shapes are compile-time contracts, while access-token responses are checked at runtime.

The deterministic Playwright suite is complemented by an opt-in live browser authentication test in `frontend/e2e/live-auth.spec.js`. It registers and signs in a real test account, writes a watchlist fixture to PostgreSQL, restores the browser session after reload, and invalidates refresh on logout. CI uses a disposable PostgreSQL database, real FastAPI, and `TESTING=true` (skips embedding, Pinecone, and Redis providers). This verifies local auth/persistence, not external semantic discovery or production deployment.
## Project Structure

```text
Nebula/
|-- backend/
|   |-- main.py          # App factory and lifespan
|   |-- config.py        # Environment-backed settings
|   |-- security.py      # Password and JWT security
|   |-- api/             # Search, auth, application, and social routers
|   |-- services/        # Use-case orchestration and graph/embedding logic
|   |-- repositories/    # PostgreSQL, Redis, and Pinecone access
|   |-- models/          # SQLAlchemy persistence models
|   |-- schemas/         # Pydantic request/response contracts
|   `-- tests/           # Unit, security, and integration tests
|-- frontend/
|   |-- app/             # Next.js App Router
|   |-- components/      # Catalog, graph, auth, and social UI
|   |-- lib/api/         # Central API client and domain modules
|   |-- store/           # Zustand UI and guest state
|   |-- __tests__/       # Jest/RTL tests
|   `-- e2e/             # Playwright journeys
|-- alembic/             # Versioned PostgreSQL migrations
|-- docs/                # Architecture and API documentation
|-- scripts/             # TMDB/Pinecone ingestion and utilities
|-- docker-compose.yml
`-- docker-compose.dev.yml
```

---

## API Documentation

- [Authentication](docs/authentication.md)
- [Database](docs/database.md)
- [Profiles, watchlists, and diary](docs/application-data-api.md)
- [Social relationships and notifications](docs/social-api.md)
- [Caching, rate limiting, and Redis failure behavior](docs/caching-and-rate-limiting.md)
- [Testing and coverage](docs/testing.md)
- [Interview and knowledge guide](docs/interview-guide.md)
- [Beginner-friendly interview preparation guide](docs/interview2.md)
- [Operations and deployment](docs/operations.md)
- [Ingestion, catalog activation, and rollback](docs/ingestion.md)
- [Interactive OpenAPI documentation](http://localhost:8000/docs) while the backend is running

---

## License

MIT License. Created by Rajeev K.
