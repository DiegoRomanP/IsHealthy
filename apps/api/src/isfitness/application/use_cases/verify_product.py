from __future__ import annotations

from isfitness.application.dtos import VerificationSummaryDTO
from isfitness.application.errors import BusinessValidationError, NotFoundError
from isfitness.domain.entities.verification import ProductVerification
from isfitness.domain.ports.clock import Clock
from isfitness.domain.ports.repositories import (
    ProductRepository,
    ProductVerificationRepository,
)

ALLOWED_VERDICTS = (
    "confirm",
    "dispute_ocr",
    "dispute_formula_changed",
    "wrong_product",
)


class VerifyProduct:
    def __init__(
        self,
        products: ProductRepository,
        verifications: ProductVerificationRepository,
        clock: Clock,
    ) -> None:
        self._products = products
        self._verifications = verifications
        self._clock = clock

    async def execute(
        self,
        actor_id: str,
        product_id: str,
        *,
        verdict: str,
        notes: str | None = None,
        suggested_correction: dict[str, object] | None = None,
    ) -> VerificationSummaryDTO:
        if verdict not in ALLOWED_VERDICTS:
            raise BusinessValidationError("Veredicto de verificación inválido")
        product = await self._products.get(product_id)
        if product is None:
            raise NotFoundError("Producto no encontrado")
        await self._verifications.upsert(
            ProductVerification(
                user_id=actor_id,
                product_id=product_id,
                verdict=verdict,
                notes=notes,
                suggested_correction=suggested_correction,
                created_at=self._clock.now(),
            )
        )
        summary = await self._verifications.get_summary(product_id, user_id=actor_id)
        if summary.disputes_count >= 2:
            status = "disputed"
        elif summary.confirms_count >= 3:
            status = "community_verified"
        else:
            status = "unverified"
        await self._products.update_verification_status(product_id, status)
        return VerificationSummaryDTO(
            status=status,
            confirms_count=summary.confirms_count,
            disputes_count=summary.disputes_count,
            user_verdict=summary.user_verdict,
        )
