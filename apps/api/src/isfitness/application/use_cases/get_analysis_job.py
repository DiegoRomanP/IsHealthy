from __future__ import annotations

from isfitness.application.dtos import AnalysisJobDTO
from isfitness.application.errors import ForbiddenError, NotFoundError
from isfitness.application.mappers import build_analysis_job_dto
from isfitness.domain.ports.repositories import AnalysisJobRepository


class GetAnalysisJob:
    def __init__(self, jobs: AnalysisJobRepository) -> None:
        self._jobs = jobs

    async def execute(self, actor_id: str, job_id: str) -> AnalysisJobDTO:
        job = await self._jobs.get(job_id)
        if job is None:
            raise NotFoundError("Trabajo de análisis no encontrado")
        if job.user_id != actor_id:
            raise ForbiddenError("No tienes permiso para ver este análisis")
        return build_analysis_job_dto(job)
