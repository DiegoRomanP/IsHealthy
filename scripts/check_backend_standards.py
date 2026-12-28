from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import yaml

_BRACE_RE = re.compile(r"\{([^{}]+)\}")
_CODE_SPAN_RE = re.compile(r"`([^`]+)`")
_PLAN_STATUS_RE = re.compile(r"-\s+\*\*Estado:\*\*\s+`([^`]+)`")


@dataclass(frozen=True, slots=True)
class Violation:
    rule: str
    severity: str
    file: str
    line: int
    message: str


class _CFNLoader(yaml.SafeLoader):
    pass


for _tag in (
    "!Ref",
    "!GetAtt",
    "!Sub",
    "!Join",
    "!Select",
    "!If",
    "!Equals",
    "!FindInMap",
    "!ImportValue",
    "!Base64",
    "!Cidr",
    "!And",
    "!Or",
    "!Not",
):
    _CFNLoader.add_constructor(
        _tag,
        lambda loader, node: (
            loader.construct_scalar(node)
            if isinstance(node, yaml.ScalarNode)
            else loader.construct_sequence(node)
            if isinstance(node, yaml.SequenceNode)
            else loader.construct_mapping(node)
        ),
    )


def _rel(root: Path, path: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def _parse_ast(path: Path) -> ast.AST | None:
    try:
        return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, SyntaxError):
        return None


def _expand_braces(pattern: str) -> list[str]:
    match = _BRACE_RE.search(pattern)
    if match is None:
        return [pattern]
    prefix = pattern[: match.start()]
    suffix = pattern[match.end() :]
    expanded: list[str] = []
    for part in match.group(1).split(","):
        expanded.extend(_expand_braces(f"{prefix}{part.strip()}{suffix}"))
    return expanded


def _check_unwired_adapters(root: Path) -> list[Violation]:
    violations: list[Violation] = []
    api_src = root / "apps" / "api" / "src" / "isfitness"
    deps_path = api_src / "presentation" / "dependencies.py"
    main_path = api_src / "main.py"
    wiring_text = ""
    for p in (deps_path, main_path):
        if p.is_file():
            wiring_text += "\n" + p.read_text(encoding="utf-8")

    candidates: list[Path] = []
    for sub in (
        api_src / "infrastructure" / "persistence" / "dynamodb",
        api_src / "infrastructure" / "storage",
        api_src / "infrastructure" / "queue",
    ):
        if sub.is_dir():
            for py in sorted(sub.glob("*.py")):
                if py.name in ("__init__.py", "table.py", "minio_storage.py", "redis_job_queue.py"):
                    continue
                candidates.append(py)
    static_repo = api_src / "infrastructure" / "persistence" / "static_ingredient_repository.py"
    if static_repo.is_file():
        candidates.append(static_repo)

    for py in candidates:
        tree = _parse_ast(py)
        if tree is None:
            continue
        classes = [
            node.name
            for node in tree.body
            if isinstance(node, ast.ClassDef) and not node.name.startswith("_")
        ]
        if not classes:
            continue
        if not any(cls in wiring_text for cls in classes):
            violations.append(
                Violation(
                    rule="no-unwired-adapters",
                    severity="P0",
                    file=_rel(root, py),
                    line=1,
                    message=f"Adapter module defines {classes} but is never wired in dependencies.py or main.py",
                )
            )
    return violations


