import json
import logging
import threading
from collections import defaultdict
from time import perf_counter
from typing import Any


logger = logging.getLogger("nebula.http")


def log_event(level: str, event: str, **fields: Any) -> None:
    payload = {"event": event, **fields}
    getattr(logger, level)(json.dumps(payload, default=str, separators=(",", ":")))


class Metrics:
    """Small process-local metrics registry; aggregate at the scraper across workers."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._http_count: dict[tuple[str, str, int], int] = defaultdict(int)
        self._http_duration: dict[tuple[str, str], float] = defaultdict(float)
        self._semantic_count: dict[str, int] = defaultdict(int)
        self._semantic_duration: dict[str, float] = defaultdict(float)
        self._cache_events: dict[str, int] = defaultdict(int)
        self._rate_limit_rejections = 0
        self._auth_failures = 0

    def observe_http(
        self, method: str, path: str, status: int, duration: float
    ) -> None:
        with self._lock:
            self._http_count[(method, path, status)] += 1
            self._http_duration[(method, path)] += duration

    def observe_semantic(self, operation: str, duration: float) -> None:
        with self._lock:
            self._semantic_count[operation] += 1
            self._semantic_duration[operation] += duration

    def cache_event(self, event: str) -> None:
        with self._lock:
            self._cache_events[event] += 1

    def rate_limit_rejected(self) -> None:
        with self._lock:
            self._rate_limit_rejections += 1

    def auth_failed(self) -> None:
        with self._lock:
            self._auth_failures += 1

    def render(self) -> str:
        with self._lock:
            lines = [
                "# TYPE nebula_http_requests_total counter",
                *(
                    f'nebula_http_requests_total{{method="{method}",path="{path}",status="{status}"}} {count}'
                    for (method, path, status), count in sorted(
                        self._http_count.items()
                    )
                ),
                "# TYPE nebula_http_request_duration_seconds_sum counter",
                *(
                    f'nebula_http_request_duration_seconds_sum{{method="{method}",path="{path}"}} {duration:.6f}'
                    for (method, path), duration in sorted(self._http_duration.items())
                ),
                "# TYPE nebula_semantic_operation_duration_seconds summary",
                *(
                    f'nebula_semantic_operation_duration_seconds_sum{{operation="{operation}"}} {self._semantic_duration[operation]:.6f}'
                    for operation in sorted(self._semantic_duration)
                ),
                *(
                    f'nebula_semantic_operation_duration_seconds_count{{operation="{operation}"}} {self._semantic_count[operation]}'
                    for operation in sorted(self._semantic_count)
                ),
                "# TYPE nebula_cache_events_total counter",
                *(
                    f'nebula_cache_events_total{{event="{event}"}} {count}'
                    for event, count in sorted(self._cache_events.items())
                ),
                "# TYPE nebula_rate_limit_rejections_total counter",
                f"nebula_rate_limit_rejections_total {self._rate_limit_rejections}",
                "# TYPE nebula_auth_failures_total counter",
                f"nebula_auth_failures_total {self._auth_failures}",
            ]
        return "\n".join(lines) + "\n"


class Timer:
    def __init__(self, metrics: Metrics | None, operation: str) -> None:
        self.metrics = metrics
        self.operation = operation
        self.started = 0.0

    def __enter__(self) -> "Timer":
        self.started = perf_counter()
        return self

    def __exit__(self, *args: object) -> None:
        if self.metrics:
            self.metrics.observe_semantic(self.operation, perf_counter() - self.started)
