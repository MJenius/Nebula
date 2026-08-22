# Nebula Interview Preparation Guide

This guide is written for someone who built or owns Nebula but is still learning the technologies used in it.

The goal is not to memorize complicated words. The goal is to understand the project well enough that you can explain:

- what problem it solves;
- how one user request moves through the system;
- why each technology was chosen;
- what can fail;
- what the current limitations are;
- what you would improve if real usage required it.

Read this guide in order the first time. After that, use the questions and checklists for revision.

---

# 1. First: make the resume claims accurate

Your current resume bullets are close to the project, but two phrases are not fully supported by repository evidence.

## Claim 1: 10,000+ movies

The ingestion configuration has a default target of 10,000 records. That is not the same as proving that the active Pinecone namespace currently contains more than 10,000 valid movies.

Safe wording:

> Built a semantic movie-discovery platform over a versioned TMDB catalog using 384-dimensional SentenceTransformer embeddings and Pinecone vector search.

Only say “10,000+ movies” if you run the real ingestion pipeline, inspect the active Pinecone namespace, and record a vector count above 10,000.

## Claim 2: background cache writes

The Redis cache write is asynchronous in the Python sense, but the request currently waits for it to finish. It is not launched as a separate background task.

Safe wording:

> Improved repeated-query performance with Redis cache-aside storage, configurable TTLs, and batched embedding ingestion.

Do not say “background cache writes” unless the implementation is changed to schedule them separately.

## Recommended three resume bullets

- Built a full-stack semantic movie-discovery platform over a versioned TMDB catalog using 384-dimensional SentenceTransformer embeddings, Pinecone vector search, metadata filters, and natural-language movie discovery.
- Developed an interactive force-directed discovery graph that builds up to 31-movie neighborhoods, computes cosine-similarity edges, and adds fallback neighbor connections to avoid isolated catalog nodes.
- Engineered an async FastAPI backend with PostgreSQL authentication and social data, Redis cache-aside and rate limiting, resumable batched ingestion, 126 backend tests at 80.73% coverage, 25 Jest tests, 7 Playwright flows, Docker, and GitHub Actions.

## One-line stack for the resume

Next.js, React, FastAPI, PostgreSQL, SQLAlchemy, Alembic, Redis, Pinecone, SentenceTransformers, scikit-learn, JWT, Argon2id, Docker, GitHub Actions, Pytest, Jest, Playwright

---

# 2. The simplest explanation of Nebula

## 30-second answer

Nebula is a movie-discovery application. Instead of searching only by title or exact keywords, a user can type a description such as “a lonely science-fiction movie about memory and grief.” A SentenceTransformer model turns that sentence into a 384-number vector. Pinecone searches for movie vectors that are close to it. The frontend shows the results and lets the user explore similar movies through an interactive graph.

The project also includes accounts, secure login, watchlists, diary entries, follows, friend requests, notifications, Redis caching and rate limiting, PostgreSQL persistence, testing, Docker, and CI.

## The problem

Normal movie search works well when the user knows the title, actor, or exact genre. It is weaker when the user knows only the feeling or idea they want.

Examples:

- “a hopeful film about starting over”;
- “a tense mystery in an isolated place”;
- “something like Interstellar but more philosophical”;
- “a quiet movie about loneliness.”

Nebula solves this by comparing meaning, not only matching words.

## Main use cases

1. A guest searches using a natural-language description.
2. A user browses movies with genre, decade, rating, or year filters.
3. A user opens a movie and explores a graph of similar movies.
4. A guest saves temporary watchlist and diary information locally.
5. A registered user saves watchlist and diary data permanently.
6. A user follows another profile or sends a friend request.
7. A user receives stored notifications.
8. An operator ingests and versions a TMDB movie catalog.
9. An operator checks health, readiness, logs, and metrics.
10. GitHub Actions checks tests and Docker builds before code is merged.

## What Nebula is not

Nebula is not currently:

- a trained recommendation model based on user behavior;
- collaborative filtering;
- a claim of production traffic or real users;
- a proven 10,000+ active catalog unless Pinecone is checked;
- a microservice system;
- a real-time WebSocket notification system;
- a system with measured recommendation accuracy;
- a complete Netflix-scale platform.

A strong interview answer is honest about these limits.

---

# 3. The full architecture

## Simple diagram

~~~text
TMDB
  |
  | offline ingestion
  v
Validate -> Normalize -> Deduplicate -> Batch embed -> Pinecone namespace

Browser
  |
  v
Next.js frontend
  |
  | HTTP requests
  v
FastAPI backend
  |
  +-- PostgreSQL: users, sessions, watchlists, diaries, social data
  |
  +-- Redis: cached search results and rate-limit counters
  |
  +-- SentenceTransformer: converts text into vectors
  |
  +-- Pinecone: searches movie vectors
~~~

## Who owns which data?

### PostgreSQL

PostgreSQL owns important permanent application data:

- users;
- password hashes;
- refresh sessions;
- watchlists;
- diary entries;
- follows;
- friend requests;
- notifications.

If Redis is deleted, this data remains safe.

### Pinecone

Pinecone owns the searchable movie catalog:

- movie vector;
- TMDB movie ID;
- title;
- overview;
- genres;
- date and year;
- rating;
- poster path;
- catalog and model version metadata.

### Redis

Redis owns temporary data:

- cached semantic search results;
- cached similar-movie results;
- cached catalog graph results;
- rate-limit counters.

Redis is not the source of truth. It is allowed to fail without losing permanent user data.

### Browser localStorage

localStorage stores guest-only watchlist, diary, and rating data. After login, guest watchlist data can be imported. Diary import requires user consent.

## Why this is a modular monolith

FastAPI is one backend application and one deployment unit. Inside it, code is separated into modules:

- routers handle HTTP;
- schemas validate request and response shapes;
- services perform business actions;
- repositories talk to databases or external providers;
- models describe PostgreSQL tables.

This gives clean organization without adding network calls and deployment complexity between many small services.

---

# 4. Technology stack explained from the beginning

## Frontend

### Next.js 16

What it is:

A React framework used to build the web interface.

Where Nebula uses it:

- app layout and home page;
- production build;
- client components;
- environment variables;
- standalone Docker output.

What to learn:

- React components;
- props and state;
- useEffect, useMemo, and useState;
- client versus server components;
- Next.js App Router;
- environment variables beginning with NEXT_PUBLIC.

### React

