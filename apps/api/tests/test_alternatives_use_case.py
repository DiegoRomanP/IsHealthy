from __future__ import annotations

from datetime import datetime, timezone

import pytest

from isfitness.application.errors import NotFoundError
from isfitness.application.use_cases.get_product_alternatives import (
    GetProductAlternatives,
)
from isfitness.domain.entities.product import Product
from tests.fakes import FakeProductRepository

NOW = datetime(2026, 12, 25, 3, 0, 0, tzinfo=timezone.utc)


def _product(
    product_id: str,
    *,
    category: str | None = "barritas",
    score: int | None = 50,
    classification: str | None = "moderado",
) -> Product:
    return Product(
        id=product_id,
        name=f"Product {product_id}",
        brand="Brand",
        fingerprint=f"fp-{product_id}",
        created_at=NOW,
        score=score,
        classification=classification,
        category=category,
    )


async def test_alternatives_unknown_product_raises_404():
    use_case = GetProductAlternatives(FakeProductRepository())
    with pytest.raises(NotFoundError):
        await use_case.execute("missing")


async def test_alternatives_empty_when_product_has_no_category():
    repo = FakeProductRepository(
        [_product("p1", category=None, score=30), _product("p2", category=None, score=90)]
    )
    use_case = GetProductAlternatives(repo)

    result = await use_case.execute("p1")

    assert result.alternatives == []


async def test_alternatives_returns_only_strictly_higher_same_category_excluding_self():
    target = _product("target", category="barritas", score=50)
    equal_score = _product("equal", category="barritas", score=50)
    lower_score = _product("lower", category="barritas", score=40)
    other_category = _product("other", category="yogures", score=95)
    better_a = _product("better_a", category="barritas", score=80, classification="saludable")
    better_b = _product("better_b", category="barritas", score=65, classification="moderado")

    repo = FakeProductRepository(
        [target, equal_score, lower_score, other_category, better_a, better_b]
    )
    use_case = GetProductAlternatives(repo)

    result = await use_case.execute("target", limit=10)

    assert [p.id for p in result.alternatives] == ["better_a", "better_b"]
