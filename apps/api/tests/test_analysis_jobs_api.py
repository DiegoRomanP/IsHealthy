from __future__ import annotations

import json
from datetime import datetime, timezone

import httpx
from fastapi import FastAPI

from isfitness.application.use_cases.get_analysis_job import GetAnalysisJob
from isfitness.domain.entities.analysis_job import AnalysisJob, VisualCandidate
from isfitness.presentation.dependencies import (
    get_analysis_job_queue,
    get_get_analysis_job,
    get_token_user_id,
)
from isfitness.presentation.errors import register_exception_handlers
from isfitness.presentation.routers import analysis
from tests.fakes import FakeAnalysisJobQueue, FakeAnalysisJobRepository

NOW = datetime(2026, 12, 25, 3, 0, 0, tzinfo=timezone.utc)


def _job(job_id: str, user_id: str, status: str = "processing") -> AnalysisJob:
    return AnalysisJob(
        id=job_id,
        user_id=user_id,
        status=status,
        image_id="img1",
        barcode="7791234567890",
        result_product_id="p1" if status == "completed" else None,
        candidate_products=(
            VisualCandidate(
                product_id="p1",
                name="Barrita",
                brand="Brand",
                score=72,
                classification="saludable",
                similarity=0.91,
                image_id="img1",
            ),
        ),
        ocr_provider="rapidocr",
        latency_ms=1100,
        error_code=None,
        created_at=NOW,
        updated_at=NOW,
    )


def _build_app(
    jobs: FakeAnalysisJobRepository,
    queue: FakeAnalysisJobQueue,
    actor_id: str,
) -> FastAPI:
    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(analysis.router, prefix="/api/v1")
    app.dependency_overrides[get_token_user_id] = lambda: actor_id
    app.dependency_overrides[get_get_analysis_job] = lambda: GetAnalysisJob(jobs)
    app.dependency_overrides[get_analysis_job_queue] = lambda: queue
    return app


async def test_get_analysis_job_404_when_missing():
    app = _build_app(FakeAnalysisJobRepository(), FakeAnalysisJobQueue(), "u1")
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        resp = await client.get("/api/v1/analysis/jobs/missing")
    assert resp.status_code == 404
    assert resp.json()["code"] == "NOT_FOUND"


async def test_get_analysis_job_403_for_wrong_owner():
    jobs = FakeAnalysisJobRepository()
    await jobs.add(_job("j1", "owner"))
    app = _build_app(jobs, FakeAnalysisJobQueue(), "other-user")
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        resp = await client.get("/api/v1/analysis/jobs/j1")
    assert resp.status_code == 403
    assert resp.json()["code"] == "FORBIDDEN"


async def test_get_analysis_job_200_for_owner():
    jobs = FakeAnalysisJobRepository()
    await jobs.add(_job("j1", "u1", status="completed"))
    app = _build_app(jobs, FakeAnalysisJobQueue(), "u1")
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        resp = await client.get("/api/v1/analysis/jobs/j1")
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == "j1"
    assert body["status"] == "completed"
    assert body["candidates"][0]["product_id"] == "p1"
    assert body["result_product_id"] == "p1"


async def test_stream_analysis_job_emits_sse_and_stops_on_terminal():
    jobs = FakeAnalysisJobRepository()
    await jobs.add(_job("j1", "u1", status="queued"))
    events = [
        json.dumps({"id": "j1", "status": "processing"}).encode("utf-8"),
        json.dumps({"id": "j1", "status": "completed", "result_product_id": "p1"}).encode("utf-8"),
        json.dumps({"id": "j1", "status": "should_not_appear"}).encode("utf-8"),
    ]
    queue = FakeAnalysisJobQueue(events={"j1": events})
    app = _build_app(jobs, queue, "u1")

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        resp = await client.get("/api/v1/analysis/jobs/j1/stream")

    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")
    frames = [
        line.removeprefix("data: ")
        for line in resp.text.strip().split("\n\n")
        if line.startswith("data: ")
    ]
    assert len(frames) == 3
    parsed = [json.loads(frame) for frame in frames]
    assert [p["status"] for p in parsed] == ["queued", "processing", "completed"]


async def test_stream_analysis_job_rejects_wrong_owner_403():
    jobs = FakeAnalysisJobRepository()
    await jobs.add(_job("j1", "owner", status="queued"))
    app = _build_app(jobs, FakeAnalysisJobQueue(), "other-user")
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        resp = await client.get("/api/v1/analysis/jobs/j1/stream")
    assert resp.status_code == 403