What it is:

A library for building user interfaces from reusable components.

Where Nebula uses it:

Movie cards, graph, modal, header, watchlist panel, diary panel, profile panel, command palette, and search engine drawer.

What to learn:

- component rendering;
- hooks;
- event handling;
- conditional rendering;
- list keys;
- controlled forms;
- effects and dependency arrays.

### TanStack Query

What it is:

A library that manages data fetched from the server.

Where Nebula uses it:

- authenticated watchlist;
- diary;
- relationships;
- notifications;
- refetching and invalidation after mutations.

Important idea:

Server state comes from the backend and can become stale. TanStack Query knows how to fetch, cache, refetch, and invalidate it.

### Zustand

What it is:

A small client-side state store.

Where Nebula uses it:

- current UI view;
- selected movie;
- graph state;
- auth status;
- memory representation of the current user;
- guest localStorage data.

Important distinction:

TanStack Query manages server state. Zustand manages UI, authentication lifecycle, and guest state.

### react-force-graph-2d and d3-force

What they are:

Libraries that display nodes and edges using force-based movement.

Where Nebula uses them:

The movie constellation. Movies are nodes. Similarity relationships are edges.

### Framer Motion

What it is:

An animation library.

Where Nebula uses it:

Panels, modals, page transitions, and visual movement.

---

## Backend

### FastAPI

What it is:

A Python web framework for building APIs.

Why it fits Nebula:

- Python works naturally with SentenceTransformers;
- request validation through Pydantic;
- async endpoints;
- dependency injection;
- automatically generated OpenAPI documentation.

What to learn:

- routes and HTTP methods;
- path, query, body, cookies, and headers;
- dependency injection;
- status codes;
- exception handling;
- application lifespan;
- sync versus async code.

### Pydantic

What it is:

A validation library used by FastAPI.

Where Nebula uses it:

It checks registration, login, diary, watchlist, social, and search inputs and controls public response fields.

Why it matters:

Invalid input is rejected before business logic runs.

### SQLAlchemy 2.x async

What it is:

A Python toolkit for database models and SQL queries.

Where Nebula uses it:

- table models;
- async sessions;
- SELECT, INSERT, UPDATE, and DELETE;
- transactions;
- row locks;
- relationship and count queries.

What to learn:

- model versus table;
- session;
- commit and rollback;
- select and update;
- indexes and constraints;
- with_for_update;
- async engine and connection pool.

### Alembic

What it is:

A database migration tool for SQLAlchemy.

Why it exists:

Changing Python models alone does not change a real database. Alembic records ordered schema changes.

Nebula policy:

Run migrations as a separate deployment step before application workers start.

### PostgreSQL

What it is:

A relational database.

Why Nebula uses it:

User and social data needs transactions, constraints, indexes, row locks, foreign keys, and durable storage.

### Redis

What it is:

A fast in-memory key-value database.

Nebula uses it for:

- cache-aside search results;
- TTL expiration;
- atomic rate-limit counters using Lua.

Redis is optional for readiness because permanent correctness does not depend on it.

---

## Authentication and security

### Argon2id

What it is:

A password-hashing algorithm designed to make password guessing expensive.

Nebula never stores the original password. It stores an encoded Argon2id hash containing its parameters, random salt, and output hash.

### JWT access token

What it is:

A signed short-lived token sent with protected API requests.

Nebula includes:

- user ID;
- issued time;
- expiry time;
- issuer;
- audience;
- unique token ID.

The token is signed, not encrypted. Do not put secrets in JWT claims.

### Opaque refresh token

What it is:

A long random string with no readable information inside it.

Nebula stores only its SHA-256 digest in PostgreSQL and sends the raw value as an HttpOnly cookie.

### HttpOnly cookie

JavaScript cannot read an HttpOnly cookie. This reduces direct refresh-token theft through malicious scripts. It does not make XSS harmless.

---

## AI and search

### TMDB

The Movie Database provides movie source records used by the offline ingestion script.

### SentenceTransformer

A model that converts text into a vector.

Nebula uses all-MiniLM-L6-v2 by default. It produces 384 values.

A vector is simply a list of numbers representing meaning in the model's learned space.

### Embedding

An embedding is the vector produced from text.

Example:

~~~text
"quiet science-fiction movie about grief"
          |
          v
[0.021, -0.104, 0.338, ... 384 values]
~~~

Movies with related meanings should have vectors pointing in similar directions.

### Cosine similarity

Cosine similarity compares the direction of two vectors.

- close to 1 means highly similar;
- close to 0 means weakly related;
- negative means opposite direction in the vector space.

Nebula uses scikit-learn to compute pairwise cosine similarity for graph edges.

### Pinecone

Pinecone is a managed vector database.

It accepts a query vector and returns nearby stored movie vectors. It also supports metadata filters such as genre, rating, and year.

Pinecone uses approximate nearest-neighbor search. It is designed to avoid comparing the query with every vector one by one in application code.

---

## Testing and delivery

### Pytest

Tests backend services, security, repositories, APIs, PostgreSQL, Redis, graph behavior, and ingestion logic.

### Jest and React Testing Library

Test frontend API behavior, auth lifecycle, guest merging, hooks, components, and user interactions.

### Playwright

Runs a real browser and verifies seven frontend flows. Nebula's Playwright tests use a deterministic mocked FastAPI contract. They are not a live browser-to-PostgreSQL test.

### Docker

Packages the frontend and backend with their runtime dependencies.

Both final images run as non-root users.

### Docker Compose

Defines how local or production-style services are configured together.

### GitHub Actions

Runs backend checks, frontend checks, browser tests, Docker builds, and Compose validation on pushes and pull requests to main or dev.

---

# 5. How the project was implemented, in order

This section gives you a believable step-by-step development story.

## Step 1: define the discovery problem

Decision:

Support natural-language movie discovery rather than only exact keyword search.

Result:

The core API needed a text-embedding model and vector search.

Interview sentence:

> I started with the user problem: people often remember a mood or idea, not a title. That made semantic retrieval the central feature.

## Step 2: obtain movie data from TMDB

Implementation:

- call popular, top-rated, now-playing, and upcoming TMDB endpoints;
- fetch configured pages;
- use timeouts;
- retry temporary failures;
- stop at the configured target.

Result:

Raw source movies are available for processing.

Important honesty:

The default target is 10,000. The active catalog count must be measured before claiming 10,000+ indexed movies.

