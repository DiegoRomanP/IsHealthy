from __future__ import annotations

import json

from isfitness.application.dtos import AnalysisDTO, AnalysisJobDTO
from isfitness.application.errors import (
    BusinessValidationError,
    ForbiddenError,
    NotFoundError,
)
from isfitness.application.mappers import build_analysis_dto, build_analysis_job_dto
from isfitness.application.use_cases.analyze_product_photo import VISUAL_DISCLAIMER
from isfitness.domain.ports.clock import Clock
from isfitness.domain.ports.job_queue import AnalysisJobPayload, AnalysisJobQueue
from isfitness.domain.ports.repositories import (
    AnalysisJobRepository,
    ProductRepository,
)


class ConfirmVisualMatch:
    def __init__(
        self,
        jobs: AnalysisJobRepository,
        products: ProductRepository,
        job_queue: AnalysisJobQueue,
        clock: Clock,
    ) -> None:
        self._jobs = jobs
        self._products = products
        self._job_queue = job_queue
        self._clock = clock

    async def execute(
        self,
        actor_id: str,
        job_id: str,
        *,
        action: str,
        product_id: str | None = None,
    ) -> tuple[AnalysisDTO | None, AnalysisJobDTO]:
        job = await self._jobs.get(job_id)
        if job is None:
            raise NotFoundError("Trabajo de análisis no encontrado")
        if job.user_id != actor_id:
            raise ForbiddenError("No tienes permiso para confirmar este análisis")

        now = self._clock.now()
        if action == "confirm":
            if not product_id or not product_id.strip():
                raise BusinessValidationError(
                    "product_id es requerido para confirmar el producto"
                )
            product = await self._products.get(product_id.strip())
            if product is None:
                raise NotFoundError("Producto no encontrado")
            await self._products.bump_analysis_count(product.id)
            updated = await self._jobs.update_status(
                job.id, "completed", now, result_product_id=product.id
            )
            if updated is None:
                raise NotFoundError("Trabajo de análisis no encontrado")
            job_dto = build_analysis_job_dto(updated)
            event_payload = json.dumps(
                {
                    "id": job.id,
                    "status": "completed",
                    "result_product_id": product.id,
                }
            ).encode("utf-8")
            await self._job_queue.publish_event(job.id, event_payload)
            analysis_dto = build_analysis_dto(product, cached=True).model_copy(
                update={
                    "recognition_source": "visual",
                    "requires_confirmation": False,
                    "disclaimer": VISUAL_DISCLAIMER,
                    "job_id": job.id,
                    "status": "completed",
                }
            )
            return analysis_dto, job_dto

        if action == "force_ocr":
            updated = await self._jobs.update_status(job.id, "queued", now)
            if updated is None:
                raise NotFoundError("Trabajo de análisis no encontrado")
            await self._job_queue.enqueue(
                AnalysisJobPayload(
                    job_id=job.id,
                    user_id=actor_id,
                    image_id=job.image_id,
                    content_type="image/webp",
                    barcode=job.barcode,
                    force_ocr=True,
                )
            )
            event_payload = json.dumps({"id": job.id, "status": "queued"}).encode(
                "utf-8"
            )
            await self._job_queue.publish_event(job.id, event_payload)
            return None, build_analysis_job_dto(updated)

        raise BusinessValidationError("Acción inválida; usa 'confirm' o 'force_ocr'")
