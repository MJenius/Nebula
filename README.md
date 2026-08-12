#  Nebula

### **The Semantic Cinema Engine.**
> "Describe the vibe. Discover the film."

Nebula is a movie discovery platform that moves beyond simple keyword matching. It uses **SentenceTransformer embeddings** and **Pinecone Vector Search** to understand the "vibe" of cinema through natural language.

---

##  Screenshots

<p align="center">
  <!-- PRIMARY HERO SCREENSHOT -->
  <img src="https://github.com/user-attachments/assets/17b3b261-85f6-44fb-9eb8-3ba334a74f86" alt="Nebula Hero" width="100%">
</p>

<p align="center">
  <img src="https://github.com/user-attachments/assets/82a95aa9-921c-49c7-a7cf-a619dafc2c20" alt="The Nebula Graph" width="49%">
  <img src="https://github.com/user-attachments/assets/a8bf8de3-2f0f-4fde-80b0-c9db49ae71a0" alt="Semantic Browser" width="49%">
</p>
<p align="center">
  <em>2D Constellation Graph (Left) | Semantic Browser (Right)</em>
</p>

---

##  Core Features

###  1. The Launch Engine
A **Connected Papers-style** 2D constellation graph for nonlinear movie discovery.
- **Semantic Discovery**: Input a query like *"Interstellar vibes but with more philosophy"* to generate a seed neighborhood of films.
- **Force-Directed Physics**: Interactive nodes that bounce, attract, and repel based on thematic similarity.
- **Neighborhood Exploration**: Click any node to "jump" into its specific neighborhood, expanding the graph dynamically.
- **Hover Exploration**: Glide over nodes to see details instantly without losing your place in the nebula.
- **Glassmorphic UI**: High-fidelity detail panels that slide in without breaking your focus.

###  2. Semantic Browser
A powerful, responsive movie catalog designed for organized browsing.
- **Semantic Search**: Use the search bar for both specific titles and broad concepts.
- **Advanced Filters**: Filter by Decade, Rating, Genre, and Runtime.
- **Watchlist & Diary**: Save movies to your watchlist or log them in your personal diary with ratings and reviews.
- **Social Activity**: Search and follow other users to explore their diaries and discover new cinematic tastes.
- **Interactive Posters**: 3D tilt-and-glare effects on movie cards that respond to your mouse movement.
- **Account Sync**: The current implementation syncs profiles, lists, and activity through Supabase while a backend-owned PostgreSQL replacement is built.

---

## 🛠 Tech Stack

- **Frontend**: `Next.js 16`, `React`, `Framer Motion`, `react-force-graph-2d`, `Zustand`.
- **Backend**: `FastAPI` (Python 3.11).
- **AI/ML/Vector**: `SentenceTransformers`, `Pinecone Vector DB`.
- **Data/Auth**: `Supabase` (user/social data), `Redis` (ephemeral caching and rate limits).
- **CI/CD**: `GitHub Actions` (automated tests, linting, Docker builds).
- **Data Source**: `The Movie Database (TMDB)`.

---

## Data ownership and migration

The current runtime uses one authoritative store per responsibility:

- **Supabase** owns authentication, profiles, watchlists, diary entries, follows, friend requests, notifications, and realtime user/social updates.
- **Pinecone** owns searchable movie vectors and retrieval metadata.
- **Redis** stores disposable semantic-search cache entries and rate-limit counters.
- **Browser localStorage** supports guests and caches the latest account state. After sign-in, Supabase data replaces that cache; it is not a second account database.
- **FastAPI** currently owns semantic search, embedding, and graph computation. It does not yet persist user or social records.

Nebula has deliberately chosen to migrate user and social state behind FastAPI
with backend-owned PostgreSQL, SQLAlchemy, Alembic, and authentication. Supabase
remains authoritative only until each replacement path is implemented and
verified; the browser will not dual-write both systems. See
[ADR 001](docs/adr/001-backend-owned-postgresql.md) for the decision, account
policy, tradeoffs, and milestone boundaries.