## Step 3: validate and normalize records

Validation rejects:

- missing or invalid ID;
- missing title;
- overview too short for useful embedding;
- invalid release date.

Normalization creates consistent:

- string ID;
- trimmed title and overview;
- sorted genres;
- release date and year;
- language;
- rating and popularity;
- version metadata.

Result:

The same TMDB record creates the same normalized payload.

## Step 4: deduplicate movies

Problem:

One movie may appear in several TMDB lists.

Implementation:

Group records by stable TMDB ID. If duplicates exist, choose the richer record using overview length, rating, and popularity.

Result:

One logical Pinecone vector per TMDB movie ID.

## Step 5: create embeddings in batches

Implementation:

Combine title, genres, and overview into embedding text. Send a list of movies to SentenceTransformer instead of calling it once per movie.

Result:

Fewer model calls and better throughput.

Safety check:

If the model returns a different number of vectors than input movies, the batch is marked as failed instead of silently losing records.

## Step 6: upsert vectors to Pinecone in batches

Implementation:

- stable TMDB ID becomes Pinecone vector ID;
- movie information becomes metadata;
- embeddings are sent in configured batches;
- failed calls use bounded exponential retry.

Result:

Rerunning an upsert replaces the same movie ID instead of creating a duplicate.

## Step 7: add checkpoints and versioned catalogs

Implementation:

Checkpoint stores:

- catalog version;
- model and dimension;
- schema and index;
- stage progress;
- completed IDs;
- counts and failed IDs.

Each catalog version uses a Pinecone namespace.

Result:

A stopped ingestion can resume. A new catalog can be built without destroying the previous catalog. Rollback changes configuration back to the old namespace.

## Step 8: build semantic search endpoints

Request flow:

1. validate query;
2. apply Redis rate limit;
3. normalize query;
4. build versioned cache key;
5. return cached result if present;
6. embed query;
7. query Pinecone;
8. map movie metadata;
9. await Redis cache write;
10. return response.

Result:

Natural-language search and structured filters are available through FastAPI.

## Step 9: build the similarity graph

Implementation:

- get candidate movie IDs and vectors;
- compute an all-pairs cosine-similarity matrix;
- create edges above a threshold;
- always keep central-movie edges in neighborhood mode;
- add strongest-neighbor fallback edges for isolated catalog nodes.

Result:

The frontend receives nodes and links for force-directed exploration.

Limitation:

All-pairs graph work is O(n squared). It is safe only because candidate sets are bounded.

## Step 10: build the frontend

Implementation:

- Next.js and React UI;
- one central API client;
- semantic browser;
- engine search drawer;
- movie detail panel;
- force-directed graph;
- command palette;
- auth modal;
- profile, watchlist, diary, relationships, and notifications.

Result:

Users can move from a sentence to results, then into an interactive movie neighborhood.

## Step 11: add PostgreSQL application data

Tables:

- users;
- refresh sessions;
- watchlists;
- diary entries;
- follows;
- friend requests;
- notifications.

Important constraints:

- case-insensitive unique email and username;
- one watchlist row per user and movie;
- rating between 0.5 and 5;
- no self-follow;
- no self-friend-request;
- one pending friend request per unordered pair.

Result:

Permanent application state has database-level protection against invalid and concurrent writes.

## Step 12: add secure authentication

Registration:

- validate email, username, and password;
- hash password using Argon2id in a worker thread;
- insert user;
- let PostgreSQL enforce final uniqueness.

Login:

- look up email or username;
- verify password;
- create access JWT;
- create refresh session;
- send refresh token as HttpOnly cookie.

Refresh:

- hash incoming token;
- lock its database row;
- create a replacement token;
- revoke old token;
- commit once;
- revoke the family if an already replaced token is reused.

Result:

Short-lived access plus controlled long-lived sessions.

## Step 13: add authorization

Implementation:

The backend gets user ID from the verified access token. It does not trust an owner ID supplied by the client.

Diary, watchlist, and notification queries include the authenticated user ID.

Result:

Knowing another record's UUID does not allow the current user to read or modify it. This protects against IDOR.

## Step 14: add social behavior

Features:

- public profile search;
- follows;
- friend request create, accept, reject, and cancel;
- stored notifications;
- unread counts;
- notification polling every 45 seconds.

Transactions:

Creating a follow or friend request and its notification happens in one transaction.

Result:

The social state and notification cannot be partially committed.

## Step 15: add Redis caching and abuse protection

Caching:

Search results use cache-aside with different TTLs.

Rate limiting:

A Redis Lua script performs increment, first expiry, and TTL reading atomically.

Result:

Repeated searches can avoid model and Pinecone work. Auth, search, and social creation have shared limits.

Failure decision:

Redis fails open. Search remains correct, but performance and abuse protection are temporarily weaker.

## Step 16: add operations features

Implemented:

- X-Request-ID;
- structured JSON request events;
- request counts and timings;
- semantic-stage timings;
- cache and rate-limit metrics;
- safe error envelope;
- liveness;
- readiness.

Result:

An operator can connect a client error to logs and can decide whether an instance should receive traffic.

## Step 17: add tests and CI

Current verified local results:

- 126 backend tests passed;
- 80.73 percent backend coverage;
- 51 PostgreSQL integration tests passed separately;
- 2 Redis integration tests passed separately;
- 25 Jest tests passed;
- 7 Playwright flows passed;
- frontend production build passed;
- both Docker images built;
- dependency audit found zero vulnerabilities.

Result:

The repository has evidence for its engineering claims.

Important honesty:

The GitHub Actions workflow was validated locally, but a hosted GitHub Actions run has not been proven in this workspace.

---

# 6. Main feature explanations

## Semantic browser

The browser sends a text query and optional filters. Pinecone returns at most 200 candidates, and the backend slices that candidate list for pages.

Limitation:

This is not full-catalog cursor pagination. Page 20 cannot search beyond the original bounded candidate set.

## Discovery engine

The engine first returns up to 25 semantically related results. Choosing a result loads up to 31 nearby movies and their graph.

## Force-directed graph

Nodes are movies. Edges are semantic relationships. The browser library decides visual positions using forces, while the backend decides which edges exist.

Do not confuse:

- backend similarity graph: deterministic data;
- frontend force layout: moving visual arrangement.

## Watchlist

Guest watchlist lives in localStorage. Authenticated watchlist lives in PostgreSQL. A database unique constraint makes repeated authenticated adds safe.

