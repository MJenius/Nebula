# Ingestion

Nebula has one canonical catalog command: `python scripts/bulk_ingest.py`. It performs fetch, validation, normalization, deterministic deduplication, batch embedding, bounded Pinecone upserts, checkpointing, validation, and quality reporting. `scripts/check_pinecone.py` is a separate live smoke check; ordinary tests and CI never contact TMDB, Pinecone, or SentenceTransformer.

## Configuration

The command reads `.env` and requires `TMDB_API_KEY` and `PINECONE_API_KEY`. Online and ingestion configuration share `PINECONE_INDEX_NAME`, `CATALOG_VERSION`, `EMBEDDING_MODEL_NAME`, `EMBEDDING_DIMENSION`, and `SEARCH_ALGORITHM_VERSION`. Ingestion-only controls are `INGEST_TARGET_COUNT`, `INGEST_MAX_PAGES`, `INGEST_EMBED_BATCH_SIZE`, `INGEST_UPSERT_BATCH_SIZE`, `INGEST_MAX_RETRIES`, `INGEST_RETRY_BASE_SECONDS`, `PINECONE_CLOUD`, and `PINECONE_REGION`.

`CATALOG_VERSION` is the Pinecone namespace. Stable TMDB IDs are vector IDs, so repeated upserts are idempotent.

## Initial build

```bash
python scripts/bulk_ingest.py
```

Default artifacts are written under `artifacts/`:

- `ingestion-checkpoint.json`: compatible version metadata, stage progress, counts, completed IDs, and failed IDs.
- `ingestion-failures.json`: movie ID, stage, safe reason type, and retryability.
- `ingestion-report.json`: fetched, accepted, rejected, duplicates, embedded, upserted, failed, retries, duration, model, dimension, schema, index, and namespace.

Invalid IDs, missing titles, unusable overviews, and invalid release dates are rejected explicitly. Duplicate TMDB IDs select the richest deterministic record. Embedding and upsert calls use configurable batches and bounded exponential backoff; invalid payload errors are not retried.

## Resume after failure

Run the same command with the same version configuration. The checkpoint is validated against catalog, model, dimension, schema, and index. Source pages may be fetched again, but completed vector IDs are skipped and stable Pinecone upserts make retries safe.

Use `--fresh` only to ignore checkpoint progress. It does not delete an existing namespace.

## Build and activate a new version

Build the candidate without touching the active namespace:

```bash
$env:CATALOG_VERSION = "2026-08-v2"
$env:EMBEDDING_MODEL_NAME = "candidate-model"
python scripts/bulk_ingest.py --checkpoint artifacts/v2-checkpoint.json --report artifacts/v2-report.json --failures artifacts/v2-failures.json
python scripts/bulk_ingest.py --validate-only
```

Review the quality report, rejection/failure records, vector count, embedding dimension, and sample semantic results from `python scripts/check_pinecone.py`. Nebula does not invent a fixed acceptance percentage; compare the candidate with the current catalog and approve it deliberately.

Activate by deploying the backend with the validated `CATALOG_VERSION` and matching embedding settings. The search repository then queries that namespace, and cache keys include the same catalog/model versions, preventing cross-version cache contamination.

## Rollback

Restore the previous `CATALOG_VERSION`, embedding model, and dimension in deployment configuration and redeploy. The previous namespace remains available, so rollback requires no re-embedding. Retain old namespaces for an intentional rollback window, then remove them manually after confidence is established.