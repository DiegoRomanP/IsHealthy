from __future__ import annotations

import importlib.util
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

from isfitness.application.use_cases.analyze_product_photo import (
    BARCODE_DISCLAIMER,
    OCR_DISCLAIMER,
    VISUAL_DISCLAIMER,
    AnalyzeProductPhoto,
)
from isfitness.application.use_cases.confirm_visual_match import ConfirmVisualMatch
from isfitness.domain.entities.ingredient import Ingredient
from isfitness.domain.entities.nutrition import NutritionPerServing
from isfitness.domain.ports.extractor import ExtractedProductData
from isfitness.domain.ports.vision_pipeline import DetectedRegion, OcrLine
from isfitness.domain.scoring.label_parser import parse_ocr_label
from isfitness.infrastructure.vision.free_ocr_adapter import FreeOcrProductExtractor
from isfitness.presentation.dependencies import (
    get_analyze_product_photo,
    get_confirm_visual_match,
    get_token_user_id,
)
from isfitness.presentation.errors import register_exception_handlers
from isfitness.presentation.routers import analysis as analysis_router
from fastapi import FastAPI
import httpx
import pytest
from isfitness.application.errors import BusinessValidationError
from ocr_worker.phash import compute_phash
from ocr_worker.pipeline import FreeOcrPipeline
from ocr_worker.siglip2_embedder import SigLip2OnnxEmbedder
from tests.fakes import (
    FakeAnalysisCache,
    FakeAnalysisJobQueue,
    FakeAnalysisJobRepository,
    FakeClock,
    FakeImageStorage,
    FakeIngredientRepository,
    FakeProductRepository,
    FakeVisualIndexRepository,
)

_VERSIONS_DIR = Path(__file__).resolve().parents[2] / "alembic" / "versions"


def _load_catalog() -> list[Ingredient]:
    def _load(filename: str):
        spec = importlib.util.spec_from_file_location(filename, _VERSIONS_DIR / filename)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    m0002 = _load("0002_analysis.py")
    m0008 = _load("0008_expand_ingredients_catalog.py")
    rows = list(m0002._INGREDIENTS) + list(m0008._NEW_INGREDIENTS)
    result: list[Ingredient] = []
    for row in rows:
        aliases = tuple(row["aliases"])
        if row["id"] == "ing_03":
            aliases = tuple(a for a in aliases if a != "fructosa")
        result.append(
            Ingredient(
                id=row["id"],
                name=row["name"],
                aliases=aliases,
                category=row["category"],
                harm_score=row["harm_score"],
                description=row["description"],
                source=row["source"],
            )
        )
    return result


class _CountingExtractor:
    def __init__(self, data: ExtractedProductData) -> None:
        self._data = data
        self.calls = 0

    async def extract(self, image: bytes, content_type: str) -> ExtractedProductData:
        self.calls += 1
        return self._data


class _StaticBarcodeReader:
    def __init__(self, code: str | None) -> None:
        self._code = code

    def read(self, image: bytes) -> str | None:
        return self._code


class _StaticOffClient:
    def __init__(self, data: ExtractedProductData | None) -> None:
        self._data = data
        self.calls = 0

    async def fetch_by_barcode(self, barcode: str) -> ExtractedProductData | None:
        self.calls += 1
        return self._data


class _RealPhasher:
    def compute(self, image: bytes) -> int:
        return compute_phash(image)


class _StubRegionDetector:
    def detect(self, image: bytes) -> list[DetectedRegion]:
        return []


class _StubOcrEngine:
    def __init__(self, lines: list[OcrLine]) -> None:
        self._lines = lines

    def extract_lines(self, image: bytes) -> list[OcrLine]:
        return list(self._lines)


class _SemanticEmbedder:
    model_version = "siglip2-test-v1"
    is_semantic = True

    def __init__(self) -> None:
        self._inner = SigLip2OnnxEmbedder()

    def embed(self, image: bytes) -> tuple[float, ...]:
        return self._inner.embed(image)


class _FallbackVersionEmbedder:
    model_version = "fallback-hist-768-v1"
    is_semantic = True

    def embed(self, image: bytes) -> tuple[float, ...]:
        return (1.0, 0.0, 0.0)


