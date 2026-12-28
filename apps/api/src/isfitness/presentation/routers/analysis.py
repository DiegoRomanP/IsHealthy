from __future__ import annotations

import json
import re
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse

from isfitness.application.dtos import AnalysisDTO
from isfitness.application.errors import BusinessValidationError
from isfitness.application.use_cases.analyze_product_photo import AnalyzeProductPhoto
from isfitness.application.use_cases.confirm_visual_match import ConfirmVisualMatch
from isfitness.application.use_cases.get_analysis_job import GetAnalysisJob
from isfitness.domain.ports.job_queue import AnalysisJobQueue
from isfitness.presentation.dependencies import (
    get_analysis_job_queue,
    get_analyze_product_photo,
    get_confirm_visual_match,
    get_get_analysis_job,
    get_token_user_id,
)
from isfitness.presentation.image_upload import read_validated_image
from isfitness.presentation.mappers import analysis_job_to_schema, analysis_to_schema
from isfitness.presentation.schemas.analysis import (
    AnalysisJobSchema,
    ConfirmVisualMatchRequest,
    ConfirmVisualMatchResponse,
)

router = APIRouter(prefix="/analysis", tags=["analysis"])

_TERMINAL_JOB_STATUSES = frozenset({"completed", "failed", "needs_confirmation"})
_BARCODE_RE = re.compile(r"[0-9]{8,14}")


@router.post("")
async def analyze_photo(
    image: UploadFile | None = File(None),
    barcode: str | None = Form(None),
    ocr_text: str | None = Form(None),
    force_ocr: bool = Form(False),
    user_id: str = Depends(get_token_user_id),
    analyze: AnalyzeProductPhoto = Depends(get_analyze_product_photo),
) -> JSONResponse:
    cleaned_barcode: str | None = None
    if barcode is not None:
        candidate = barcode.strip()
        if candidate:
            if _BARCODE_RE.fullmatch(candidate) is None:
                raise BusinessValidationError(
                    "El código de barras debe contener entre 8 y 14 dígitos"
                )
            cleaned_barcode = candidate
    cleaned_ocr_text: str | None = None
    if ocr_text is not None:
        candidate_ocr = ocr_text.strip()
        if len(candidate_ocr) > 10000:
            raise BusinessValidationError(
                "El texto OCR supera el límite permitido de 10000 caracteres"
            )
        if candidate_ocr:
            cleaned_ocr_text = candidate_ocr
    if image is None and cleaned_ocr_text is None and cleaned_barcode is None:
        raise BusinessValidationError(
            "Debes proporcionar una imagen, texto OCR o un código de barras"
        )
    data: bytes | None = None
    content_type = "image/jpeg"
    if image is not None:
        data, content_type = await read_validated_image(image)
    dto: AnalysisDTO = await analyze.execute(
        image=data,
        content_type=content_type,
        barcode=cleaned_barcode,
        force_ocr=force_ocr,
        actor_id=user_id,
        ocr_text=cleaned_ocr_text,
    )
    schema = analysis_to_schema(dto)
    status_code = (
        202
        if (dto.status == "queued" or not (dto.cached or dto.requires_confirmation))
        else 200
    )
    return JSONResponse(
        status_code=status_code,
        content=schema.model_dump(mode="json"),
        media_type="application/json; charset=utf-8",
    )


@router.post("/jobs/{job_id}/confirm", response_model=ConfirmVisualMatchResponse)
async def confirm_visual_match(
    job_id: str,
    payload: ConfirmVisualMatchRequest,
    user_id: str = Depends(get_token_user_id),
    use_case: ConfirmVisualMatch = Depends(get_confirm_visual_match),
) -> ConfirmVisualMatchResponse:
    analysis_dto, job_dto = await use_case.execute(
        actor_id=user_id,
        job_id=job_id,
        action=payload.action,
        product_id=payload.product_id,
    )
    return ConfirmVisualMatchResponse(
        job=analysis_job_to_schema(job_dto),
        analysis=analysis_to_schema(analysis_dto) if analysis_dto is not None else None,
    )


@router.get("/jobs/{job_id}", response_model=AnalysisJobSchema)
async def get_analysis_job(
    job_id: str,
    user_id: str = Depends(get_token_user_id),
    use_case: GetAnalysisJob = Depends(get_get_analysis_job),
) -> AnalysisJobSchema:
    dto = await use_case.execute(actor_id=user_id, job_id=job_id)
    return analysis_job_to_schema(dto)


@router.get("/jobs/{job_id}/stream")
async def stream_analysis_job(
    job_id: str,
    user_id: str = Depends(get_token_user_id),
    use_case: GetAnalysisJob = Depends(get_get_analysis_job),
    job_queue: AnalysisJobQueue = Depends(get_analysis_job_queue),
) -> StreamingResponse:
    dto = await use_case.execute(actor_id=user_id, job_id=job_id)
    initial_payload = analysis_job_to_schema(dto).model_dump_json()

    async def event_stream() -> AsyncIterator[str]:
        yield f"data: {initial_payload}\n\n"
        if dto.status in _TERMINAL_JOB_STATUSES:
            return
        async for raw_event in job_queue.subscribe_events(job_id):
            text_event = raw_event.decode("utf-8")
            yield f"data: {text_event}\n\n"
            try:
                parsed = json.loads(text_event)
            except ValueError:
                continue
            if isinstance(parsed, dict) and parsed.get("status") in _TERMINAL_JOB_STATUSES:
                break

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
