from __future__ import annotations

import json
import re
from collections.abc import Sequence
from pathlib import Path

import httpx

from isfitness.domain.knowledge.explainer import normalize_for_kb

_OFF_DEFAULT_BASE_URL = "https://static.openfoodfacts.org/data/taxonomies"
_E_CODE_RE = re.compile(r"\be([1-9]\d{2})([a-z]?)\b")
_SOURCE_NAME = "open_food_facts_odbl"
_DEFAULT_CURATED_PATH = (
    Path(__file__).resolve().parents[2]
    / "domain"
    / "knowledge"
    / "ingredients_kb.json"
)

_OFF_ALLERGEN_MAP: dict[str, str] = {
    "gluten": "gluten",
    "wheat": "gluten",
    "barley": "gluten",
    "rye": "gluten",
    "oats": "gluten",
    "milk": "lacteos",
    "dairy": "lacteos",
    "lactose": "lacteos",
    "soybeans": "soya",
    "soy": "soya",
    "soya": "soya",
    "eggs": "huevo",
    "egg": "huevo",
    "peanuts": "mani",
    "peanut": "mani",
    "nuts": "frutos_secos",
    "tree-nuts": "frutos_secos",
    "almonds": "frutos_secos",
    "hazelnuts": "frutos_secos",
    "walnuts": "frutos_secos",
    "fish": "pescado",
    "crustaceans": "mariscos",
    "molluscs": "mariscos",
    "shellfish": "mariscos",
    "sesame-seeds": "sesamo",
    "sesame": "sesamo",
    "sulphur-dioxide-and-sulphites": "sulfitos",
    "sulfites": "sulfitos",
    "sulphites": "sulfitos",
    "tartrazine": "tartrazina_sensibilidad",
}

_ALLERGEN_PRECAUTIONS: dict[str, str] = {
    "gluten": "Evitar en enfermedad celíaca o sensibilidad al gluten.",
    "lacteos": "Evitar en alergia a la proteína de leche o ajustar según tolerancia a lactosa.",
    "soya": "Evitar en personas con alergia a la soya.",
    "huevo": "Evitar en personas con alergia al huevo.",
    "mani": "Precaución estricta en alergia al maní.",
    "frutos_secos": "Evitar en alergia a frutos secos de árbol.",
    "pescado": "Evitar en personas con alergia al pescado.",
    "mariscos": "Evitar en personas con alergia a crustáceos o moluscos.",
    "sesamo": "Evitar en personas con alergia al sésamo.",
    "sulfitos": "Precaución en personas asmáticas o sensibles a sulfitos.",
    "tartrazina_sensibilidad": "Precaución en personas sensibles a tartrazina o salicilatos.",
}

_RISK_LABELS: dict[str, str] = {
    "high": "riesgo alto de sobreexposición según EFSA",
    "moderate": "riesgo moderado de sobreexposición según EFSA",
    "low": "riesgo bajo de sobreexposición según EFSA",
    "no_risk": "sin riesgo relevante reportado por EFSA",
}


def _strip_lang_prefix(value: str) -> str:
    return value.split(":", 1)[1] if ":" in value else value


def _extract_name(raw_value: dict[str, object], raw_key: str) -> tuple[str | None, str | None]:
    names = raw_value.get("name")
    es_name: str | None = None
    en_name: str | None = None
    if isinstance(names, dict):
        es_raw = names.get("es")
        en_raw = names.get("en")
        if isinstance(es_raw, str) and es_raw.strip():
            es_name = es_raw.strip()
        if isinstance(en_raw, str) and en_raw.strip():
            en_name = en_raw.strip()
    if es_name is None and en_name is None:
        fallback = _strip_lang_prefix(raw_key).replace("-", " ").strip()
        return (fallback or None, None)
    return es_name, en_name


def _additive_kind(e_code: str | None) -> str:
    if e_code is None:
        return "aditivo"
    match = _E_CODE_RE.match(e_code)
    if match is None:
        return "aditivo"
    number = int(match.group(1))
    if 100 <= number <= 199:
        return "colorante"
    if 200 <= number <= 299:
        return "conservante"
    if 400 <= number <= 499:
        return "emulsionante"
    if 950 <= number <= 969:
        return "edulcorante"
    return "aditivo"


def _extract_allergens(
    taxonomy_kind: str,
    raw_key: str,
    raw_value: dict[str, object],
) -> tuple[list[str], list[str]]:
    found: list[str] = []
    seen: set[str] = set()

    candidates: list[str] = []
    if taxonomy_kind == "allergens":
        candidates.append(_strip_lang_prefix(raw_key).lower())
    raw_allergens = raw_value.get("allergens")
    if isinstance(raw_allergens, list):
        for item in raw_allergens:
            if isinstance(item, str):
                candidates.append(_strip_lang_prefix(item).lower())

    for candidate in candidates:
        mapped = _OFF_ALLERGEN_MAP.get(candidate)
        if mapped and mapped not in seen:
            seen.add(mapped)
            found.append(mapped)

    precautions = [
        _ALLERGEN_PRECAUTIONS[code]
        for code in found
        if code in _ALLERGEN_PRECAUTIONS
    ]
    return found, precautions