class _MappingEmbedder:
    model_version = "stub-siglip2-v1"
    is_semantic = True

    def __init__(self, vectors: dict[bytes, tuple[float, ...]]) -> None:
        self._vectors = vectors

    def embed(self, image: bytes) -> tuple[float, ...]:
        return self._vectors[image]


def _sample_rice_data() -> ExtractedProductData:
    return ExtractedProductData(
        name="Arroz Integral Premium",
        brand="Dorado",
        ingredients=(
            "arroz blanco pulido",
            "colorante caramelo iv (E150d)",
            "benzoato de sodio",
            "sal",
        ),
        nutrition=NutritionPerServing(
            serving_size="50 g",
            calories_kcal=Decimal("180"),
            sugars_g=Decimal("0.5"),
            added_sugars_g=Decimal("0.0"),
            sodium_mg=Decimal("290"),
            saturated_fat_g=Decimal("0.4"),
            fiber_g=Decimal("1.0"),
            protein_g=Decimal("3.5"),
        ),
        barcode="7790000000012",
        category="arroz",
        ocr_confidence=0.92,
        recognition_source="ocr_fast",
    )


async def test_stage0_exact_sha256_cache_hit() -> None:
    extractor = _CountingExtractor(_sample_rice_data())
    use_case = AnalyzeProductPhoto(
        extractor=extractor,
        ingredients=FakeIngredientRepository(_load_catalog()),
        products=FakeProductRepository(),
        storage=FakeImageStorage(),
        analysis_cache=FakeAnalysisCache(),
        clock=FakeClock(),
    )
    first = await use_case.execute(image=b"img-sha", content_type="image/jpeg")
    second = await use_case.execute(image=b"img-sha", content_type="image/jpeg")
    assert first.cached is False
    assert second.cached is True
    assert second.disclaimer
    assert extractor.calls == 1


async def test_stage0_phash_near_duplicate_hit() -> None:
    products = FakeProductRepository()
    visual_index = FakeVisualIndexRepository()
    embedder = _SemanticEmbedder()
    phasher = _RealPhasher()
    extractor = _CountingExtractor(_sample_rice_data())
    use_case = AnalyzeProductPhoto(
        extractor=extractor,
        ingredients=FakeIngredientRepository(_load_catalog()),
        products=products,
        storage=FakeImageStorage(),
        analysis_cache=FakeAnalysisCache(),
        clock=FakeClock(),
        phasher=phasher,
        visual_embedder=embedder,
        visual_index=visual_index,
    )
    base_image = bytes([(i * 5) % 256 for i in range(512)])
    first = await use_case.execute(image=base_image, content_type="image/jpeg")
    assert extractor.calls == 1

    near_dup = bytearray(base_image)
    near_dup[-1] = (near_dup[-1] + 1) % 256
    second = await use_case.execute(image=bytes(near_dup), content_type="image/jpeg")
    assert second.product.id == first.product.id
    assert second.recognition_source == "visual"
    assert second.requires_confirmation is True
    assert second.disclaimer == VISUAL_DISCLAIMER
    assert second.cached is True
    assert extractor.calls == 1


async def test_stage1_local_barcode_fast_path() -> None:
    extractor = _CountingExtractor(_sample_rice_data())
    use_case = AnalyzeProductPhoto(
        extractor=extractor,
        ingredients=FakeIngredientRepository(_load_catalog()),
        products=FakeProductRepository(),
        storage=FakeImageStorage(),
        analysis_cache=FakeAnalysisCache(),
        clock=FakeClock(),
        barcode_reader=_StaticBarcodeReader("7790000000012"),
    )
    first = await use_case.execute(image=b"pack-1", content_type="image/jpeg")
    assert extractor.calls == 1

    second = await use_case.execute(image=b"pack-2-different-angle", content_type="image/jpeg")
    assert second.product.id == first.product.id
    assert second.recognition_source == "barcode"
    assert second.confidence == 1.0
    assert second.requires_confirmation is False
    assert second.disclaimer == BARCODE_DISCLAIMER
    assert second.cached is True
    assert extractor.calls == 1


