import json
import os
import time
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Callable, Iterable, Sequence


GENRE_MAP = {
    28: "Action",
    12: "Adventure",
    16: "Animation",
    35: "Comedy",
    80: "Crime",
    99: "Documentary",
    18: "Drama",
    10751: "Family",
    14: "Fantasy",
    36: "History",
    27: "Horror",
    10402: "Music",
    9648: "Mystery",
    10749: "Romance",
    878: "Science Fiction",
    10770: "TV Movie",
    53: "Thriller",
    10752: "War",
    37: "Western",
}


class InvalidMovie(ValueError):
    pass


class IncompatibleCheckpoint(ValueError):
    pass


@dataclass(frozen=True)
class VersionMetadata:
    catalog_version: str
    embedding_model: str
    embedding_dimension: int
    schema_version: str
    index_name: str


@dataclass(frozen=True)
class IngestionConfig:
    tmdb_api_key: str
    pinecone_api_key: str
    version: VersionMetadata
    target_count: int = 10_000
    max_pages: int = 500
    embed_batch_size: int = 256
    upsert_batch_size: int = 100
    max_retries: int = 3
    retry_base_seconds: float = 1.0
    pinecone_cloud: str = "aws"
    pinecone_region: str = "us-east-1"

    @classmethod
    def from_env(cls) -> "IngestionConfig":
        version = VersionMetadata(
            catalog_version=os.getenv("CATALOG_VERSION") or "v1",
            embedding_model=os.getenv("EMBEDDING_MODEL_NAME") or "all-MiniLM-L6-v2",
            embedding_dimension=int(os.getenv("EMBEDDING_DIMENSION") or "384"),
            schema_version=os.getenv("SEARCH_ALGORITHM_VERSION") or "v1",
            index_name=os.getenv("PINECONE_INDEX_NAME") or "nebula-index",
        )
        return cls(
            tmdb_api_key=os.getenv("TMDB_API_KEY") or "",
            pinecone_api_key=os.getenv("PINECONE_API_KEY") or "",
            version=version,
            target_count=int(os.getenv("INGEST_TARGET_COUNT") or "10000"),
            max_pages=int(os.getenv("INGEST_MAX_PAGES") or "500"),
            embed_batch_size=int(os.getenv("INGEST_EMBED_BATCH_SIZE") or "256"),
            upsert_batch_size=int(os.getenv("INGEST_UPSERT_BATCH_SIZE") or "100"),
            max_retries=int(os.getenv("INGEST_MAX_RETRIES") or "3"),
            retry_base_seconds=float(os.getenv("INGEST_RETRY_BASE_SECONDS") or "1"),
            pinecone_cloud=os.getenv("PINECONE_CLOUD") or "aws",
            pinecone_region=os.getenv("PINECONE_REGION") or "us-east-1",
        )

    def validate(self) -> None:
        if not self.tmdb_api_key or not self.pinecone_api_key:
            raise RuntimeError("TMDB_API_KEY and PINECONE_API_KEY are required")
        values = (
            self.target_count,
            self.max_pages,
            self.embed_batch_size,
            self.upsert_batch_size,
            self.max_retries,
            self.version.embedding_dimension,
        )
        if any(value <= 0 for value in values):
            raise RuntimeError(
                "Ingestion counts, batches, retries, and dimension must be positive"
            )
        if not self.version.catalog_version.strip():
            raise RuntimeError("CATALOG_VERSION is required")


@dataclass(frozen=True)
class Failure:
    movie_id: str | None
    stage: str
    reason: str
    retryable: bool


@dataclass
class Checkpoint:
    version: VersionMetadata
    source_stage: str = "tmdb"
    last_completed_page: int = 0
    records_fetched: int = 0
    records_embedded: int = 0
    records_upserted: int = 0
    completed_ids: list[str] = field(default_factory=list)
    failed_ids: list[str] = field(default_factory=list)


@dataclass
class QualityReport:
    version: VersionMetadata
    fetched: int = 0
    accepted: int = 0
    rejected: int = 0
    duplicates: int = 0
    embedded: int = 0
    upserted: int = 0
    failed: int = 0
    retry_count: int = 0
    duration_seconds: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        version = result.pop("version")
        result.update(version)
        result["namespace"] = self.version.catalog_version
        return result


def normalize_movie(raw: dict[str, Any], version: VersionMetadata) -> dict[str, Any]:
    movie_id = str(raw.get("id") or "").strip()
    title = str(raw.get("title") or "").strip()
    overview = " ".join(str(raw.get("overview") or "").split())
    if not movie_id.isdigit() or int(movie_id) <= 0:
        raise InvalidMovie("missing_or_invalid_id")
    if not title:
        raise InvalidMovie("missing_title")
    if len(overview) < 20:
        raise InvalidMovie("unusable_overview")

    release_date = str(raw.get("release_date") or "").strip()
    year = 0
    if release_date:
        try:
            year = date.fromisoformat(release_date).year
        except ValueError as exc:
            raise InvalidMovie("invalid_release_date") from exc

    genres = sorted(
        {
            GENRE_MAP[genre_id]
            for genre_id in raw.get("genre_ids", [])
            if genre_id in GENRE_MAP
        }
    )
    return {
        "id": movie_id,
        "title": title,
        "poster_path": str(raw.get("poster_path") or "").strip(),
        "overview": overview,
        "rating": float(raw.get("vote_average") or 0),
        "genres": ", ".join(genres) or "Unknown",
        "release_date": release_date or "Unknown",
        "year": year,
        "original_language": str(raw.get("original_language") or "en").strip().lower(),
        "popularity": float(raw.get("popularity") or 0),
        "catalog_version": version.catalog_version,
        "embedding_model": version.embedding_model,
        "embedding_dimension": version.embedding_dimension,
        "schema_version": version.schema_version,
    }


