"""Matching determinista de ingredientes contra la tabla (.docs/backend/scoring.md §5).

Nivel 1 (exacto): texto normalizado == name o alias de una fila.
Nivel 2 (tokens): todos los tokens de un name/alias aparecen como tokens
CONTIGUOS del texto del ingrediente.

Precedencia estricta: si existe al menos un match de Nivel 1, se resuelve
entre esos candidatos SIN considerar los de Nivel 2. Solo si no hay Nivel 1
se consultan los matches por tokens.
Desempate dentro de cada nivel: mayor harm_score; empate → name alfabéticamente
menor. Sin match → matched=False, sin penalización, sin warning.

`match_ingredients` precomputa las formas normalizadas de la tabla una sola
vez para todos los ingredientes extraídos.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Sequence

from isfitness.domain.entities.ingredient import Ingredient
from isfitness.domain.scoring.normalization import normalize_text

_SIN_INS_RE = re.compile(
    r"\b(?:sin|ins)\s+(\d{3,4}[a-z]?)(?:\s+(?:i{1,3}|iv|v|vi{1,3}))?\b"
)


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


@dataclass(frozen=True, slots=True)
class _PreparedRow:
    row: Ingredient
    exact_forms: frozenset[str]
    token_forms: tuple[tuple[str, ...], ...]


def _prepare(table: Sequence[Ingredient]) -> tuple[_PreparedRow, ...]:
    prepared: list[_PreparedRow] = []
    for row in table:
        candidates = (row.name, *row.aliases)
        normalized_forms = {
            normalized
            for candidate in candidates
            if (normalized := normalize_text(candidate))
        }
        token_forms = tuple(
            dict.fromkeys(tuple(form.split()) for form in normalized_forms)
        )
        prepared.append(
            _PreparedRow(
                row=row,
                exact_forms=frozenset(normalized_forms),
                token_forms=token_forms,
            )
        )
    return tuple(prepared)


def _tokens_contiguous(text_tokens: list[str], candidate: tuple[str, ...]) -> bool:
    length = len(candidate)
    if length == 0 or length > len(text_tokens):
        return False
    return any(
        tuple(text_tokens[i : i + length]) == candidate
        for i in range(len(text_tokens) - length + 1)
    )


def _better(candidate: Ingredient, current: Ingredient | None) -> bool:
    if current is None:
        return True
    return candidate.harm_score > current.harm_score or (
        candidate.harm_score == current.harm_score and candidate.name < current.name
    )


def _candidate_forms(norm: str) -> tuple[str, ...]:
    codex_norm = _SIN_INS_RE.sub(r"e\1", norm)
    if codex_norm != norm:
        return (norm, codex_norm)
    return (norm,)


def _match_prepared(
    norm: str, prepared: Sequence[_PreparedRow]
) -> Ingredient | None:
    if not norm:
        return None

    forms = _candidate_forms(norm)
    best_exact: Ingredient | None = None
    for form in forms:
        for item in prepared:
            if form in item.exact_forms and _better(item.row, best_exact):
                best_exact = item.row
    if best_exact is not None:
        return best_exact

    best_tokens: Ingredient | None = None
    for form in forms:
        text_tokens = form.split()
        for item in prepared:
            if any(
                _tokens_contiguous(text_tokens, candidate)
                for candidate in item.token_forms
            ) and _better(item.row, best_tokens):
                best_tokens = item.row
    return best_tokens


def match_one(text: str, table: Sequence[Ingredient]) -> Ingredient | None:
    return _match_prepared(normalize_text(text), _prepare(table))


def match_ingredients(
    texts: Sequence[str], table: Sequence[Ingredient]
) -> list[IngredientMatch]:
    prepared = _prepare(table)
    matches: list[IngredientMatch] = []
    for text in texts:
        row = _match_prepared(normalize_text(text), prepared)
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
