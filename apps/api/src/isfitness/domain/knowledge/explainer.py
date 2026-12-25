from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from isfitness.domain.entities.claim_alert import ClaimAlert
from isfitness.domain.entities.nutrition import NutritionPerServing
from isfitness.domain.knowledge.loader import load_default_knowledge_base
from isfitness.domain.knowledge.models import (
    AllergenAlert,
    IngredientExplanation,
    IngredientKnowledgeEntry,
    ProductExplanation,
)
from isfitness.domain.scoring.matching import IngredientMatch
from isfitness.domain.scoring.normalization import normalize_text

_CODE_PREFIX_RE = re.compile(r"\b(?:sin|ins|e)\s+([1-9]\d{2}[a-z]?)\b")
_E_CODE_TOKEN_RE = re.compile(r"\be([1-9]\d{2})([a-z]?)\b")

_ALLERGEN_LABELS: dict[str, str] = {
    "gluten": "Gluten",
    "lacteos": "Lácteos",
    "soya": "Soya",
    "huevo": "Huevo",
    "mani": "Maní",
    "frutos_secos": "Frutos secos",
    "pescado": "Pescado",
    "mariscos": "Mariscos",
    "sesamo": "Sésamo",
    "sulfitos": "Sulfitos",
    "tartrazina_sensibilidad": "Sensibilidad a tartrazina",
}

_DEFAULT_PRECAUTIONS: dict[str, str] = {
    "gluten": "Evitar en enfermedad celíaca o sensibilidad al gluten no celíaca.",
    "lacteos": "Evitar en alergia a la proteína de leche o ajustar según tolerancia a la lactosa.",
    "soya": "Evitar en personas con alergia a la soya o derivados.",
    "huevo": "Evitar en personas con alergia al huevo.",
    "mani": "Precaución estricta en alergia al maní; puede provocar reacciones graves.",
    "frutos_secos": "Evitar en alergia a frutos secos de árbol.",
    "pescado": "Evitar en personas con alergia al pescado.",
    "mariscos": "Evitar en personas con alergia a crustáceos o moluscos.",
    "sesamo": "Evitar en personas con alergia al ajonjolí o sésamo.",
    "sulfitos": "Precaución en personas asmáticas o con sensibilidad a sulfitos.",
    "tartrazina_sensibilidad": "Precaución en personas con asma o intolerancia a salicilatos/aspirina.",
}

_RISK_KINDS = frozenset(
    {"aditivo", "colorante", "conservante", "edulcorante", "emulsionante", "riesgoso"}
)

_HIGH_RISK_KINDS = frozenset({"riesgoso", "colorante", "conservante", "edulcorante"})


@dataclass(frozen=True, slots=True)
class _PreparedEntry:
    entry: IngredientKnowledgeEntry
    exact_forms: frozenset[str]
    token_forms: tuple[tuple[str, ...], ...]


def normalize_for_kb(text: str) -> str:
    normalized = normalize_text(text)
    return _CODE_PREFIX_RE.sub(r"e\1", normalized)


