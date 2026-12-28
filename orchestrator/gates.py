"""Deterministic precheck, delta classification, AST test-quality and planning gates."""
from __future__ import annotations

import argparse
import ast
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

SENSITIVE_EXACT = frozenset({
    ".bb/roles.json",
    ".gitleaks.toml",
    ".gitleaksignore",
    "docs/specs/openapi.yaml",
    "orchestrator/gates.py",
    "orchestrator/policy.py",
})
SENSITIVE_PREFIXES = (
    ".github/",
    "infra/",
    "discover/migrations/",
)
SENSITIVE_TOKENS = ("auth", "billing")
SAFETY_CONST_HINTS = ("SOURCE_MARK", "SECRET", "TOKEN", "FORBIDDEN", "APPROVAL_MARK")
MAX_D1_PROD_FILES = 3
MAX_D1_PROD_LINES = 150


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-c", f"safe.directory={repo.as_posix()}", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        encoding="utf8",
        errors="replace",
        timeout=60,
    )


def _is_test_path(rel: str) -> bool:
    name = Path(rel).name
    return name.startswith("test_") or ".test." in name or name.endswith("_test.py")


def _is_sensitive(rel: str) -> bool:
    norm = rel.replace("\\", "/")
    if norm in SENSITIVE_EXACT or norm.startswith(SENSITIVE_PREFIXES):
        return True
    parts = [part.lower() for part in norm.split("/")]
    return any(tok in part for part in parts for tok in SENSITIVE_TOKENS)


def _is_doc_path(rel: str) -> bool:
    norm = rel.replace("\\", "/")
    return norm.endswith(".md") or norm.startswith("docs/")


def _changed_files(repo: Path, base: str, head: str = "HEAD", *, triple: bool = True) -> list[str]:
    spec = f"{base}...{head}" if triple else f"{base}"
    args = ["diff", "--name-only", spec] if triple else ["diff", "--name-only", base, head]
    proc = _git(repo, *args)
    if proc.returncode != 0:
        return []
    return [line.strip().replace("\\", "/") for line in proc.stdout.splitlines() if line.strip()]


def _show_file(repo: Path, rev: str, rel: str) -> str | None:
    proc = _git(repo, "show", f"{rev}:{rel}")
    return proc.stdout if proc.returncode == 0 else None


def _python_ast_equal(old_src: str | None, new_src: str | None) -> bool:
    if old_src is None or new_src is None:
        return False
    try:
        old_tree = ast.parse(old_src)
        new_tree = ast.parse(new_src)
    except SyntaxError:
        return False
    return ast.dump(old_tree, include_attributes=False) == ast.dump(
        new_tree, include_attributes=False
    )


def _test_methods(src: str | None) -> set[str]:
    if not src:
        return set()
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return set()
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
            names.add(node.name)
    return names


def _deleted_tests(repo: Path, passed_sha: str, head_sha: str, files: list[str]) -> list[str]:
    removed: list[str] = []
    for rel in files:
        if not rel.endswith(".py") or not _is_test_path(rel):
            continue
        old_methods = _test_methods(_show_file(repo, passed_sha, rel))
        new_methods = _test_methods(_show_file(repo, head_sha, rel))
        for name in sorted(old_methods - new_methods):
            removed.append(f"{rel}:{name}")
    return removed


def _numstat(repo: Path, passed_sha: str, head_sha: str) -> dict[str, int]:
    proc = _git(repo, "diff", "--numstat", passed_sha, head_sha)
    counts: dict[str, int] = {}
    if proc.returncode != 0:
        return counts
    for line in proc.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        added = int(parts[0]) if parts[0].isdigit() else 1000
        deleted = int(parts[1]) if parts[1].isdigit() else 1000
        counts[parts[2].replace("\\", "/")] = added + deleted
    return counts


def _is_mechanical_file(repo: Path, passed_sha: str, head_sha: str, rel: str) -> bool:
    if rel == "docs/HANDOFF.md":
        return True
    if not rel.endswith(".py") or _is_test_path(rel) or _is_sensitive(rel):
        return False
    return _python_ast_equal(
        _show_file(repo, passed_sha, rel),
        _show_file(repo, head_sha, rel),
    )


