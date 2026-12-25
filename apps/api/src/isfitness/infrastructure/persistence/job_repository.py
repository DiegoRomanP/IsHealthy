from __future__ import annotations

from datetime import datetime

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from isfitness.domain.entities.analysis_job import AnalysisJob, VisualCandidate
from isfitness.infrastructure.persistence.models import AnalysisJobORM


def _candidates_to_json(candidates: tuple[VisualCandidate, ...]) -> list[dict]:
    return [
        {
            "product_id": c.product_id,
            "name": c.name,
            "brand": c.brand,
            "score": c.score,
            "classification": c.classification,
            "similarity": c.similarity,
            "image_id": c.image_id,
        }
        for c in candidates
    ]


def _candidates_from_json(data: list[dict] | None) -> tuple[VisualCandidate, ...]:
    return tuple(
        VisualCandidate(
            product_id=item["product_id"],
            name=item["name"],
            brand=item.get("brand"),
            score=item.get("score"),
            classification=item.get("classification"),
            similarity=float(item["similarity"]),
            image_id=item.get("image_id"),
        )
        for item in (data or [])
    )


def _job_from_orm(obj: AnalysisJobORM) -> AnalysisJob:
    return AnalysisJob(
        id=obj.id,
        user_id=obj.user_id,
        status=obj.status,
        image_id=obj.image_id,
        barcode=obj.barcode,
        result_product_id=obj.result_product_id,
        candidate_products=_candidates_from_json(obj.candidate_products),
        ocr_provider=obj.ocr_provider,
        latency_ms=obj.latency_ms,
        error_code=obj.error_code,
        created_at=obj.created_at,
        updated_at=obj.updated_at,
    )


class SqlAlchemyAnalysisJobRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, job: AnalysisJob) -> AnalysisJob:
        self._session.add(
            AnalysisJobORM(
                id=job.id,
                user_id=job.user_id,
                status=job.status,
                image_id=job.image_id,
                barcode=job.barcode,
                result_product_id=job.result_product_id,
                candidate_products=_candidates_to_json(job.candidate_products),
                ocr_provider=job.ocr_provider,
                latency_ms=job.latency_ms,
                error_code=job.error_code,
                created_at=job.created_at,
                updated_at=job.updated_at,
            )
        )
        await self._session.flush()
        return job

    async def get(self, job_id: str) -> AnalysisJob | None:
        obj = await self._session.get(AnalysisJobORM, job_id)
        return _job_from_orm(obj) if obj is not None else None

    async def update_status(
        self,
        job_id: str,
        status: str,
        updated_at: datetime,
        *,
        result_product_id: str | None = None,
        candidate_products: tuple[VisualCandidate, ...] | None = None,
        ocr_provider: str | None = None,
        latency_ms: int | None = None,
        error_code: str | None = None,
    ) -> AnalysisJob | None:
        values: dict[str, object] = {"status": status, "updated_at": updated_at}
        if result_product_id is not None:
            values["result_product_id"] = result_product_id
        if candidate_products is not None:
            values["candidate_products"] = _candidates_to_json(candidate_products)
        if ocr_provider is not None:
            values["ocr_provider"] = ocr_provider
        if latency_ms is not None:
            values["latency_ms"] = latency_ms
        if error_code is not None:
            values["error_code"] = error_code

        stmt = (
            update(AnalysisJobORM)
            .where(AnalysisJobORM.id == job_id)
            .values(**values)
            .returning(AnalysisJobORM)
        )
        result = await self._session.execute(stmt)
        obj = result.scalar_one_or_none()
        return _job_from_orm(obj) if obj is not None else None
