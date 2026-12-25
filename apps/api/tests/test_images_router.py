"""Router GET /images/{id}: ETag y If-None-Match (débil, lista, comodín)."""
from __future__ import annotations

import hashlib

import httpx
from fastapi import FastAPI

from isfitness.application.use_cases.get_image import GetImage
from isfitness.presentation.dependencies import get_get_image
from isfitness.presentation.routers import images
from tests.fakes import FakePostImageStorage

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"p" * 16


def _app(storage: FakePostImageStorage) -> FastAPI:
    app = FastAPI()
    app.include_router(images.router, prefix="/api/v1")
    app.dependency_overrides[get_get_image] = lambda: GetImage(storage)
    return app


async def _get(app: FastAPI, image_id: str, headers: dict[str, str] | None = None):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(f"/api/v1/images/{image_id}", headers=headers or {})


async def test_get_image_devuelve_etag_y_304_con_lista_y_etag_debil():
    storage = FakePostImageStorage()
    image_id = await storage.save_post_image(PNG_BYTES, "image/png")
    etag = f'"{hashlib.sha256(PNG_BYTES).hexdigest()}"'
    app = _app(storage)

    ok = await _get(app, image_id)
    assert ok.status_code == 200
    assert ok.content == PNG_BYTES
    assert ok.headers["etag"] == etag

    exact = await _get(app, image_id, {"If-None-Match": etag})
    assert exact.status_code == 304

    weak = await _get(app, image_id, {"If-None-Match": f"W/{etag}"})
    assert weak.status_code == 304

    listed = await _get(app, image_id, {"If-None-Match": f'"otro", W/{etag}'})
    assert listed.status_code == 304

    wildcard = await _get(app, image_id, {"If-None-Match": "*"})
    assert wildcard.status_code == 304

    mismatch = await _get(app, image_id, {"If-None-Match": '"no-coincide"'})
    assert mismatch.status_code == 200
    assert mismatch.content == PNG_BYTES