async def test_stage1_open_food_facts_hit_persists_and_indexes() -> None:
    off_data = replace(
        _sample_rice_data(),
        barcode="7791234567890",
        recognition_source="open_food_facts",
    )
    off_client = _StaticOffClient(off_data)
    extractor = _CountingExtractor(_sample_rice_data())
    visual_index = FakeVisualIndexRepository()
    use_case = AnalyzeProductPhoto(
        extractor=extractor,
        ingredients=FakeIngredientRepository(_load_catalog()),
        products=FakeProductRepository(),
        storage=FakeImageStorage(),
        analysis_cache=FakeAnalysisCache(),
        clock=FakeClock(),
        off_client=off_client,
        phasher=_RealPhasher(),
        visual_embedder=_SemanticEmbedder(),
        visual_index=visual_index,
    )
    dto = await use_case.execute(
        image=b"off-image-bytes-1234567890" * 16,
        content_type="image/jpeg",
        barcode="7791234567890",
    )
    assert off_client.calls == 1
    assert extractor.calls == 0
    assert dto.recognition_source == "open_food_facts"
    assert dto.disclaimer == BARCODE_DISCLAIMER
    assert dto.cached is False
    assert len(visual_index._records) == 1


async def test_stage2_high_confidence_visual_match_skips_ocr() -> None:
    products = FakeProductRepository()
    visual_index = FakeVisualIndexRepository()
    embedder = _MappingEmbedder(
        {
            b"orig": (1.0, 0.0, 0.0),
            b"query": (0.95, 0.312, 0.0),
        }
    )
    extractor = _CountingExtractor(_sample_rice_data())
    clock = FakeClock()
    use_case = AnalyzeProductPhoto(
        extractor=extractor,
        ingredients=FakeIngredientRepository(_load_catalog()),
        products=products,
        storage=FakeImageStorage(),
        analysis_cache=FakeAnalysisCache(),
        clock=clock,
        visual_embedder=embedder,
        visual_index=visual_index,
    )
    first = await use_case.execute(image=b"orig", content_type="image/jpeg")
    assert extractor.calls == 1

    second = await use_case.execute(image=b"query", content_type="image/jpeg")
    assert extractor.calls == 1
    assert second.product.id == first.product.id
    assert second.recognition_source == "visual"
    assert second.requires_confirmation is True
    assert second.disclaimer == VISUAL_DISCLAIMER
    assert second.confidence is not None and second.confidence >= 0.88
    assert len(second.candidates) == 1


async def test_stage2_ambiguous_visual_match_creates_job_and_confirms_or_forces_ocr() -> None:
    products = FakeProductRepository()
    visual_index = FakeVisualIndexRepository()
    jobs = FakeAnalysisJobRepository()
    queue = FakeAnalysisJobQueue()
    clock = FakeClock()
    embedder = _MappingEmbedder(
        {
            b"orig": (1.0, 0.0, 0.0),
            b"ambig": (0.82, 0.572, 0.0),
        }
    )
    extractor = _CountingExtractor(_sample_rice_data())
    use_case = AnalyzeProductPhoto(
        extractor=extractor,
        ingredients=FakeIngredientRepository(_load_catalog()),
        products=products,
        storage=FakeImageStorage(),
        analysis_cache=FakeAnalysisCache(),
        clock=clock,
        visual_embedder=embedder,
        visual_index=visual_index,
        jobs=jobs,
    )
    first = await use_case.execute(image=b"orig", content_type="image/jpeg")
    assert extractor.calls == 1

    ambig_dto = await use_case.execute(
        image=b"ambig", content_type="image/jpeg", actor_id="user-1"
    )
    assert extractor.calls == 1
    assert ambig_dto.status == "needs_confirmation"
    assert ambig_dto.job_id is not None
    assert ambig_dto.requires_confirmation is True
    assert ambig_dto.disclaimer == VISUAL_DISCLAIMER
    assert len(ambig_dto.candidates) == 1

    confirm_uc = ConfirmVisualMatch(jobs, products, queue, clock)
    confirmed_analysis, confirmed_job = await confirm_uc.execute(
        "user-1",
        ambig_dto.job_id,
        action="confirm",
        product_id=first.product.id,
    )
    assert confirmed_analysis is not None
    assert confirmed_analysis.product.id == first.product.id
    assert confirmed_analysis.requires_confirmation is False
    assert confirmed_job.status == "completed"
    assert confirmed_job.result_product_id == first.product.id
    assert len(queue.published) == 1

    ambig_dto_2 = await use_case.execute(
        image=b"ambig", content_type="image/jpeg", actor_id="user-1"
    )
    assert ambig_dto_2.job_id is not None
    forced_analysis, forced_job = await confirm_uc.execute(
        "user-1",
        ambig_dto_2.job_id,
        action="force_ocr",
    )
    assert forced_analysis is None
    assert forced_job.status == "queued"
    assert len(queue.enqueued) == 1
    assert queue.enqueued[0].force_ocr is True


