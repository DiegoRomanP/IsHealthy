"""AnalyzeProductPhoto — flujo completo de POST /api/v1/analysis (§9).

Orden: hash de imagen → cache de análisis → (hit: producto almacenado,
sin extractor) → subir imagen original a S3 (degradación silenciosa) →
extraer con Gemini (o Fake) → dedupe por huella → matching + scoring
deterministas → upsert de Product → respuesta con `cached`.

`cached=true` significa que NO se extrajo ni puntuó: se devolvió el
producto ya persistido para esa foto (cache de imagen) o esa huella
(nombre+marca ya analizados antes).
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

ANALYSIS_CACHE_TTL_SECONDS = 60 * 60 * 24  # 24 h: una foto no se re-extrae.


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

        # 1) Cache de análisis: esta foto exacta ya fue procesada.
        cached_product_id = await self._cache.get_product_id(image_hash)
        if cached_product_id is not None:
            cached_product = await self._products.get(cached_product_id)
            if cached_product is not None:
                await self._products.bump_analysis_count(cached_product.id)
                return build_analysis_dto(cached_product, cached=True)

        # 2) Foto nueva: guardarla (silencioso si S3 no responde) y extraer.
        await self._storage.save_image(image, content_type)
        extracted = await self._extractor.extract(image, content_type)

        # 3) Dedupe por huella de nombre+marca ya analizada antes.
        fingerprint = compute_fingerprint(extracted.name, extracted.brand)
        existing = await self._products.get_by_fingerprint(fingerprint)
        if existing is not None:
            await self._products.bump_analysis_count(existing.id)
            await self._cache.set_product_id(
                image_hash, existing.id, ANALYSIS_CACHE_TTL_SECONDS
            )
            return build_analysis_dto(existing, cached=True)

        # 4) Producto nuevo: matching + scoring deterministas.
        product = await self._build_new_product(extracted, fingerprint)
        try:
            product = await self._products.add(product)
        except AlreadyExistsError:
            # Carrera de dos análisis simultáneos del mismo producto.
            existing = await self._products.get_by_fingerprint(fingerprint)
            if existing is None:  # pragma: no cover - condición de carrera improbable
                raise
            await self._products.bump_analysis_count(existing.id)
            await self._cache.set_product_id(
                image_hash, existing.id, ANALYSIS_CACHE_TTL_SECONDS
            )
            return build_analysis_dto(existing, cached=True)

        await self._cache.set_product_id(
            image_hash, product.id, ANALYSIS_CACHE_TTL_SECONDS
        )
        return build_analysis_dto(product, cached=False)

    async def _build_new_product(
        self, extracted: ExtractedProductData, fingerprint: str
    ) -> Product:
        table = await self._ingredients.list_all()
        matches = match_ingredients(extracted.ingredients, table)
        health = score_product(extracted, table)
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
