from __future__ import annotations

import math
import struct
import time
import zlib
from decimal import Decimal

from isfitness.application.use_cases.analyze_product_photo import AnalyzeProductPhoto
from isfitness.domain.entities.nutrition import NutritionPerServing
from isfitness.domain.entities.product import Product
from isfitness.domain.ports.extractor import ExtractedProductData
from isfitness.domain.ports.visual_index import VisualEmbeddingRecord
from isfitness.domain.scoring.claims_auditor import audit_claims, extract_front_claims
from isfitness.domain.scoring.engine import score as score_product
from isfitness.domain.scoring.matching import match_ingredients
from isfitness.domain.scoring.nova import classify_nova
from isfitness.infrastructure.vision.fake_extractor import FakeGeminiExtractor
from ocr_worker.phash import compute_phash
from ocr_worker.siglip2_embedder import SigLip2OnnxEmbedder
from tests.fakes import (
    FakeAnalysisCache,
    FakeClock,
    FakeImageStorage,
    FakeIngredientRepository,
    FakeProductRepository,
    FakeVisualIndexRepository,
)
from tests.table import make_table

_ITERATIONS = 30
_STAGE0_BUDGET_MS = 50.0
_STAGE1_BUDGET_MS = 80.0
_STAGE2_BUDGET_MS = 250.0
_STAGE34_BUDGET_MS = 250.0


def _make_png(size: int = 64) -> bytes:
    row_len = 1 + size * 3
    framed = b"".join(
        b"\x00"
        + b"".join(
            bytes(((x * 7 + y * 13) % 256, 120, (x * 5) % 256))
            for x in range(size)
        )
        for y in range(size)
    )
    assert len(framed) == size * row_len

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(framed, 6))
        + chunk(b"IEND", b"")
    )


def _p95_ms(samples: list[float]) -> float:
    ordered = sorted(samples)
    index = max(0, math.ceil(0.95 * len(ordered)) - 1)
    return ordered[index]


class _PhashAdapter:
    def compute(self, image: bytes) -> int:
        return compute_phash(image)


def _sample_product(clock: FakeClock, barcode: str = "7501000000001") -> Product:
    return Product(
        id="prod_latency_benchmark_001",
        name="Arroz integral Especial",
        brand="BenchBrand",
        fingerprint="bench-fingerprint-001",
        created_at=clock.now(),
        score=34,
        classification="no_saludable",
        nutrition=NutritionPerServing(
            serving_size="50 g",
            calories_kcal=Decimal("180"),
            sugars_g=Decimal("2.0"),
            added_sugars_g=Decimal("1.0"),
            sodium_mg=Decimal("180"),
            saturated_fat_g=Decimal("0.6"),
            fiber_g=Decimal("1.2"),
            protein_g=Decimal("3.4"),
        ),
        ingredients=(),
        warnings=(),
        analysis_count=1,
        barcode=barcode,
        category="cereales",
        nova_group=4,
        front_claims=("integral",),
        claim_alerts=(),
        ocr_confidence=0.95,
        recognition_source="ocr_fast",
        verification_status="unverified",
    )


async def test_stage0_sha256_cache_latency_budget() -> None:
    image = _make_png()
    clock = FakeClock()
    extracted = {
        "name": "Yogur Natural Light",
        "brand": "BenchBrand",
        "ingredients": ["leche descremada", "azucar"],
        "nutrition": {
            "serving_size": "125 g",
            "calories_kcal": 90,
            "sugars_g": 11.0,
            "added_sugars_g": 5.0,
            "sodium_mg": 70,
            "saturated_fat_g": 0.5,
            "fiber_g": 0.0,
            "protein_g": 6.0,
        },
    }
    use_case = AnalyzeProductPhoto(
        extractor=FakeGeminiExtractor(fixtures=[extracted]),
        ingredients=FakeIngredientRepository(make_table()),
        products=FakeProductRepository(),
        storage=FakeImageStorage(),
        analysis_cache=FakeAnalysisCache(),
        clock=clock,
    )
    await use_case.execute(image=image, content_type="image/png")

    samples_ms: list[float] = []
    for _ in range(_ITERATIONS):
        start = time.perf_counter()
        dto = await use_case.execute(image=image, content_type="image/png")
        samples_ms.append((time.perf_counter() - start) * 1000.0)
        assert dto.cached is True

    p95 = _p95_ms(samples_ms)
    print(f"[latency] Stage 0 SHA-256 cache p95={p95:.3f}ms (budget < {_STAGE0_BUDGET_MS:.1f}ms)")
    assert p95 < _STAGE0_BUDGET_MS