## Diary

A diary entry represents a viewing event with date, rating, review, and rewatch flag. A user may have multiple entries for the same movie.

## Profiles

Profiles expose safe public data and diary statistics. There is no private-profile switch in the current implementation.

## Follows

Follows are directed. A can follow B without B following A.

## Friend requests

Friend requests have a state:

~~~text
pending -> accepted
pending -> rejected
pending -> cancelled
~~~

Receiver can accept or reject. Sender can cancel.

## Notifications

Notifications are stored in PostgreSQL and owned by one user. The frontend polls every 45 seconds. It does not use WebSockets or Server-Sent Events.

## Guest migration

After login:

- watchlist merge is attempted automatically;
- failed watchlist imports stay local;
- diary import requires explicit consent;
- declined or failed diary entries stay local.

## Error handling

Public error shape:

~~~json
{
  "error": {
    "code": "RESOURCE_NOT_FOUND",
    "message": "The requested resource was not found.",
    "request_id": "..."
  }
}
~~~

Raw SQL, Pinecone, JWT, or stack-trace details are not sent to users.

## Liveness and readiness

Liveness asks:

> Is the FastAPI process alive?

Readiness asks:

> Can this instance perform its required work?

Required for readiness:

- PostgreSQL;
- loaded embedding model;
- active nonempty Pinecone namespace.

Optional/degraded:

- Redis.

---

# 7. Database design you must understand

## Primary key

A primary key uniquely identifies a row.

Most Nebula tables use UUID primary keys. Follows use a pair of user IDs because that pair is the relationship identity.

## Foreign key

A foreign key ensures a referenced row exists.

Example:

A watchlist user_id must point to a real user.

## Unique constraint

Prevents duplicate values or combinations.

Examples:

- lowercased email;
- lowercased username;
- user plus movie in watchlist;
- pending unordered friend pair.

## Check constraint

Rejects invalid values.

Examples:

- diary rating range;
- no self-follow;
- no self-friend-request;
- valid friend status.

## Index

An index makes selected queries faster and can enforce uniqueness.

Nebula examples:

- user diary ordered by watched date;
- notifications by user and created time;
- unread notification partial index;
- reverse follow lookup;
- refresh token family.

## Partial index

An index that contains only rows matching a condition.

Nebula uses one for unread notifications and one for pending friend requests.

## Transaction

A transaction makes several database operations succeed or fail together.

Example:

Creating a friend request and its notification commits once. If one insert fails, neither should remain.

## Row lock

SELECT FOR UPDATE locks a selected row until the transaction ends.

Nebula uses it to prevent two refresh requests or friend transitions from changing the same state independently.

## Connection pool

Opening a new database connection for every request is expensive. A pool keeps reusable connections.

Nebula configures pool size, overflow, timeout, recycling, and pre-ping.

---

# 8. Authentication flow in detail

## Registration

~~~text
request
 -> Pydantic validation
 -> check existing email/username
 -> Argon2id hash in worker thread
 -> insert user
 -> PostgreSQL uniqueness check
 -> commit
 -> return safe user fields
~~~

Why both pre-check and database constraint?

The pre-check gives a friendly response. Only the database constraint is safe against two concurrent requests.

## Login

~~~text
identifier + password
 -> find user
 -> verify real hash or dummy hash
 -> reject inactive/invalid account
 -> create refresh session
 -> commit
 -> create access JWT
 -> return JWT + refresh cookie
~~~

Why dummy hash?

It makes an unknown username still perform expensive password verification, reducing timing differences used for account discovery.

## Access JWT

Default lifetime: 15 minutes.

Frontend stores it in JavaScript module memory, not localStorage.

Every protected request sends:

~~~text
Authorization: Bearer <access-token>
~~~

Backend verifies signature, algorithm, issuer, audience, expiry, required claims, UUID user ID, and active user.

## Refresh token

Default absolute lifetime: 30 days.

The raw token is random and stored only in the cookie. PostgreSQL stores SHA-256 of it.

Why not Argon2id for the refresh token?

Passwords are weak human inputs and need expensive hashing. A refresh token already has very high random entropy, so SHA-256 is suitable for safe indexed lookup.

## Rotation

Each refresh token is intended for one successful use.

~~~text
token A
 -> lock A
 -> create token B in same family
 -> revoke A
 -> link A to B
 -> commit
 -> return B
~~~

## Replay

If token A is presented again after it created B, Nebula treats it as reuse and revokes the family.

## Concurrent refresh

Two requests with token A wait on the same database row lock.

One rotates successfully. The other then sees that A was replaced and revokes the family. This is conservative but avoids two valid successor sessions.

## Logout

Logout revokes the presented refresh session and clears its cookie.

The current access JWT remains usable until its short expiry. Nebula does not have an access-token denylist.

## XSS and CSRF

XSS means attacker-controlled JavaScript runs in the application.

HttpOnly stops JavaScript from reading the refresh cookie, but an XSS script can still perform actions as the user.

CSRF means another site causes the browser to send an unwanted cookie-authenticated request.

SameSite=Lax reduces this risk for the current same-site setup. A cross-site frontend using SameSite=None would need an explicit CSRF-token or trusted-origin design.

---

# 9. Semantic search and graph algorithms

## Search input

Example:

> “a warm animated film about family and loss”

## Embedding

SentenceTransformer converts the query into 384 numbers.

The ingestion pipeline must use the same model and dimension. Vectors from different models do not share a meaningful coordinate system.

## Cache key

The key includes:

- normalized query;
- filters;
- pagination;
- embedding model;
- dimension;
- Pinecone index;
- catalog version;
- algorithm version;
- graph threshold when relevant.

This prevents results from an old catalog or model being reused after activation.

## Pinecone query

Pinecone receives:

- vector;
- top_k;
- namespace;
- metadata filter;
- whether metadata and vector values are needed.

## Result mapping

Provider matches are converted to the frontend's stable fields, including title, poster, overview, rating, genre, date, score, and rank.

## Graph algorithm

For n candidate movies:

1. collect all n vectors;
2. compute an n by n cosine-similarity matrix;
3. inspect every unique pair;
4. keep edges that pass the relevant threshold;
5. add mode-specific fallback connections.

Time and memory are O(n squared).

Why acceptable now?

The candidate count is bounded. It would not be acceptable for every movie in a huge catalog.

---

# 10. Cache and rate limiting

## Cache-aside

