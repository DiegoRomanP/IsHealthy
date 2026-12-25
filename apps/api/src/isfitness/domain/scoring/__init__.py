"""Motor de scoring determinista + matching + huella (.docs/backend/scoring.md)."""
from isfitness.domain.scoring.claims_auditor import audit_claims, extract_front_claims
from isfitness.domain.scoring.engine import classify, score
from isfitness.domain.scoring.fingerprint import compute_fingerprint
from isfitness.domain.scoring.label_parser import parse_ocr_label
from isfitness.domain.scoring.matching import match_ingredients, match_one
from isfitness.domain.scoring.normalization import normalize_text
from isfitness.domain.scoring.nova import classify_nova

__all__ = [
    "audit_claims",
    "classify",
    "classify_nova",
    "compute_fingerprint",
    "extract_front_claims",
    "match_ingredients",
    "match_one",
    "normalize_text",
    "parse_ocr_label",
    "score",
]