def _prepare_kb(
    kb: Sequence[IngredientKnowledgeEntry],
) -> tuple[_PreparedEntry, ...]:
    prepared: list[_PreparedEntry] = []
    for entry in kb:
        candidates = (entry.canonical_name, *entry.aliases)
        forms = {
            norm for candidate in candidates if (norm := normalize_for_kb(candidate))
        }
        token_forms = tuple(
            dict.fromkeys(
                sorted(
                    (tuple(form.split()) for form in forms),
                    key=lambda tokens: len(tokens),
                    reverse=True,
                )
            )
        )
        prepared.append(
            _PreparedEntry(
                entry=entry,
                exact_forms=frozenset(forms),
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


def _match_rank(
    entry: IngredientKnowledgeEntry, matched_len: int
) -> tuple[int, int, str]:
    risk_priority = 1 if entry.kind in _RISK_KINDS else 0
    return (matched_len, risk_priority, entry.canonical_name)


def _find_entry(
    normalized: str, prepared: Sequence[_PreparedEntry]
) -> IngredientKnowledgeEntry | None:
    if not normalized:
        return None

    exact_matches = [item.entry for item in prepared if normalized in item.exact_forms]
    if exact_matches:
        exact_matches.sort(
            key=lambda e: (1 if e.kind in _RISK_KINDS else 0, e.canonical_name),
            reverse=True,
        )
        return exact_matches[0]

    text_tokens = normalized.split()
    best_entry: IngredientKnowledgeEntry | None = None
    best_score: tuple[int, int, str] | None = None
    for item in prepared:
        for token_form in item.token_forms:
            if _tokens_contiguous(text_tokens, token_form):
                score = _match_rank(item.entry, len(token_form))
                if best_score is None or score > best_score:
                    best_score = score
                    best_entry = item.entry
                break
    return best_entry


def _chemical_class_fallback(
    raw_text: str, normalized: str
) -> IngredientExplanation | None:
    match = _E_CODE_TOKEN_RE.search(normalized)
    if match is None:
        return None
    number = int(match.group(1))
    suffix = match.group(2)
    code = f"e{number}{suffix}"

    if 100 <= number <= 199:
        kind = "colorante"
        why = (
            f"El código {code.upper()} pertenece al grupo de colorantes alimentarios "
            "(E100-E199), usados para modificar la apariencia visual sin aportar valor nutricional."
        )
        effects = (
            "Algunos colorantes sintéticos se asocian con sensibilidad o intolerancia en personas susceptibles."
        )
    elif 200 <= number <= 299:
        kind = "conservante"
        why = (
            f"El código {code.upper()} pertenece al grupo de conservantes alimentarios "
            "(E200-E299), empleados para prolongar la vida útil inhibiendo microorganismos."
        )
        effects = (
            "Uso regulado; conviene moderar el consumo frecuente de productos con múltiples conservantes."
        )
    elif 300 <= number <= 399:
        kind = "aditivo"
        why = (
            f"El código {code.upper()} pertenece al grupo de antioxidantes o reguladores de acidez "
            "(E300-E399), usados para estabilizar el producto y evitar oxidación."
        )
        effects = (
            "Suelen emplearse en dosis bajas; su efecto depende de la frecuencia de consumo y del alimento."
        )
    elif 400 <= number <= 499:
        kind = "emulsionante"
        why = (
            f"El código {code.upper()} pertenece al grupo de emulsionantes, espesantes o estabilizadores "
            "(E400-E499), que mejoran la textura y mezcla del producto."
        )
        effects = (
            "Algunos estabilizantes pueden causar molestias digestivas en personas sensibles si se consumen en exceso."
        )
    elif 500 <= number <= 599:
        kind = "aditivo"
        why = (
            f"El código {code.upper()} pertenece al grupo de reguladores de acidez, leudantes o antiaglomerantes "
            "(E500-E599)."
        )
        effects = (
            "En cantidades de uso habitual suelen ser seguros, aunque reflejan procesamiento industrial."
        )
    elif 600 <= number <= 699:
        kind = "aditivo"
        why = (
            f"El código {code.upper()} pertenece al grupo de potenciadores de sabor (E600-E699), "
            "utilizados para intensificar el gusto en productos procesados."
        )
        effects = (
            "Pueden favorecer el sobreconsumo de alimentos ultraprocesados y aportar sodio adicional."
        )
    elif 950 <= number <= 969:
        kind = "edulcorante"
        why = (
            f"El código {code.upper()} pertenece al grupo de edulcorantes (E950-E969), "
            "que aportan dulzor sin azúcar."
        )
        effects = (
            "Moderar su consumo habitual; algunos polioles pueden causar malestar digestivo en exceso."
        )
    else:
        return None

    return IngredientExplanation(
        raw_name=raw_text,
        canonical_name=code,
        kind=kind,
        is_nutritious=False,
        nutritional_value="Aporte nutricional nulo o despreciable.",
        why_explanation=why,
        allergens=(),
        allergy_precautions=(),
        health_effects=effects,
        source="chemical_class_fallback",
        known=False,
    )


def _explain_with_prepared(
    raw_text: str,
    prepared: Sequence[_PreparedEntry],
    match: IngredientMatch | None = None,
) -> IngredientExplanation:
    normalized = normalize_for_kb(raw_text)
    entry = _find_entry(normalized, prepared)
    if entry is None and match is not None and match.matched and match.name:
        entry = _find_entry(normalize_for_kb(match.name), prepared)

    if entry is not None:
        return IngredientExplanation(
            raw_name=raw_text,
            canonical_name=entry.canonical_name,
            kind=entry.kind,
            is_nutritious=entry.is_nutritious,
            nutritional_value=entry.nutritional_value,
            why_explanation=entry.why_explanation,
            allergens=entry.allergens,
            allergy_precautions=entry.allergy_precautions,
            health_effects=entry.health_effects,
            source=entry.source,
            known=True,
        )

    fallback = _chemical_class_fallback(raw_text, normalized)
    if fallback is not None:
        return fallback

    if match is not None and match.matched and match.description:
        kind = match.category or "aditivo"
        is_nutritious = kind in ("alimento", "nutriente")
        return IngredientExplanation(
            raw_name=raw_text,
            canonical_name=match.name,
            kind=kind,
            is_nutritious=is_nutritious,
            nutritional_value="Valor nutricional específico no registrado en la base local.",
            why_explanation=match.description,
            allergens=(),
            allergy_precautions=(),
            health_effects="Revisar etiqueta completa y tabla nutricional para mayor contexto.",
            source="ingredient_table_match",
            known=True,
        )

    return IngredientExplanation(
        raw_name=raw_text,
        canonical_name=None,
        kind="ingrediente_culinario",
        is_nutritious=None,
        nutritional_value="No hay información nutricional específica en la base local.",
        why_explanation=(
            "Ingrediente aún no catalogado en nuestra base abierta local; se recomienda revisar "
            "su posición en la lista (los primeros ingredientes están en mayor proporción)."
        ),
        allergens=(),
        allergy_precautions=(),
        health_effects="Sin alertas conocidas en la base local.",
        source="unknown_local_fallback",
        known=False,
    )


def explain_ingredient(
    raw_text: str,
    kb: Sequence[IngredientKnowledgeEntry],
    match: IngredientMatch | None = None,
) -> IngredientExplanation:
    prepared = _prepare_kb(kb)
    return _explain_with_prepared(raw_text, prepared, match=match)


def _dedupe(items: Sequence[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        cleaned = item.strip()
        if not cleaned or cleaned in seen:
            continue
        seen.add(cleaned)
        out.append(cleaned)
    return tuple(out)


def _build_allergen_alerts(
    explanations: Sequence[IngredientExplanation],
) -> tuple[AllergenAlert, ...]:
    triggers: dict[str, list[str]] = {}
    precautions: dict[str, list[str]] = {}

    for item in explanations:
        for allergen in item.allergens:
            triggers.setdefault(allergen, []).append(item.raw_name)
            bucket = precautions.setdefault(allergen, [])
            default_tip = _DEFAULT_PRECAUTIONS.get(allergen)
            if default_tip:
                bucket.append(default_tip)
            for tip in item.allergy_precautions:
                bucket.append(tip)

    alerts = [
        AllergenAlert(
            allergen=allergen,
            label=_ALLERGEN_LABELS.get(allergen, allergen),
            triggered_by=_dedupe(names),
            precautions=_dedupe(precautions.get(allergen, ())),
        )
        for allergen, names in triggers.items()
    ]
    alerts.sort(key=lambda a: a.label)
    return tuple(alerts)


def _compute_verdict(
    *,
    score: int | None,
    classification: str | None,
    nutrition: NutritionPerServing | None,
    nova_group: int | None,
    claim_alerts: Sequence[ClaimAlert],
    explanations: Sequence[IngredientExplanation],
) -> str:
    if score is not None:
        if score >= 70:
            return "nutritivo"
        if score >= 40:
            return "moderado"
        return "poco_nutritivo"

    if classification == "saludable":
        return "nutritivo"
    if classification == "moderado":
        return "moderado"
    if classification == "no_saludable":
        return "poco_nutritivo"

    points = 50
    if nutrition is not None:
        added = (
            nutrition.added_sugars_g
            if nutrition.added_sugars_g is not None
            else nutrition.sugars_g
        )
        if added is not None:
            if added > Decimal("20"):
                points -= 18
            elif added > Decimal("10"):
                points -= 10
            elif added > Decimal("5"):
                points -= 5
        if nutrition.sodium_mg is not None:
            if nutrition.sodium_mg > Decimal("600"):
                points -= 15
            elif nutrition.sodium_mg > Decimal("400"):
                points -= 10
            elif nutrition.sodium_mg > Decimal("120"):
                points -= 5
        if nutrition.saturated_fat_g is not None:
            if nutrition.saturated_fat_g > Decimal("5"):
                points -= 12
            elif nutrition.saturated_fat_g > Decimal("3"):
                points -= 8
            elif nutrition.saturated_fat_g > Decimal("1.5"):
                points -= 4
        if nutrition.fiber_g is not None:
            if nutrition.fiber_g >= Decimal("3"):
                points += 10
            elif nutrition.fiber_g > Decimal("1.5"):
                points += 5
        if nutrition.protein_g is not None:
            if nutrition.protein_g >= Decimal("8"):
                points += 10
            elif nutrition.protein_g > Decimal("4"):
                points += 5

    nutritious_count = 0
    seen_canonical: set[str] = set()
    for item in explanations:
        key = item.canonical_name or normalize_for_kb(item.raw_name)
        if key in seen_canonical:
            continue
        seen_canonical.add(key)
        if item.is_nutritious is True and item.kind in ("alimento", "nutriente"):
            nutritious_count += 1
        elif item.kind in _HIGH_RISK_KINDS:
            points -= 8
        elif item.kind == "emulsionante" or item.kind == "aditivo":
            points -= 4
        elif item.is_nutritious is False:
            points -= 3

    points += min(25, nutritious_count * 5)

    if nova_group == 4:
        points -= 10
    elif nova_group == 1:
        points += 5

    if claim_alerts:
        points -= min(10, len(claim_alerts) * 5)

    if points >= 70:
        return "nutritivo"
    if points >= 40:
        return "moderado"
    return "poco_nutritivo"


def _collect_factors(
    *,
    nutrition: NutritionPerServing | None,
    nova_group: int | None,
    claim_alerts: Sequence[ClaimAlert],
    explanations: Sequence[IngredientExplanation],
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    positives: list[str] = []
    negatives: list[str] = []

    if nutrition is not None:
        if nutrition.protein_g is not None and nutrition.protein_g >= Decimal("5"):
            positives.append(
                f"Aporta {nutrition.protein_g} g de proteína por porción."
            )
        if nutrition.fiber_g is not None and nutrition.fiber_g >= Decimal("2"):
            positives.append(
                f"Buena fuente de fibra dietética ({nutrition.fiber_g} g por porción)."
            )
        added = (
            nutrition.added_sugars_g
            if nutrition.added_sugars_g is not None
            else nutrition.sugars_g
        )
        if added is not None and added > Decimal("10"):
            negatives.append(
                f"Contenido elevado de azúcares ({added} g por porción)."
            )
        elif (
            nutrition.added_sugars_g is not None
            and nutrition.added_sugars_g <= Decimal("2")
        ):
            positives.append("Bajo en azúcares añadidos.")

        if nutrition.sodium_mg is not None and nutrition.sodium_mg > Decimal("400"):
            negatives.append(
                f"Sodio elevado ({nutrition.sodium_mg} mg por porción)."
            )
        elif nutrition.sodium_mg is not None and nutrition.sodium_mg <= Decimal("120"):
            positives.append("Bajo en sodio por porción.")

        if (
            nutrition.saturated_fat_g is not None
            and nutrition.saturated_fat_g > Decimal("3")
        ):
            negatives.append(
                f"Grasa saturada elevada ({nutrition.saturated_fat_g} g por porción)."
            )

    if nova_group == 1:
        positives.append("Mínimamente procesado (NOVA 1).")
    elif nova_group == 4:
        negatives.append("Producto ultraprocesado (NOVA 4).")

    for item in explanations:
        label = item.canonical_name or item.raw_name
        if item.is_nutritious is True and item.kind in ("alimento", "nutriente"):
            positives.append(f"Incluye {item.raw_name}: {item.nutritional_value}")
        elif item.kind == "riesgoso":
            negatives.append(f"Contiene {item.raw_name} ({label}): {item.health_effects}")
        elif item.kind in ("colorante", "conservante", "edulcorante"):
            negatives.append(f"Contiene {item.kind} ({item.raw_name}).")
        elif item.kind == "emulsionante" and not item.is_nutritious:
            negatives.append(f"Contiene emulsionante/estabilizante ({item.raw_name}).")
        elif item.kind == "aditivo" and not item.is_nutritious:
            negatives.append(f"Contiene aditivo ({item.raw_name}).")
        elif item.is_nutritious is False and item.kind == "ingrediente_culinario":
            negatives.append(f"Ingrediente refinado o de bajo valor nutricional: {item.raw_name}.")

    for alert in claim_alerts:
        negatives.append(f"Alerta de etiquetado ({alert.claim_detected}): {alert.explanation}")

    return _dedupe(positives), _dedupe(negatives)


def _build_summary(
    *,
    product_name: str,
    verdict: str,
    positives: Sequence[str],
    negatives: Sequence[str],
    allergen_alerts: Sequence[AllergenAlert],
) -> str:
    if verdict == "nutritivo":
        base = f"{product_name} presenta un perfil nutritivo equilibrado basado principalmente en ingredientes de valor nutricional."
    elif verdict == "moderado":
        base = f"{product_name} tiene un perfil moderado: combina ingredientes útiles con componentes procesados o aditivos que conviene moderar."
    else:
        base = f"{product_name} es poco nutritivo por la presencia de ingredientes refinados, azúcares, sodio o aditivos de uso industrial."

    extras: list[str] = []
    if positives and verdict != "poco_nutritivo":
        extras.append(f"Destacan {len(positives)} factores positivos.")
    if negatives:
        extras.append(f"Se identificaron {len(negatives)} factores a vigilar.")
    if allergen_alerts:
        labels = ", ".join(alert.label for alert in allergen_alerts)
        extras.append(f"Precaución por alérgenos: {labels}.")

    return " ".join([base, *extras])


def explain_product(
    product_id: str | None,
    product_name: str,
    raw_ingredients: Sequence[str],
    matches: Sequence[IngredientMatch] | None = None,
    nutrition: NutritionPerServing | None = None,
    score: int | None = None,
    classification: str | None = None,
    claim_alerts: Sequence[ClaimAlert] | None = None,
    nova_group: int | None = None,
    kb: Sequence[IngredientKnowledgeEntry] | None = None,
) -> ProductExplanation:
    active_kb = kb if kb is not None else load_default_knowledge_base()
    prepared = _prepare_kb(active_kb)
    alerts_seq = tuple(claim_alerts) if claim_alerts is not None else ()

    ingredient_explanations: list[IngredientExplanation] = []
    for idx, raw_text in enumerate(raw_ingredients):
        cleaned = raw_text.strip()
        if not cleaned:
            continue
        match = matches[idx] if matches is not None and idx < len(matches) else None
        ingredient_explanations.append(
            _explain_with_prepared(cleaned, prepared, match=match)
        )

    explanations_tuple = tuple(ingredient_explanations)
    allergen_alerts = _build_allergen_alerts(explanations_tuple)
    positives, negatives = _collect_factors(
        nutrition=nutrition,
        nova_group=nova_group,
        claim_alerts=alerts_seq,
        explanations=explanations_tuple,
    )
    verdict = _compute_verdict(
        score=score,
        classification=classification,
        nutrition=nutrition,
        nova_group=nova_group,
        claim_alerts=alerts_seq,
        explanations=explanations_tuple,
    )
    summary = _build_summary(
        product_name=product_name,
        verdict=verdict,
        positives=positives,
        negatives=negatives,
        allergen_alerts=allergen_alerts,
    )

    return ProductExplanation(
        product_id=product_id,
        product_name=product_name,
        is_nutritious_verdict=verdict,
        summary=summary,
        positive_factors=positives,
        negative_factors=negatives,
        allergen_alerts=allergen_alerts,
        ingredient_explanations=explanations_tuple,
    )
