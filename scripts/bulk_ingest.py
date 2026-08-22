"""Canonical resumable TMDB -> SentenceTransformer -> Pinecone ingestion command."""

import argparse
import json
import time
from pathlib import Path

import requests
from dotenv import load_dotenv
from pinecone import Pinecone, ServerlessSpec
from sentence_transformers import SentenceTransformer

from scripts.ingestion import (
    Checkpoint,
    IngestionConfig,
    QualityReport,
    deduplicate,
    embed_batches,
    load_checkpoint,
    normalize_records,
    pending_movies,
    save_checkpoint,
    upsert_batches,
    write_failures,
    write_report,
)


ENDPOINTS = ("popular", "top_rated", "now_playing", "upcoming")


def fetch_page(session, api_key: str, endpoint: str, page: int) -> list[dict]:
    response = session.get(
        f"https://api.themoviedb.org/3/movie/{endpoint}",
        params={"api_key": api_key, "language": "en-US", "page": page},
        timeout=10,
    )
    if response.status_code == 422:
        return []
    if response.status_code == 429:
        raise ConnectionError("tmdb_rate_limited")
    response.raise_for_status()
    return response.json().get("results", [])


def fetch_catalog(
    config: IngestionConfig, checkpoint: Checkpoint, on_checkpoint=None
) -> list[dict]:
    records = []
    with requests.Session() as session:
        for endpoint in ENDPOINTS:
            for page in range(1, config.max_pages + 1):
                if len(records) >= config.target_count:
                    return records[: config.target_count]
                batch = None
                for attempt in range(config.max_retries):
                    try:
                        batch = fetch_page(session, config.tmdb_api_key, endpoint, page)
                        break
                    except Exception:
                        if attempt + 1 >= config.max_retries:
                            raise
                        time.sleep(config.retry_base_seconds * (2**attempt))
                if not batch:
                    break
                records.extend(batch)
                checkpoint.source_stage = endpoint
                checkpoint.last_completed_page = page
                checkpoint.records_fetched = len(records)
                if on_checkpoint:
                    on_checkpoint(checkpoint)
                time.sleep(0.25)
    return records[: config.target_count]


def index_for(config: IngestionConfig):
    client = Pinecone(api_key=config.pinecone_api_key)
    names = [item.name for item in client.list_indexes()]
    if config.version.index_name not in names:
        client.create_index(
            name=config.version.index_name,
            dimension=config.version.embedding_dimension,
            metric="cosine",
            spec=ServerlessSpec(
                cloud=config.pinecone_cloud,
                region=config.pinecone_region,
            ),
        )
    return client.Index(config.version.index_name)


def namespace_count(stats, namespace: str) -> int:
    namespaces = getattr(stats, "namespaces", None) or stats.get("namespaces", {})
    value = namespaces.get(namespace, {})
    return int(getattr(value, "vector_count", None) or value.get("vector_count", 0))


def validate_catalog(index, config: IngestionConfig) -> dict:
    stats = index.describe_index_stats()
    dimension = int(getattr(stats, "dimension", None) or stats.get("dimension", 0))
    count = namespace_count(stats, config.version.catalog_version)
    if dimension != config.version.embedding_dimension:
        raise RuntimeError(
            "Pinecone index dimension does not match EMBEDDING_DIMENSION"
        )
    if count <= 0:
        raise RuntimeError("Catalog namespace contains no vectors")
    return {
        "namespace": config.version.catalog_version,
        "vector_count": count,
        "dimension": dimension,
    }


def run(args) -> QualityReport:
    started = time.perf_counter()
    load_dotenv()
    config = IngestionConfig.from_env()
    config.validate()
    checkpoint_path = Path(args.checkpoint)
    checkpoint = (
        load_checkpoint(checkpoint_path, config.version)
        if checkpoint_path.exists() and not args.fresh
        else Checkpoint(version=config.version)
    )
    index = index_for(config)
    if args.validate_only:
        print(json.dumps(validate_catalog(index, config), indent=2))
        return QualityReport(version=config.version)

    raw = fetch_catalog(
        config, checkpoint, lambda state: save_checkpoint(checkpoint_path, state)
    )
    normalized, failures = normalize_records(raw, config.version)
    movies, duplicate_count = deduplicate(normalized)
    completed = set(checkpoint.completed_ids)
    pending = pending_movies(movies, checkpoint)
    retries = 0

    def retried() -> None:
        nonlocal retries
        retries += 1

    model = SentenceTransformer(config.version.embedding_model)
    embedded, embed_failures = embed_batches(
        model,
        pending,
        batch_size=config.embed_batch_size,
        max_retries=config.max_retries,
        base_delay=config.retry_base_seconds,
        on_retry=retried,
    )
    failures.extend(embed_failures)
    checkpoint.records_embedded = len(completed) + len(embedded)
    checkpoint.source_stage = "embed"
    save_checkpoint(checkpoint_path, checkpoint)

    def completed_batch(ids: list[str]) -> None:
        checkpoint.completed_ids.extend(
            movie_id for movie_id in ids if movie_id not in completed
        )
        completed.update(ids)
        checkpoint.records_upserted = len(checkpoint.completed_ids)
        checkpoint.source_stage = "upsert"
        save_checkpoint(checkpoint_path, checkpoint)

    upserted, upsert_failures = upsert_batches(
        index,
        embedded,
        namespace=config.version.catalog_version,
        batch_size=config.upsert_batch_size,
        max_retries=config.max_retries,
        base_delay=config.retry_base_seconds,
        on_retry=retried,
        on_batch=completed_batch,
    )
    failures.extend(upsert_failures)
    checkpoint.failed_ids = sorted(
        {item.movie_id for item in failures if item.movie_id}
    )
    checkpoint.source_stage = "complete"
    save_checkpoint(checkpoint_path, checkpoint)

    report = QualityReport(
        version=config.version,
        fetched=len(raw),
        accepted=len(movies),
        rejected=len([item for item in failures if item.stage == "validate"]),
        duplicates=duplicate_count,
        embedded=len(embedded),
        upserted=upserted,
        failed=len(failures),
        retry_count=retries,
        duration_seconds=round(time.perf_counter() - started, 3),
    )
    write_failures(Path(args.failures), failures)
    write_report(Path(args.report), report)
    validation = validate_catalog(index, config)
    print(
        json.dumps(
            {"quality_report": report.to_dict(), "validation": validation}, indent=2
        )
    )
    return report


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", default="artifacts/ingestion-checkpoint.json")
    parser.add_argument("--failures", default="artifacts/ingestion-failures.json")
    parser.add_argument("--report", default="artifacts/ingestion-report.json")
    parser.add_argument(
        "--fresh", action="store_true", help="Ignore an existing checkpoint"
    )
    parser.add_argument("--validate-only", action="store_true")
    return parser.parse_args()


if __name__ == "__main__":
    run(parse_args())