~~~text
request
 -> calculate key
 -> Redis GET
 -> hit: return cached result
 -> miss: compute result
 -> Redis SET with TTL
 -> return result
~~~

Current cache writes are awaited. They are not separate background tasks.

## TTL

TTL means time to live.

Defaults:

- search: 900 seconds;
- similar movies: 3600 seconds;
- catalog: 21600 seconds.

## Fixed-window rate limiter

A counter represents one identity and one time window.

Example:

30 semantic requests per 60 seconds.

Lua performs:

1. increment count;
2. set expiry on the first request;
3. return remaining TTL.

Why Lua?

Those commands execute atomically in Redis. Separate network commands could race.

## Fail-open decision

If Redis is down:

- cached results are unavailable;
- writes are skipped;
- rate limiting is skipped;
- the main request can continue.

Benefit:

Availability.

Cost:

Higher model/Pinecone load and temporarily weaker abuse protection.

---

# 11. Ingestion, versioning, activation, and rollback

## Initial catalog build

1. choose catalog version;
2. configure model, dimension, index, and batch sizes;
3. fetch TMDB;
4. validate;
5. normalize;
6. deduplicate;
7. batch embed;
8. batch upsert;
9. save checkpoints;
10. write failure and quality reports;
11. verify index dimension and namespace vector count;
12. run sample semantic searches.

## Resume after failure

Run with the same version settings and checkpoint.

The command rejects a checkpoint if model, dimension, schema, catalog, or index differs.

Source pages may be fetched again. Completed vector IDs are skipped.

## Build a new model/catalog version

~~~text
active namespace: catalog-v1
candidate namespace: catalog-v2
~~~

Build and validate v2 without deleting v1.

## Activate

Deploy the backend with:

- CATALOG_VERSION for v2;
- matching EMBEDDING_MODEL_NAME;
- matching EMBEDDING_DIMENSION.

No source-code rewrite is required.

## Rollback

Restore v1 configuration and redeploy.

No re-embedding is required because v1 namespace still exists.

## Why cache does not mix versions

Catalog, model, dimension, index, and algorithm participate in Redis cache keys. Version changes produce different keys.

---

# 12. Testing strategy

## Unit tests

Small logic tests without live external services.

Examples:

- JWT claims;
- password verification;
- graph thresholds;
- metadata filters;
- cache keys;
- retries;
- normalization;
- checkpoint compatibility.

## PostgreSQL integration tests

Use real PostgreSQL because SQLite does not behave the same for:

- PostgreSQL UUID and JSONB;
- partial/expression indexes;
- SELECT FOR UPDATE;
- concurrent uniqueness;
- cascades;
- transaction behavior.

## Redis integration tests

Use real Redis to verify TTL and Lua atomicity.

## Fakes

SentenceTransformer, Pinecone, and TMDB are faked in ordinary tests. CI does not need production credentials or a model download.

## Frontend tests

Jest and React Testing Library cover:

- API client;
- coordinated refresh;
- auth status;
- server-state hooks;
- guest migration;
- domain API calls;
- selected components.

## Playwright

Seven flows:

1. register/login/restore/logout;
2. guest semantic discovery;
3. persistent watchlist after reload;
4. diary create/update/delete;
5. follow and friend request;
6. notification after refetch;
7. expired access token, one refresh, one retry.

Limitation:

The API is contract-mocked. This is browser E2E behavior, not a live PostgreSQL full-stack test.

---

# 13. CI/CD and Docker

## GitHub Actions flow

~~~text
push or pull request
  |
  +-- backend job
  |     PostgreSQL + Redis
  |     Ruff + Black + compile
  |     Alembic migration
  |     Pytest + coverage
  |     Alembic drift check
  |
  +-- frontend job
  |     npm ci
  |     dependency audit
  |     ESLint
  |     Jest coverage
  |     production build
  |
  +-- Playwright job
  |     install Chromium
  |     run seven flows
  |
  +-- Docker job after all pass
        build backend
        build frontend
        validate Compose
~~~

## Why npm ci?

It installs exactly the package-lock file into a clean dependency directory. This is more repeatable than changing dependency resolution during CI.

## Docker backend

- Python 3.12 slim base;
- install requirements before source for caching;
- non-root appuser;
- liveness health check;
- starts Uvicorn.

Important limitation:

The image is about 3.67 GB because the ML stack brings TensorFlow, PyTorch, and related binaries.

## Docker frontend

- multi-stage build;
- build with Node;
- copy standalone Next.js output;
- non-root nextjs user;
- about 72 MB in the verified build.

## Migration policy

A separate one-shot migrate service runs Alembic before workers.

Why not migrate in every worker?

Several workers could race or start against different schema states.

---

# 14. Observability and failure handling

## Request ID

Every request receives a bounded X-Request-ID from the client or a generated UUID.

The response and logs include the same ID.

Use:

A user reports an error and gives the request ID. You search logs for that ID.

## Structured logs

Request event includes:

- method;
- normalized route;
- status;
- duration;
- request ID.

Bodies, passwords, tokens, hashes, and credentials are not logged.

## Metrics

Current metrics include:

- HTTP request count;
- HTTP duration sum;
- semantic operation count and time;
- cache hit/miss events;
- rate-limit rejections;
- authentication failures.

They are stored per Python process. Multiple workers need external scraping and aggregation.

## Failure behavior table

| Failure | What happens |
| --- | --- |
| Redis down | Cache becomes misses, writes skip, limiter fails open, readiness may still pass |
| PostgreSQL down | Auth and user/social data fail, readiness returns 503 |
| Pinecone down | Search returns safe 503, readiness fails |
| Model fails to load | Search service is unavailable, readiness fails |
| Invalid JWT | Protected endpoint returns 401 |
| Expired JWT | Frontend tries one coordinated refresh and retries once |
| Reused refresh token | Session family is revoked |
| Same cold query arrives many times | Duplicate computation can happen |
| Ingestion batch fails | Retry, record failure, preserve checkpoint |
| Unknown server bug | Log stack internally, return safe generic error |

---

# 15. System-design questions and simple answers

## Product and architecture

### 1. Explain Nebula in one minute.

Nebula is a semantic movie-discovery application. Next.js sends a natural-language query to FastAPI. SentenceTransformer converts it into a 384-dimensional vector, Pinecone finds nearby movie vectors, and the frontend shows the results and a similarity graph. PostgreSQL stores permanent user and social data. Redis stores temporary search caches and shared rate-limit counters.

