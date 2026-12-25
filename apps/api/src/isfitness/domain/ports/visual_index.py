from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True, slots=True)
class VisualEmbeddingRecord:
    id: str
    product_id: str
    image_id: str
    phash: int
    embedding: tuple[float, ...]
    model_version: str
    created_at: datetime
    view_type: str = "front"


@dataclass(frozen=True, slots=True)
class VisualMatch:
    product_id: str
    similarity: float
    image_id: str


class VisualIndexRepository(Protocol):
    async def add_embedding(self, record: VisualEmbeddingRecord) -> None: ...

    async def find_by_phash(
        self, phash: int, max_hamming_distance: int = 4
    ) -> list[VisualMatch]: ...

    async def search_similar(
        self,
        embedding: tuple[float, ...],
        model_version: str,
        limit: int = 5,
        min_similarity: float = 0.0,
    ) -> list[VisualMatch]: ...
