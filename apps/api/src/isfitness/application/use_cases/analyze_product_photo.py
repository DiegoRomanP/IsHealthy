from __future__ import annotations

import hashlib
from collections.abc import Callable, Sequence
from dataclasses import replace

from isfitness.application.dtos import AnalysisDTO, VisualCandidateDTO
from isfitness.application.errors import AlreadyExistsError
from isfitness.application.mappers import build_analysis_dto
from isfitness.domain.entities.analysis_job import AnalysisJob, VisualCandidate
from isfitness.domain.entities.claim_alert import ClaimAlert
from isfitness.domain.entities.product import Product
from isfitness.domain.ids import new_id
from isfitness.domain.ports.cache import AnalysisCache
from isfitness.domain.ports.clock import Clock
from isfitness.domain.ports.extractor import ExtractedProductData, ProductExtractor
from isfitness.domain.ports.open_food_facts import OpenFoodFactsClient
from isfitness.domain.ports.repositories import (
    AnalysisJobRepository,
    IngredientRepository,
    ProductRepository,
)
from isfitness.domain.ports.storage import ImageStorage
from isfitness.domain.ports.vision_pipeline import (
    BarcodeReader,
    PerceptualHasher,
    VisualEmbedder,
)
from isfitness.domain.ports.visual_index import (
    VisualEmbeddingRecord,
    VisualIndexRepository,
)
from isfitness.domain.scoring.claims_auditor import audit_claims, extract_front_claims
from isfitness.domain.scoring.engine import score as score_product
from isfitness.domain.scoring.fingerprint import compute_fingerprint
from isfitness.domain.scoring.matching import match_ingredients
from isfitness.domain.scoring.nova import classify_nova

ANALYSIS_CACHE_TTL_SECONDS = 60 * 60 * 24 * 7
VISUAL_HIGH_THRESHOLD = 0.88
VISUAL_CANDIDATE_THRESHOLD = 0.76
OCR_CONFIRM_THRESHOLD = 0.85
VISUAL_DISCLAIMER = (
    "Producto reconocido visualmente. Los fabricantes pueden cambiar fórmulas o "
    "presentaciones; verifica la etiqueta y confirma o re-escanea los ingredientes."
)
OCR_DISCLAIMER = (
    "Lectura automática de etiqueta: puede contener errores de OCR. Verifica los "
    "ingredientes en el envase físico."
)
BARCODE_DISCLAIMER = (
    "Producto identificado por código de barras. Verifica la etiqueta por posibles "
    "reformulaciones."
)


def _serialize_dto(dto: AnalysisDTO) -> bytes:
    return dto.model_dump_json().encode("utf-8")


def _deserialize_dto(payload: bytes) -> AnalysisDTO | None:
    try:
        return AnalysisDTO.model_validate_json(payload)
    except Exception:
        return None


def _extraction_disclaimer(recognition_source: str) -> str:
    if recognition_source == "open_food_facts":
        return BARCODE_DISCLAIMER
    return OCR_DISCLAIMER


