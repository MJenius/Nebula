import json
from pathlib import Path

import pytest

from scripts.ingestion import (
    Checkpoint,
    Failure,
    IncompatibleCheckpoint,
    InvalidMovie,
    QualityReport,
    VersionMetadata,
    deduplicate,
    embed_batches,
    load_checkpoint,
    normalize_movie,
    pending_movies,
    retry_call,
    save_checkpoint,
    upsert_batches,
    write_failures,
    write_report,
)


VERSION = VersionMetadata("2026-08-v1", "model-v1", 2, "schema-v1", "movies")
RAW = {
    "id": 42,
    "title": "  Arrival  ",
    "overview": "  A linguist learns to communicate with mysterious visitors.  ",
    "genre_ids": [878, 18, 878],
    "release_date": "2016-11-11",
    "original_language": "EN",
    "vote_average": 8,
    "popularity": 10,
    "poster_path": "/arrival.jpg",
}


def test_normalization_is_deterministic_and_carries_version_metadata():
    movie = normalize_movie(RAW, VERSION)
    assert movie == normalize_movie(dict(reversed(list(RAW.items()))), VERSION)
    assert movie["id"] == "42"
    assert movie["genres"] == "Drama, Science Fiction"
    assert movie["year"] == 2016
    assert movie["original_language"] == "en"
    assert movie["catalog_version"] == VERSION.catalog_version
    assert movie["embedding_model"] == VERSION.embedding_model


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"id": None}, "missing_or_invalid_id"),
        ({"title": ""}, "missing_title"),
        ({"overview": "short"}, "unusable_overview"),
        ({"release_date": "not-a-date"}, "invalid_release_date"),
    ],
)
def test_validation_reports_specific_rejection_reason(changes, reason):
    with pytest.raises(InvalidMovie, match=reason):
        normalize_movie({**RAW, **changes}, VERSION)


def test_deduplication_uses_stable_ids_and_prefers_richer_record():
    first = normalize_movie(RAW, VERSION)
    richer = {**first, "overview": first["overview"] + " More detail."}
    other = {**first, "id": "7", "title": "Seven"}
    movies, duplicates = deduplicate([first, other, richer])
    assert [movie["id"] for movie in movies] == ["7", "42"]
    assert movies[1] == richer
    assert duplicates == 1


def test_checkpoint_round_trip_resume_and_version_rejection(tmp_path: Path):
    path = tmp_path / "checkpoint.json"
    checkpoint = Checkpoint(version=VERSION, completed_ids=["42"], records_upserted=1)
    save_checkpoint(path, checkpoint)
    loaded = load_checkpoint(path, VERSION)
    assert loaded == checkpoint
    assert pending_movies([{"id": "42"}, {"id": "43"}], loaded) == [{"id": "43"}]

    incompatible = VersionMetadata("v2", "model-v2", 2, "schema-v1", "movies")
    with pytest.raises(IncompatibleCheckpoint):
        load_checkpoint(path, incompatible)


def test_retry_uses_bounded_exponential_backoff_and_stops_on_value_error():
    calls, delays = [], []

    def transient():
        calls.append(1)
        if len(calls) < 3:
            raise ConnectionError("offline")
        return "ok"

    assert (
        retry_call(transient, max_retries=3, base_delay=0.5, sleep=delays.append)
        == "ok"
    )
    assert delays == [0.5, 1.0]
    with pytest.raises(ValueError):
        retry_call(
            lambda: (_ for _ in ()).throw(ValueError("bad payload")),
            max_retries=3,
            base_delay=1,
            sleep=delays.append,
        )


def test_batch_embedding_and_upsert_are_bounded_versioned_and_idempotent():
    movie = normalize_movie(RAW, VERSION)

    class Model:
        def encode(self, texts, show_progress_bar=False):
            assert texts == [
                "Arrival (Drama, Science Fiction): A linguist learns to communicate with mysterious visitors."
            ]
            return [[0.1, 0.2]]

    embedded, failures = embed_batches(
        Model(),
        [movie],
        batch_size=10,
        max_retries=2,
        base_delay=0,
        sleep=lambda _: None,
    )
    assert failures == []

    class Index:
        def __init__(self):
            self.calls = []

        def upsert(self, **kwargs):
            self.calls.append(kwargs)

    index = Index()
    completed = []
    count, failures = upsert_batches(
        index,
        embedded,
        namespace=VERSION.catalog_version,
        batch_size=10,
        max_retries=2,
        base_delay=0,
        sleep=lambda _: None,
        on_batch=completed.extend,
    )
    upsert_batches(
        index,
        embedded,
        namespace=VERSION.catalog_version,
        batch_size=10,
        max_retries=1,
        base_delay=0,
    )
    assert count == 1 and failures == [] and completed == ["42"]
    assert index.calls[0]["namespace"] == VERSION.catalog_version
    assert (
        index.calls[0]["vectors"][0]["id"] == index.calls[1]["vectors"][0]["id"] == "42"
    )
    assert (
        index.calls[0]["vectors"][0]["metadata"]["catalog_version"]
        == VERSION.catalog_version
    )


def test_embedding_count_mismatch_is_reported_instead_of_silently_dropped():
    movie = normalize_movie(RAW, VERSION)

    class BrokenModel:
        def encode(self, texts, show_progress_bar=False):
            return []

    embedded, failures = embed_batches(
        BrokenModel(),
        [movie],
        batch_size=10,
        max_retries=1,
        base_delay=0,
    )
    assert embedded == []
    assert failures == [Failure("42", "embed", "ValueError", False)]


def test_failure_and_quality_outputs_are_machine_readable(tmp_path: Path):
    failures_path = tmp_path / "failures.json"
    report_path = tmp_path / "report.json"
    write_failures(failures_path, [Failure("42", "upsert", "TimeoutError", True)])
    write_report(report_path, QualityReport(version=VERSION, fetched=1, failed=1))
    assert json.loads(failures_path.read_text())[0] == {
        "movie_id": "42",
        "stage": "upsert",
        "reason": "TimeoutError",
        "retryable": True,
    }
    report = json.loads(report_path.read_text())
    assert report["namespace"] == VERSION.catalog_version
    assert report["embedding_model"] == VERSION.embedding_model