def classify_delta(repo: Path, passed_sha: str, head_sha: str = "HEAD") -> dict:
    """Deterministically classify tree diff between passed_sha and head_sha into D0/D1/D2."""
    files = _changed_files(repo, passed_sha, head_sha, triple=False)
    stats = _numstat(repo, passed_sha, head_sha)
    test_files = [f for f in files if _is_test_path(f)]
    doc_files = [f for f in files if _is_doc_path(f) and not _is_test_path(f)]
    prod_files = [f for f in files if not _is_test_path(f) and not _is_doc_path(f)]
    prod_lines = sum(stats.get(f, 0) for f in prod_files)

    if not files:
        return {
            "delta_class": "D0",
            "reasons": ["no tree differences"],
            "changed_files": [],
            "prod_files": [],
            "test_files": [],
            "prod_lines": 0,
        }

    reasons: list[str] = []
    sensitive = [f for f in files if _is_sensitive(f)]
    if sensitive:
        reasons.append(f"sensitive paths touched: {', '.join(sensitive)}")
    removed_tests = _deleted_tests(repo, passed_sha, head_sha, files)
    if removed_tests:
        reasons.append(f"existing tests deleted: {', '.join(removed_tests)}")
    if len(prod_files) > MAX_D1_PROD_FILES:
        reasons.append(f"{len(prod_files)} production files changed (>{MAX_D1_PROD_FILES})")
    if prod_lines > MAX_D1_PROD_LINES:
        reasons.append(f"{prod_lines} production lines changed (>{MAX_D1_PROD_LINES})")

    if reasons:
        delta_class = "D2"
    elif all(_is_mechanical_file(repo, passed_sha, head_sha, f) for f in files):
        delta_class = "D0"
        reasons = ["only docs/HANDOFF.md or AST-identical Python formatting changed"]
    else:
        delta_class = "D1"
        if not prod_files:
            reasons = ["production code byte-identical; only tests/docs changed"]
        else:
            reasons = [f"bounded non-sensitive delta ({len(prod_files)} prod files, {prod_lines} lines)"]

    return {
        "delta_class": delta_class,
        "reasons": reasons,
        "changed_files": files,
        "prod_files": prod_files,
        "test_files": test_files,
        "doc_files": doc_files,
        "prod_lines": prod_lines,
    }


def _scan_test_file(path: Path, rel: str) -> tuple[list[str], list[str]]:
    fakes: list[str] = []
    tautologies: list[str] = []
    try:
        tree = ast.parse(path.read_text(encoding="utf8"))
    except (OSError, SyntaxError):
        return fakes, tautologies
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name.startswith("Fake"):
            fakes.append(node.name)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr in ("assertIn", "assertNotIn") and node.args:
                needle = node.args[0]
                if isinstance(needle, ast.Attribute) and any(
                    hint in needle.attr.upper() for hint in SAFETY_CONST_HINTS
                ):
                    tautologies.append(
                        f"{rel}:{node.lineno}: {node.func.attr} uses implementation constant "
                        f"'{needle.attr}' instead of an independent expected literal"
                    )
    return fakes, tautologies


def check_test_quality(repo: Path, base: str = "origin/main") -> list[str]:
    """Flag duplicate Fake* harnesses and safety-constant tautologies in changed tests."""
    files = [
        rel
        for rel in _changed_files(repo, base, "HEAD", triple=True)
        if rel.endswith(".py") and _is_test_path(rel) and (repo / rel).is_file()
    ]
    fake_locations: dict[str, list[str]] = {}
    errors: list[str] = []
    for rel in files:
        fakes, tautologies = _scan_test_file(repo / rel, rel)
        for name in set(fakes):
            fake_locations.setdefault(name, []).append(rel)
        errors.extend(tautologies)
    for name, locs in sorted(fake_locations.items()):
        if len(locs) > 1:
            errors.append(
                f"Duplicate fake class '{name}' defined across multiple changed test files: "
                f"{', '.join(locs)}. Extract a shared test harness."
            )
    return errors