### 2. Why not just use SQL LIKE?

LIKE finds exact text patterns. It cannot reliably connect different words with similar meaning. Semantic embeddings are better for mood and theme. SQL remains appropriate for username prefix search and permanent relational data.

### 3. Why FastAPI?

Python fits the ML library, FastAPI supports async APIs and Pydantic validation, and it gives a simple dependency and lifespan model.

### 4. Why a monolith instead of microservices?

The current team and scale do not require independently deployed services. One backend is easier to test, deploy, and transact across. I would split a workload only after measured scaling, ownership, or failure-isolation needs.

### 5. Which component is the source of truth?

PostgreSQL for user data, Pinecone for the movie vector catalog, Redis only for temporary cache and counters.

## Vector search

### 6. What is an embedding?

A list of numbers learned by a model to represent the meaning of text.

### 7. Why 384 dimensions?

The chosen all-MiniLM-L6-v2 model outputs 384 values. It offers a useful size and quality tradeoff, but Nebula does not claim it is universally optimal.

### 8. What is cosine similarity?

It compares vector direction. Similar text should point in similar directions.

### 9. Why Pinecone?

It provides managed vector indexing, nearest-neighbor search, metadata filters, and namespaces.

### 10. Why not pgvector?

pgvector could reduce the number of external systems. Pinecone was chosen for managed vector retrieval and namespace versioning. The downside is extra provider cost and split data ownership.

### 11. Is search exact?

Pinecone uses approximate nearest-neighbor indexing. It trades exact exhaustive comparison for efficient retrieval.

### 12. How would you measure search quality?

Create a judged test set of queries and relevant movies, then measure precision at k, recall at k, or NDCG and compare models. Nebula currently has functional checks, not a measured relevance benchmark.

### 13. Why must query and movie embeddings use the same model?

Different models create different vector spaces. Their numbers are not directly comparable.

### 14. What happens when the model changes?

Build a new versioned Pinecone namespace with the new model and dimension, validate it, change active configuration, and keep the old namespace for rollback.

## Graph

### 15. Is this a recommendation graph?

It is more accurate to call it a semantic discovery graph. It uses movie-content similarity, not personalized user behavior.

### 16. What are nodes and edges?

Movies are nodes. Edges connect semantically similar movie vectors.

### 17. Why fallback edges?

Thresholds can leave some nodes isolated. The catalog graph adds the strongest available neighbor so the visualization stays explorable.

### 18. What is the graph complexity?

O(n squared) because it compares every candidate pair.

### 19. How would you scale the graph?

Keep a small candidate set or ask Pinecone for a few neighbors per movie and build a sparse k-nearest-neighbor graph instead of all pairs.

## Redis and performance

### 20. What does Redis cache?

Only deterministic semantic, similar-movie, and catalog responses. It does not cache private user data.

### 21. How do you invalidate cache?

Output-affecting versions are part of the key. Old entries expire through TTL. This avoids deleting every old key during catalog activation.

### 22. Are cache writes in the background?

No. They are async Redis calls, but the request awaits them.

### 23. What is cache-aside?

The application checks cache first, computes on miss, then stores the result.

### 24. What is a cache stampede?

Many identical cold requests miss together and perform the same expensive work. Nebula currently allows this. I would add a bounded distributed single-flight lock only if metrics show it is important.

### 25. Why is Redis allowed to fail?

It is not permanent storage. Failing open preserves availability, but increases compute and removes rate limits temporarily.

### 26. How does the rate limiter work?

A fixed-window Redis counter. Lua atomically increments it, sets first expiry, and reads the TTL.

### 27. What is the fixed-window weakness?

A client can burst near the end of one window and the start of the next.

## PostgreSQL

### 28. Why PostgreSQL?

Transactions, constraints, indexes, foreign keys, row locks, JSONB, and reliable concurrent writes.

### 29. Why test with PostgreSQL instead of SQLite?

The project relies on PostgreSQL-specific behavior that SQLite cannot reproduce accurately.

### 30. What prevents duplicate users?

Case-insensitive unique indexes on lowercased email and username.

### 31. What prevents duplicate pending friend requests?

A partial unique index over the unordered pair of user IDs while status is pending.

### 32. How do you prevent IDOR?

Queries include both resource ID and authenticated owner ID. Another user's resource appears not found.

### 33. Where are commits made?

Services own transaction boundaries. Repositories execute queries but do not decide when the business action commits.

### 34. What is SELECT FOR UPDATE used for?

It serializes refresh-token rotation and friend-request transitions for the same row.

### 35. How would you support 100 million diary records?

First inspect queries and indexes, move offset pages to cursor pagination, consider read replicas for read traffic, and partition by time or user only when measured database maintenance or query limits justify it.

## Authentication

### 36. Why Argon2id?

It is memory-hard and expensive for password guessing.

### 37. What is a salt?

A random value used per password so equal passwords do not produce equal hashes. It is stored with the hash and is not secret.

### 38. Why JWT access plus opaque refresh?

The short JWT supports stateless protected requests. The opaque refresh session supports server-side revocation, rotation, and replay detection.

### 39. Is JWT encrypted?

No. It is signed. Anyone holding it can decode the claims, so claims must not contain secrets.

### 40. Where is the access token stored?

Only in frontend module memory.

### 41. Why HttpOnly refresh cookie?

Frontend JavaScript cannot directly read the refresh token.

### 42. Can logout immediately invalidate the access JWT?

No. It remains valid until its short expiry because there is no access-token denylist.

### 43. What happens if a refresh token is stolen?

If both attacker and user present copies, reuse of the replaced token revokes the family. The user must log in again.

### 44. What happens with simultaneous frontend 401 responses?

They share one refresh promise. Exactly one refresh is sent, and each original request retries at most once.

### 45. Does HttpOnly solve XSS?

No. It prevents reading the cookie, but malicious same-origin JavaScript can still perform actions.

### 46. What about CSRF?

SameSite=Lax reduces it for the current setup. A cross-site cookie setup would need explicit CSRF protection.

## Frontend

### 47. Why TanStack Query and Zustand?

TanStack Query manages server data and refetching. Zustand manages UI, auth lifecycle, and guest state.

### 48. Why not store authenticated watchlist in Zustand?

That would duplicate server state and create synchronization problems. TanStack Query already manages it.

### 49. How are notifications delivered?

Polling every 45 seconds and on focus, not WebSockets.

