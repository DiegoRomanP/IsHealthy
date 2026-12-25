"""AnalyzeProductPhoto + ScoreProduct: extracción → match → score → persist.

El fake extractor es determinista (sha256 de la imagen elige fixture, sin
red): primera llamada extrae y persiste (cached=False); la misma foto
segunda vez → cache hit (cached=True) SIN segunda extracción; una foto
distinta del mismo producto → dedupe por fingerprint (cached=True).
"""
from __future__ import annotations

from decimal import Decimal

from isfitness.application.use_cases.analyze_product_photo import AnalyzeProductPhoto
from isfitness.application.use_cases.score_product import ScoreProduct
from isfitness.domain.entities.nutrition import NutritionPerServing
from isfitness.domain.scoring.fingerprint import compute_fingerprint
from isfitness.infrastructure.vision.fake_extractor import (
    DEFAULT_FIXTURES,
    FakeGeminiExtractor,
)
from tests.fakes import (
    FakeAnalysisCache,
    FakeClock,
    FakeImageStorage,
    FakeIngredientRepository,
    FakeProductRepository,
)
from tests.table import make_table

BAR_FIXTURE = DEFAULT_FIXTURES[0]  # barrita §8 → score 28

EXPECTED_FINGERPRINT = compute_fingerprint(
    "Barrita de cereal Crunchy",
    "NutriBar",
    ("jarabe de maíz de alta fructosa", "harina de trigo integral"),
    NutritionPerServing(
        serving_size="40 g",
        calories_kcal=Decimal("180"),
        sugars_g=Decimal("8.2"),
        added_sugars_g=Decimal("6.0"),
        sodium_mg=Decimal("210"),
        saturated_fat_g=Decimal("1.2"),
        fiber_g=Decimal("2.0"),
        protein_g=Decimal("3.5"),
    ),
)


def _make_use_case() -> tuple[
    AnalyzeProductPhoto,
    FakeGeminiExtractor,
    FakeProductRepository,
    FakeImageStorage,
    FakeAnalysisCache,
]:
    extractor = FakeGeminiExtractor(fixtures=[BAR_FIXTURE])  # cualquier foto → barrita
    products = FakeProductRepository()
    storage = FakeImageStorage()
    cache = FakeAnalysisCache()
    use_case = AnalyzeProductPhoto(
        extractor=extractor,
        ingredients=FakeIngredientRepository(make_table()),
        products=products,
        storage=storage,
        analysis_cache=cache,
        clock=FakeClock(),
    )
    return use_case, extractor, products, storage, cache


async def test_primera_llamada_extrae_y_persiste():
    use_case, extractor, products, storage, cache = _make_use_case()

    dto = await use_case.execute(image=b"foto-1", content_type="image/jpeg")

    assert dto.cached is False
    assert dto.score == 28
    assert dto.classification == "no_saludable"
    assert dto.fingerprint == "sha256:" + EXPECTED_FINGERPRINT
    assert dto.product.id and dto.product.name == "Barrita de cereal Crunchy"
    assert [w.code for w in dto.warnings] == [
        "JARABE_DE_MAIZ_ALTA_FRUCTOSA",
        "ADDED_SUGARS",
        "SODIUM",
    ]
    assert extractor.calls == 1
    assert storage.calls == 1
    assert cache.set_analysis_calls == 1
    assert cache.set_fingerprint_calls == 1
    assert products.get_by_fingerprint_calls == 1

    persisted = await products.get(dto.product.id)
    assert persisted is not None
    assert persisted.analysis_count == 1
    assert persisted.fingerprint == EXPECTED_FINGERPRINT


async def test_segunda_llamada_misma_foto_es_cached_sin_reextraer():
    use_case, extractor, products, storage, cache = _make_use_case()
    first = await use_case.execute(image=b"foto-1", content_type="image/jpeg")
    assert first.cached is False

    second = await use_case.execute(image=b"foto-1", content_type="image/jpeg")

    assert second.cached is True
    assert second.score == 28 and second.classification == "no_saludable"
    assert second.product.id == first.product.id
    assert extractor.calls == 1  # SIN segunda extracción (cache de imagen)
    assert storage.calls == 1  # ni segundo upload
    assert cache.set_analysis_calls == 1  # ya estaba cacheada
    assert cache.set_fingerprint_calls == 1
    # Cache hit completo: ni SELECT ni UPDATE de análisis en PostgreSQL.
    assert products.get_by_fingerprint_calls == 1
    assert products.bump_calls == 0
    assert second.warnings == first.warnings
    assert second.product.id == first.product.id

    persisted = await products.get(first.product.id)
    assert persisted is not None and persisted.analysis_count == 1


async def test_foto_distinta_mismo_producto_dedupe_por_fingerprint():
    use_case, extractor, products, storage, cache = _make_use_case()
    first = await use_case.execute(image=b"foto-1", content_type="image/jpeg")

    # Otra foto (otro hash) del mismo producto: se extrae una vez más…
    second = await use_case.execute(image=b"foto-otra", content_type="image/jpeg")

    assert extractor.calls == 2  # extrajo (no había cache para esta foto)
    assert second.cached is True  # …pero el fingerprint ya existía en Redis
    assert second.product.id == first.product.id
    assert cache.set_fingerprint_calls == 2  # ambas fotos apuntan ahora al producto
    assert cache.set_analysis_calls == 1  # el análisis ya estaba cacheado
    assert products.get_by_fingerprint_calls == 1  # hit Redis sin tocar DB
    assert products.bump_calls == 0
    assert storage.calls == 1  # no se subió la segunda foto

    all_rows = await products.search(None, None, 10)
    assert len(all_rows) == 1  # no se creó un segundo producto
    assert all_rows[0].analysis_count == 1


async def test_score_product_es_puro_y_reutilizable():
    extractor = FakeGeminiExtractor(fixtures=[BAR_FIXTURE])
    use_case = ScoreProduct(FakeIngredientRepository(make_table()))

    extracted = await extractor.extract(b"cualquier", "image/jpeg")
    health = await use_case.execute(extracted)
    assert (health.score, health.classification) == (28, "no_saludable")

    # Determinista: mismas datos → mismo score.
    again = await use_case.execute(await extractor.extract(b"cualquier", "image/jpeg"))
    assert again == health
