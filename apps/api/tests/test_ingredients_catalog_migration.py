from __future__ import annotations

import importlib.util
from pathlib import Path

from isfitness.domain.scoring.normalization import normalize_text

_VERSIONS_DIR = Path(__file__).resolve().parents[1] / "alembic" / "versions"


def _load_migration(filename: str):
    spec = importlib.util.spec_from_file_location(filename, _VERSIONS_DIR / filename)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_ingredients_catalog_migrations_are_valid_and_unique() -> None:
    m0002 = _load_migration("0002_analysis.py")
    m0008 = _load_migration("0008_expand_ingredients_catalog.py")

    rows = list(m0002._INGREDIENTS) + list(m0008._NEW_INGREDIENTS)

    assert len(m0008._NEW_INGREDIENTS) == 105
    assert len(rows) >= 120
    assert len(rows) == 125

    ids = [row["id"] for row in rows]
    assert len(ids) == len(set(ids))

    normalized_names = [normalize_text(row["name"]) for row in rows]
    assert len(normalized_names) == len(set(normalized_names))

    valid_categories = {"nutriente", "aditivo", "riesgoso"}
    valid_sources = {"EFSA", "IARC", "OMS", "FDA", "JECFA"}

    for row in rows:
        assert row["name"] == normalize_text(row["name"])
        assert row["category"] in valid_categories
        assert isinstance(row["harm_score"], int)
        assert 0 <= row["harm_score"] <= 100
        if row["category"] == "nutriente":
            assert row["harm_score"] == 0
        assert isinstance(row["description"], str) and row["description"].strip()
        assert row["source"] in valid_sources
        assert isinstance(row["aliases"], list)