### 50. Why polling?

It is simpler and reliable at current requirements. WebSockets or SSE would be justified if measured latency or request volume made polling unsuitable.

## Ingestion

### 51. Why batch embeddings?

One model call for a list uses resources more efficiently than one call per movie.

### 52. Why stable TMDB IDs?

Repeated Pinecone upserts replace the same logical movie, making retries idempotent.

### 53. What is a checkpoint?

A saved progress file containing compatible version details, counts, completed IDs, and failures.

### 54. How does resume work?

Validate checkpoint compatibility, fetch source data, skip completed IDs, and continue pending batches.

### 55. What is exponential backoff?

Wait longer after each temporary failure, such as base delay, two times base, four times base.

### 56. How do you roll back a bad catalog?

Restore the previous catalog version, model, and dimension configuration and redeploy. The old namespace still exists.

## Testing and CI

### 57. What is a unit test?

A small isolated logic test, usually using fakes.

### 58. What is an integration test?

A test using a real boundary such as PostgreSQL or Redis.

### 59. What does Playwright prove?

Browser behavior and frontend/backend contract expectations. It does not prove live PostgreSQL or Pinecone integration.

### 60. Why not 100 percent coverage?

Coverage only proves lines ran. Important assertions and realistic boundary tests matter more.

### 61. What happens on a pull request?

Backend, frontend, browser, dependency, migration, Docker, and Compose checks run according to the workflow.

### 62. Has remote GitHub CI definitely passed?

Not proven by local validation. Say the workflow and its commands were validated locally unless you have a real hosted run.

## Reliability and scale

### 63. Liveness versus readiness?

Liveness asks whether the process is alive. Readiness asks whether it can serve required work.

### 64. Why is PostgreSQL required for readiness?

It owns permanent account and social responsibilities.

### 65. Why is Pinecone required?

Semantic discovery is a core responsibility and the active namespace must be available.

### 66. Why is Redis not required?

Its loss changes performance and protection, not permanent correctness.

### 67. How would you scale to one million users?

Start with multiple stateless FastAPI and Next.js replicas behind a load balancer, shared managed PostgreSQL, Redis, and Pinecone, tuned pools, and external metrics. Do not jump directly to microservices.

### 68. When would you add background workers?

When ingestion or another task needs scheduling, durable retry ownership, survives an operator disconnect, or must scale separately from HTTP.

### 69. When would you add Redis Cluster?

Only after one managed Redis deployment reaches measured memory, throughput, or availability limits.

### 70. When would microservices become reasonable?

When a domain has clearly different scaling, team ownership, release timing, or failure-isolation needs.

---

# 16. Questions where you must be especially honest

## “How many movies are actually indexed?”

Good answer:

> The pipeline's default target is 10,000, but the repository alone does not prove the active namespace count. I would check Pinecone index statistics before giving an exact number.

## “How much faster did Redis make it?”

Good answer:

> I instrumented cache hits and semantic-stage timing, but I have not recorded a controlled before-and-after latency benchmark, so I do not claim a percentage improvement.

## “What is recommendation accuracy?”

Good answer:

> It is semantic retrieval rather than a trained personalized recommender. I have functional and smoke validation, but no labelled relevance benchmark yet.

## “How many users does it support?”

Good answer:

> I did not run a production load test, so I do not invent a user count. I can explain current bottlenecks and how I would measure and scale them.

## “Did GitHub Actions pass?”

Good answer:

> The workflow syntax and every local constituent command were validated. I would show the hosted Actions run before claiming remote CI success.

## “Did you write every line yourself?”

Good answer:

> I used AI-assisted development, but I verified the architecture, tests, database behavior, security flows, Docker builds, and documentation. I can trace the important flows and explain the tradeoffs.

Only use that answer after you can actually complete the study checklist.

---

# 17. Practical learning plan

## Week 1: understand the core request flow

### Day 1: HTTP and FastAPI

Learn:

- GET, POST, PATCH, DELETE;
- status codes;
- headers, cookies, JSON;
- route, schema, service, repository.

Exercise:

Trace POST /engine/search from frontend call to SearchService and PineconeRepository.

### Day 2: embeddings and Pinecone

Learn:

- vector;
- embedding;
- dimension;
- cosine similarity;
- top-k;
- metadata filter;
- approximate nearest neighbor.

Exercise:

Explain why “sad robot movie” can match a movie without those exact words.

### Day 3: graph

Learn:

- nodes and edges;
- adjacency;
- similarity threshold;
- all-pairs complexity;
- force layout versus backend edge selection.

Exercise:

For four imaginary movies, list all six unique pairs.

### Day 4: Redis

Learn:

- key-value;
- GET and SET;
- TTL;
- cache-aside;
- hit and miss;
- fixed window;
- atomic operation;
- fail-open.

Exercise:

Draw one cache hit and one cache miss.

### Day 5: PostgreSQL basics

Learn:

- table and row;
- primary and foreign key;
- unique/check constraint;
- index;
- transaction;
- commit and rollback.

Exercise:

Explain every Nebula table in one sentence.

### Day 6: SQLAlchemy and Alembic

Learn:

- model;
- session;
- select;
- async engine;
- connection pool;
- migration.

Exercise:

Trace add-watchlist from API to unique constraint.

### Day 7: review

Without notes, explain the search flow and one PostgreSQL mutation.

## Week 2: security and frontend

### Day 8: password security

Learn Argon2id, salt, hashing versus encryption, and dummy hash verification.

### Day 9: JWT

Learn signature, claims, expiry, issuer, audience, and why JWT is not encrypted.

### Day 10: refresh sessions

Learn opaque tokens, SHA-256 digest, rotation, token family, reuse, and SELECT FOR UPDATE.

### Day 11: browser security

Learn HttpOnly, Secure, SameSite, XSS, CSRF, CORS, and access-token memory storage.

### Day 12: React and Next.js

Learn component, props, state, hooks, client component, App Router, and event handling.

### Day 13: TanStack Query and Zustand

Explain why authenticated collections are server state and guest data is client state.

### Day 14: review

Explain login, refresh, logout, simultaneous 401s, and guest migration without notes.

## Week 3: reliability and interviews

### Day 15: ingestion

Trace fetch to quality report. Explain batching, idempotency, checkpoint, namespace, activation, and rollback.

### Day 16: testing

Learn unit versus integration versus E2E, fakes, real PostgreSQL/Redis, and coverage limitations.

