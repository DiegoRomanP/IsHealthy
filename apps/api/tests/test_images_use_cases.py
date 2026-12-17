"""Imágenes de posts: upload → image_id, GET por id, y validación en CreatePost."""
from __future__ import annotations

import pytest

from isfitness.application.errors import ImageNotFoundError
from isfitness.application.use_cases.create_post import CreatePost
from isfitness.application.use_cases.get_image import is_image_id
from tests.conftest import make_post, make_user

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"0" * 32  # firma PNG + relleno arbitrario


async def test_upload_image_returns_image_id(upload_image):
    image_id = await upload_image.execute(PNG_BYTES, "image/png")
    assert is_image_id(image_id)


async def test_get_image_roundtrip(upload_image, get_image):
    image_id = await upload_image.execute(PNG_BYTES, "image/png")
    stored = await get_image.execute(image_id)
    assert stored.data == PNG_BYTES
    assert stored.content_type == "image/png"


async def test_get_image_unknown_id_raises_404(get_image):
    from isfitness.application.errors import NotFoundError

    with pytest.raises(NotFoundError) as exc_info:
        await get_image.execute("a" * 25)
    assert exc_info.value.code == "IMAGE_NOT_FOUND"


async def test_get_image_malformed_id_raises_404(get_image):
    with pytest.raises(ImageNotFoundError):
        await get_image.execute("../etc/passwd")
    with pytest.raises(ImageNotFoundError):
        await get_image.execute("")


async def test_create_post_with_valid_image_id(create_post, upload_image, users, posts):
    author = await users.add(make_user())
    image_id = await upload_image.execute(PNG_BYTES, "image/png")
    dto = await create_post.execute(
        author, content="con foto", image_id=image_id, product_id=None
    )
    assert dto.image_id == image_id


async def test_create_post_with_unknown_image_id_raises_404(
    upload_image, users, posts, products, images, feed_cache, clock
):
    author = await users.add(make_user())
    bogus = "z" * 25  # formato válido, nunca subido
    with pytest.raises(ImageNotFoundError):
        await CreatePost(posts, products, images, feed_cache, clock).execute(
            author, content="foto fantasma", image_id=bogus, product_id=None
        )
    # Nada se publicó.
    assert not posts._by_id  # noqa: SLF001 — aserción directa sobre el fake
