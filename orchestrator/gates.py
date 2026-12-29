"""Deterministic precheck, delta classification, AST test-quality and planning gates."""
from __future__ import annotations

import argparse
import ast
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from . import policy

SENSITIVE_EXACT = frozenset({
    "AGENTS.md",
    ".bb/AGENTS.md",
    ".bb/roles.json",
    ".gitleaks.toml",
    ".gitleaksignore",
    ".claude/settings.json",
    ".codex/hooks.json",
    ".agents/hooks.json",
    ".githooks/pre-push",
    "docs/specs/openapi.yaml",
    "orchestrator/checks.py",
    "orchestrator/dispatch.py",
    "orchestrator/gates.py",
    "orchestrator/hooks.py",
    "orchestrator/policy.py",
    "orchestrator/Verifier.Dockerfile",
})
SENSITIVE_PREFIXES = (
    ".github/",
    ".bb/skills/",
    "docs/agents/",
    "docs/specs/",
    "infra/",
    "discover/migrations/",
)
SENSITIVE_TOKENS = ("auth", "billing", "schema", "contract", "state")
SAFETY_CONST_HINTS = ("SOURCE_MARK", "SECRET", "TOKEN", "FORBIDDEN", "APPROVAL_MARK")
SAFE_REF_RE = re.compile(r"^[A-Za-z0-9._/~^][A-Za-z0-9._/~^-]*$")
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


def _changed_status(
    repo: Path, base: str, head: str = "HEAD", *, triple: bool = True
) -> list[tuple[str, str]]:
    """Return [(status, rel_path)] without rename detection; fail closed on Git errors."""
    args = (
        ["diff", "--name-status", "--no-renames", f"{base}...{head}"]
        if triple
        else ["diff", "--name-status", "--no-renames", base, head]
    )
    proc = _git(repo, *args)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip() or f"exit {proc.returncode}"
        raise RuntimeError(f"git {' '.join(args)} failed: {detail}")
    rows: list[tuple[str, str]] = []
    for line in proc.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) >= 2:
            rows.append((parts[0].strip(), parts[1].strip().replace("\\", "/")))
    return rows


def _changed_files(repo: Path, base: str, head: str = "HEAD", *, triple: bool = True) -> list[str]:
    return [rel for _status, rel in _changed_status(repo, base, head, triple=triple)]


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


def _collect_test_methods(node: ast.AST, prefix: str, out: set[str]) -> None:
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.ClassDef):
            next_prefix = f"{prefix}.{child.name}" if prefix else child.name
            _collect_test_methods(child, next_prefix, out)
        elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if child.name.startswith("test_"):
                qual = f"{prefix}.{child.name}" if prefix else child.name
                out.add(qual)


def _test_methods(src: str | None) -> set[str]:
    if not src:
        return set()
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return set()
    names: set[str] = set()
    _collect_test_methods(tree, "", names)
    return names


def _numstat(repo: Path, passed_sha: str, head_sha: str) -> dict[str, tuple[int, int]]:
    proc = _git(repo, "diff", "--numstat", "--no-renames", passed_sha, head_sha)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip() or f"exit {proc.returncode}"
        raise RuntimeError(f"git diff --numstat failed: {detail}")
    counts: dict[str, tuple[int, int]] = {}
    for line in proc.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        added = int(parts[0]) if parts[0].isdigit() else 1000
        deleted = int(parts[1]) if parts[1].isdigit() else 1000
        counts[parts[2].replace("\\", "/")] = (added, deleted)
    return counts


def _deleted_tests(
    repo: Path,
    passed_sha: str,
    head_sha: str,
    rows: list[tuple[str, str]],
    stats: dict[str, tuple[int, int]],
) -> list[str]:
    removed: list[str] = []
    for status, rel in rows:
        if not _is_test_path(rel):
            continue
        if status == "D":
            removed.append(f"{rel} (file deleted)")
            continue
        if rel.endswith(".py"):
            old_methods = _test_methods(_show_file(repo, passed_sha, rel))
            new_methods = _test_methods(_show_file(repo, head_sha, rel))
            for name in sorted(old_methods - new_methods):
                removed.append(f"{rel}:{name}")
        else:
            _added, deleted = stats.get(rel, (0, 0))
            if deleted > 0:
                removed.append(f"{rel} ({deleted} non-Python test lines deleted)")
    return removed