class AnalyzeProductPhoto:
    def __init__(
        self,
        extractor: ProductExtractor,
        ingredients: IngredientRepository,
        products: ProductRepository,
        storage: ImageStorage,
        analysis_cache: AnalysisCache,
        clock: Clock,
        *,
        barcode_reader: BarcodeReader | None = None,
        off_client: OpenFoodFactsClient | None = None,
        phasher: PerceptualHasher | None = None,
        visual_embedder: VisualEmbedder | None = None,
        visual_index: VisualIndexRepository | None = None,
        jobs: AnalysisJobRepository | None = None,
        visual_high_threshold: float = VISUAL_HIGH_THRESHOLD,
        visual_candidate_threshold: float = VISUAL_CANDIDATE_THRESHOLD,
        on_stage_complete: Callable[[str], None] | None = None,
        on_claim_alert: Callable[[str, str], None] | None = None,
    ) -> None:
        self._extractor = extractor
        self._ingredients = ingredients
        self._products = products
        self._storage = storage
        self._cache = analysis_cache
        self._clock = clock
        self._barcode_reader = barcode_reader
        self._off_client = off_client
        self._phasher = phasher
        self._visual_embedder = visual_embedder
        self._visual_index = visual_index
        self._jobs = jobs
        self._visual_high_threshold = visual_high_threshold
        self._visual_candidate_threshold = visual_candidate_threshold
        self._on_stage_complete = on_stage_complete
        self._on_claim_alert = on_claim_alert

    async def execute(
        self,
        *,
        image: bytes,
        content_type: str,
        barcode: str | None = None,
        force_ocr: bool = False,
        actor_id: str | None = None,
    ) -> AnalysisDTO:
        image_hash = hashlib.sha256(image).hexdigest()

        if not force_ocr:
            cached_fingerprint = await self._cache.get_fingerprint(image_hash)
            if cached_fingerprint is not None:
                cached_dto = await self._get_cached_analysis(cached_fingerprint)
                if cached_dto is not None:
                    self._record_stage("cache")
                    return self._ensure_disclaimer(cached_dto)

        image_phash = self._compute_phash(image)
        if not force_ocr and image_phash is not None and self._visual_index is not None:
            phash_matches = await self._visual_index.find_by_phash(
                image_phash, max_hamming_distance=4
            )
            for match in phash_matches:
                product = await self._products.get(match.product_id)
                if product is not None:
                    await self._products.bump_analysis_count(product.id)
                    self._record_stage("phash")
                    return build_analysis_dto(product, cached=True).model_copy(
                        update={
                            "recognition_source": "visual",
                            "confidence": match.similarity,
                            "requires_confirmation": True,
                            "disclaimer": VISUAL_DISCLAIMER,
                        }
                    )

        resolved_barcode = self._resolve_barcode(image, barcode)
        extracted: ExtractedProductData | None = None

        if resolved_barcode and not force_ocr:
            existing_by_barcode = await self._products.get_by_barcode(resolved_barcode)
            if existing_by_barcode is not None:
                await self._products.bump_analysis_count(existing_by_barcode.id)
                dto = build_analysis_dto(existing_by_barcode, cached=True).model_copy(
                    update={
                        "recognition_source": "barcode",
                        "confidence": 1.0,
                        "requires_confirmation": False,
                        "disclaimer": BARCODE_DISCLAIMER,
                    }
                )
                self._record_stage("barcode")
                return await self._store_and_return(
                    image_hash=image_hash,
                    fingerprint=existing_by_barcode.fingerprint or "",
                    dto=dto,
                )
            if self._off_client is not None:
                try:
                    extracted = await self._off_client.fetch_by_barcode(resolved_barcode)
                except Exception:
                    extracted = None

        embedding = self._compute_embedding(image)
        if (
            extracted is None
            and not force_ocr
            and embedding is not None
            and self._visual_index is not None
            and self._visual_embedder is not None
        ):
            visual_dto = await self._try_visual_match(
                image=image,
                content_type=content_type,
                embedding=embedding,
                barcode=resolved_barcode,
                actor_id=actor_id,
            )
            if visual_dto is not None:
                self._record_stage("visual")
                return visual_dto

        if extracted is None:
            extracted = await self._extractor.extract(image, content_type)

        fingerprint = compute_fingerprint(
            extracted.name,
            extracted.brand,
            extracted.ingredients,
            extracted.nutrition,
        )
        disclaimer = _extraction_disclaimer(extracted.recognition_source)

        if not force_ocr:
            cached_dto = await self._get_cached_analysis(fingerprint)
            if cached_dto is not None:
                await self._cache.set_fingerprint(
                    image_hash, fingerprint, ANALYSIS_CACHE_TTL_SECONDS
                )
                self._record_stage("cache")
                return self._ensure_disclaimer(cached_dto, default=disclaimer)

        existing = await self._products.get_by_fingerprint(fingerprint)
        if existing is not None:
            if not force_ocr:
                await self._products.bump_analysis_count(existing.id)
                await self._try_index_embedding(
                    product_id=existing.id,
                    image_id=(existing.image_id or existing.id)[-25:],
                    image_phash=image_phash,
                    embedding=embedding,
                )
                dto = build_analysis_dto(existing, cached=True).model_copy(
                    update={"disclaimer": disclaimer}
                )
                self._record_stage(extracted.recognition_source)
                return await self._store_and_return(
                    image_hash=image_hash,
                    fingerprint=fingerprint,
                    dto=dto,
                )
            fresh = await self._build_new_product(
                extracted, fingerprint, barcode=resolved_barcode
            )
            scored_existing = replace(
                fresh,
                id=existing.id,
                created_at=existing.created_at,
                analysis_count=existing.analysis_count,
                image_id=existing.image_id,
            )
            dto = build_analysis_dto(scored_existing, cached=False).model_copy(
                update={
                    "disclaimer": disclaimer,
                    "confidence": extracted.ocr_confidence,
                    "requires_confirmation": bool(
                        extracted.ocr_confidence is not None
                        and extracted.ocr_confidence < OCR_CONFIRM_THRESHOLD
                    ),
                }
            )
            self._record_stage(extracted.recognition_source)
            return await self._store_and_return(
                image_hash=image_hash,
                fingerprint=fingerprint,
                dto=dto,
            )

        product = await self._build_new_product(
            extracted, fingerprint, barcode=resolved_barcode
        )
        try:
            product = await self._products.add(product)
        except AlreadyExistsError:
            existing = await self._products.get_by_fingerprint(fingerprint)
            if existing is None:
                raise
            await self._products.bump_analysis_count(existing.id)
            self._record_stage(extracted.recognition_source)
            return await self._store_and_return(
                image_hash=image_hash,
                fingerprint=fingerprint,
                dto=build_analysis_dto(existing, cached=True).model_copy(
                    update={"disclaimer": disclaimer}
                ),
            )

        saved_key = await self._storage.save_image(image, content_type)
        await self._try_index_embedding(
            product_id=product.id,
            image_id=(saved_key or product.id)[-25:],
            image_phash=image_phash,
            embedding=embedding,
        )
        dto = build_analysis_dto(product, cached=False).model_copy(
            update={
                "disclaimer": disclaimer,
                "confidence": extracted.ocr_confidence,
                "requires_confirmation": bool(
                    extracted.ocr_confidence is not None
                    and extracted.ocr_confidence < OCR_CONFIRM_THRESHOLD
                ),
            }
        )
        self._record_stage(extracted.recognition_source)
        return await self._store_and_return(
            image_hash=image_hash,
            fingerprint=fingerprint,
            dto=dto,
        )

    def _resolve_barcode(self, image: bytes, barcode: str | None) -> str | None:
        if barcode and barcode.strip():
            return barcode.strip()
        if self._barcode_reader is None:
            return None
        try:
            detected = self._barcode_reader.read(image)
        except Exception:
            return None
        return detected.strip() if detected and detected.strip() else None

    def _compute_phash(self, image: bytes) -> int | None:
        if self._phasher is None:
            return None
        try:
            return self._phasher.compute(image)
        except Exception:
            return None

    def _has_semantic_embedder(self) -> bool:
        if self._visual_embedder is None:
            return False
        if getattr(self._visual_embedder, "is_semantic", True) is False:
            return False
        return not self._visual_embedder.model_version.startswith("fallback-")

    def _compute_embedding(self, image: bytes) -> tuple[float, ...] | None:
        if not self._has_semantic_embedder() or self._visual_index is None:
            return None
        try:
            return self._visual_embedder.embed(image)
        except Exception:
            return None

    async def _try_visual_match(
        self,
        *,
        image: bytes,
        content_type: str,
        embedding: tuple[float, ...],
        barcode: str | None,
        actor_id: str | None,
    ) -> AnalysisDTO | None:
        if self._visual_index is None or not self._has_semantic_embedder():
            return None
        matches = await self._visual_index.search_similar(
            embedding,
            model_version=self._visual_embedder.model_version,
            limit=3,
            min_similarity=self._visual_candidate_threshold,
        )
        if not matches:
            return None
        products_map = await self._products.get_by_ids(
            [m.product_id for m in matches]
        )
        candidates: list[VisualCandidateDTO] = []
        for match in matches:
            product = products_map.get(match.product_id)
            if product is None:
                continue
            candidates.append(
                VisualCandidateDTO(
                    product_id=product.id,
                    name=product.name,
                    brand=product.brand,
                    score=product.score,
                    classification=product.classification,
                    similarity=match.similarity,
                    image_id=match.image_id,
                )
            )
        if not candidates:
            return None
        candidates.sort(key=lambda c: c.similarity, reverse=True)
        top = candidates[0]
        top_product = products_map[top.product_id]
        if top.similarity >= self._visual_high_threshold:
            await self._products.bump_analysis_count(top_product.id)
            return build_analysis_dto(top_product, cached=True).model_copy(
                update={
                    "recognition_source": "visual",
                    "confidence": top.similarity,
                    "requires_confirmation": True,
                    "disclaimer": VISUAL_DISCLAIMER,
                    "candidates": candidates,
                }
            )
        job_id: str | None = None
        if self._jobs is not None and actor_id is not None:
            saved_key = await self._storage.save_image(image, content_type)
            now = self._clock.now()
            job = AnalysisJob(
                id=new_id(),
                user_id=actor_id,
                status="needs_confirmation",
                image_id=(saved_key or new_id())[-25:],
                barcode=barcode,
                result_product_id=None,
                candidate_products=tuple(
                    VisualCandidate(
                        product_id=c.product_id,
                        name=c.name,
                        brand=c.brand,
                        score=c.score,
                        classification=c.classification,
                        similarity=c.similarity,
                        image_id=c.image_id,
                    )
                    for c in candidates
                ),
                ocr_provider=None,
                latency_ms=None,
                error_code=None,
                created_at=now,
                updated_at=now,
            )
            created = await self._jobs.add(job)
            job_id = created.id
        return build_analysis_dto(top_product, cached=True).model_copy(
            update={
                "recognition_source": "visual",
                "confidence": top.similarity,
                "requires_confirmation": True,
                "disclaimer": VISUAL_DISCLAIMER,
                "candidates": candidates,
                "job_id": job_id,
                "status": "needs_confirmation",
            }
        )

    async def _try_index_embedding(
        self,
        *,
        product_id: str,
        image_id: str,
        image_phash: int | None,
        embedding: tuple[float, ...] | None,
    ) -> None:
        if (
            self._visual_index is None
            or not self._has_semantic_embedder()
            or embedding is None
        ):
            return
        try:
            record = VisualEmbeddingRecord(
                id=new_id(),
                product_id=product_id,
                image_id=image_id,
                phash=image_phash or 0,
                embedding=embedding,
                model_version=self._visual_embedder.model_version,
                created_at=self._clock.now(),
            )
            await self._visual_index.add_embedding(record)
        except Exception:
            return

    def _record_stage(self, source: str) -> None:
        if self._on_stage_complete is not None:
            self._on_stage_complete(source)

    def _record_claim_alerts(self, alerts: Sequence[ClaimAlert]) -> None:
        if self._on_claim_alert is None:
            return
        for alert in alerts:
            self._on_claim_alert(alert.code, alert.severity)

    def _ensure_disclaimer(
        self, dto: AnalysisDTO, default: str = OCR_DISCLAIMER
    ) -> AnalysisDTO:
        if dto.disclaimer:
            return dto
        return dto.model_copy(update={"disclaimer": default})

    async def _get_cached_analysis(self, fingerprint: str) -> AnalysisDTO | None:
        payload = await self._cache.get_analysis(fingerprint)
        if payload is None:
            return None
        dto = _deserialize_dto(payload)
        if dto is None:
            return None
        return dto.model_copy(update={"cached": True})

    async def _store_and_return(
        self,
        *,
        image_hash: str,
        fingerprint: str,
        dto: AnalysisDTO,
    ) -> AnalysisDTO:
        if fingerprint:
            await self._cache.set_analysis(
                fingerprint, _serialize_dto(dto), ANALYSIS_CACHE_TTL_SECONDS
            )
            await self._cache.set_fingerprint(
                image_hash, fingerprint, ANALYSIS_CACHE_TTL_SECONDS
            )
        return dto

    async def _build_new_product(
        self,
        extracted: ExtractedProductData,
        fingerprint: str,
        *,
        barcode: str | None = None,
    ) -> Product:
        table = await self._ingredients.list_all()
        matches = match_ingredients(extracted.ingredients, table)
        health = score_product(extracted, table, matches=matches)
        front_claims = extracted.front_claims or extract_front_claims(extracted.name)
        claim_alerts = audit_claims(
            extracted.name,
            front_claims,
            extracted.ingredients,
            matches,
            extracted.nutrition,
            score=health.score,
        )
        self._record_claim_alerts(claim_alerts)
        nova_group = classify_nova(extracted.ingredients, matches)
        return Product(
            id=new_id(),
            name=extracted.name,
            brand=extracted.brand,
            fingerprint=fingerprint,
            created_at=self._clock.now(),
            score=health.score,
            classification=health.classification,
            nutrition=extracted.nutrition,
            ingredients=tuple(matches),
            warnings=health.warnings,
            analysis_count=1,
            barcode=barcode or extracted.barcode,
            category=extracted.category,
            nova_group=nova_group,
            front_claims=front_claims,
            claim_alerts=claim_alerts,
            ocr_confidence=extracted.ocr_confidence,
            recognition_source=extracted.recognition_source,
            verification_status="unverified",
        )
