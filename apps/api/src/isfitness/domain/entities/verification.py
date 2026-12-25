from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class ProductVerification:
    user_id: str
    product_id: str
    verdict: str
    notes: str | None
    suggested_correction: dict[str, object] | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class VerificationSummary:
    status: str
    confirms_count: int
    disputes_count: int
    user_verdict: str | None
