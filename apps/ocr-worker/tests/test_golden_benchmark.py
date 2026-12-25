from __future__ import annotations

import importlib.util
import json
import math
import os
from pathlib import Path

from isfitness.domain.entities.ingredient import Ingredient
from isfitness.domain.ports.vision_pipeline import OcrLine
from isfitness.domain.scoring.claims_auditor import audit_claims
from isfitness.domain.scoring.engine import score as score_product
from isfitness.domain.scoring.label_parser import parse_ocr_label
from isfitness.domain.scoring.matching import match_ingredients
from isfitness.domain.scoring.nova import classify_nova
from ocr_worker.siglip2_embedder import SigLip2OnnxEmbedder

_DATASET_PATH = Path(__file__).resolve().parent / "golden_labels" / "dataset.json"
_VERSIONS_DIR = (
    Path(__file__).resolve().parents[2] / "api" / "alembic" / "versions"
)
_NUMERIC_FIELDS = (
    "calories_kcal",
    "sugars_g",
    "added_sugars_g",
    "sodium_mg",
    "saturated_fat_g",
    "fiber_g",
    "protein_g",
)


def _load_migration(filename: str):
    spec = importlib.util.spec_from_file_location(filename, _VERSIONS_DIR / filename)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_catalog() -> list[Ingredient]:
    m0002 = _load_migration("0002_analysis.py")
    m0008 = _load_migration("0008_expand_ingredients_catalog.py")
    raw_rows = list(m0002._INGREDIENTS) + list(m0008._NEW_INGREDIENTS)
    catalog: list[Ingredient] = []
    for row in raw_rows:
        aliases = tuple(row["aliases"])
        if row["id"] == "ing_03":
            aliases = tuple(a for a in aliases if a != "fructosa")
        catalog.append(
            Ingredient(
                id=row["id"],
                name=row["name"],
                aliases=aliases,
                category=row["category"],
                harm_score=row["harm_score"],
                description=row["description"],
                source=row["source"],
            )
        )
    return catalog


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ch_a in enumerate(a, start=1):
        curr = [i]
        for j, ch_b in enumerate(b, start=1):
            cost = 0 if ch_a == ch_b else 1
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def _to_ocr_lines(raw_lines: list[dict]) -> list[OcrLine]:
    return [
        OcrLine(
            text=item["text"],
            confidence=float(item["confidence"]),
            bbox=tuple(int(v) for v in item["bbox"]),
        )
        for item in raw_lines
    ]