def _check_blocking_sync_in_async(root: Path) -> list[Violation]:
    violations: list[Violation] = []
    roots = [
        root / "apps" / "api" / "src",
        root / "apps" / "ocr-worker" / "src",
    ]
    blocked_attrs = {
        ("time", "sleep"),
        ("requests", "get"),
        ("requests", "post"),
        ("requests", "put"),
        ("requests", "delete"),
        ("Image", "open"),
    }
    cpu_pipeline_methods = {"extract_lines", "embed", "detect", "read"}

    for base in roots:
        if not base.is_dir():
            continue
        for py in sorted(base.rglob("*.py")):
            tree = _parse_ast(py)
            if tree is None:
                continue
            for node in ast.walk(tree):
                if not isinstance(node, ast.AsyncFunctionDef):
                    continue
                for child in ast.walk(node):
                    if not isinstance(child, ast.Call):
                        continue
                    func = child.func
                    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
                        pair = (func.value.id, func.attr)
                        if pair in blocked_attrs:
                            violations.append(
                                Violation(
                                    rule="no-blocking-sync-in-async",
                                    severity="P0",
                                    file=_rel(root, py),
                                    line=child.lineno,
                                    message=f"Blocking call {pair[0]}.{pair[1]}() inside async def {node.name}()",
                                )
                            )
                    if (
                        py.name == "pipeline.py"
                        and isinstance(func, ast.Attribute)
                        and func.attr in cpu_pipeline_methods
                        and isinstance(func.value, ast.Attribute)
                        and isinstance(func.value.value, ast.Name)
                        and func.value.value.id == "self"
                    ):
                        violations.append(
                            Violation(
                                rule="no-blocking-sync-in-async",
                                severity="P0",
                                file=_rel(root, py),
                                line=child.lineno,
                                message=f"Synchronous CPU-bound call self.{func.value.attr}.{func.attr}() inside async def {node.name}() without asyncio.to_thread",
                            )
                        )
    return violations


def _resolve_handler_file(root: Path, code_uri: str, handler_ref: str) -> tuple[Path | None, str]:
    if "." not in handler_ref:
        return None, handler_ref
    module_part, symbol = handler_ref.rsplit(".", 1)
    rel_module = Path(*module_part.split(".")).with_suffix(".py")
    base = (root / "infra" / "aws" / code_uri).resolve()
    for candidate_root in (base, base / "src"):
        candidate = candidate_root / rel_module
        if candidate.is_file():
            return candidate, symbol
    return None, symbol