def _has_merge_between(repo: Path, passed_sha: str, head_sha: str) -> bool:
    proc = _git(repo, "rev-list", "--merges", f"{passed_sha}..{head_sha}")
    return proc.returncode == 0 and bool(proc.stdout.strip())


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
    try:
        rows = _changed_status(repo, passed_sha, head_sha, triple=False)
        stats = _numstat(repo, passed_sha, head_sha)
    except RuntimeError as exc:
        return {
            "delta_class": "D2",
            "error": str(exc),
            "reasons": [f"git diff failed (fail-closed): {exc}"],
            "changed_files": [],
            "prod_files": [],
            "test_files": [],
            "doc_files": [],
            "prod_lines": 0,
        }

    files = [rel for _st, rel in rows]
    test_files = [f for f in files if _is_test_path(f)]
    doc_files = [f for f in files if _is_doc_path(f) and not _is_test_path(f)]
    prod_files = [f for f in files if not _is_test_path(f) and not _is_doc_path(f)]
    prod_lines = sum(stats.get(f, (0, 0))[0] + stats.get(f, (0, 0))[1] for f in prod_files)

    if not files:
        return {
            "delta_class": "D0",
            "reasons": ["no tree differences"],
            "changed_files": [],
            "prod_files": [],
            "test_files": [],
            "doc_files": [],
            "prod_lines": 0,
        }

    reasons: list[str] = []
    sensitive = [f for f in files if _is_sensitive(f)]
    if sensitive:
        reasons.append(f"sensitive paths touched: {', '.join(sensitive)}")
    removed_tests = _deleted_tests(repo, passed_sha, head_sha, rows, stats)
    if removed_tests:
        reasons.append(f"existing tests deleted: {', '.join(removed_tests)}")
    if len(prod_files) > MAX_D1_PROD_FILES:
        reasons.append(f"{len(prod_files)} production files changed (>{MAX_D1_PROD_FILES})")
    if prod_lines > MAX_D1_PROD_LINES:
        reasons.append(f"{prod_lines} production lines changed (>{MAX_D1_PROD_LINES})")
    if prod_files and _has_merge_between(repo, passed_sha, head_sha):
        reasons.append("merge commit touched production files between passed_sha and head_sha")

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


def _imported_safety_names(tree: ast.AST) -> dict[str, str]:
    """Map locally imported alias -> original constant name when it looks like a safety constant."""
    names: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if any(hint in alias.name.upper() for hint in SAFETY_CONST_HINTS):
                    local = alias.asname or alias.name
                    names[local] = alias.name
    return names


def _needle_safety_const(needle: ast.AST, imported_safety: dict[str, str]) -> str | None:
    if isinstance(needle, ast.Attribute) and any(
        hint in needle.attr.upper() for hint in SAFETY_CONST_HINTS
    ):
        return needle.attr
    if isinstance(needle, ast.Name) and needle.id in imported_safety:
        return imported_safety[needle.id]
    return None


