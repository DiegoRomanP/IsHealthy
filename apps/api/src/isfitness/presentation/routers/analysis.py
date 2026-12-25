"""Router analysis: POST /api/v1/analysis (.docs/backend/api.md §9).

Multipart "image" (jpeg/png/webp, máx 8 MB). 202 análisis nuevo
(cached=false) · 200 cache hit (cached=true).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import JSONResponse

from isfitness.application.dtos import AnalysisDTO
from isfitness.application.use_cases.analyze_product_photo import AnalyzeProductPhoto
from isfitness.presentation.dependencies import (
    get_analyze_product_photo,
    get_token_user_id,
)
from isfitness.presentation.image_upload import read_validated_image
from isfitness.presentation.mappers import analysis_to_schema

router = APIRouter(prefix="/analysis", tags=["analysis"])

@router.post("")
async def analyze_photo(
    image: UploadFile = File(...),
    _user_id: str = Depends(get_token_user_id),
    analyze: AnalyzeProductPhoto = Depends(get_analyze_product_photo),
) -> JSONResponse:
    data, content_type = await read_validated_image(image)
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