async def test_stage3_free_ocr_deceptive_rice_auto_indexes_and_reidentifies(
    monkeypatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    lines = [
        OcrLine("Arroz Integral Premium", 0.96, (10, 10, 260, 40)),
        OcrLine("DoradoDelCampo", 0.94, (10, 45, 190, 70)),
        OcrLine(
            "Ingredientes: arroz blanco pulido, colorante caramelo iv (E150d), benzoato de sodio, sal.",
            0.93,
            (10, 90, 380, 120),
        ),
        OcrLine("Informacion nutricional", 0.95, (10, 130, 240, 150)),
        OcrLine("Porcion: 50 g", 0.94, (10, 155, 170, 175)),
        OcrLine("Calorias: 180 kcal", 0.95, (10, 180, 190, 200)),
        OcrLine("Azucares totales: 0.5 g", 0.92, (10, 205, 210, 225)),
        OcrLine("Azucares anadidos: 0.0 g", 0.92, (10, 230, 210, 250)),
        OcrLine("Sodio: 290 mg", 0.94, (10, 255, 180, 275)),
        OcrLine("Grasas saturadas: 0.4 g", 0.93, (10, 280, 210, 300)),
        OcrLine("Fibra dietetica: 1.0 g", 0.93, (10, 305, 200, 325)),
        OcrLine("Proteinas: 3.5 g", 0.94, (10, 330, 180, 350)),
    ]
    embedder = _SemanticEmbedder()
    pipeline = FreeOcrPipeline(
        barcode_reader=_StaticBarcodeReader(None),
        region_detector=_StubRegionDetector(),
        ocr_engine=_StubOcrEngine(lines),
        embedder=embedder,
        ocr_line_parser=parse_ocr_label,
    )
    extractor = FreeOcrProductExtractor(pipeline=pipeline)
    visual_index = FakeVisualIndexRepository()
    use_case = AnalyzeProductPhoto(
        extractor=extractor,
        ingredients=FakeIngredientRepository(_load_catalog()),
        products=FakeProductRepository(),
        storage=FakeImageStorage(),
        analysis_cache=FakeAnalysisCache(),
        clock=FakeClock(),
        phasher=_RealPhasher(),
        visual_embedder=embedder,
        visual_index=visual_index,
    )
    orig = bytes([(i * 9) % 256 for i in range(512)])
    first = await use_case.execute(image=orig, content_type="image/jpeg")
    assert first.cached is False
    assert first.nova_group == 4
    assert "MISLEADING_WHOLE_GRAIN" in [a.code for a in first.claim_alerts]
    assert first.disclaimer == OCR_DISCLAIMER
    assert len(visual_index._records) == 1

    perturbed = bytearray(orig)
    for pos in range(0, len(perturbed), 64):
        perturbed[pos] = (perturbed[pos] + 1) % 256
    second = await use_case.execute(image=bytes(perturbed), content_type="image/jpeg")
    assert second.product.id == first.product.id
    assert second.recognition_source == "visual"
    assert second.requires_confirmation is True
    assert second.disclaimer == VISUAL_DISCLAIMER


async def test_force_ocr_bypasses_cache_barcode_and_visual_match() -> None:
    extractor = _CountingExtractor(_sample_rice_data())
    products = FakeProductRepository()
    visual_index = FakeVisualIndexRepository()
    embedder = _MappingEmbedder({b"img": (1.0, 0.0, 0.0)})
    use_case = AnalyzeProductPhoto(
        extractor=extractor,
        ingredients=FakeIngredientRepository(_load_catalog()),
        products=products,
        storage=FakeImageStorage(),
        analysis_cache=FakeAnalysisCache(),
        clock=FakeClock(),
        barcode_reader=_StaticBarcodeReader("7790000000012"),
        phasher=_RealPhasher(),
        visual_embedder=embedder,
        visual_index=visual_index,
    )
    first = await use_case.execute(image=b"img", content_type="image/jpeg")
    assert extractor.calls == 1

    forced = await use_case.execute(
        image=b"img",
        content_type="image/jpeg",
        barcode="7790000000012",
        force_ocr=True,
    )
    assert extractor.calls == 2
    assert forced.cached is False
    assert forced.product.id == first.product.id
    assert forced.disclaimer == OCR_DISCLAIMER
    assert len(await products.search(None, None, 10)) == 1


async def test_analysis_router_accepts_barcode_force_ocr_and_confirm_endpoint() -> None:
    products = FakeProductRepository()
    visual_index = FakeVisualIndexRepository()
    jobs = FakeAnalysisJobRepository()
    queue = FakeAnalysisJobQueue()
    clock = FakeClock()
    png_orig = b"\x89PNG\r\n\x1a\n" + b"A" * 32
    png_ambig = b"\x89PNG\r\n\x1a\n" + b"B" * 32
    embedder = _MappingEmbedder(
        {
            png_orig: (1.0, 0.0, 0.0),
            png_ambig: (0.82, 0.572, 0.0),
        }
    )
    extractor = _CountingExtractor(_sample_rice_data())
    analyze_uc = AnalyzeProductPhoto(
        extractor=extractor,
        ingredients=FakeIngredientRepository(_load_catalog()),
        products=products,
        storage=FakeImageStorage(),
        analysis_cache=FakeAnalysisCache(),
        clock=clock,
        visual_embedder=embedder,
        visual_index=visual_index,
        jobs=jobs,
    )
    confirm_uc = ConfirmVisualMatch(jobs, products, queue, clock)

    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(analysis_router.router, prefix="/api/v1")
    app.dependency_overrides[get_token_user_id] = lambda: "user-1"
    app.dependency_overrides[get_analyze_product_photo] = lambda: analyze_uc
    app.dependency_overrides[get_confirm_visual_match] = lambda: confirm_uc

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        first = await client.post(
            "/api/v1/analysis",
            files={"image": ("label.png", png_orig, "image/png")},
            data={"barcode": "7790000000012"},
        )
        assert first.status_code == 202
        first_body = first.json()
        product_id = first_body["analysis"]["product"]["id"]

        ambig = await client.post(
            "/api/v1/analysis",
            files={"image": ("label2.png", png_ambig, "image/png")},
        )
        assert ambig.status_code == 200
        ambig_body = ambig.json()
        assert ambig_body["status"] == "needs_confirmation"
        job_id = ambig_body["job_id"]
        assert job_id is not None

        bad = await client.post(
            f"/api/v1/analysis/jobs/{job_id}/confirm",
            json={"action": "confirm"},
        )
        assert bad.status_code == 400

        confirmed = await client.post(
            f"/api/v1/analysis/jobs/{job_id}/confirm",
            json={"action": "confirm", "product_id": product_id},
        )
        assert confirmed.status_code == 200
        conf_body = confirmed.json()
        assert conf_body["job"]["status"] == "completed"
        assert conf_body["analysis"]["analysis"]["product"]["id"] == product_id
        assert conf_body["analysis"]["analysis"]["requires_confirmation"] is False

        app.dependency_overrides[get_token_user_id] = lambda: "other-user"
        forbidden = await client.post(
            f"/api/v1/analysis/jobs/{job_id}/confirm",
            json={"action": "force_ocr"},
        )
        assert forbidden.status_code == 403

        app.dependency_overrides[get_token_user_id] = lambda: "user-1"
        forced = await client.post(
            "/api/v1/analysis",
            files={"image": ("label.png", png_orig, "image/png")},
            data={"force_ocr": "true", "barcode": "7790000000012"},
        )
        assert forced.status_code == 202
        assert forced.json()["cached"] is False

        bad_barcode = await client.post(
            "/api/v1/analysis",
            files={"image": ("label.png", png_orig, "image/png")},
            data={"barcode": "invalid-code"},
        )
        assert bad_barcode.status_code == 400


async def test_stage2_skips_non_semantic_and_fallback_embedders() -> None:
    for embedder in (SigLip2OnnxEmbedder(), _FallbackVersionEmbedder()):
        products = FakeProductRepository()
        visual_index = FakeVisualIndexRepository()
        extractor = _CountingExtractor(_sample_rice_data())
        use_case = AnalyzeProductPhoto(
            extractor=extractor,
            ingredients=FakeIngredientRepository(_load_catalog()),
            products=products,
            storage=FakeImageStorage(),
            analysis_cache=FakeAnalysisCache(),
            clock=FakeClock(),
            phasher=_RealPhasher(),
            visual_embedder=embedder,
            visual_index=visual_index,
        )
        first = await use_case.execute(image=b"photo-a", content_type="image/jpeg")
        second = await use_case.execute(image=b"photo-b", content_type="image/jpeg")
        assert first.cached is False
        assert second.product.id == first.product.id
        assert len(visual_index._records) == 0


async def test_stage0_phash_uses_strict_hamming_distance_4() -> None:
    class _RecordingVisualIndex(FakeVisualIndexRepository):
        def __init__(self) -> None:
            super().__init__()
            self.distances: list[int] = []

        async def find_by_phash(self, phash: int, *, max_hamming_distance: int = 6):
            self.distances.append(max_hamming_distance)
            return await super().find_by_phash(
                phash, max_hamming_distance=max_hamming_distance
            )

    visual_index = _RecordingVisualIndex()
    use_case = AnalyzeProductPhoto(
        extractor=_CountingExtractor(_sample_rice_data()),
        ingredients=FakeIngredientRepository(_load_catalog()),
        products=FakeProductRepository(),
        storage=FakeImageStorage(),
        analysis_cache=FakeAnalysisCache(),
        clock=FakeClock(),
        phasher=_RealPhasher(),
        visual_embedder=_SemanticEmbedder(),
        visual_index=visual_index,
    )
    await use_case.execute(image=b"strict-phash-img", content_type="image/jpeg")
    assert visual_index.distances == [4]


async def test_confirm_visual_match_enforces_state_and_candidate_allowlist() -> None:
    products = FakeProductRepository()
    visual_index = FakeVisualIndexRepository()
    jobs = FakeAnalysisJobRepository()
    queue = FakeAnalysisJobQueue()
    clock = FakeClock()
    embedder = _MappingEmbedder(
        {
            b"orig": (1.0, 0.0, 0.0),
            b"ambig": (0.82, 0.572, 0.0),
        }
    )
    use_case = AnalyzeProductPhoto(
        extractor=_CountingExtractor(_sample_rice_data()),
        ingredients=FakeIngredientRepository(_load_catalog()),
        products=products,
        storage=FakeImageStorage(),
        analysis_cache=FakeAnalysisCache(),
        clock=clock,
        visual_embedder=embedder,
        visual_index=visual_index,
        jobs=jobs,
    )
    first = await use_case.execute(image=b"orig", content_type="image/jpeg")
    non_candidate_data = replace(
        _sample_rice_data(),
        name="Otro Producto Distinto",
        barcode="7790000000099",
    )
    other_product = await AnalyzeProductPhoto(
        extractor=_CountingExtractor(non_candidate_data),
        ingredients=FakeIngredientRepository(_load_catalog()),
        products=products,
        storage=FakeImageStorage(),
        analysis_cache=FakeAnalysisCache(),
        clock=clock,
    ).execute(image=b"other-image", content_type="image/jpeg")

    ambig_dto = await use_case.execute(
        image=b"ambig", content_type="image/jpeg", actor_id="user-1"
    )
    assert ambig_dto.job_id is not None

    confirm_uc = ConfirmVisualMatch(jobs, products, queue, clock)
    with pytest.raises(BusinessValidationError):
        await confirm_uc.execute(
            "user-1",
            ambig_dto.job_id,
            action="confirm",
            product_id=other_product.product.id,
        )

    await confirm_uc.execute(
        "user-1",
        ambig_dto.job_id,
        action="confirm",
        product_id=first.product.id,
    )

    with pytest.raises(BusinessValidationError):
        await confirm_uc.execute(
            "user-1",
            ambig_dto.job_id,
            action="confirm",
            product_id=first.product.id,
        )

    with pytest.raises(BusinessValidationError):
        await confirm_uc.execute(
            "user-1",
            ambig_dto.job_id,
            action="force_ocr",
        )