def _scan_test_file(path: Path, rel: str) -> tuple[list[str], list[str]]:
    fakes: list[str] = []
    tautologies: list[str] = []
    try:
        tree = ast.parse(path.read_text(encoding="utf8"))
    except (OSError, SyntaxError):
        return fakes, tautologies
    imported_safety = _imported_safety_names(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name.startswith("Fake"):
            fakes.append(node.name)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr in ("assertIn", "assertNotIn") and node.args:
                const_name = _needle_safety_const(node.args[0], imported_safety)
                if const_name:
                    tautologies.append(
                        f"{rel}:{node.lineno}: {node.func.attr} uses implementation constant "
                        f"'{const_name}' instead of an independent expected literal"
                    )
    return fakes, tautologies


def check_test_quality(
    repo: Path,
    base: str = "origin/main",
    *,
    include_uncommitted: bool = False,
) -> list[str]:
    """Flag duplicate Fake* harnesses and safety-constant tautologies in changed tests."""
    changed_set: set[str] = set()
    try:
        changed_set.update(_changed_files(repo, base, "HEAD", triple=True))
    except RuntimeError as exc:
        if not include_uncommitted:
            return [f"Cannot inspect changed test files against '{base}': {exc}"]
    if include_uncommitted:
        changed_set.update(_uncommitted_files(repo))
    files = [
        rel
        for rel in sorted(changed_set)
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


def _extract_contract_refs(val: str, issue: int) -> list[str]:
    if val.lower() == "none":
        return []
    prefix = f"docs/specs/features/issue-{issue}/"
    refs: list[str] = []
    for token in re.findall(r"`([^`]+)`|([A-Za-z0-9_./-]+)", val):
        raw = (token[0] or token[1]).strip().rstrip(".,;:")
        if not raw:
            continue
        if raw.startswith("docs/specs/features/issue-"):
            refs.append(raw)
        elif raw == "contracts.md" or raw.startswith("fixtures/"):
            refs.append(prefix + raw)
    return refs


def _parse_task_cards(text: str, issue: int = 0) -> list[dict]:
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
            current["contracts"].extend(_extract_contract_refs(contract_match.group(1).strip(), issue))
    return cards


def _parse_table_cells(line: str) -> list[str]:
    stripped = line.strip()
    if not stripped.startswith("|") or not stripped.endswith("|"):
        return []
    return [cell.strip() for cell in stripped[1:-1].split("|")]


def _check_unproven_table(plan_text: str) -> list[str]:
    if "unproven" not in plan_text.lower():
        return []
    lines = plan_text.splitlines()
    for idx, line in enumerate(lines):
        if "unproven" not in line.lower():
            continue
        for pos in range(idx, min(idx + 12, len(lines))):
            header = [c.lower() for c in _parse_table_cells(lines[pos])]
            if (
                len(header) >= 4
                and any("unknown" in c for c in header)
                and any("owner" in c for c in header)
                and any("verify" in c for c in header)
                and any("fallback" in c for c in header)
            ):
                if pos + 2 < len(lines):
                    sep = _parse_table_cells(lines[pos + 1])
                    if sep and all(set(c) <= {"-", ":"} and "-" in c for c in sep):
                        data_rows: list[list[str]] = []
                        cur = pos + 2
                        while cur < len(lines):
                            row = _parse_table_cells(lines[cur])
                            if not row:
                                break
                            data_rows.append(row)
                            cur += 1
                        if data_rows and all(len(r) >= 4 and all(r[:4]) for r in data_rows):
                            return []
    return [
        "plan.md mentions Unproven assumptions without a complete "
        "'| Unknown | Owner | Verify before | Fallback |' table with at least one filled row"
    ]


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

    cards = _parse_task_cards(tasks_path.read_text(encoding="utf8"), issue=issue)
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


def _optional_quality_steps(repo: Path, base: str) -> list[dict]:
    results: list[dict] = []
    if shutil.which("gitleaks") and (repo / ".gitleaks.toml").is_file():
        if not SAFE_REF_RE.fullmatch(base):
            results.append({"name": "gitleaks", "exit_code": 1, "output": f"Invalid base ref: {base}"})
        else:
            results.append(
                _run_step(
                    repo,
                    "gitleaks",
                    [
                        "gitleaks",
                        "git",
                        "--config",
                        ".gitleaks.toml",
                        f"--log-opts={base}..HEAD",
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
    else:
        results.append({"name": "ruff", "exit_code": 1, "output": "Mandatory tool 'ruff' not found on PATH"})

    results.append(_run_step(repo, "roles", [sys.executable, "-B", "-m", "orchestrator", "roles"]))
    if (repo / ".github/scripts/issue-workflow.test.mjs").is_file():
        if shutil.which("node"):
            results.append(
                _run_step(repo, "issue-workflow", ["node", "--test", ".github/scripts/issue-workflow.test.mjs"])
            )
        else:
            results.append(
                {"name": "issue-workflow", "exit_code": 1, "output": "Mandatory tool 'node' not found on PATH"}
            )
    if not fast:
        results.append(
            _run_step(
                repo,
                "unittest-orchestrator",
                [sys.executable, "-B", "-m", "unittest", "discover", "-s", "orchestrator", "-t", "."],
            )
        )
    results.extend(_optional_quality_steps(repo, base))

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
    try:
        changed = _changed_files(repo, base, "HEAD", triple=True)
    except RuntimeError as exc:
        return {"ok": False, "errors": [f"Cannot inspect PR diff against '{base}': {exc}"], "checked_issues": []}
    errors = check_test_quality(repo, base=base)
    touched_issues: set[int] = set()
    for rel in changed:
        match = re.match(
            r"^docs/specs/features/issue-(\d+)/(?:spec|plan|tasks|contracts)\.md$|"
            r"^docs/specs/features/issue-(\d+)/fixtures/",
            rel,
        )
        if match:
            touched_issues.add(int(match.group(1) or match.group(2)))
    for issue_num in sorted(touched_issues):
        errors.extend(validate_planning(repo, issue_num))
    return {"ok": not errors, "errors": errors, "checked_issues": sorted(touched_issues)}


def _uncommitted_files(repo: Path) -> list[str]:
    proc = _git(repo, "status", "--porcelain", "-z", "--untracked-files=all", "--no-renames")
    if proc.returncode != 0:
        raise RuntimeError("Cannot verify working tree: git status failed")
    files: list[str] = []
    for line in proc.stdout.split("\0"):
        if len(line) < 4:
            continue
        norm = line[3:].replace("\\", "/")
        if norm.startswith(".runtime/") or norm == ".runtime":
            continue
        files.append(norm)
    return files


def _extract_bb_output(raw: object) -> str:
    """Extract plain text from bb thread output (--json returns {'output': '...'})."""
    if isinstance(raw, str):
        return raw
    if isinstance(raw, dict):
        for key in ("output", "text", "content"):
            val = raw.get(key)
            if isinstance(val, str):
                return val
    return json.dumps(raw)


def _module_name_for_path(repo: Path, rel: str) -> str | None:
    path = Path(rel)
    if path.suffix != ".py" or path.stem == "__main__":
        return None
    parts = list(path.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    if not parts or not all(p.isidentifier() for p in parts):
        return None
    # Verify intermediate directories are Python packages so relative imports resolve.
    cur = repo
    for part in parts[:-1]:
        cur = cur / part
        if not (cur / "__init__.py").is_file():
            return None
    return ".".join(parts)


def _check_imports(repo: Path, py_files: list[str]) -> list[str]:
    modules = [m for rel in py_files if (m := _module_name_for_path(repo, rel))]
    if not modules:
        return []
    env = {**os.environ, "PYTHONPATH": str(repo)}
    proc = subprocess.run(
        [
            sys.executable,
            "-B",
            "-c",
            "import importlib, sys\nfor m in sys.argv[1:]:\n    importlib.import_module(m)\n",
            *modules,
        ],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf8",
        errors="replace",
        timeout=60,
    )
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout).strip().splitlines()[-6:]
        return ["Import check failed:\n" + "\n".join(tail)]
    return []


def verify_wave(repo: Path, issue: int, *, task_ids: list[str] | None = None) -> dict:
    """Verify Dev wave stays within allowed files, parses and imports cleanly, and passes ruff."""
    errors: list[str] = []
    tasks_path = repo / "docs" / "specs" / "features" / f"issue-{issue}" / "tasks.md"
    changed = _uncommitted_files(repo)

    if tasks_path.is_file():
        cards = _parse_task_cards(tasks_path.read_text(encoding="utf8"), issue=issue)
        selected = [c for c in cards if not task_ids or c["id"] in task_ids]
        allowed = {f.replace("\\", "/") for c in selected for f in c["files"]}
        missing = sorted(set(task_ids or []) - {card["id"] for card in selected})
        if missing:
            errors.append(f"Requested task ids not found in tasks.md: {', '.join(missing)}")
        if not selected or any(not card["files"] for card in selected):
            errors.append("Wave requires task cards with explicit allowed files.")
        outside = [rel for rel in changed if rel not in allowed]
        if outside:
            errors.append(f"Files modified outside wave task cards: {', '.join(outside)}")
    elif task_ids:
        errors.append("Cannot verify named tasks without tasks.md.")

    parsed_py: list[str] = []
    for rel in changed:
        full = repo / rel
        if rel.endswith(".py") and full.is_file():
            try:
                ast.parse(full.read_text(encoding="utf8"), filename=rel)
                parsed_py.append(rel)
            except (OSError, SyntaxError) as exc:
                errors.append(f"Syntax/compile error in {rel}: {exc}")

    if parsed_py:
        errors.extend(_check_imports(repo, parsed_py))
    if parsed_py and shutil.which("ruff"):
        step = _run_step(repo, "ruff", ["ruff", "check", "--isolated", *parsed_py])
        if step["exit_code"] != 0:
            errors.append(f"ruff failed:\n{step['output']}")
    return {"ok": not errors, "changed_files": changed, "errors": errors}


def cleanup_thread(thread_id: str, *, call=policy.command) -> dict:
    """Retire a thread only after confirming that its queued work is gone."""
    actions: list[str] = []
    errors: list[str] = []

    def queue_ids() -> list[str]:
        rows = call("thread", "queue", "list", thread_id)
        items = rows.get("messages") if isinstance(rows, dict) else rows
        if not isinstance(items, list):
            raise ValueError("Unknown queue response")
        ids = [item["id"] for item in items]
        if not all(isinstance(msg_id, str) and msg_id for msg_id in ids):
            raise ValueError("Missing queue message id")
        return ids

    def perform(label: str, *argv: str) -> None:
        result = call(*argv)
        if isinstance(result, dict) and result.get("ok") is False:
            raise RuntimeError(label)
        actions.append(label)

    stage = "cancel-retry"
    try:
        try:
            perform(stage, "provider-retry", "cancel", thread_id)
        except Exception:
            if call("provider-retry", "status", thread_id).get("retries") != []:
                raise
        stage = "stop"
        perform(stage, "thread", "stop", thread_id)
        stage = "list queue"
        for msg_id in queue_ids():
            stage = "delete queue message"
            perform(f"delete-queue:{msg_id}", "thread", "queue", "delete", thread_id, msg_id)
        stage = "verify empty queue"
        if queue_ids():
            raise RuntimeError(stage)
        stage = "archive"
        perform(stage, "thread", "archive", thread_id)
    except Exception:
        errors.append(f"Could not {stage} for {thread_id}; cleanup incomplete.")
    return {"ok": not errors, "thread_id": thread_id, "actions": actions, "errors": errors}


def _latest_role_pass(runs: list[dict], roles: tuple[str, ...], call=policy.command) -> dict | None:
    for run in reversed(runs):
        if run.get("role") not in roles:
            continue
        tid = run.get("thread_id")
        if not tid or not run.get("model") or run.get("verdict") not in (None, "PASS", "PASS WITH NOTES"):
            return None
        try:
            text = _extract_bb_output(call("thread", "output", tid))
        except Exception:
            return None
        verdicts = re.findall(r"^VERDICT:[ \t]*(.*)$", text, re.MULTILINE)
        allowed = ("PASS",) if run["role"] == "qa" else ("PASS", "PASS WITH NOTES")
        if len(verdicts) != 1 or verdicts[0].strip() not in allowed:
            return None
        if run["role"] in ("qa", "final-review") and run.get("sha"):
            label = "Verified" if run["role"] == "qa" else "Reviewed"
            reported = re.findall(rf"^{label} SHA:[ \t]*(.*)$", text, re.MULTILINE)
            if len(reported) != 1 or reported[0].strip() != run["sha"]:
                return None
        return {**run, "verdict": verdicts[0].strip()}
    return None


def _load_gate_runs(repo: Path, issue: int) -> list[dict]:
    gate_file = repo / ".runtime" / "gates" / f"issue-{issue}.json"
    if not gate_file.is_file():
        return []
    try:
        data = json.loads(gate_file.read_text(encoding="utf8"))
        return data.get("runs", []) if isinstance(data, dict) else []
    except (OSError, json.JSONDecodeError):
        return []


def audit_run(repo: Path, issue: int, *, call=policy.command, base: str = "origin/main") -> dict:
    """Audit gate state, git tree, and recorded QA/Review verdicts before merge (0 LLM tokens)."""
    errors: list[str] = []
    if _uncommitted_files(repo):
        errors.append("Worktree has uncommitted changes.")
    errors.extend(check_test_quality(repo, base=base))
    errors.extend(validate_planning(repo, issue))

    head_proc = _git(repo, "rev-parse", "HEAD")
    head_sha = head_proc.stdout.strip() if head_proc.returncode == 0 else ""
    if not head_sha:
        errors.append("Cannot resolve HEAD commit SHA.")

    runs = _load_gate_runs(repo, issue)
    dev_models = {
        r.get("model") for r in runs if r.get("role") in ("dev", "dev-critical") and r.get("model")
    }
    pm_models = {r.get("model") for r in runs if r.get("role") == "pm" and r.get("model")}
    plan_pass = _latest_role_pass(runs, ("plan-review", "plan-review-complex"), call=call)
    if plan_pass and plan_pass.get("model") in pm_models:
        errors.append(f"plan-review model '{plan_pass.get('model')}' matches PM model")

    qa_pass = _latest_role_pass(runs, ("qa",), call=call)
    rev_pass = _latest_role_pass(runs, ("final-review",), call=call)
    d1_stale = 0
    for label, entry in (("qa", qa_pass), ("final-review", rev_pass)):
        if entry is None:
            errors.append(f"Missing verified {label} PASS in .runtime/gates/issue-{issue}.json")
            continue
        if entry.get("model") in dev_models:
            errors.append(f"{label} model '{entry.get('model')}' matches a Dev author model")
        passed_sha = entry.get("sha") or ""
        if not passed_sha:
            errors.append(f"{label} entry in .runtime/gates/issue-{issue}.json is missing a verified SHA")
        elif head_sha and passed_sha != head_sha:
            delta = classify_delta(repo, passed_sha, head_sha)
            if delta["delta_class"] == "D2":
                errors.append(
                    f"{label} passed on stale SHA {passed_sha[:7]} (D2 change to {head_sha[:7]})"
                )
            elif delta["delta_class"] == "D1":
                d1_stale += 1
    if d1_stale == 2:
        errors.append("Both qa and final-review passed on older SHAs across a D1 change; at least one must verify HEAD")
    return {"ok": not errors, "head_sha": head_sha, "errors": errors}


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

    wave = sub.add_parser("verify-wave", help="Verify Dev wave files, compilation and lint")
    wave.add_argument("--issue", type=int, required=True)
    wave.add_argument("--tasks", default="")
    wave.add_argument("--json", action="store_true")

    audit = sub.add_parser("audit-run", help="Audit pre-merge verdicts and model distinctness")
    audit.add_argument("--issue", type=int, required=True)
    audit.add_argument("--base", default="origin/main")
    audit.add_argument("--json", action="store_true")

    clean = sub.add_parser("cleanup-thread", help="Cancel retries, stop, clear queue and archive thread")
    clean.add_argument("thread_id")
    clean.add_argument("--json", action="store_true")
    return parser


def _print_result(result: dict, *, as_json: bool, ok_msg: str, err_prefix: str) -> int:
    if as_json:
        print(json.dumps(result, indent=2))
    elif result.get("errors"):
        for err in result["errors"]:
            print(f"{err_prefix}: {err}", file=sys.stderr)
    else:
        print(ok_msg)
    return 0 if result.get("ok") else 1


def _cmd_precheck(root: Path, args: argparse.Namespace) -> int:
    result = run_precheck(root, issue=args.issue, base=args.base, fast=args.fast)
    if args.json:
        print(json.dumps(result, indent=2))
        return 0 if result["ok"] else 1
    for item in result["checks"]:
        status = "PASS" if item["exit_code"] == 0 else f"FAIL ({item['exit_code']})"
        print(f"{item['name']}: {status}")
        if item["exit_code"] != 0 and item["output"]:
            print(item["output"], file=sys.stderr)
    return 0 if result["ok"] else 1


def _cmd_delta(root: Path, args: argparse.Namespace) -> int:
    result = classify_delta(root, args.passed_sha, args.head_sha)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"{result['delta_class']}: {'; '.join(result['reasons'])}")
    return 1 if result.get("error") else 0


def _cmd_cleanup(args: argparse.Namespace) -> int:
    result = cleanup_thread(args.thread_id)
    return _print_result(
        result, as_json=args.json, err_prefix="CLEANUP FAIL",
        ok_msg=f"Cleaned {result['thread_id']}: {', '.join(result['actions'])}",
    )


def main(argv: list[str] | None = None, *, repo: Path | None = None) -> int:
    args = _build_parser().parse_args(argv)
    root = repo or Path.cwd()
    if args.cmd == "delta":
        return _cmd_delta(root, args)
    if args.cmd == "check-pr":
        return _print_result(
            run_check_pr(root, base=args.base),
            as_json=args.json,
            ok_msg="PR gate checks passed.",
            err_prefix="FAIL",
        )
    if args.cmd == "verify-wave":
        task_ids = [t.strip() for t in args.tasks.split(",") if t.strip()]
        return _print_result(
            verify_wave(root, args.issue, task_ids=task_ids or None),
            as_json=args.json,
            ok_msg="Wave verification passed.",
            err_prefix="WAVE FAIL",
        )
    if args.cmd == "audit-run":
        return _print_result(
            audit_run(root, args.issue, base=args.base),
            as_json=args.json,
            ok_msg="Audit passed.",
            err_prefix="AUDIT FAIL",
        )
    if args.cmd == "cleanup-thread":
        return _cmd_cleanup(args)
    return _cmd_precheck(root, args)
