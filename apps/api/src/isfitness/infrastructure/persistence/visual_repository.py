from __future__ import annotations

import math

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from isfitness.domain.ports.visual_index import VisualEmbeddingRecord, VisualMatch


def _format_vector(values: tuple[float, ...]) -> str:
    for value in values:
        if not math.isfinite(value):
            raise ValueError("Embedding contains non-finite value")
    return "[" + ",".join(str(float(v)) for v in values) + "]"


def _to_signed_int64(value: int) -> int:
    masked = value & 0xFFFFFFFFFFFFFFFF
    return masked - (1 << 64) if masked >= (1 << 63) else masked


class SqlAlchemyVisualIndexRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_embedding(self, record: VisualEmbeddingRecord) -> None:
        stmt = text(
            "INSERT INTO product_visual_embeddings "
            "(id, product_id, image_id, phash, view_type, model_version, created_at, embedding) "
            "VALUES (:id, :product_id, :image_id, :phash, :view_type, :model_version, :created_at, "
            "CAST(:embedding AS vector))"
        )
        await self._session.execute(
            stmt,
            {
                "id": record.id,
                "product_id": record.product_id,
                "image_id": record.image_id,
                "phash": _to_signed_int64(record.phash),
                "view_type": record.view_type,
                "model_version": record.model_version,
                "created_at": record.created_at,
                "embedding": _format_vector(record.embedding),
            },
        )
        await self._session.flush()

    async def find_by_phash(
        self, phash: int, max_hamming_distance: int = 4
    ) -> list[VisualMatch]:
        stmt = text(
            "SELECT DISTINCT ON (product_id) product_id, image_id, "
            "bit_count(CAST((phash # :phash) AS bit(64))) AS dist "
            "FROM product_visual_embeddings "
            "WHERE bit_count(CAST((phash # :phash) AS bit(64))) <= :max_hamming "
            "ORDER BY product_id, dist ASC"
        )
        rows = (
            await self._session.execute(
                stmt,
                {
                    "phash": _to_signed_int64(phash),
                    "max_hamming": max_hamming_distance,
                },
            )
        ).all()
        matches = [
            VisualMatch(
                product_id=row.product_id,
                similarity=1.0 - (int(row.dist) / 64.0),
                image_id=row.image_id,
            )
            for row in rows
        ]
        matches.sort(key=lambda m: m.similarity, reverse=True)
        return matches

    async def search_similar(
        self,
        embedding: tuple[float, ...],
        model_version: str,
        limit: int = 5,
        min_similarity: float = 0.0,
    ) -> list[VisualMatch]:
        await self._session.execute(text("SET LOCAL hnsw.ef_search = 40"))
        stmt = text(
            "SELECT product_id, image_id, "
            "1 - (embedding <=> CAST(:embedding AS vector)) AS similarity "
            "FROM product_visual_embeddings "
            "WHERE model_version = :model_version "
            "AND 1 - (embedding <=> CAST(:embedding AS vector)) >= :min_similarity "
            "ORDER BY embedding <=> CAST(:embedding AS vector) ASC "
            "LIMIT :limit"
        )
        rows = (
            await self._session.execute(
                stmt,
                {
                    "embedding": _format_vector(embedding),
                    "model_version": model_version,
                    "min_similarity": min_similarity,
                    "limit": limit,
                },
            )
        ).all()
        return [
            VisualMatch(
                product_id=row.product_id,
                similarity=float(row.similarity),
                image_id=row.image_id,
            )
            for row in rows
        ]
