from __future__ import annotations

import json
from typing import Any

from ocr_worker.worker import AnalysisWorker


class FakeRedis:
    def __init__(self, messages: list[tuple[bytes, list[tuple[bytes, dict[bytes, bytes]]]]] | None = None) -> None:
        self.created_groups: list[tuple[str, str, str, bool]] = []
        self.raise_busygroup = False
        self.messages = list(messages or [])
        self.acked: list[tuple[str, str, str]] = []
        self.published: list[tuple[str, str]] = []

    async def xgroup_create(
        self,
        name: str,
        groupname: str,
        id: str = "0",
        mkstream: bool = False,
    ) -> None:
        if self.raise_busygroup:
            raise RuntimeError("BUSYGROUP Consumer Group name already exists")
        self.created_groups.append((name, groupname, id, mkstream))

    async def xreadgroup(
        self,
        groupname: str,
        consumername: str,
        streams: dict[str, str],
        count: int | None = None,
        block: int | None = None,
    ) -> list[tuple[bytes, list[tuple[bytes, dict[bytes, bytes]]]]]:
        if not self.messages:
            return []
        batch = self.messages
        self.messages = []
        return batch

    async def xack(self, name: str, groupname: str, message_id: str) -> int:
        self.acked.append((name, groupname, message_id))
        return 1

    async def publish(self, channel: str, message: str) -> int:
        self.published.append((channel, message))
        return 1


async def test_worker_ensure_group_creates_stream_and_ignores_busygroup() -> None:
    redis = FakeRedis()
    worker = AnalysisWorker(
        redis_client=redis,
        handler=lambda payload: _noop(payload),
        stream_name="isfitness:analysis:jobs",
        consumer_group="ocr-workers",
    )
    await worker.ensure_group()
    assert redis.created_groups == [("isfitness:analysis:jobs", "ocr-workers", "0", True)]

    redis.raise_busygroup = True
    await worker.ensure_group()


async def _noop(_: dict[str, Any]) -> dict[str, Any] | None:
    return None


async def test_worker_consumes_json_payload_publishes_progress_and_acks() -> None:
    payload = {"job_id": "job-123", "image_id": "img-456", "content_type": "image/jpeg"}
    redis = FakeRedis(
        messages=[
            (
                b"isfitness:analysis:jobs",
                [
                    (
                        b"1700000000000-0",
                        {b"payload": json.dumps(payload).encode("utf-8")},
                    )
                ],
            )
        ]
    )
    received: list[dict[str, Any]] = []

    async def handler(data: dict[str, Any]) -> dict[str, Any]:
        received.append(data)
        return {"status": "completed", "provider": "ocr_fast"}

    worker = AnalysisWorker(
        redis_client=redis,
        handler=handler,
        stream_name="isfitness:analysis:jobs",
        consumer_group="ocr-workers",
    )
    processed = await worker.process_once()

    assert processed == 1
    assert received == [payload]
    assert redis.acked == [("isfitness:analysis:jobs", "ocr-workers", "1700000000000-0")]
    assert len(redis.published) == 1
    channel, body = redis.published[0]
    assert channel == "analysis:job:job-123"
    assert json.loads(body) == {"status": "completed", "provider": "ocr_fast"}


async def test_worker_acks_and_publishes_failed_event_when_handler_raises() -> None:
    redis = FakeRedis(
        messages=[
            (
                b"isfitness:analysis:jobs",
                [
                    (
                        b"1700000000001-0",
                        {b"job_id": b"job-err", b"image_id": b"img-999"},
                    )
                ],
            )
        ]
    )

    async def failing_handler(_: dict[str, Any]) -> dict[str, Any]:
        raise RuntimeError("sensitive internal trace /etc/passwd")

    worker = AnalysisWorker(redis_client=redis, handler=failing_handler)
    processed = await worker.process_once()

    assert processed == 1
    assert redis.acked == [("isfitness:analysis:jobs", "ocr-workers", "1700000000001-0")]
    assert len(redis.published) == 1
    channel, body = redis.published[0]
    assert channel == "analysis:job:job-err"
    event = json.loads(body)
    assert event == {"status": "failed", "error_code": "ocr_failed"}
    assert "sensitive" not in body
    assert "error" not in event


async def test_worker_run_stops_when_stop_called() -> None:
    redis = FakeRedis(
        messages=[
            (
                b"isfitness:analysis:jobs",
                [(b"1-0", {b"job_id": b"job-stop"})],
            )
        ]
    )
    worker_ref: list[AnalysisWorker] = []

    async def stopping_handler(_: dict[str, Any]) -> dict[str, Any]:
        worker_ref[0].stop()
        return {"status": "completed"}

    worker = AnalysisWorker(redis_client=redis, handler=stopping_handler)
    worker_ref.append(worker)
    await worker.run()

    assert redis.created_groups == [("isfitness:analysis:jobs", "ocr-workers", "0", True)]
    assert redis.acked == [("isfitness:analysis:jobs", "ocr-workers", "1-0")]