def _parse_task_cards(text: str) -> list[dict]:
    cards: list[dict] = []
    current: dict | None = None
    for line in text.splitlines():
        heading = re.match(r"^###\s+([a-z0-9][a-z0-9_-]*)\s*$", line)
        if heading:
            current = {"id": heading.group(1), "files": [], "criteria": [], "contracts": []}
            cards.append(current)
            continue
        if current is None:
            continue
        files_match = re.match(r"^-\s+Files:\s*(.+)$", line)
        if files_match:
            raw = files_match.group(1)
            found = re.findall(r"`([^`]+)`", raw) or [p.strip() for p in raw.split(",") if p.strip()]
            current["files"].extend(found)
        crit_match = re.match(r"^-\s+Criteria:\s*(.+)$", line)
        if crit_match:
            current["criteria"].extend(int(n) for n in re.findall(r"\b(\d+)\b", crit_match.group(1)))
        contract_match = re.match(r"^-\s+Contracts:\s*(.+)$", line)
        if contract_match:
            val = contract_match.group(1).strip()
            if val.lower() != "none":
                current["contracts"].extend(
                    re.findall(r"docs/specs/features/issue-\d+/[A-Za-z0-9_./-]+", val)
                )
    return cards


def _check_unproven_table(plan_text: str) -> list[str]:
    if "unproven" not in plan_text.lower():
        return []
    lines = plan_text.splitlines()
    for idx, line in enumerate(lines):
        if "unproven" in line.lower():
            window = "\n".join(lines[idx : idx + 15]).lower()
            if "| unknown" in window and "owner" in window:
                return []
    return ["plan.md mentions Unproven assumptions without a structured '| Unknown | Owner | ... |' table"]


def validate_planning(repo: Path, issue: int) -> list[str]:
    """Validate spec.md, plan.md, and tasks.md consistency for an Issue."""
    folder = repo / "docs" / "specs" / "features" / f"issue-{issue}"
    plan_path = folder / "plan.md"
    if not plan_path.is_file():
        return []
    errors: list[str] = []
    spec_path = folder / "spec.md"
    tasks_path = folder / "tasks.md"
    if not spec_path.is_file():
        errors.append(f"Missing {spec_path.relative_to(repo).as_posix()}")
    if not tasks_path.is_file():
        errors.append(f"Missing {tasks_path.relative_to(repo).as_posix()} alongside plan.md")
        return errors

    plan_text = plan_path.read_text(encoding="utf8")
    errors.extend(_check_unproven_table(plan_text))

    cards = _parse_task_cards(tasks_path.read_text(encoding="utf8"))
    if not cards:
        errors.append(f"No '### <task-id>' cards found in {tasks_path.relative_to(repo).as_posix()}")
        return errors

    owners: dict[str, str] = {}
    covered: set[int] = set()
    for card in cards:
        covered.update(card["criteria"])
        for rel in card["files"]:
            if rel in owners:
                errors.append(f"File '{rel}' listed in both '{owners[rel]}' and '{card['id']}'")
            owners[rel] = card["id"]
        for ref in card["contracts"]:
            if not (repo / ref).exists():
                errors.append(f"Card '{card['id']}' references missing contract artifact '{ref}'")

    if spec_path.is_file():
        spec_text = spec_path.read_text(encoding="utf8")
        criteria_count = len(re.findall(r"^- \[[ xX]\] ", spec_text, re.MULTILINE))
        missing = [i for i in range(1, criteria_count + 1) if i not in covered]
        if missing:
            errors.append(f"Criteria not covered by tasks.md: {', '.join(str(i) for i in missing)}")
    return errors


def _run_step(repo: Path, name: str, argv: list[str]) -> dict:
    proc = subprocess.run(
        argv,
        cwd=repo,
        capture_output=True,
        text=True,
        encoding="utf8",
        errors="replace",
        timeout=300,
    )
    tail = (proc.stdout + "\n" + proc.stderr).strip().splitlines()[-6:]
    return {"name": name, "exit_code": proc.returncode, "output": "\n".join(tail)}


def _optional_quality_steps(repo: Path) -> list[dict]:
    results: list[dict] = []
    if shutil.which("gitleaks") and (repo / ".gitleaks.toml").is_file():
        results.append(
            _run_step(
                repo,
                "gitleaks",
                [
                    "gitleaks",
                    "git",
                    "--config",
                    ".gitleaks.toml",
                    "--log-opts=origin/main..HEAD",
                    "--redact=100",
                    "--exit-code",
                    "1",
                    ".",
                ],
            )
        )
    if importlib.util.find_spec("xenon"):
        results.append(
            _run_step(
                repo,
                "xenon",
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "xenon",
                    "--max-absolute",
                    "F",
                    "--max-modules",
                    "C",
                    "--max-average",
                    "A",
                    "discover",
                    "orchestrator",
                    "landing",
                    "docs/specs",
                ],
            )
        )
    if importlib.util.find_spec("vulture"):
        results.append(
            _run_step(
                repo,
                "vulture",
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "vulture",
                    "discover",
                    "orchestrator",
                    "landing",
                    "docs/specs",
                    "--min-confidence",
                    "100",
                    "--exclude",
                    "*test_*.py",
                    "--ignore-names",
                    "traceback,explain,client_address",
                ],
            )
        )
    return results


