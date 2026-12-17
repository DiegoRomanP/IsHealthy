"""Router analysis: POST /api/v1/analysis (docs/api.md §9).

Multipart "image" (jpeg/png/webp, máx 8 MB). 202 análisis nuevo
(cached=false) · 200 cache hit (cached=true).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import JSONResponse

from isfitness.application.dtos import AnalysisDTO
from isfitness.application.errors import (
    BusinessValidationError,
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
)
from isfitness.application.use_cases.analyze_product_photo import AnalyzeProductPhoto
from isfitness.domain.entities.user import User
from isfitness.presentation.dependencies import (
    get_analyze_product_photo,
    get_current_user,
)
from isfitness.presentation.mappers import analysis_to_schema

router = APIRouter(prefix="/analysis", tags=["analysis"])

MAX_IMAGE_BYTES = 8 * 1024 * 1024  # 8 MB (docs/api.md §9)
ALLOWED_CONTENT_TYPES = ("image/jpeg", "image/png", "image/webp")


@router.post("")
async def analyze_photo(
    image: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    analyze: AnalyzeProductPhoto = Depends(get_analyze_product_photo),
) -> JSONResponse:
    content_type = image.content_type or ""
    if content_type not in ALLOWED_CONTENT_TYPES:
        raise UnsupportedMediaTypeError(
            "Formato no soportado: usa JPEG, PNG o WebP."
        )
    # Chequeo ANTES de materializar el cuerpo: rechaza >8 MB sin leer
    # el stream completo (tamaño declarado del part, conocido por Starlette).
    if image.size is not None and image.size > MAX_IMAGE_BYTES:
        raise PayloadTooLargeError("La imagen supera el máximo de 8 MB.")
    data = await image.read()
    if not data:
        raise BusinessValidationError("La imagen está vacía.")
    if len(data) > MAX_IMAGE_BYTES:
        raise PayloadTooLargeError("La imagen supera el máximo de 8 MB.")
    dto: AnalysisDTO = await analyze.execute(
        image=data, content_type=content_type
    )
    schema = analysis_to_schema(dto)
    status_code = 200 if dto.cached else 202
    return JSONResponse(
        status_code=status_code,
        content=schema.model_dump(mode="json"),  # fechas ISO-Z + floats
        media_type="application/json; charset=utf-8",
    )
