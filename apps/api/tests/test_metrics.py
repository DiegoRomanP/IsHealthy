from __future__ import annotations

import httpx
import pytest
from types import SimpleNamespace
from starlette.middleware.base import BaseHTTPMiddleware

from isfitness.application.use_cases.analyze_product_photo import AnalyzeProductPhoto
from isfitness.infrastructure.metrics import (
    MetricsMiddleware,
    MetricsRegistry,
    get_metrics_registry,
    metrics_registry,
    normalize_metric_path,
)
from isfitness.infrastructure.vision.fake_extractor import FakeGeminiExtractor
from isfitness.main import app
from tests.fakes import (
    FakeAnalysisCache,
    FakeClock,
    FakeImageStorage,
    FakeIngredientRepository,
    FakeProductRepository,
)
from tests.table import make_table


@pytest.fixture(autouse=True)
def _clean_global_registry():
    metrics_registry.reset()
    yield
    metrics_registry.reset()


def test_normalize_metric_path_collapses_dynamic_ids() -> None:
    assert normalize_metric_path("/") == "/"
    assert normalize_metric_path("") == "/"
    assert normalize_metric_path("/api/v1/products/ckxyz1234567890abcdefghij") == "/api/v1/products/{id}"
    assert normalize_metric_path("/api/v1/products/ckxyz1234567890abcdefghij/alternatives") == "/api/v1/products/{id}/alternatives"
    assert normalize_metric_path("/api/v1/posts/550e8400-e29b-41d4-a716-446655440000/comments") == "/api/v1/posts/{id}/comments"
    assert normalize_metric_path("/api/v1/analysis/jobs/12345/confirm") == "/api/v1/analysis/jobs/{id}/confirm"
    assert normalize_metric_path("/api/v1/posts/a1b2c3d4e5f6g7h8i9j0") == "/api/v1/posts/{id}"
    assert normalize_metric_path("/api/v1/posts/a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6") == "/api/v1/posts/{id}"
    assert normalize_metric_path("/api/v1/feed?post_type=misleading_claim") == "/api/v1/feed"
    assert normalize_metric_path("/api/v1/products/verify") == "/api/v1/products/verify"
    assert normalize_metric_path("/api/v1/analysis/jobs/12345/stream") == "/api/v1/analysis/jobs/{id}/stream"


def test_registry_counters_histograms_and_reset() -> None:
    registry = MetricsRegistry()
    registry.record_http_request("get", "/api/v1/posts/12345", 200, 0.03)
    registry.record_http_request("GET", "/api/v1/posts/67890", 200, 0.4)
    registry.record_http_request("post", "/api/v1/analysis", 429, 0.005)
    registry.record_analysis_stage("cache")
    registry.record_analysis_stage("barcode")
    registry.record_analysis_stage("cache")
    registry.record_claim_alert("MISLEADING_WHOLE_GRAIN", "high")
    registry.record_claim_alert('QUOTED"CODE', "medium")

    rendered = registry.render_prometheus()

    assert "# HELP isfitness_http_requests_total" in rendered
    assert "# TYPE isfitness_http_requests_total counter" in rendered
    assert 'isfitness_http_requests_total{method="GET",path="/api/v1/posts/{id}",status="200"} 2' in rendered
    assert 'isfitness_http_requests_total{method="POST",path="/api/v1/analysis",status="429"} 1' in rendered

    assert "# TYPE isfitness_http_request_duration_seconds histogram" in rendered
    assert 'isfitness_http_request_duration_seconds_bucket{method="GET",path="/api/v1/posts/{id}",le="0.01"} 0' in rendered
    assert 'isfitness_http_request_duration_seconds_bucket{method="GET",path="/api/v1/posts/{id}",le="0.05"} 1' in rendered
    assert 'isfitness_http_request_duration_seconds_bucket{method="GET",path="/api/v1/posts/{id}",le="0.25"} 1' in rendered
    assert 'isfitness_http_request_duration_seconds_bucket{method="GET",path="/api/v1/posts/{id}",le="0.5"} 2' in rendered
    assert 'isfitness_http_request_duration_seconds_bucket{method="GET",path="/api/v1/posts/{id}",le="+Inf"} 2' in rendered
    assert 'isfitness_http_request_duration_seconds_sum{method="GET",path="/api/v1/posts/{id}"} 0.430000' in rendered
    assert 'isfitness_http_request_duration_seconds_count{method="GET",path="/api/v1/posts/{id}"} 2' in rendered

    assert 'isfitness_analysis_stage_total{source="barcode"} 1' in rendered
    assert 'isfitness_analysis_stage_total{source="cache"} 2' in rendered
    assert 'isfitness_claim_alerts_total{code="MISLEADING_WHOLE_GRAIN",severity="high"} 1' in rendered
    assert 'isfitness_claim_alerts_total{code="QUOTED\\"CODE",severity="medium"} 1' in rendered

    registry.reset()
    empty_rendered = registry.render_prometheus()
    assert 'isfitness_http_requests_total{' not in empty_rendered
    assert 'isfitness_analysis_stage_total{' not in empty_rendered
    assert 'isfitness_claim_alerts_total{' not in empty_rendered


