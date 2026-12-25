from __future__ import annotations

import ast
from pathlib import Path

_DOMAIN_DIR = Path(__file__).resolve().parents[1] / "src" / "isfitness" / "domain"
_FORBIDDEN_ROOTS = {"fastapi", "sqlalchemy", "redis", "minio", "httpx", "pydantic"}


def _imported_roots(tree: ast.AST) -> set[str]:
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                roots.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            roots.add(node.module.split(".")[0])
    return roots


def test_domain_has_no_framework_imports() -> None:
    files = sorted(_DOMAIN_DIR.rglob("*.py"))
    assert files

    violations: list[str] = []
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        bad = sorted(_imported_roots(tree) & _FORBIDDEN_ROOTS)
        if bad:
            violations.append(f"{path.relative_to(_DOMAIN_DIR)}: {bad}")

    assert not violations, "\n".join(violations)
