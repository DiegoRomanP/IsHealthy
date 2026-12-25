"""HealthScore — salida del motor determinista (.docs/backend/scoring.md §§1-6).

`warnings` es la lista determinista, ordenada y sin duplicados de §6:
 primero ingredientes (harm DESC, name ASC), luego nutrientes en orden
 fijo azúcares → sodio → grasas saturadas.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Warning:
    type: str  # "ingredient" | "nutrient"
    code: str
    message: str


@dataclass(frozen=True, slots=True)
class HealthScore:
    score: int  # 0..100 entero
    classification: str  # saludable | moderado | no_saludable
    warnings: tuple[Warning, ...]
