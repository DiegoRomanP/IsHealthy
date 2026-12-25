"""Excepciones de dominio/aplicación → mapeadas a HTTP en presentation/.

Los códigos siguen .docs/backend/api.md §2: 400 VALIDATION_ERROR, 401 UNAUTHORIZED,
403 FORBIDDEN, 404 NOT_FOUND, 409 ALREADY_EXISTS, 413 PAYLOAD_TOO_LARGE,
415 UNSUPPORTED_MEDIA_TYPE, 422 EXTRACTION_FAILED, 429 RATE_LIMITED,
500 INTERNAL_ERROR.
"""
from __future__ import annotations


class AppError(Exception):
    """Error controlado con shape {detail, code} garantizado."""

    code = "INTERNAL_ERROR"

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class BusinessValidationError(AppError):
    code = "VALIDATION_ERROR"


class InvalidCursorError(BusinessValidationError):
    """Cursor opaco malformado → 400 VALIDATION_ERROR."""


class UnauthorizedError(AppError):
    code = "UNAUTHORIZED"


class ForbiddenError(AppError):
    code = "FORBIDDEN"


class NotFoundError(AppError):
    code = "NOT_FOUND"


class ImageNotFoundError(NotFoundError):
    """image_id inexistente → 404 IMAGE_NOT_FOUND (.docs/backend/api.md §11)."""

    code = "IMAGE_NOT_FOUND"


class AlreadyExistsError(AppError):
    code = "ALREADY_EXISTS"


class RateLimitedError(AppError):
    """Estructura lista (429 RATE_LIMITED); sin rate limiter real aún."""
    code = "RATE_LIMITED"


class PayloadTooLargeError(AppError):
    """Imagen > 8 MB → 413 PAYLOAD_TOO_LARGE (.docs/backend/api.md §9)."""

    code = "PAYLOAD_TOO_LARGE"


class UnsupportedMediaTypeError(AppError):
    """Content-Type no soportado (jpeg/png/webp) → 415 (.docs/backend/api.md §9)."""

    code = "UNSUPPORTED_MEDIA_TYPE"


class ExtractionFailedError(AppError):
    """El extractor no logró leer el envase → 422 EXTRACTION_FAILED."""

    code = "EXTRACTION_FAILED"
