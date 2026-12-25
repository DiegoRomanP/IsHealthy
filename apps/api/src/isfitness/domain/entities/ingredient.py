"""Entidad Ingredient — fila de la tabla versionada de ingredientes.

`harm_score` 0..100: 0 = inocuo documentado; 30..49 = controvertido;
50..69 = vigilado por autoridades; >=70 = riesgo documentado (OMS/IARC).
Los `nutriente` llevan harm_score = 0 fijo (.docs/backend/scoring.md §5).
"""
from __future__ import annotations

from dataclasses import dataclass

VALID_CATEGORIES = ("nutriente", "aditivo", "riesgoso")


@dataclass(frozen=True, slots=True)
class Ingredient:
    id: str
    name: str
    aliases: tuple[str, ...] = ()
    category: str = "aditivo"
    harm_score: int = 0
    description: str = ""
    source: str = ""
