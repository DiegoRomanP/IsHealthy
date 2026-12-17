"""Router images: POST /api/v1/images · GET /api/v1/images/{id} (docs/api.md §11).

- POST: Bearer requerido; multipart "image" (jpeg/png/webp, máx 8 MB) →
  201 {image_id, url}. url = "/api/v1/images/{image_id}" (los clientes
  renderizan con GET).
- GET: público — los clientes lo usan directamente como <img src> /
  <Image source> sin Authorization; devuelve los BYTES con su
  Content-Type, 404 IMAGE_NOT_FOUND si no existe.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Response, UploadFile, status

from isfitness.application.errors import (
    BusinessValidationError,
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
)
from isfitness.application.use_cases.get_image import GetImage
from isfitness.application.use_cases.upload_image import UploadImage
from isfitness.domain.entities.user import User
from isfitness.presentation.dependencies import (
    get_current_user,
    get_get_image,
    get_upload_image,
)
from isfitness.presentation.schemas.images import ImageUploadResponse

router = APIRouter(prefix="/images", tags=["images"])

MAX_IMAGE_BYTES = 8 * 1024 * 1024  # 8 MB (docs/api.md §11)
ALLOWED_CONTENT_TYPES = ("image/jpeg", "image/png", "image/webp")


@router.post("", response_model=ImageUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_image(
    image: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    upload: UploadImage = Depends(get_upload_image),
) -> ImageUploadResponse:
    content_type = image.content_type or ""
    if content_type not in ALLOWED_CONTENT_TYPES:
        raise UnsupportedMediaTypeError("Formato no soportado: usa JPEG, PNG o WebP.")
    # Chequeo ANTES de materializar el cuerpo: rechaza >8 MB sin leer el
    # stream completo (tamaño declarado del part, conocido por Starlette).
    if image.size is not None and image.size > MAX_IMAGE_BYTES:
        raise PayloadTooLargeError("La imagen supera el máximo de 8 MB.")
    data = await image.read()
    if not data:
        raise BusinessValidationError("La imagen está vacía.")
    if len(data) > MAX_IMAGE_BYTES:
        raise PayloadTooLargeError("La imagen supera el máximo de 8 MB.")
    image_id = await upload.execute(data, content_type)
    return ImageUploadResponse(image_id=image_id, url=f"/api/v1/images/{image_id}")


@router.get("/{image_id}")
async def get_image(
    image_id: str,
    get_image_use_case: GetImage = Depends(get_get_image),
) -> Response:
    stored = await get_image_use_case.execute(image_id)
    return Response(content=stored.data, media_type=stored.content_type)