def normalize_records(
    records: Iterable[dict[str, Any]], version: VersionMetadata
) -> tuple[list[dict[str, Any]], list[Failure]]:
    accepted, failures = [], []
    for raw in records:
        try:
            accepted.append(normalize_movie(raw, version))
        except InvalidMovie as exc:
            failures.append(
                Failure(str(raw.get("id") or "") or None, "validate", str(exc), False)
            )
    return accepted, failures


def deduplicate(movies: Iterable[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for movie in movies:
        grouped.setdefault(movie["id"], []).append(movie)
    selected = [
        max(
            items,
            key=lambda item: (
                len(item["overview"]),
                item["rating"],
                item["popularity"],
            ),
        )
        for items in grouped.values()
    ]
    selected.sort(key=lambda movie: int(movie["id"]))
    return selected, sum(len(items) - 1 for items in grouped.values())


def pending_movies(
    movies: Iterable[dict[str, Any]], checkpoint: Checkpoint
) -> list[dict[str, Any]]:
    completed = set(checkpoint.completed_ids)
    return [movie for movie in movies if movie["id"] not in completed]


def is_retryable(exc: Exception) -> bool:
    return not isinstance(exc, (TypeError, ValueError))


def retry_call(
    operation: Callable[[], Any],
    *,
    max_retries: int,
    base_delay: float,
    sleep: Callable[[float], None] = time.sleep,
    on_retry: Callable[[], None] | None = None,
) -> Any:
    for attempt in range(max_retries):
        try:
            return operation()
        except (TypeError, ValueError):
            raise
        except Exception:
            if attempt + 1 >= max_retries:
                raise
            if on_retry:
                on_retry()
            sleep(base_delay * (2**attempt))
    raise AssertionError("unreachable")


def embedding_text(movie: dict[str, Any]) -> str:
    return f"{movie['title']} ({movie['genres']}): {movie['overview']}"


def embed_batches(
    model: Any,
    movies: Sequence[dict[str, Any]],
    *,
    batch_size: int,
    max_retries: int,
    base_delay: float,
    sleep: Callable[[float], None] = time.sleep,
    on_retry: Callable[[], None] | None = None,
) -> tuple[list[tuple[dict[str, Any], list[float]]], list[Failure]]:
    embedded, failures = [], []
    for start in range(0, len(movies), batch_size):
        batch = movies[start : start + batch_size]
        try:
            vectors = retry_call(
                lambda: model.encode(
                    [embedding_text(movie) for movie in batch], show_progress_bar=False
                ),
                max_retries=max_retries,
                base_delay=base_delay,
                sleep=sleep,
                on_retry=on_retry,
            )
            if len(vectors) != len(batch):
                raise ValueError("embedding_count_mismatch")
            for movie, vector in zip(batch, vectors):
                values = vector.tolist() if hasattr(vector, "tolist") else list(vector)
                embedded.append((movie, values))
        except Exception as exc:
            failures.extend(
                Failure(movie["id"], "embed", type(exc).__name__, is_retryable(exc))
                for movie in batch
            )
    return embedded, failures


def pinecone_vector(movie: dict[str, Any], values: list[float]) -> dict[str, Any]:
    metadata = {key: value for key, value in movie.items() if key != "id"}
    metadata["overview"] = metadata["overview"][:1000]
    return {"id": movie["id"], "values": values, "metadata": metadata}


def upsert_batches(
    index: Any,
    embedded: Sequence[tuple[dict[str, Any], list[float]]],
    *,
    namespace: str,
    batch_size: int,
    max_retries: int,
    base_delay: float,
    sleep: Callable[[float], None] = time.sleep,
    on_retry: Callable[[], None] | None = None,
    on_batch: Callable[[list[str]], None] | None = None,
) -> tuple[int, list[Failure]]:
    vectors = [pinecone_vector(movie, values) for movie, values in embedded]
    completed, failures = 0, []
    for start in range(0, len(vectors), batch_size):
        batch = vectors[start : start + batch_size]
        try:
            retry_call(
                lambda: index.upsert(vectors=batch, namespace=namespace),
                max_retries=max_retries,
                base_delay=base_delay,
                sleep=sleep,
                on_retry=on_retry,
            )
            ids = [vector["id"] for vector in batch]
            completed += len(ids)
            if on_batch:
                on_batch(ids)
        except Exception as exc:
            failures.extend(
                Failure(vector["id"], "upsert", type(exc).__name__, is_retryable(exc))
                for vector in batch
            )
    return completed, failures


def save_checkpoint(path: Path, checkpoint: Checkpoint) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(asdict(checkpoint), indent=2, sort_keys=True), encoding="utf-8"
    )
    temporary.replace(path)


def load_checkpoint(path: Path, version: VersionMetadata) -> Checkpoint:
    data = json.loads(path.read_text(encoding="utf-8"))
    stored_version = VersionMetadata(**data.pop("version"))
    if stored_version != version:
        raise IncompatibleCheckpoint(
            "Checkpoint catalog/index/model/schema version does not match"
        )
    return Checkpoint(version=stored_version, **data)


def write_failures(path: Path, failures: Sequence[Failure]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps([asdict(item) for item in failures], indent=2), encoding="utf-8"
    )


def write_report(path: Path, report: QualityReport) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(report.to_dict(), indent=2, sort_keys=True), encoding="utf-8"
    )
