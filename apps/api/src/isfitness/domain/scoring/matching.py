"""Matching determinista de ingredientes contra la tabla (docs/scoring.md §5).

Nivel 1 (exacto): texto normalizado == name o alias de una fila.
Nivel 2 (tokens): todos los tokens de un name/alias aparecen como tokens
CONTIGUOS del texto del ingrediente.
Desempate: mayor harm_score; empate → name alfabéticamente menor.
Sin match → matched=False, sin penalización, sin warning.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from isfitness.domain.entities.ingredient import Ingredient
from isfitness.domain.scoring.normalization import normalize_text


@dataclass(frozen=True, slots=True)
class IngredientMatch:
    """Un ingrediente tal como aparece en el envase + su fila matched.

    Los campos name/harm_score/category/description están denormalizados
    para persistir/presentar el resultado sin recargar la tabla.
    """

    text: str
    matched: bool
    name: str | None = None
    harm_score: int | None = None
    category: str | None = None
    description: str | None = None


def _tokens_contiguous(text_tokens: list[str], candidate: str) -> bool:
    cand_tokens = normalize_text(candidate).split()
    length = len(cand_tokens)
    if length == 0:
        return False
    return any(
        text_tokens[i : i + length] == cand_tokens
        for i in range(len(text_tokens) - length + 1)
    )


def _row_matches(norm: str, row: Ingredient) -> bool:
    if norm == normalize_text(row.name):
        return True
    return any(norm == normalize_text(alias) for alias in row.aliases) or any(
        _tokens_contiguous(norm.split(), candidate)
        for candidate in (row.name, *row.aliases)
    )


def match_one(text: str, table: Sequence[Ingredient]) -> Ingredient | None:
    norm = normalize_text(text)
    if not norm:
        return None
    best: Ingredient | None = None
    for row in table:
        if not _row_matches(norm, row):
            continue
        if best is None:
            best = row
            continue
        # Desempate determinista: harm DESC, name ASC (orden de la tabla irrelevante).
        if row.harm_score > best.harm_score or (
            row.harm_score == best.harm_score and row.name < best.name
        ):
            best = row
    return best


def match_ingredients(
    texts: Sequence[str], table: Sequence[Ingredient]
) -> list[IngredientMatch]:
    matches: list[IngredientMatch] = []
    for text in texts:
        row = match_one(text, table)
        if row is None:
            matches.append(IngredientMatch(text=text, matched=False))
        else:
            matches.append(
                IngredientMatch(
                    text=text,
                    matched=True,
                    name=row.name,
                    harm_score=row.harm_score,
                    category=row.category,
                    description=row.description,
                )
            )
    return matches