---

### Authentication boundary

Supabase Auth establishes the browser session, and Supabase RLS authorizes access to user and social rows. The frontend does not send Supabase access tokens to FastAPI because the current semantic-search and graph endpoints use only public movie/vector data.

FastAPI therefore has no protected route today and intentionally advertises no
bearer/JWT security scheme. Backend-owned authentication is planned as a later
milestone and is not part of the current semantic API baseline.

---

### Backend request flow

FastAPI routers translate HTTP input and errors. `SearchService` owns search/graph use cases, calls the injectable `EmbeddingService` and `PineconeRepository`, and delegates cosine-similarity math to `GraphService`. Redis access is isolated in `CacheRepository`. Concrete model, Pinecone, and Redis clients are created and closed through FastAPI lifespan, so importing the app during tests performs no live initialization.

##  Getting Started

### Prerequisites

- **Node.js**: `v20.9.0` or higher
- **Python**: `3.11` or higher
- **Docker**: Optional, for containerized execution
- **API Keys**: 
  - [Pinecone](https://www.pinecone.io/) (vector database)
  - [TMDB](https://www.themoviedb.org/documentation/api) (movie metadata)
  - [Supabase](https://supabase.com/) (auth and user data)

### 1. Environment Configuration

Clone the repository and create a `.env` file in the root directory by copying the example:

```bash
git clone https://github.com/rajeev8008/Nebula.git
cd Nebula
cp .env.example .env
```

Fill in your API keys and configuration in the `.env` file.

---

### 2. How to Run

You can run Nebula either using Docker (recommended for quick start) or manually for development.

#### Option A: Running with Docker (Recommended)

This starts the frontend and backend containers. Pinecone, Supabase, and Redis are configured as external services.

```bash
docker-compose up --build
```

- **Frontend**: [http://localhost:3000](http://localhost:3000)
- **Backend API**: [http://localhost:8000](http://localhost:8000)
- **API Docs**: [http://localhost:8000/docs](http://localhost:8000/docs)

#### Option B: Manual Local Setup (Development)

**Backend Setup:**
1. Navigate to the projects root directory (if not already there).
2. Create and activate a virtual environment:
   ```bash
   # Windows:
   python -m venv backend/venv
   .\backend\venv\Scripts\activate
   # macOS/Linux:
   python3 -m venv backend/venv
   source backend/venv/bin/activate
   ```
3. Install dependencies:
   ```bash
   pip install -r backend/requirements.txt
   ```
4. Start the FastAPI server (Run from root):
   ```bash
   uvicorn backend.main:app --reload --port 8000
   ```

**Frontend Setup:**
1. Open a new terminal and navigate to the frontend directory:
   ```bash
   cd frontend
   ```
2. Install dependencies:
   ```bash
   npm install
   ```
3. Start the development server:
   ```bash
   npm run dev
   ```
   The app will be available at [http://localhost:3000](http://localhost:3000).

---

### 3. Data Ingestion (Optional)
If you need to seed your Pinecone index with movie data:
```bash
cd scripts
python ingest.py  # Follow internal instructions for data source
```

---

## 📂 Project Structure

```text
Nebula/
|-- backend/
|   |-- main.py          # App factory and lifespan
|   |-- config.py        # Environment-backed settings
|   |-- dependencies.py  # FastAPI dependency wiring
|   |-- api/             # HTTP routers
|   |-- services/        # Search orchestration, embeddings, graph math
|   |-- repositories/    # Pinecone and Redis adapters
|   |-- schemas/         # Request contracts
|   `-- tests/           # Backend unit/integration tests
|-- frontend/            # Next.js application
|-- scripts/             # TMDB/Pinecone ingestion and utilities
`-- docker-compose.yml   # Container orchestration
```

---

## 📜 License
MIT License. Created by Rajeev K.
