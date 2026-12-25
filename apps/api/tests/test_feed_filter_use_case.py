from __future__ import annotations

from datetime import datetime, timezone

import pytest

from isfitness.application.errors import BusinessValidationError, NotFoundError
from isfitness.domain.entities.product import Product
from tests.conftest import make_user

NOW = datetime(2026, 12, 25, 3, 0, 0, tzinfo=timezone.utc)


def _product(product_id: str, score: int, name: str) -> Product:
    return Product(
        id=product_id,
        name=name,
        brand="Brand",
        fingerprint=f"fp-{product_id}",
        created_at=NOW,
        score=score,
        classification="saludable" if score >= 70 else "no_saludable",
    )


async def test_create_post_with_post_type_and_alternative_product(
    create_post, get_post, users, products
):
    author = await users.add(make_user())
    bad = await products.add(_product("p_bad", 28, "Barrita Azucar"))
    alt = await products.add(_product("p_alt", 82, "Barrita Avena"))

    created = await create_post.execute(
        author,
        content="Ojo con el claim integral",
        image_id=None,
        product_id=bad.id,
        post_type="misleading_claim",
        alternative_product_id=alt.id,
    )
    assert created.post_type == "misleading_claim"
    assert created.alternative_product is not None
    assert created.alternative_product.id == alt.id

    loaded = await get_post.execute(viewer_id=author.id, post_id=created.id)
    assert loaded.post_type == "misleading_claim"
    assert loaded.alternative_product is not None
    assert loaded.alternative_product.id == alt.id


async def test_create_post_unknown_alternative_product_raises_404(create_post, users):
    author = await users.add(make_user())
    with pytest.raises(NotFoundError):
        await create_post.execute(
            author,
            content="Mejor alternativa",
            image_id=None,
            product_id=None,
            post_type="alternative",
            alternative_product_id="missing_alt",
        )


async def test_create_post_invalid_post_type_rejected(create_post, users):
    author = await users.add(make_user())
    with pytest.raises(BusinessValidationError):
        await create_post.execute(
            author,
            content="test",
            image_id=None,
            product_id=None,
            post_type="not_a_type",
        )


async def test_get_feed_filters_by_post_type_with_isolated_cache_keys(
    create_post, get_feed, users, products, feed_cache
):
    author = await users.add(make_user())
    alt = await products.add(_product("p_alt", 85, "Yogur Natural"))

    p_warn = await create_post.execute(
        author,
        content="Alerta sodio",
        image_id=None,
        product_id=None,
        post_type="warning",
    )
    p_alt = await create_post.execute(
        author,
        content="Buen reemplazo",
        image_id=None,
        product_id=None,
        post_type="alternative",
        alternative_product_id=alt.id,
    )

    page_all = await get_feed.execute(viewer_id=author.id, cursor=None, limit=20)
    page_warn = await get_feed.execute(
        viewer_id=author.id, cursor=None, limit=20, post_type="warning"
    )
    page_alt = await get_feed.execute(
        viewer_id=author.id, cursor=None, limit=20, post_type="alternative"
    )

    assert {p.id for p in page_all.posts} == {p_warn.id, p_alt.id}
    assert [p.id for p in page_warn.posts] == [p_warn.id]
    assert [p.id for p in page_alt.posts] == [p_alt.id]
    assert page_alt.posts[0].alternative_product is not None
    assert page_alt.posts[0].alternative_product.id == alt.id

    keys = list(feed_cache.pages.keys())
    assert any("type=all" in k for k in keys)
    assert any("type=warning" in k for k in keys)
    assert any("type=alternative" in k for k in keys)