def _extract_efsa_risk(raw_value: dict[str, object]) -> str | None:
    risk_field = raw_value.get("efsa_evaluation_overexposure_risk")
    if isinstance(risk_field, dict):
        en_val = risk_field.get("en")
        if isinstance(en_val, str):
            risk_key = _strip_lang_prefix(en_val).lower().strip()
            return _RISK_LABELS.get(risk_key)
    elif isinstance(risk_field, str):
        risk_key = _strip_lang_prefix(risk_field).lower().strip()
        return _RISK_LABELS.get(risk_key)
    return None


def parse_off_taxonomy_entries(
    taxonomy_kind: str,
    payload: dict[str, object],
) -> list[dict[str, object]]:
    entries: list[dict[str, object]] = []
    for raw_key, raw_value in payload.items():
        if not isinstance(raw_value, dict):
            continue
        es_name, en_name = _extract_name(raw_value, raw_key)
        preferred = es_name or en_name
        if not preferred:
            continue
        canonical_name = normalize_for_kb(preferred)
        if not canonical_name:
            continue

        aliases: list[str] = []
        key_token = normalize_for_kb(_strip_lang_prefix(raw_key))
        e_code: str | None = None
        if taxonomy_kind == "additives" and _E_CODE_RE.fullmatch(key_token):
            e_code = key_token
            aliases.append(e_code)

        if en_name:
            norm_en = normalize_for_kb(en_name)
            if norm_en and norm_en != canonical_name and norm_en not in aliases:
                aliases.append(norm_en)

        allergens, precautions = _extract_allergens(taxonomy_kind, raw_key, raw_value)
        efsa_risk = _extract_efsa_risk(raw_value)

        if taxonomy_kind == "additives":
            kind = _additive_kind(e_code)
            is_nutritious = False
            nutritional_value = "Aporte nutricional nulo o despreciable."
            why_explanation = (
                f"Aditivo alimentario catalogado en la taxonomía abierta Open Food Facts ({_strip_lang_prefix(raw_key)})."
            )
            health_effects = (
                f"Evaluación reportada: {efsa_risk}."
                if efsa_risk
                else "Uso regulado como aditivo; conviene moderar productos ultraprocesados."
            )
        elif taxonomy_kind == "allergens":
            kind = "ingrediente_culinario"
            is_nutritious = False
            nutritional_value = "Depende del alimento fuente que contiene este alérgeno."
            why_explanation = (
                "Entrada de referencia de alérgenos procedente de Open Food Facts (ODbL)."
            )
            health_effects = (
                "Puede provocar reacciones alérgicas o intolerancias en personas sensibles."
            )
        else:
            kind = "alimento"
            is_nutritious = True
            nutritional_value = "Ingrediente alimentario registrado en la taxonomía abierta Open Food Facts."
            why_explanation = (
                "Ingrediente importado de datos abiertos Open Food Facts (ODbL)."
            )
            health_effects = (
                "Revisar tabla nutricional y grado de procesamiento del producto final."
            )

        entries.append(
            {
                "canonical_name": canonical_name,
                "aliases": aliases,
                "kind": kind,
                "is_nutritious": is_nutritious,
                "nutritional_value": nutritional_value,
                "why_explanation": why_explanation,
                "allergens": allergens,
                "allergy_precautions": precautions,
                "health_effects": health_effects,
                "source": _SOURCE_NAME,
            }
        )
    return entries


def merge_into_kb(
    curated: Sequence[dict[str, object]],
    imported: Sequence[dict[str, object]],
) -> list[dict[str, object]]:
    merged: list[dict[str, object]] = [dict(item) for item in curated]
    seen: set[str] = {
        normalize_for_kb(str(item.get("canonical_name", "")))
        for item in curated
        if item.get("canonical_name")
    }
    for item in imported:
        canonical = normalize_for_kb(str(item.get("canonical_name", "")))
        if not canonical or canonical in seen:
            continue
        seen.add(canonical)
        merged.append(dict(item))
    return merged


class OpenFoodFactsTaxonomyCollector:
    def __init__(
        self,
        base_url: str = _OFF_DEFAULT_BASE_URL,
        timeout_seconds: float = 15.0,
        transport: httpx.AsyncBaseTransport | None = None,
        curated_path: Path = _DEFAULT_CURATED_PATH,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._transport = transport
        self._curated_path = curated_path

    async def _fetch_taxonomy(
        self, client: httpx.AsyncClient, taxonomy_kind: str
    ) -> list[dict[str, object]]:
        url = f"{self._base_url}/{taxonomy_kind}.json"
        response = await client.get(url)
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            return []
        return parse_off_taxonomy_entries(taxonomy_kind, payload)

    async def collect(self) -> list[dict[str, object]]:
        curated_raw = json.loads(self._curated_path.read_text(encoding="utf-8"))
        curated = [item for item in curated_raw if isinstance(item, dict)]
        imported: list[dict[str, object]] = []
        async with httpx.AsyncClient(
            timeout=self._timeout_seconds,
            transport=self._transport,
        ) as client:
            for taxonomy_kind in ("additives", "ingredients", "allergens"):
                imported.extend(await self._fetch_taxonomy(client, taxonomy_kind))
        return merge_into_kb(curated, imported)

    async def collect_and_save(self, output_path: Path) -> Path:
        merged = await self.collect()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(
            json.dumps(merged, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return output_path
