"""Manejo de errores centralizado → shape único {detail, code}.

Mapeo según .docs/backend/api.md §2: 400 VALIDATION_ERROR, 401 UNAUTHORIZED,
403 FORBIDDEN, 404 NOT_FOUND, 409 ALREADY_EXISTS, 413 PAYLOAD_TOO_LARGE,
415 UNSUPPORTED_MEDIA_TYPE, 422 EXTRACTION_FAILED, 429 RATE_LIMITED,
500 INTERNAL_ERROR.
"""
from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from isfitness.application.errors import (
    AlreadyExistsError,
    AppError,
    ExtractionFailedError,
    ForbiddenError,
    ImageNotFoundError,
    InvalidCursorError,
    NotFoundError,
    PayloadTooLargeError,
    RateLimitedError,
    UnauthorizedError,
    UnsupportedMediaTypeError,
)

logger = logging.getLogger("isfitness.errors")

_ERROR_STATUS: dict[str, tuple[int, str]] = {
    UnauthorizedError.code: (401, "UNAUTHORIZED"),
    ForbiddenError.code: (403, "FORBIDDEN"),
    NotFoundError.code: (404, "NOT_FOUND"),
    ImageNotFoundError.code: (404, "IMAGE_NOT_FOUND"),
    AlreadyExistsError.code: (409, "ALREADY_EXISTS"),
    PayloadTooLargeError.code: (413, "PAYLOAD_TOO_LARGE"),
    UnsupportedMediaTypeError.code: (415, "UNSUPPORTED_MEDIA_TYPE"),
    ExtractionFailedError.code: (422, "EXTRACTION_FAILED"),
    RateLimitedError.code: (429, "RATE_LIMITED"),
    InvalidCursorError.code: (400, "VALIDATION_ERROR"),
}


def _error_response(status: int, code: str, detail: str) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"detail": detail, "code": code},
        media_type="application/json; charset=utf-8",
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def _validation_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        errors = exc.errors()
        if errors:
            first = errors[0]
            loc = ".".join(str(part) for part in first.get("loc", ()) if part != "body")
            detail = f"{loc}: {first.get('msg', 'request inválido')}".lstrip(": ")
        else:
            detail = "Request inválido"
        return _error_response(400, "VALIDATION_ERROR", detail)

    @app.exception_handler(AppError)
    async def _app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        status, code = _ERROR_STATUS.get(exc.code, (500, "INTERNAL_ERROR"))
        return _error_response(status, code, exc.detail)

    @app.exception_handler(Exception)
    async def _unhandled_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "Error no controlado en %s %s", request.method, request.url.path
        )
        return _error_response(500, "INTERNAL_ERROR", "Error interno del servidor")
