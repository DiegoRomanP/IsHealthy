"""AnalyzeProductPhoto — flujo completo de POST /api/v1/analysis (§9).

Orden:
1. cache por hash de imagen (`analysis:image:{sha}` → fingerprint) y por
   huella (`analysis:{fingerprint}` → AnalysisDTO completo, TTL 7 días):
   un hit devuelve el DTO sin llamar a Gemini ni tocar PostgreSQL.
2. extracción con Gemini (o Fake) — solo si la foto no estaba cacheada.
3. huella canónica (nombre, marca, ingredientes, nutrición) y cache/dedupe:
   si la huella ya existe en Redis o DB, se devuelve `cached=true`.
4. producto nuevo: matching + scoring deterministas (un solo
   `match_ingredients`), upsert en DB.
5. subir la imagen original a S3 SOLO tras validar extracción y dedupe
   (evita objetos huérfanos por fotos inválidas o productos duplicados);
   degradación silenciosa si MinIO no responde.
"""
from __future__ import annotations

import hashlib

from isfitness.application.dtos import AnalysisDTO
from isfitness.application.errors import AlreadyExistsError
from isfitness.application.mappers import build_analysis_dto
from isfitness.domain.entities.product import Product
from isfitness.domain.ids import new_id
from isfitness.domain.ports.cache import AnalysisCache
from isfitness.domain.ports.clock import Clock
from isfitness.domain.ports.extractor import ExtractedProductData, ProductExtractor
from isfitness.domain.ports.repositories import (
    IngredientRepository,
    ProductRepository,
)
from isfitness.domain.ports.storage import ImageStorage
from isfitness.domain.scoring.engine import score as score_product
from isfitness.domain.scoring.fingerprint import compute_fingerprint
from isfitness.domain.scoring.matching import match_ingredients

ANALYSIS_CACHE_TTL_SECONDS = 60 * 60 * 24 * 7  # 7 días (.docs/architecture/overview.md §3)


def _serialize_dto(dto: AnalysisDTO) -> bytes:
    return dto.model_dump_json().encode("utf-8")


def _deserialize_dto(payload: bytes) -> AnalysisDTO | None:
    try:
        return AnalysisDTO.model_validate_json(payload)
    except Exception:
        return None


class AnalyzeProductPhoto:
    def __init__(
        self,
        extractor: ProductExtractor,
        ingredients: IngredientRepository,
        products: ProductRepository,
        storage: ImageStorage,
        analysis_cache: AnalysisCache,
        clock: Clock,
    ) -> None:
        self._extractor = extractor
        self._ingredients = ingredients
        self._products = products
        self._storage = storage
        self._cache = analysis_cache
        self._clock = clock

    async def execute(self, *, image: bytes, content_type: str) -> AnalysisDTO:
        image_hash = hashlib.sha256(image).hexdigest()

        # 1) Cache por imagen exacta → huella → DTO completo.
        cached_fingerprint = await self._cache.get_fingerprint(image_hash)
        if cached_fingerprint is not None:
            cached_dto = await self._get_cached_analysis(cached_fingerprint)
            if cached_dto is not None:
                return cached_dto

        # 2) Foto nueva (o cache incompleta): extraer datos del envase.
        extracted = await self._extractor.extract(image, content_type)

        # 3) Huella canónica y cache por fingerprint (sin SELECT+UPDATE DB).
        fingerprint = compute_fingerprint(
            extracted.name,
            extracted.brand,
            extracted.ingredients,
            extracted.nutrition,
        )
        cached_dto = await self._get_cached_analysis(fingerprint)
        if cached_dto is not None:
            await self._cache.set_fingerprint(
                image_hash, fingerprint, ANALYSIS_CACHE_TTL_SECONDS
            )
            return cached_dto

        # 4) Dedupe persistente por huella (cache miss / Redis caído).
        existing = await self._products.get_by_fingerprint(fingerprint)
        if existing is not None:
            await self._products.bump_analysis_count(existing.id)
            return await self._store_and_return(
                image_hash=image_hash,
                fingerprint=fingerprint,
                dto=build_analysis_dto(existing, cached=True),
            )

        # 5) Producto nuevo: matching + scoring deterministas (una sola vez).
        product = await self._build_new_product(extracted, fingerprint)
        try:
            product = await self._products.add(product)
        except AlreadyExistsError:
            # Carrera de dos análisis simultáneos del mismo producto.
            existing = await self._products.get_by_fingerprint(fingerprint)
            if existing is None:  # pragma: no cover - carrera improbable
                raise
            await self._products.bump_analysis_count(existing.id)
            return await self._store_and_return(
                image_hash=image_hash,
                fingerprint=fingerprint,
                dto=build_analysis_dto(existing, cached=True),
            )

        # 6) Subir la imagen solo tras validar extracción y crear el producto.
        await self._storage.save_image(image, content_type)
        dto = build_analysis_dto(product, cached=False)
        await self._cache.set_analysis(
            fingerprint, _serialize_dto(dto), ANALYSIS_CACHE_TTL_SECONDS
        )
        await self._cache.set_fingerprint(
            image_hash, fingerprint, ANALYSIS_CACHE_TTL_SECONDS
        )
        return dto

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
        await self._cache.set_analysis(
            fingerprint, _serialize_dto(dto), ANALYSIS_CACHE_TTL_SECONDS
        )
        await self._cache.set_fingerprint(
            image_hash, fingerprint, ANALYSIS_CACHE_TTL_SECONDS
        )
        return dto

    async def _build_new_product(
        self, extracted: ExtractedProductData, fingerprint: str
    ) -> Product:
        table = await self._ingredients.list_all()
        matches = match_ingredients(extracted.ingredients, table)
        health = score_product(extracted, table, matches=matches)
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
        )
