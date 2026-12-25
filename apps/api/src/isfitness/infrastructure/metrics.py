from __future__ import annotations

import re
import threading
import time

from starlette.types import ASGIApp, Message, Receive, Scope, Send

HISTOGRAM_BUCKETS: tuple[float, ...] = (
    0.01,
    0.05,
    0.1,
    0.25,
    0.5,
    1.0,
    2.5,
    5.0,
)

_UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)
_ALNUM_ID_RE = re.compile(r"^[0-9a-zA-Z]{20,32}$")
_NUMERIC_ID_RE = re.compile(r"^\d+$")


def _escape_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


def normalize_metric_path(path: str) -> str:
    clean = path.split("?", 1)[0]
    if clean == "unmatched":
        return "unmatched"
    if not clean or clean == "/":
        return "/"
    segments = clean.split("/")
    normalized: list[str] = []
    for segment in segments:
        if (
            _NUMERIC_ID_RE.match(segment)
            or _UUID_RE.match(segment)
            or _ALNUM_ID_RE.match(segment)
        ):
            normalized.append("{id}")
        else:
            normalized.append(segment)
    result = "/".join(normalized)
    return result if result.startswith("/") else f"/{result}"


class MetricsRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._http_requests: dict[tuple[str, str, str], int] = {}
        self._http_duration_buckets: dict[tuple[str, str], list[int]] = {}
        self._http_duration_sum: dict[tuple[str, str], float] = {}
        self._http_duration_count: dict[tuple[str, str], int] = {}
        self._analysis_stages: dict[str, int] = {}
        self._claim_alerts: dict[tuple[str, str], int] = {}

    def record_http_request(
        self, method: str, path: str, status: int, duration_seconds: float
    ) -> None:
        norm_method = method.upper()
        norm_path = normalize_metric_path(path)
        status_label = str(status)
        duration = max(0.0, duration_seconds)
        hist_key = (norm_method, norm_path)
        req_key = (norm_method, norm_path, status_label)

        with self._lock:
            self._http_requests[req_key] = self._http_requests.get(req_key, 0) + 1
            buckets = self._http_duration_buckets.get(hist_key)
            if buckets is None:
                buckets = [0] * len(HISTOGRAM_BUCKETS)
                self._http_duration_buckets[hist_key] = buckets
            for idx, bound in enumerate(HISTOGRAM_BUCKETS):
                if duration <= bound:
                    buckets[idx] += 1
            self._http_duration_sum[hist_key] = (
                self._http_duration_sum.get(hist_key, 0.0) + duration
            )
            self._http_duration_count[hist_key] = (
                self._http_duration_count.get(hist_key, 0) + 1
            )

    def record_analysis_stage(self, source: str) -> None:
        with self._lock:
            self._analysis_stages[source] = self._analysis_stages.get(source, 0) + 1

    def record_claim_alert(self, code: str, severity: str) -> None:
        key = (code, severity)
        with self._lock:
            self._claim_alerts[key] = self._claim_alerts.get(key, 0) + 1

    def reset(self) -> None:
        with self._lock:
            self._http_requests.clear()
            self._http_duration_buckets.clear()
            self._http_duration_sum.clear()
            self._http_duration_count.clear()
            self._analysis_stages.clear()
            self._claim_alerts.clear()

    def render_prometheus(self) -> str:
        with self._lock:
            http_requests = dict(self._http_requests)
            duration_buckets = {
                k: list(v) for k, v in self._http_duration_buckets.items()
            }
            duration_sum = dict(self._http_duration_sum)
            duration_count = dict(self._http_duration_count)
            analysis_stages = dict(self._analysis_stages)
            claim_alerts = dict(self._claim_alerts)

        lines: list[str] = [
            "# HELP isfitness_http_requests_total Total HTTP requests handled.",
            "# TYPE isfitness_http_requests_total counter",
        ]
        for (method, path, status), count in sorted(http_requests.items()):
            lines.append(
                f'isfitness_http_requests_total{{method="{_escape_label(method)}",'
                f'path="{_escape_label(path)}",status="{_escape_label(status)}"}} {count}'
            )

        lines.extend(
            [
                "# HELP isfitness_http_request_duration_seconds HTTP request duration in seconds.",
                "# TYPE isfitness_http_request_duration_seconds histogram",
            ]
        )
        for method, path in sorted(duration_buckets.keys()):
            em = _escape_label(method)
            ep = _escape_label(path)
            buckets = duration_buckets[(method, path)]
            for bound, count in zip(HISTOGRAM_BUCKETS, buckets):
                lines.append(
                    f'isfitness_http_request_duration_seconds_bucket{{method="{em}",'
                    f'path="{ep}",le="{bound:g}"}} {count}'
                )
            total_count = duration_count.get((method, path), 0)
            total_sum = duration_sum.get((method, path), 0.0)
            lines.append(
                f'isfitness_http_request_duration_seconds_bucket{{method="{em}",'
                f'path="{ep}",le="+Inf"}} {total_count}'
            )
            lines.append(
                f'isfitness_http_request_duration_seconds_sum{{method="{em}",'
                f'path="{ep}"}} {total_sum:.6f}'
            )
            lines.append(
                f'isfitness_http_request_duration_seconds_count{{method="{em}",'
                f'path="{ep}"}} {total_count}'
            )

        lines.extend(
            [
                "# HELP isfitness_analysis_stage_total Total analyses by cascade stage.",
                "# TYPE isfitness_analysis_stage_total counter",
            ]
        )
        for source, count in sorted(analysis_stages.items()):
            lines.append(
                f'isfitness_analysis_stage_total{{source="{_escape_label(source)}"}} {count}'
            )

        lines.extend(
            [
                "# HELP isfitness_claim_alerts_total Total misleading claim alerts detected.",
                "# TYPE isfitness_claim_alerts_total counter",
            ]
        )
        for (code, severity), count in sorted(claim_alerts.items()):
            lines.append(
                f'isfitness_claim_alerts_total{{code="{_escape_label(code)}",'
                f'severity="{_escape_label(severity)}"}} {count}'
            )

        return "\n".join(lines) + "\n"


class MetricsMiddleware:
    def __init__(
        self, app: ASGIApp, registry: MetricsRegistry | None = None
    ) -> None:
        self.app = app
        self._registry = registry if registry is not None else metrics_registry

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        if path == "/metrics":
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "UNKNOWN")
        status_code = 500
        start = time.perf_counter()

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            duration = time.perf_counter() - start
            route = scope.get("route")
            route_path = getattr(route, "path", None)
            label_path = (
                route_path if isinstance(route_path, str) and route_path else "unmatched"
            )
            self._registry.record_http_request(method, label_path, status_code, duration)


metrics_registry = MetricsRegistry()


def get_metrics_registry() -> MetricsRegistry:
    return metrics_registry