### Day 17: Docker and CI

Learn image, container, layer cache, multi-stage build, non-root user, Compose, and GitHub Actions jobs.

### Day 18: operations

Learn request ID, structured logging, metrics, liveness, readiness, and safe error handling.

### Day 19: failures

Practice all ten failure scenarios from this guide.

### Day 20: scale

Practice how to scale API replicas, PostgreSQL reads, pagination, Redis, graph construction, and ingestion without immediately saying microservices.

### Day 21: mock interview

Record yourself answering:

1. Explain Nebula in one minute.
2. Trace semantic search.
3. Explain refresh rotation.
4. Explain one database constraint.
5. Explain Redis failure.
6. Explain graph complexity.
7. Explain catalog rollback.
8. State three honest limitations.

Watch the recording. Remove words you cannot define.

---

# 18. Code-reading checklist

## Must understand deeply

- [ ] backend/main.py: app startup, middleware, and dependencies
- [ ] backend/services/search.py: cache, embedding, Pinecone, result mapping
- [ ] backend/services/graph.py: thresholds and pairwise edges
- [ ] backend/security.py: Argon2id and JWT
- [ ] backend/services/auth.py: login, refresh, replay, logout
- [ ] backend/repositories/auth.py: SELECT FOR UPDATE and revocation
- [ ] backend/models: all PostgreSQL tables and constraints
- [ ] backend/repositories/cache.py: key design, TTL, Lua limiter
- [ ] scripts/ingestion.py: pure ingestion stages
- [ ] scripts/bulk_ingest.py: real command flow
- [ ] frontend/lib/api/client.js: bearer token and coordinated refresh
- [ ] frontend/lib/api/hooks.js: TanStack Query server state
- [ ] frontend/store/useAppStore.js: Zustand and guest state
- [ ] .github/workflows/ci.yml: every job
- [ ] docker-compose.yml and both Dockerfiles
- [ ] architecture.md

## Should understand

- [ ] Pydantic schemas
- [ ] social service state transitions
- [ ] owner-scoped repository queries
- [ ] notification polling
- [ ] Alembic revisions
- [ ] coverage configuration
- [ ] health and metrics endpoints

## Nice to learn later

- [ ] precision at k, recall at k, and NDCG
- [ ] cursor pagination
- [ ] PostgreSQL EXPLAIN ANALYZE
- [ ] read replicas
- [ ] table partitioning
- [ ] Redis Cluster
- [ ] sparse k-nearest-neighbor graphs
- [ ] trusted reverse proxies
- [ ] model-serving infrastructure

---

# 19. A 15-minute interview structure

## Minute 0 to 1: problem and result

Explain semantic movie discovery and the interactive graph.

## Minute 1 to 3: architecture

Explain Next.js, FastAPI, SentenceTransformer, Pinecone, PostgreSQL, and Redis.

## Minute 3 to 6: search flow

Trace query, rate limiter, cache, embedding, Pinecone, graph, cache write, and frontend.

## Minute 6 to 9: backend engineering

Explain PostgreSQL constraints, transactions, async sessions, and authorization.

## Minute 9 to 11: security

Explain Argon2id, JWT, refresh rotation, row lock, HttpOnly, replay, and limitations.

## Minute 11 to 13: ingestion and reliability

Explain batching, retries, checkpoint, namespace activation, rollback, and cache versions.

## Minute 13 to 14: testing and CI

Give exact verified counts and explain real PostgreSQL/Redis versus mocked external AI services.

## Minute 14 to 15: tradeoffs

State:

- bounded top-200 browse pagination;
- O(n squared) graph;
- Redis fail-open;
- polling notifications;
- no measured relevance or production load;
- large backend ML image.

End with what you would measure before scaling.

---

# 20. Final preparation advice

1. Do not memorize answers word for word. Understand the request flows.
2. Never use a term you cannot define simply.
3. Draw the architecture from memory on paper.
4. Trace one file path for every resume bullet.
5. Know exact verified numbers, but do not use numbers you have not measured.
6. Prepare one failure story: Redis down, refresh replay, or failed ingestion.
7. Prepare one tradeoff story: Pinecone versus pgvector, polling versus SSE, or JWT versus sessions.
8. Prepare one bug story: the ingestion model returned the wrong vector count and the pipeline was changed to fail explicitly instead of silently dropping records.
9. Prepare one testing story: why SQLite and mocked Redis were not enough for important integration behavior.
10. Be ready to say “I have not measured that yet; here is how I would measure it.”
11. Run the project and practice a two-minute demo before the interview.
12. Open the code while studying. Reading only this document is not enough.
13. Use the existing detailed guide at docs/interview-guide.md after this beginner guide becomes comfortable.
14. Use architecture.md as the final source of truth if another document disagrees.
15. Before submitting the resume, verify the active Pinecone vector count if you want to restore the 10,000+ claim.

---

# 21. Final self-test

You are ready to defend Nebula only when you can answer all of these without notes:

- [ ] What user problem does Nebula solve?
- [ ] How does an embedding differ from a keyword?
- [ ] Why are vectors 384-dimensional?
- [ ] How does Pinecone find movies?
- [ ] How are graph edges created?
- [ ] Why is graph work O(n squared)?
- [ ] What happens on a Redis cache hit?
- [ ] What happens when Redis is down?
- [ ] What makes the limiter atomic?
- [ ] Which data belongs in PostgreSQL?
- [ ] How does the database prevent duplicate pending friend requests?
- [ ] How does owner scoping prevent IDOR?
- [ ] Why use Argon2id?
- [ ] What is inside the JWT?
- [ ] Why is the refresh token opaque and hashed?
- [ ] What does SELECT FOR UPDATE protect?
- [ ] What happens during refresh-token replay?
- [ ] What does HttpOnly protect and not protect?
- [ ] How do catalog versions support rollback?
- [ ] Why do cache keys include model and catalog versions?
- [ ] What does each testing level prove?
- [ ] What does Playwright not prove?
- [ ] What happens on a pull request?
- [ ] Why are migrations separate from workers?
- [ ] Liveness versus readiness?
- [ ] What are the project's five biggest limitations?
- [ ] How would you measure search quality?
- [ ] How would you scale without immediately using microservices?
- [ ] Which two original resume claims needed correction?
- [ ] Can you explain every technology in the stack in one sentence?

If any answer is unclear, return to the matching section and then inspect the linked project file.
