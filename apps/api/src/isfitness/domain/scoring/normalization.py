"""Normalización de texto para matching de ingredientes (.docs/backend/scoring.md §5).

NFKC → minúsculas → eliminar diacríticos (NFD + quitar combining marks)
→ todo carácter no alfanumérico a espacio → colapsar espacios → trim.
Ej: "Jarabe de Maíz HFCS!" → "jarabe de maiz hfcs".
"""
from __future__ import annotations

import re
import unicodedata

_NON_ALNUM = re.compile(r"[^0-9a-z]+")


def normalize_text(value: str) -> str:
    value = unicodedata.normalize("NFKC", value)
    value = unicodedata.normalize("NFD", value)
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = value.lower()
    value = _NON_ALNUM.sub(" ", value)
    return " ".join(value.split())


def tokenize(value: str) -> list[str]:
    return normalize_text(value).split()
