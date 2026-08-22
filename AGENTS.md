# Repository Guidelines

## Project Structure & Module Organization

Nebula is a FastAPI and Next.js application. Backend code lives in `backend/`: route handlers are in `api/`, business logic in `services/`, persistence adapters in `repositories/`, and Pydantic/SQLAlchemy definitions in `schemas/` and `models/`. Backend tests belong in `backend/tests/`. The Next.js App Router is under `frontend/app/`; reusable UI, API clients, state, Jest tests, and Playwright flows live in `frontend/components/`, `lib/`, `store/`, `__tests__/`, and `e2e/`. Database migrations are in `alembic/`, operational scripts in `scripts/`, and supporting documentation in `docs/`.

## Build, Test, and Development Commands

- `docker compose up --build`: run the full local stack.
- `uvicorn backend.main:app --reload --port 8000`: run the backend during development.
- `cd frontend && npm run dev`: start the frontend at port 3000.
- `pytest --cov -q`: run backend tests with branch coverage.
- `ruff check backend scripts && black --check backend scripts`: lint and verify Python formatting.
- `cd frontend && npm test -- --coverage --runInBand`: run Jest tests.
- `cd frontend && npm run lint && npm run build`: lint and production-build the frontend.
- `cd frontend && npm run e2e`: run deterministic Playwright journeys.
- `alembic upgrade head && alembic check`: apply migrations and verify model parity.

## Coding Style & Naming Conventions

Use four spaces and Black formatting for Python; add type hints to public boundaries and keep routers thin by delegating to services. Name Python modules and functions `snake_case`, classes `PascalCase`, and tests `test_*.py`. Follow the existing JavaScript style and ESLint configuration: React components use `PascalCase`, hooks begin with `use`, and tests end in `.test.js`. Before frontend changes, read `frontend/AGENTS.md` and the installed Next.js 16 documentation it references.

## Testing Guidelines

Use Pytest for backend unit and integration tests, Jest/React Testing Library for frontend behavior, and Playwright for browser flows. Mark service-backed tests with `db` or `redis`; configure the isolated `NEBULA_TEST_DATABASE_URL` and `NEBULA_TEST_REDIS_URL`. Backend coverage must remain at least 75%. Add the smallest regression test that proves changed behavior.

## Commit & Pull Request Guidelines

Recent commits generally use imperative Conventional Commit prefixes such as `feat:`, `fix:`, `refactor:`, and `docs:`. Keep commits focused. Pull requests should explain behavior and verification, link relevant issues, call out migrations or configuration changes, and include screenshots for visible UI changes. Never commit secrets; copy `.env.example` to `.env` and keep backend credentials out of `NEXT_PUBLIC_*` variables.
