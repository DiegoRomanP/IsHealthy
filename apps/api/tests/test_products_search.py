"""GET /api/v1/products: búsqueda por nombre/marca + cursor + detalle.

SearchProducts: substring case-insensitive en name/brand, q vacío =
recientes, keyset (created_at DESC, id DESC). GetProduct: 404 si no existe.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from isfitness.application.cursor import decode_cursor
from isfitness.application.errors import NotFoundError
from isfitness.application.use_cases.get_product import GetProduct
from isfitness.application.use_cases.search_products import SearchProducts
from isfitness.domain.entities.product import Product
from isfitness.domain.scoring.fingerprint import compute_fingerprint
from tests.fakes import FakeProductRepository

_BASE = datetime(2026, 12, 17, 3, 0, 0, tzinfo=timezone.utc)


def _make_product(
    pid: str,
    name: str,
    brand: str,
    minutes: int,
    score: int = 50,
) -> Product:
    return Product(
        id=pid,
        name=name,
        brand=brand,
        fingerprint=compute_fingerprint(name, brand),
        created_at=_BASE + timedelta(minutes=minutes),
        score=score,
        classification="moderado",
    )


def _seeded() -> tuple[SearchProducts, GetProduct, list[Product]]:
    rows = [
        _make_product("p01", "Yogur fresa", "Lácteos Los Prados", 0, score=32),
        _make_product("p02", "Lentejas cocidas", "Legumbres del Sur", 1, score=69),
        _make_product("p03", "Barrita de cereal Crunchy", "NutriBar", 2, score=28),
    ]
    repo = FakeProductRepository(rows)
    return SearchProducts(repo), GetProduct(repo), rows


async def test_search_por_nombre_case_insensitive():
    search, _, _ = _seeded()
    page = await search.execute("YOGUR", None, 20)
    assert [p.id for p in page.products] == ["p01"]
    assert page.next_cursor is None


async def test_search_por_marca():
    search, _, _ = _seeded()
    page = await search.execute("nutribar", None, 20)
    assert [p.id for p in page.products] == ["p03"]
    page = await search.execute("del sur", None, 20)  # marca de las lentejas
    assert [p.id for p in page.products] == ["p02"]


async def test_search_q_vacio_devuelve_recientes():
    search, _, _ = _seeded()
    page = await search.execute(None, None, 20)
    # (created_at DESC, id DESC): p03 (min 2) → p02 (min 1) → p01 (min 0)
    assert [p.id for p in page.products] == ["p03", "p02", "p01"]
    summary = page.products[0]
    assert (summary.name, summary.brand, summary.score, summary.classification) == (
        "Barrita de cereal Crunchy",
        "NutriBar",
        28,
        "moderado",
    )


async def test_search_sin_resultados():
    search, _, _ = _seeded()
    page = await search.execute("pizza", None, 20)
    assert page.products == [] and page.next_cursor is None


async def test_search_cursor_pagination():
    search, _, rows = _seeded()
    page1 = await search.execute(None, None, 2)
    assert [p.id for p in page1.products] == ["p03", "p02"]
    assert page1.next_cursor is not None

    # El cursor es opaco pero decodifica a la clave keyset del último ítem.
    created_at, entity_id = decode_cursor(page1.next_cursor)
    assert (created_at, entity_id) == (rows[1].created_at, "p02")

    page2 = await search.execute(None, page1.next_cursor, 2)
    assert [p.id for p in page2.products] == ["p01"]
    assert page2.next_cursor is None


async def test_get_producto_existente():
    _, get_product, _ = _seeded()
    product = await get_product.execute("p02")
    assert product.name == "Lentejas cocidas"
    assert product.score == 69


async def test_get_producto_inexistente_lanza_404():
    _, get_product, _ = _seeded()
    with pytest.raises(NotFoundError):
        await get_product.execute("no-existe")
