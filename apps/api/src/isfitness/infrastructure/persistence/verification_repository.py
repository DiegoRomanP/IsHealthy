from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from isfitness.domain.entities.verification import (
    ProductVerification,
    VerificationSummary,
)
from isfitness.infrastructure.persistence.models import ProductVerificationORM


def _compute_status(confirms: int, disputes: int) -> str:
    if disputes >= 2:
        return "disputed"
    if confirms >= 3:
        return "community_verified"
    return "unverified"


class SqlAlchemyProductVerificationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def upsert(
        self, verification: ProductVerification
    ) -> ProductVerification:
        stmt = (
            pg_insert(ProductVerificationORM)
            .values(
                user_id=verification.user_id,
                product_id=verification.product_id,
                verdict=verification.verdict,
                notes=verification.notes,
                suggested_correction=verification.suggested_correction,
                created_at=verification.created_at,
            )
            .on_conflict_do_update(
                index_elements=["user_id", "product_id"],
                set_={
                    "verdict": verification.verdict,
                    "notes": verification.notes,
                    "suggested_correction": verification.suggested_correction,
                    "created_at": verification.created_at,
                },
            )
        )
        await self._session.execute(stmt)
        await self._session.flush()
        return verification

    async def get_summary(
        self, product_id: str, user_id: str | None = None
    ) -> VerificationSummary:
        counts_stmt = select(
            func.count().filter(ProductVerificationORM.verdict == "confirm"),
            func.count().filter(ProductVerificationORM.verdict != "confirm"),
        ).where(ProductVerificationORM.product_id == product_id)
        row = (await self._session.execute(counts_stmt)).first()
        confirms = int(row[0] or 0) if row is not None else 0
        disputes = int(row[1] or 0) if row is not None else 0

        user_verdict: str | None = None
        if user_id is not None:
            user_verdict = await self._session.scalar(
                select(ProductVerificationORM.verdict).where(
                    ProductVerificationORM.product_id == product_id,
                    ProductVerificationORM.user_id == user_id,
                )
            )
        return VerificationSummary(
            status=_compute_status(confirms, disputes),
            confirms_count=confirms,
            disputes_count=disputes,
            user_verdict=user_verdict,
        )
