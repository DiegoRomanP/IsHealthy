from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ClaimAlert:
    code: str
    severity: str
    claim_detected: str
    evidence: tuple[str, ...]
    explanation: str