def run_precheck(
    repo: Path,
    *,
    issue: int | None = None,
    base: str = "origin/main",
    fast: bool = False,
) -> dict:
    """Run deterministic local prechecks before pushing or launching QA/Final Review."""
    results: list[dict] = []
    if shutil.which("ruff"):
        results.append(
            _run_step(
                repo,
                "ruff",
                ["ruff", "check", "--isolated", "orchestrator", ".agents/skills/eb-redteam-qa"],
            )
        )
    results.append(_run_step(repo, "roles", [sys.executable, "-B", "-m", "orchestrator", "roles"]))
    if shutil.which("node") and (repo / ".github/scripts/issue-workflow.test.mjs").is_file():
        results.append(
            _run_step(repo, "issue-workflow", ["node", "--test", ".github/scripts/issue-workflow.test.mjs"])
        )
    if not fast:
        results.append(
            _run_step(
                repo,
                "unittest-orchestrator",
                [sys.executable, "-B", "-m", "unittest", "discover", "-s", "orchestrator", "-t", "."],
            )
        )
    results.extend(_optional_quality_steps(repo))

    tq_errors = check_test_quality(repo, base=base)
    results.append(
        {"name": "test-quality", "exit_code": 1 if tq_errors else 0, "output": "\n".join(tq_errors)}
    )
    if issue is not None:
        plan_errors = validate_planning(repo, issue)
        results.append(
            {"name": "planning", "exit_code": 1 if plan_errors else 0, "output": "\n".join(plan_errors)}
        )

    ok = all(item["exit_code"] == 0 for item in results)
    return {"ok": ok, "checks": results}


def run_check_pr(repo: Path, *, base: str = "origin/main") -> dict:
    """Run CI-safe PR diff checks: AST test quality and touched planning docs."""
    errors = check_test_quality(repo, base=base)
    touched_issues: set[int] = set()
    for rel in _changed_files(repo, base, "HEAD", triple=True):
        match = re.match(r"^docs/specs/features/issue-(\d+)/(?:plan|tasks)\.md$", rel)
        if match:
            touched_issues.add(int(match.group(1)))
    for issue_num in sorted(touched_issues):
        errors.extend(validate_planning(repo, issue_num))
    return {"ok": not errors, "errors": errors, "checked_issues": sorted(touched_issues)}


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m orchestrator gate", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    pre = sub.add_parser("precheck", help="Run deterministic local prechecks")
    pre.add_argument("--issue", type=int, default=None)
    pre.add_argument("--base", default="origin/main")
    pre.add_argument("--fast", action="store_true")
    pre.add_argument("--json", action="store_true")

    delta = sub.add_parser("delta", help="Classify diff between two commits into D0/D1/D2")
    delta.add_argument("passed_sha")
    delta.add_argument("head_sha", nargs="?", default="HEAD")
    delta.add_argument("--json", action="store_true")

    pr = sub.add_parser("check-pr", help="Run PR diff test-quality and planning checks")
    pr.add_argument("--base", default="origin/main")
    pr.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None, *, repo: Path | None = None) -> int:
    args = _build_parser().parse_args(argv)
    root = repo or Path.cwd()
    if args.cmd == "delta":
        result = classify_delta(root, args.passed_sha, args.head_sha)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(f"{result['delta_class']}: {'; '.join(result['reasons'])}")
        return 0
    if args.cmd == "check-pr":
        result = run_check_pr(root, base=args.base)
        if args.json:
            print(json.dumps(result, indent=2))
        elif result["errors"]:
            for err in result["errors"]:
                print(f"FAIL: {err}", file=sys.stderr)
        else:
            print("PR gate checks passed.")
        return 0 if result["ok"] else 1
    result = run_precheck(root, issue=args.issue, base=args.base, fast=args.fast)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        for item in result["checks"]:
            status = "PASS" if item["exit_code"] == 0 else f"FAIL ({item['exit_code']})"
            print(f"{item['name']}: {status}")
            if item["exit_code"] != 0 and item["output"]:
                print(item["output"], file=sys.stderr)
    return 0 if result["ok"] else 1
