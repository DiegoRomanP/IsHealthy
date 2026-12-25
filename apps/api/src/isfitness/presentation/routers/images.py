"""Router images: POST /api/v1/images · GET /api/v1/images/{id} (.docs/backend/api.md §11).

- POST: Bearer requerido; multipart "image" (jpeg/png/webp, máx 8 MB) →
  201 {image_id, url}. url = "/api/v1/images/{image_id}" (los clientes
  renderizan con GET).
- GET: público — los clientes lo usan directamente como <img src> /
  <Image source> sin Authorization; devuelve los BYTES con su
  Content-Type, 404 IMAGE_NOT_FOUND si no existe.
"""
from __future__ import annotations

import hashlib

from fastapi import APIRouter, Depends, File, Request, Response, UploadFile, status
from isfitness.application.use_cases.get_image import GetImage
from isfitness.application.use_cases.upload_image import UploadImage
from isfitness.presentation.dependencies import (
    get_get_image,
    get_token_user_id,
    get_upload_image,
)
from isfitness.presentation.image_upload import read_validated_image
from isfitness.presentation.schemas.images import ImageUploadResponse

router = APIRouter(prefix="/images", tags=["images"])


def _etag_matches(if_none_match: str, etag: str) -> bool:
    """Compara If-None-Match (lista o comodín) con ETag por comparación débil."""
    for raw in if_none_match.split(","):
        candidate = raw.strip()
        if not candidate:
            continue
        if candidate == "*":
            return True
        if candidate.startswith("W/"):
            candidate = candidate[2:].strip()
        if candidate == etag:
            return True
    return False


@router.post("", response_model=ImageUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_image(
    image: UploadFile = File(...),
    _user_id: str = Depends(get_token_user_id),
    upload: UploadImage = Depends(get_upload_image),
) -> ImageUploadResponse:
    data, content_type = await read_validated_image(image)
    image_id = await upload.execute(data, content_type)
    return ImageUploadResponse(image_id=image_id, url=f"/api/v1/images/{image_id}")


@router.get("/{image_id}")
async def get_image(
    image_id: str,
    request: Request,
    get_image_use_case: GetImage = Depends(get_get_image),
) -> Response:
    stored = await get_image_use_case.execute(image_id)
    etag = f'"{hashlib.sha256(stored.data).hexdigest()}"'
    headers = {
        "Cache-Control": "public, max-age=31536000, immutable",
        "ETag": etag,
    }
    if_none_match = request.headers.get("if-none-match")
    if if_none_match and _etag_matches(if_none_match, etag):
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)
    return Response(
        content=stored.data,
        media_type=stored.content_type,
        headers=headers,
    )
