from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class AnalysisJobPayload:
    job_id: str
    user_id: str
    image_id: str
    content_type: str
    barcode: str | None = None
    force_ocr: bool = False


class AnalysisJobQueue(Protocol):
    async def enqueue(self, payload: AnalysisJobPayload) -> None: ...

    async def publish_event(self, job_id: str, payload: bytes) -> None: ...

    def subscribe_events(self, job_id: str) -> AsyncIterator[bytes]: ...