def test_middleware_is_pure_asgi_and_singleton() -> None:
    assert not issubclass(MetricsMiddleware, BaseHTTPMiddleware)
    assert get_metrics_registry() is metrics_registry


async def test_middleware_skips_metrics_and_records_500_on_error() -> None:
    registry = MetricsRegistry()

    async def failing_app(scope, receive, send):
        if scope.get("path") == "/boom":
            scope["route"] = SimpleNamespace(path="/boom/{id}")
            raise RuntimeError("unhandled")
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    middleware = MetricsMiddleware(failing_app, registry=registry)

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(_msg):
        return None

    await middleware({"type": "lifespan"}, receive, send)
    await middleware({"type": "http", "method": "GET", "path": "/metrics"}, receive, send)
    await middleware({"type": "http", "method": "GET", "path": "/probe/random-1"}, receive, send)
    await middleware({"type": "http", "method": "GET", "path": "/probe/random-2"}, receive, send)
    with pytest.raises(RuntimeError):
        await middleware({"type": "http", "method": "GET", "path": "/boom"}, receive, send)

    rendered = registry.render_prometheus()
    assert "/metrics" not in rendered
    assert 'isfitness_http_requests_total{method="GET",path="unmatched",status="200"} 2' in rendered
    assert 'isfitness_http_requests_total{method="GET",path="/boom/{id}",status="500"} 1' in rendered


async def test_metrics_endpoint_returns_prometheus_text() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        health_resp = await client.get("/health")
        assert health_resp.status_code == 200
        missing_resp = await client.get("/api/v1/unknown/550e8400-e29b-41d4-a716-446655440000")
        assert missing_resp.status_code == 404
        probe_resp = await client.get("/arbitrary/scanner/probe")
        assert probe_resp.status_code == 404
        metrics_resp = await client.get("/metrics")

    assert metrics_resp.status_code == 200
    assert "text/plain" in metrics_resp.headers["content-type"]
    body = metrics_resp.text
    assert "# HELP isfitness_http_requests_total" in body
    assert 'isfitness_http_requests_total{method="GET",path="/health",status="200"} 1' in body
    assert 'isfitness_http_requests_total{method="GET",path="unmatched",status="404"} 2' in body
    assert "/arbitrary" not in body
    assert "/api/v1/unknown" not in body
    assert 'path="/metrics"' not in body


async def test_analyze_product_photo_records_stage_and_claim_alert_callbacks() -> None:
    stages: list[str] = []
    alerts: list[tuple[str, str]] = []
    misleading = {
        "name": "Arroz integral Premium",
        "brand": "TestBrand",
        "ingredients": ["arroz blanco", "colorante caramelo E150d"],
        "nutrition": {
            "serving_size": "50 g",
            "calories_kcal": 180,
            "sugars_g": 1.0,
            "added_sugars_g": 0.0,
            "sodium_mg": 120,
            "saturated_fat_g": 0.5,
            "fiber_g": 1.0,
            "protein_g": 3.0,
        },
    }
    use_case = AnalyzeProductPhoto(
        extractor=FakeGeminiExtractor(fixtures=[misleading]),
        ingredients=FakeIngredientRepository(make_table()),
        products=FakeProductRepository(),
        storage=FakeImageStorage(),
        analysis_cache=FakeAnalysisCache(),
        clock=FakeClock(),
        on_stage_complete=stages.append,
        on_claim_alert=lambda code, severity: alerts.append((code, severity)),
    )

    first = await use_case.execute(
        image=b"img-1", content_type="image/jpeg", barcode="7501000000001"
    )
    second = await use_case.execute(image=b"img-1", content_type="image/jpeg")
    third = await use_case.execute(
        image=b"img-2", content_type="image/jpeg", barcode="7501000000001"
    )

    assert first.cached is False
    assert second.cached is True
    assert third.recognition_source == "barcode"
    assert stages == ["ocr_fast", "cache", "barcode"]
    assert ("MISLEADING_WHOLE_GRAIN", "high") in alerts
