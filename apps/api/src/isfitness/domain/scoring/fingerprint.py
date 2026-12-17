"""Huella de producto: sha256 de nombre+marca normalizados (Etapa 3).

Formato del input: f"{normalize(name)}|{normalize(brand or '')}". Se
persiste el hex digest (64 chars); la API lo presenta con prefijo
"sha256:" (docs/api.md §9).
"""
from __future__ import annotations

import hashlib

from isfitness.domain.scoring.normalization import normalize_text


def compute_fingerprint(name: str, brand: str | None) -> str:
    raw = f"{normalize_text(name)}|{normalize_text(brand or '')}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