async def test_stage1_local_barcode_latency_budget() -> None:
    clock = FakeClock()
    product = _sample_product(clock, barcode="7501000000001")
    products = FakeProductRepository([product])
    use_case = AnalyzeProductPhoto(
        extractor=FakeGeminiExtractor(),
        ingredients=FakeIngredientRepository(make_table()),
        products=products,
        storage=FakeImageStorage(),
        analysis_cache=FakeAnalysisCache(),
        clock=clock,
    )

    samples_ms: list[float] = []
    for idx in range(_ITERATIONS):
        unique_image = f"barcode-frame-{idx}".encode("ascii")
        start = time.perf_counter()
        dto = await use_case.execute(
            image=unique_image,
            content_type="image/png",
            barcode="7501000000001",
        )
        samples_ms.append((time.perf_counter() - start) * 1000.0)
        assert dto.recognition_source == "barcode"
        assert dto.cached is True

    p95 = _p95_ms(samples_ms)
    print(f"[latency] Stage 1 local barcode p95={p95:.3f}ms (budget < {_STAGE1_BUDGET_MS:.1f}ms)")
    assert p95 < _STAGE1_BUDGET_MS


class _SemanticEmbedder:
    def __init__(self, inner: SigLip2OnnxEmbedder) -> None:
        self._inner = inner

    @property
    def is_semantic(self) -> bool:
        return True

    @property
    def model_version(self) -> str:
        return "siglip2-bench-v1"

    def embed(self, image: bytes) -> tuple[float, ...]:
        return self._inner.embed(image)


async def test_stage2_siglip2_visual_match_latency_budget() -> None:
    image = _make_png()
    clock = FakeClock()
    embedder = _SemanticEmbedder(SigLip2OnnxEmbedder(model_path=""))
    phasher = _PhashAdapter()
    product = _sample_product(clock, barcode="7501000000009")
    products = FakeProductRepository([product])
    visual_index = FakeVisualIndexRepository()
    embedding = embedder.embed(image)
    image_phash = phasher.compute(image)
    await visual_index.add_embedding(
        VisualEmbeddingRecord(
            id="emb_latency_001",
            product_id=product.id,
            image_id="img_latency_001",
            phash=image_phash ^ ((1 << 32) - 1),
            embedding=embedding,
            model_version=embedder.model_version,
            created_at=clock.now(),
        )
    )
    use_case = AnalyzeProductPhoto(
        extractor=FakeGeminiExtractor(),
        ingredients=FakeIngredientRepository(make_table()),
        products=products,
        storage=FakeImageStorage(),
        analysis_cache=FakeAnalysisCache(),
        clock=clock,
        phasher=phasher,
        visual_embedder=embedder,
        visual_index=visual_index,
    )

    samples_ms: list[float] = []
    for _ in range(_ITERATIONS):
        start = time.perf_counter()
        dto = await use_case.execute(image=image, content_type="image/png")
        samples_ms.append((time.perf_counter() - start) * 1000.0)
        assert dto.recognition_source == "visual"
        assert dto.disclaimer

    p95 = _p95_ms(samples_ms)
    print(f"[latency] Stage 2 SigLIP 2 visual match p95={p95:.3f}ms (budget < {_STAGE2_BUDGET_MS:.1f}ms)")
    assert p95 < _STAGE2_BUDGET_MS


def test_stage34_scoring_claims_nova_latency_budget() -> None:
    table = make_table()
    extracted = ExtractedProductData(
        name="Arroz integral 100% Natural Light",
        brand="BenchBrand",
        ingredients=(
            "arroz blanco",
            "colorante caramelo E150d",
            "jarabe de maíz de alta fructosa",
            "maltodextrina",
            "saborizante artificial",
        ),
        nutrition=NutritionPerServing(
            serving_size="50 g",
            calories_kcal=Decimal("210"),
            sugars_g=Decimal("12.0"),
            added_sugars_g=Decimal("8.5"),
            sodium_mg=Decimal("460"),
            saturated_fat_g=Decimal("3.8"),
            fiber_g=Decimal("1.0"),
            protein_g=Decimal("3.0"),
        ),
        recognition_source="ocr_fast",
    )

    samples_ms: list[float] = []
    for _ in range(_ITERATIONS):
        start = time.perf_counter()
        matches = match_ingredients(extracted.ingredients, table)
        health = score_product(extracted, table, matches=matches)
        claims = extract_front_claims(extracted.name)
        alerts = audit_claims(
            extracted.name,
            claims,
            extracted.ingredients,
            matches,
            extracted.nutrition,
            score=health.score,
        )
        nova_group = classify_nova(extracted.ingredients, matches)
        samples_ms.append((time.perf_counter() - start) * 1000.0)
        assert alerts
        assert nova_group in (1, 2, 3, 4)

    p95 = _p95_ms(samples_ms)
    print(f"[latency] Stage 3/4 scoring+claims+NOVA p95={p95:.3f}ms (budget < {_STAGE34_BUDGET_MS:.1f}ms)")
    assert p95 < _STAGE34_BUDGET_MS