def _check_sam_template(root: Path) -> list[Violation]:
    violations: list[Violation] = []
    tpl_path = root / "infra" / "aws" / "template.yaml"
    if not tpl_path.is_file():
        return violations

    rel_tpl = _rel(root, tpl_path)
    raw_text = tpl_path.read_text(encoding="utf-8")
    try:
        data = yaml.load(raw_text, Loader=_CFNLoader)
    except yaml.YAMLError as exc:
        return [Violation("sam-valid-yaml", "P0", rel_tpl, 1, f"Invalid YAML: {exc}")]

    if not isinstance(data, dict):
        return [Violation("sam-valid-yaml", "P0", rel_tpl, 1, "SAM template must be a mapping")]

    resources: dict[str, Any] = data.get("Resources") or {}
    parameters: dict[str, Any] = data.get("Parameters") or {}
    globals_fn: dict[str, Any] = (data.get("Globals") or {}).get("Function") or {}

    total_rcu = 0
    total_wcu = 0
    has_private_media_bucket = False
    has_cloudfront = False
    log_groups: set[str] = set()

    for name, res in resources.items():
        if not isinstance(res, dict):
            continue
        res_type = res.get("Type", "")
        props = res.get("Properties") or {}

        if res_type == "AWS::CloudFront::Distribution":
            has_cloudfront = True

        if res_type == "AWS::Logs::LogGroup":
            if props.get("RetentionInDays"):
                log_groups.add(str(props.get("LogGroupName", name)))

        if res_type == "AWS::DynamoDB::Table" and props.get("BillingMode") == "PROVISIONED":
            pt = props.get("ProvisionedThroughput") or {}
            total_rcu += int(pt.get("ReadCapacityUnits", 0))
            total_wcu += int(pt.get("WriteCapacityUnits", 0))
            for gsi in props.get("GlobalSecondaryIndexes") or ():
                gpt = gsi.get("ProvisionedThroughput") or {}
                total_rcu += int(gpt.get("ReadCapacityUnits", 0))
                total_wcu += int(gpt.get("WriteCapacityUnits", 0))

        if res_type == "AWS::S3::Bucket":
            pab = props.get("PublicAccessBlockConfiguration") or {}
            if pab.get("BlockPublicPolicy") is True:
                has_private_media_bucket = True
            cors = props.get("CorsConfiguration") or {}
            for rule in cors.get("CorsRules") or ():
                origins = rule.get("AllowedOrigins") or ()
                if "*" in origins:
                    violations.append(
                        Violation(
                            rule="sam-security-and-cost-guards",
                            severity="P0",
                            file=rel_tpl,
                            line=1,
                            message=f"S3 bucket {name} allows wildcard CORS origin '*'",
                        )
                    )

        if res_type == "AWS::Budgets::Budget":
            alert_param = parameters.get("AlertEmail") or {}
            default_email = str(alert_param.get("Default", ""))
            if default_email.endswith("@example.com"):
                violations.append(
                    Violation(
                        rule="sam-security-and-cost-guards",
                        severity="P1",
                        file=rel_tpl,
                        line=1,
                        message=f"Budget AlertEmail defaults to placeholder '{default_email}'",
                    )
                )

        if res_type == "AWS::Serverless::Function":
            mem = int(props.get("MemorySize", globals_fn.get("MemorySize", 128)))
            if name == "ApiFunction" and mem < 512:
                violations.append(
                    Violation(
                        rule="sam-security-and-cost-guards",
                        severity="P1",
                        file=rel_tpl,
                        line=1,
                        message=f"ApiFunction MemorySize is {mem} MB (< 512 MB causes 2-4s Python cold starts)",
                    )
                )
            if not props.get("Policies"):
                violations.append(
                    Violation(
                        rule="sam-security-and-cost-guards",
                        severity="P0",
                        file=rel_tpl,
                        line=1,
                        message=f"Lambda function {name} declares no IAM Policies",
                    )
                )
            if not any(name in lg for lg in log_groups):
                violations.append(
                    Violation(
                        rule="sam-security-and-cost-guards",
                        severity="P1",
                        file=rel_tpl,
                        line=1,
                        message=f"Lambda function {name} has no CloudWatch LogGroup with RetentionInDays",
                    )
                )
            code_uri = str(props.get("CodeUri", ""))
            handler_ref = str(props.get("Handler", ""))
            if code_uri and handler_ref:
                handler_file, symbol = _resolve_handler_file(root, code_uri, handler_ref)
                if handler_file is None:
                    violations.append(
                        Violation(
                            rule="sam-handler-signature",
                            severity="P0",
                            file=rel_tpl,
                            line=1,
                            message=f"Handler '{handler_ref}' for {name} does not resolve to a Python module under {code_uri}",
                        )
                    )
                else:
                    tree = _parse_ast(handler_file)
                    if tree is not None:
                        found = False
                        for stmt in tree.body:
                            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)) and stmt.name == symbol:
                                found = True
                                pos_args = stmt.args.args
                                required_pos = len(pos_args) - len(stmt.args.defaults)
                                if len(pos_args) < 2 and stmt.args.vararg is None:
                                    violations.append(
                                        Violation(
                                            rule="sam-handler-signature",
                                            severity="P0",
                                            file=_rel(root, handler_file),
                                            line=stmt.lineno,
                                            message=f"Lambda handler {symbol} must accept (event, context)",
                                        )
                                    )
                                elif len(pos_args) >= 2:
                                    second = pos_args[1]
                                    ann = ast.unparse(second.annotation) if second.annotation else ""
                                    if second.arg in {"processor", "callback", "handler"} or "Callable" in ann:
                                        violations.append(
                                            Violation(
                                                rule="sam-handler-signature",
                                                severity="P0",
                                                file=_rel(root, handler_file),
                                                line=stmt.lineno,
                                                message=f"Lambda handler {symbol} second argument '{second.arg}' is incompatible with AWS LambdaContext (required_pos={required_pos})",
                                            )
                                        )
                            elif isinstance(stmt, ast.Assign):
                                for target in stmt.targets:
                                    if isinstance(target, ast.Name) and target.id == symbol:
                                        found = True
                        if not found:
                            violations.append(
                                Violation(
                                    rule="sam-handler-signature",
                                    severity="P0",
                                    file=_rel(root, handler_file),
                                    line=1,
                                    message=f"Symbol '{symbol}' not found in {_rel(root, handler_file)}",
                                )
                            )

    if total_rcu > 25 or total_wcu > 25:
        violations.append(
            Violation(
                rule="dynamodb-free-tier-budget",
                severity="P0",
                file=rel_tpl,
                line=1,
                message=f"Total provisioned DynamoDB capacity (table + GSIs) is {total_rcu} RCU / {total_wcu} WCU, exceeding Always Free 25 RCU / 25 WCU limit",
            )
        )

    if has_private_media_bucket and not has_cloudfront:
        violations.append(
            Violation(
                rule="sam-cloudfront-required",
                severity="P0",
                file=rel_tpl,
                line=1,
                message="Private S3 MediaBucket declared without AWS::CloudFront::Distribution (public media URLs will return 403)",
            )
        )

    return violations


