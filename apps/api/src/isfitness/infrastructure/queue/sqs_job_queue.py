from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from dataclasses import asdict
from typing import Any

from isfitness.domain.ports.job_queue import AnalysisJobPayload


class SqsAnalysisJobQueue:
    def __init__(
        self,
        queue_url: str,
        *,
        client: Any | None = None,
        region_name: str = "us-east-1",
    ) -> None:
        self._queue_url = queue_url
        self._client_instance = client
        self._region_name = region_name

    def _client(self) -> Any:
        if self._client_instance is None:
            import boto3

            self._client_instance = boto3.client("sqs", region_name=self._region_name)
        return self._client_instance

    async def enqueue(self, payload: AnalysisJobPayload) -> None:
        client = self._client()
        await asyncio.to_thread(
            client.send_message,
            QueueUrl=self._queue_url,
            MessageBody=json.dumps(asdict(payload)),
        )

    async def publish_event(self, job_id: str, payload: bytes) -> None:
        return None

    async def subscribe_events(self, job_id: str) -> AsyncIterator[bytes]:
        if False:
            yield b""