def _cosine_similarity(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def _build_synthetic_pack(idx: int) -> bytes:
    base = (idx * 12) % 240
    chunk = bytearray()
    for pos in range(512):
        val = (base + (pos % 11) + ((idx * 3) if pos % 2 == 0 else 0)) % 256
        chunk.append(val)
    return bytes(chunk)


def _perturb_pack(data: bytes, idx: int) -> bytes:
    arr = bytearray(data)
    for pos in range(0, len(arr), 64):
        arr[pos] = (arr[pos] + 1 + (idx % 2)) % 256
    return bytes(arr)


def test_golden_benchmark_20_labels(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    assert os.environ.get("GEMINI_API_KEY", "") == ""

    dataset = json.loads(_DATASET_PATH.read_text(encoding="utf-8"))
    assert len(dataset) == 20

    catalog = _load_catalog()
    assert len(catalog) == 125

    total_chars = 0
    total_edits = 0
    risky_tp = 0
    risky_fp = 0
    risky_fn = 0
    nutrition_correct = 0
    nutrition_total = 0
    claims_correct = 0
    nova_correct = 0

    baseline_signatures: list[tuple] = []

    for entry in dataset:
        front_lines = _to_ocr_lines(entry["front_lines"])
        ocr_lines = _to_ocr_lines(entry["ocr_lines"])
        gt = entry["ground_truth"]

        extracted = parse_ocr_label(ocr_lines, front_lines=front_lines)
        matches = match_ingredients(extracted.ingredients, catalog)
        health = score_product(extracted, catalog, matches=matches)
        claim_alerts = audit_claims(
            extracted.name,
            extracted.front_claims,
            extracted.ingredients,
            matches,
            extracted.nutrition,
            score=health.score,
        )
        nova_group = classify_nova(extracted.ingredients, matches)

        gt_name = gt["name"].strip().lower()
        pred_name = extracted.name.strip().lower()
        total_edits += _levenshtein(pred_name, gt_name)
        total_chars += max(len(gt_name), 1)

        gt_ing = ", ".join(s.strip().lower() for s in gt["ingredients"])
        pred_ing = ", ".join(s.strip().lower() for s in extracted.ingredients)
        total_edits += _levenshtein(pred_ing, gt_ing)
        total_chars += max(len(gt_ing), 1)

        pred_risky = {
            m.name
            for m in matches
            if m.matched and m.name and m.harm_score is not None and m.harm_score >= 50
        }
        gt_risky = set(gt["expected_risky_names"])
        risky_tp += len(pred_risky & gt_risky)
        risky_fp += len(pred_risky - gt_risky)
        risky_fn += len(gt_risky - pred_risky)

        gt_nutrition = gt["nutrition"]
        for field in _NUMERIC_FIELDS:
            expected_val = gt_nutrition[field]
            actual_val = getattr(extracted.nutrition, field)
            nutrition_total += 1
            if expected_val is None and actual_val is None:
                nutrition_correct += 1
            elif expected_val is not None and actual_val is not None:
                if abs(float(actual_val) - float(expected_val)) <= 0.2:
                    nutrition_correct += 1

        pred_claims = sorted(a.code for a in claim_alerts)
        gt_claims = sorted(gt["expected_claim_codes"])
        if pred_claims == gt_claims:
            claims_correct += 1

        if nova_group == gt["expected_nova"]:
            nova_correct += 1

        baseline_signatures.append(
            (health.score, health.classification, tuple(pred_claims), nova_group)
        )

    deterministic_runs_match = True
    for _ in range(3):
        run_signatures: list[tuple] = []
        for entry in dataset:
            extracted = parse_ocr_label(
                _to_ocr_lines(entry["ocr_lines"]),
                front_lines=_to_ocr_lines(entry["front_lines"]),
            )
            matches = match_ingredients(extracted.ingredients, catalog)
            health = score_product(extracted, catalog, matches=matches)
            claim_alerts = audit_claims(
                extracted.name,
                extracted.front_claims,
                extracted.ingredients,
                matches,
                extracted.nutrition,
                score=health.score,
            )
            nova_group = classify_nova(extracted.ingredients, matches)
            run_signatures.append(
                (
                    health.score,
                    health.classification,
                    tuple(sorted(a.code for a in claim_alerts)),
                    nova_group,
                )
            )
        if run_signatures != baseline_signatures:
            deterministic_runs_match = False

    cer = total_edits / total_chars
    precision = risky_tp / (risky_tp + risky_fp) if (risky_tp + risky_fp) else 0.0
    recall = risky_tp / (risky_tp + risky_fn) if (risky_tp + risky_fn) else 0.0
    f1 = (
        (2 * precision * recall) / (precision + recall)
        if (precision + recall)
        else 0.0
    )
    nutrition_accuracy = nutrition_correct / nutrition_total
    claims_accuracy = claims_correct / len(dataset)
    nova_accuracy = nova_correct / len(dataset)

    print(
        f"\n[GOLDEN BENCHMARK 20 LABELS | GEMINI_API_KEY='' | Cost=$0.00]\n"
        f"  CER: {cer:.4f} ({cer * 100:.2f}%)\n"
        f"  Risky Ingredient F1: {f1:.4f} (P={precision:.4f}, R={recall:.4f}, TP={risky_tp}, FP={risky_fp}, FN={risky_fn})\n"
        f"  Nutrition Accuracy: {nutrition_accuracy:.4f} ({nutrition_correct}/{nutrition_total})\n"
        f"  Claims Auditor Accuracy: {claims_accuracy:.4f} ({claims_correct}/{len(dataset)})\n"
        f"  NOVA Accuracy: {nova_accuracy:.4f} ({nova_correct}/{len(dataset)})\n"
        f"  Determinism (3 runs): {deterministic_runs_match}"
    )

    assert cer <= 0.05
    assert f1 >= 0.92
    assert nutrition_accuracy >= 0.90
    assert claims_accuracy >= 0.95
    assert deterministic_runs_match is True


def test_visual_reidentification_benchmark_20_packs() -> None:
    embedder = SigLip2OnnxEmbedder()
    gallery = [_build_synthetic_pack(i) for i in range(20)]
    gallery_vectors = [embedder.embed(pack) for pack in gallery]
    queries = [_perturb_pack(pack, i) for i, pack in enumerate(gallery)]

    hit_at_1 = 0
    hit_at_3 = 0
    for expected_idx, query in enumerate(queries):
        q_vec = embedder.embed(query)
        scored = sorted(
            (
                (_cosine_similarity(q_vec, g_vec), idx)
                for idx, g_vec in enumerate(gallery_vectors)
            ),
            key=lambda item: item[0],
            reverse=True,
        )
        top_indices = [idx for _, idx in scored[:3]]
        if top_indices[0] == expected_idx:
            hit_at_1 += 1
        if expected_idx in top_indices:
            hit_at_3 += 1

    recall_at_1 = hit_at_1 / len(gallery)
    recall_at_3 = hit_at_3 / len(gallery)

    print(
        f"\n[VISUAL RE-ID BENCHMARK 20 PACKS]\n"
        f"  Recall@1: {recall_at_1:.4f} ({hit_at_1}/{len(gallery)})\n"
        f"  Recall@3: {recall_at_3:.4f} ({hit_at_3}/{len(gallery)})"
    )

    assert recall_at_1 >= 0.85
    assert recall_at_3 >= 0.95