def _check_dynamodb_table_safety(root: Path) -> list[Violation]:
    violations: list[Violation] = []
    table_path = root / "apps" / "api" / "src" / "isfitness" / "infrastructure" / "persistence" / "dynamodb" / "table.py"
    if not table_path.is_file():
        return violations

    rel_table = _rel(root, table_path)
    tree = _parse_ast(table_path)
    if tree is None:
        return violations

    for node in tree.body:
        if not isinstance(node, ast.ClassDef) or node.name != "Boto3DynamoTable":
            continue
        methods = {
            m.name: m
            for m in node.body
            if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        get_m = methods.get("get_item")
        if get_m is not None:
            src = ast.unparse(get_m)
            if "ttl" not in src:
                violations.append(
                    Violation(
                        rule="dynamodb-ttl-read-filter",
                        severity="P0",
                        file=rel_table,
                        line=get_m.lineno,
                        message="Boto3DynamoTable.get_item does not filter expired ttl items on read (AWS TTL deletion lags up to 48h)",
                    )
                )
        batch_m = methods.get("batch_get_item")
        if batch_m is not None:
            src = ast.unparse(batch_m)
            if "UnprocessedKeys" not in src or "100" not in src:
                violations.append(
                    Violation(
                        rule="dynamodb-batch-resilience",
                        severity="P0",
                        file=rel_table,
                        line=batch_m.lineno,
                        message="Boto3DynamoTable.batch_get_item must chunk keys <= 100 and retry UnprocessedKeys",
                    )
                )
        query_m = methods.get("query")
        if query_m is not None:
            for stmt in ast.walk(query_m):
                if isinstance(stmt, ast.If):
                    test_src = ast.unparse(stmt.test)
                    if "sk_prefix" in test_src and stmt.orelse:
                        orelse_first = stmt.orelse[0]
                        if isinstance(orelse_first, ast.If) and "exclusive_start_sk" in ast.unparse(orelse_first.test):
                            violations.append(
                                Violation(
                                    rule="dynamodb-query-cursor-prefix",
                                    severity="P0",
                                    file=rel_table,
                                    line=orelse_first.lineno,
                                    message="Boto3DynamoTable.query ignores exclusive_start_sk when sk_prefix is set (elif branch)",
                                )
                            )

    repos_path = root / "apps" / "api" / "src" / "isfitness" / "infrastructure" / "persistence" / "dynamodb" / "repositories.py"
    if repos_path.is_file():
        repos_tree = _parse_ast(repos_path)
        if repos_tree is not None:
            for node in ast.walk(repos_tree):
                if isinstance(node, ast.For):
                    for child in ast.walk(node):
                        if (
                            isinstance(child, ast.Call)
                            and isinstance(child.func, ast.Attribute)
                            and child.func.attr == "put_item"
                        ):
                            violations.append(
                                Violation(
                                    rule="dynamodb-unbounded-loop-writes",
                                    severity="P0",
                                    file=_rel(root, repos_path),
                                    line=child.lineno,
                                    message="Sequential put_item() inside loop risks exhausting 25 WCU Free Tier; use bounded tokens + batch_write_item",
                                )
                            )
    return violations


def _check_silent_exceptions(root: Path) -> list[Violation]:
    violations: list[Violation] = []
    targets = [
        root / "apps" / "api" / "src" / "isfitness" / "infrastructure" / "storage",
        root / "apps" / "api" / "src" / "isfitness" / "infrastructure" / "queue",
        root / "apps" / "api" / "src" / "isfitness" / "infrastructure" / "persistence" / "dynamodb",
    ]
    for folder in targets:
        if not folder.is_dir():
            continue
        for py in sorted(folder.rglob("*.py")):
            if py.name == "minio_storage.py":
                continue
            tree = _parse_ast(py)
            if tree is None:
                continue
            for node in ast.walk(tree):
                if not isinstance(node, ast.ExceptHandler):
                    continue
                if node.type is not None and not (isinstance(node.type, ast.Name) and node.type.id == "Exception"):
                    continue
                body_src = "\n".join(ast.unparse(s) for s in node.body)
                if "logger" in body_src or "logging" in body_src:
                    continue
                if len(node.body) == 1:
                    stmt = node.body[0]
                    is_swallow = isinstance(stmt, (ast.Pass, ast.Continue)) or (
                        isinstance(stmt, ast.Return)
                        and isinstance(stmt.value, ast.Constant)
                        and stmt.value.value in (None, False)
                    )
                    if is_swallow:
                        violations.append(
                            Violation(
                                rule="no-silent-exception-swallow",
                                severity="P1",
                                file=_rel(root, py),
                                line=node.lineno,
                                message="Broad except Exception silently swallows error without logging",
                            )
                        )
    return violations


def _check_pil_bomb_guard(root: Path) -> list[Violation]:
    violations: list[Violation] = []
    for base in (root / "apps" / "media-processor", root / "apps" / "api" / "src"):
        if not base.is_dir():
            continue
        for py in sorted(base.rglob("*.py")):
            text = py.read_text(encoding="utf-8")
            if "Image.open(" in text and "MAX_IMAGE_PIXELS" not in text:
                violations.append(
                    Violation(
                        rule="pil-decompression-bomb-guard",
                        severity="P0",
                        file=_rel(root, py),
                        line=1,
                        message="PIL Image.open() used without explicit Image.MAX_IMAGE_PIXELS guard",
                    )
                )
    return violations


def _check_client_resilience(root: Path) -> list[Violation]:
    violations: list[Violation] = []
    for rel_path in (
        "apps/web/src/services/api.ts",
        "apps/mobile/src/services/api.ts",
    ):
        p = root / rel_path
        if not p.is_file():
            continue
        text = p.read_text(encoding="utf-8")
        if "AbortController" not in text:
            violations.append(
                Violation(
                    rule="client-network-resilience",
                    severity="P1",
                    file=rel_path,
                    line=1,
                    message="HTTP client calls fetch() without AbortController timeout",
                )
            )
        if "Idempotency-Key" not in text:
            violations.append(
                Violation(
                    rule="client-network-resilience",
                    severity="P1",
                    file=rel_path,
                    line=1,
                    message="HTTP client does not send Idempotency-Key header on social writes",
                )
            )
    return violations


def _git_changed_files(root: Path, diff_base: str) -> set[str]:
    try:
        out = subprocess.check_output(
            ["git", "diff", "--name-only", f"{diff_base}...HEAD"],
            cwd=root,
            text=True,
            stderr=subprocess.DEVNULL,
        )
        staged = subprocess.check_output(
            ["git", "diff", "--cached", "--name-only"],
            cwd=root,
            text=True,
            stderr=subprocess.DEVNULL,
        )
        return {line.strip() for line in (out + "\n" + staged).splitlines() if line.strip()}
    except Exception:
        return set()


def _check_plan_integrity(root: Path, diff_base: str | None) -> list[Violation]:
    violations: list[Violation] = []
    plans_dir = root / ".plans"
    if not plans_dir.is_dir():
        return violations
    changed = _git_changed_files(root, diff_base) if diff_base else set()

    for md in sorted(plans_dir.rglob("*.md")):
        rel_md = _rel(root, md)
        if diff_base and rel_md not in changed:
            continue
        text = md.read_text(encoding="utf-8")
        status_m = _PLAN_STATUS_RE.search(text)
        if status_m is None or status_m.group(1) != "terminado":
            continue
        in_files_section = False
        for lineno, line in enumerate(text.splitlines(), start=1):
            if line.startswith("## ") and "Archivos" in line:
                in_files_section = True
                continue
            if in_files_section and line.startswith("## "):
                break
            if not in_files_section or not line.startswith("|"):
                continue
            for span in _CODE_SPAN_RE.findall(line):
                if "/" not in span:
                    continue
                for candidate in _expand_braces(span):
                    if "*" in candidate:
                        continue
                    if not (root / candidate).exists():
                        violations.append(
                            Violation(
                                rule="plan-integrity-gate",
                                severity="P0",
                                file=rel_md,
                                line=lineno,
                                message=f"Plan marked 'terminado' but listed file does not exist: {candidate}",
                            )
                        )
                    elif diff_base and candidate not in changed:
                        violations.append(
                            Violation(
                                rule="plan-integrity-gate",
                                severity="P0",
                                file=rel_md,
                                line=lineno,
                                message=f"Plan marked 'terminado' on branch without touching listed file: {candidate}",
                            )
                        )
    return violations


def run_backend_rules(
    root: Path,
    *,
    diff_base: str | None = "main",
    staged_files: set[str] | None = None,
) -> list[Violation]:
    all_violations: list[Violation] = []
    all_violations.extend(_check_unwired_adapters(root))
    all_violations.extend(_check_blocking_sync_in_async(root))
    all_violations.extend(_check_sam_template(root))
    all_violations.extend(_check_dynamodb_table_safety(root))
    all_violations.extend(_check_silent_exceptions(root))
    all_violations.extend(_check_pil_bomb_guard(root))
    all_violations.extend(_check_client_resilience(root))
    all_violations.extend(_check_plan_integrity(root, diff_base))

    if staged_files is None:
        return all_violations

    filtered: list[Violation] = []
    for v in all_violations:
        if v.file in staged_files:
            filtered.append(v)
        elif v.rule == "plan-integrity-gate" and any(f.startswith(".plans/") for f in staged_files):
            filtered.append(v)
        elif v.rule in {"dynamodb-free-tier-budget", "sam-handler-signature", "sam-cloudfront-required", "sam-security-and-cost-guards"} and any(
            f.startswith("infra/aws/") for f in staged_files
        ):
            filtered.append(v)
    return filtered


def _get_staged_files(root: Path) -> set[str]:
    out = subprocess.check_output(
        ["git", "diff", "--cached", "--name-only"],
        cwd=root,
        text=True,
    )
    return {line.strip() for line in out.splitlines() if line.strip()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="IsFitNess backend & AWS standards checker")
    parser.add_argument("--root", default=".", help="Repository root path")
    parser.add_argument("--staged", action="store_true", help="Only report violations relevant to git staged files")
    parser.add_argument("--diff-base", default="main", help="Git base branch for plan integrity checks")
    parser.add_argument("--no-git", action="store_true", help="Disable git diff lookup")
    parser.add_argument("--json", action="store_true", help="Emit JSON report")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    staged = _get_staged_files(root) if args.staged else None
    diff_base = None if args.no_git else args.diff_base
    violations = run_backend_rules(root, diff_base=diff_base, staged_files=staged)

    if args.json:
        print(json.dumps([asdict(v) for v in violations], ensure_ascii=False, indent=2))
    else:
        if not violations:
            print("Backend & AWS deterministic checks passed (0 violations).")
        else:
            for v in violations:
                print(f"[{v.severity}] {v.file}:{v.line} ({v.rule}) {v.message}")
            print(f"\nFound {len(violations)} violation(s).")
    return 1 if violations else 0


if __name__ == "__main__":
    raise SystemExit(main())
