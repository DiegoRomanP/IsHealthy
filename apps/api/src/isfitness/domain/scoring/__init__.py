"""Motor de scoring determinista + matching + huella (.docs/backend/scoring.md)."""
from isfitness.domain.scoring.engine import classify, score
from isfitness.domain.scoring.fingerprint import compute_fingerprint
from isfitness.domain.scoring.matching import match_ingredients, match_one
from isfitness.domain.scoring.normalization import normalize_text

__all__ = [
    "classify",
    "compute_fingerprint",
    "match_ingredients",
    "match_one",
    "normalize_text",
    "score",
]
