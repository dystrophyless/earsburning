"""Deterministic precheck, delta classification, AST test-quality and planning gates."""
from __future__ import annotations

import argparse
import ast
from collections import Counter
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile

from . import policy
from .hooks import DEV_ROLES, is_component_row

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
    "orchestrator/watchdog.py",
    "orchestrator/watch_helpers.py",
    "orchestrator/watch_detect.py",
    "orchestrator/bridge/textsafety.py",
    "orchestrator/bridge/questions.py",
    "orchestrator/bridge/store.py",
    "orchestrator/bridge/outbound.py",
    "orchestrator/bridge/router.py",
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
MAX_PLAN_CRITERIA = 16
MAX_PLAN_CARDS = 6
MAX_PLAN_PROD_FILES = 15
STEP_TIMEOUT = 300
FULL_UNITTEST_TIMEOUT = 1500
TIMEOUT_EXIT_CODE = 124
_TASKKILL_TIMEOUT = 10
_KILL_GRACE_SECONDS = 5

# Component-only dispatch (ADR 0034). All paths below are relative to design-system/.
DESIGN_ROOT = "design-system/"
COMPONENT_KINDS = ("affect", "custom")
SLUG_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
TASK_RE = re.compile(r"[a-z0-9][a-z0-9_-]*")
CATALOG = "src/catalog/Catalog.tsx"
PINNED_FILE = "scripts/affect-registry.mjs"
LOCK_FILE = "affect/registry.lock.json"
PROVENANCE = "affect/README.md"
VERIFIER = "verify_affect.py"
BARREL = "src/ui/index.ts"
STYLE_INDEX = "src/styles/index.css"
REGISTRY_CSS = "src/styles/affect-registry.css"
THEME_CSS = "src/styles/affect-theme.css"
THEME_TEST = "tests/affect-theme.test.mjs"
RESERVED_SHARED = frozenset({
    PINNED_FILE, LOCK_FILE, PROVENANCE, VERIFIER, CATALOG, BARREL, STYLE_INDEX, REGISTRY_CSS, THEME_CSS, THEME_TEST,
})
DENIED_SUBSTRINGS = ("auth", "billing", "schema", "contract", "state")
DENIED_SEGMENTS = frozenset({
    "login", "signup", "password", "payment", "checkout", "subscription", "session", "token", "secret", "admin",
    "account", "settings", "onboarding", "feed", "signals", "page", "screen", "view", "shell", "layout", "route",
    "router", "store", "api", "fetch",
})
DEVICE_NAMES = frozenset({"CON", "PRN", "AUX", "NUL", *(f"{p}{n}" for p in ("COM", "LPT") for n in range(1, 10))})
SCOPE_KEYS = (
    "role", "task", "mode", "component_kind", "component", "allowed_files", "baseline_sha", "dispatch_sha",
    "project_id", "environment_id", "host_id",
)
FORBIDDEN_SOURCE_RE = re.compile(
    r"<script\b|dangerouslySetInnerHTML|\bfetch\s*\(|XMLHttpRequest|WebSocket|EventSource|sendBeacon|\beval\s*\("
    r"|\bFunction\s*\(|localStorage|sessionStorage|indexedDB|window\.location|document\.cookie|\bimport\s*\("
)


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
    if _is_test_path(norm):
        return False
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
    if isinstance(needle, (ast.Tuple, ast.List)):
        for elt in needle.elts:
            found = _needle_safety_const(elt, imported_safety)
            if found:
                return found
        return None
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
        if isinstance(node, ast.Attribute) and node.attr == "co_consts":
            tautologies.append(
                f"{rel}:{node.lineno}: inspects bytecode '.co_consts' instead of testing behavior"
            )
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Attribute):
                if node.func.attr in ("assertIn", "assertNotIn", "startswith", "endswith") and node.args:
                    const_name = _needle_safety_const(node.args[0], imported_safety)
                    if const_name:
                        tautologies.append(
                            f"{rel}:{node.lineno}: {node.func.attr} uses implementation constant "
                            f"'{const_name}' instead of an independent expected literal"
                        )
            elif (
                isinstance(node.func, ast.Name)
                and node.func.id == "hasattr"
                and len(node.args) >= 2
                and isinstance(node.args[1], ast.Constant)
                and isinstance(node.args[1].value, str)
                and node.args[1].value.startswith("_")
                and not (node.args[1].value.startswith("__") and node.args[1].value.endswith("__"))
            ):
                tautologies.append(
                    f"{rel}:{node.lineno}: hasattr checks private attribute '{node.args[1].value}' "
                    "instead of observable behavior"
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
    names: set[str] = set()
    errors: list[str] = []
    for rel in files:
        fakes, tautologies = _scan_test_file(repo / rel, rel)
        names.update(fakes)
        errors.extend(tautologies)
    for name in sorted(names):
        now = _defining_tests(repo, name)
        before = _defining_tests(repo, name, base)
        if before is None:
            before = _defining_tests(repo, name, "HEAD") or []
        # Duplication that already existed at the base is left alone.
        if len(now) > max(len(before), 1):
            errors.append(
                f"Duplicate fake class '{name}' defined in several test files: "
                f"{', '.join(now)}. Extract a shared test harness."
            )
    return errors


def _defining_tests(repo: Path, name: str, revision: str | None = None) -> list[str] | None:
    """Test files that define the class, in the worktree or at a revision."""
    where = [revision] if revision else []
    extra = [] if revision else ["--untracked"]
    found = subprocess.run(
        ["git", "grep", "-l", *extra, "-E", f"^[[:space:]]*class {name}[(:]", *where, "--", "*.py"],
        cwd=repo, capture_output=True, text=True, encoding="utf8", errors="replace",
    )
    if found.returncode > 1:
        return None
    paths = [line.removeprefix(f"{revision}:") for line in found.stdout.splitlines()]
    return sorted(path for path in paths if _is_test_path(path))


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
            current = {"id": heading.group(1), "files": [], "criteria": [], "contracts": [], "fields": {}}
            cards.append(current)
            continue
        if current is None:
            continue
        field = re.match(r"^-\s+(\w+):\s*(.*)$", line)
        if field:
            current["fields"][field[1]] = field[2].strip()
        elif line.startswith("  - ") and "Verification" in current["fields"]:
            current["fields"]["Verification"] += line.strip()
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


def is_fast_track(repo: Path, issue: int) -> bool:
    folder = repo / "docs/specs/features" / f"issue-{issue}"
    spec = folder / "spec.md"
    if not spec.is_file() or any((folder / name).exists() for name in ("plan.md", "tasks.md")):
        return False
    tracks = re.findall(r"(?im)^Track:[ \t]*(.*)$", spec.read_text(encoding="utf8"))
    return [track.strip().lower() for track in tracks] == ["fast"] and not component_history(repo, issue)


def component_history(repo: Path, issue: int) -> bool:
    """True after any component reservation or run. Unreadable gate state also counts."""
    path = repo / ".runtime" / "gates" / f"issue-{issue}.json"
    if not os.path.lexists(path):
        return False
    try:
        data = json.loads(path.read_text(encoding="utf8"))
        if data["issue"] != issue or not isinstance(data["runs"], list):
            return True
        return any([is_component_row(row) for row in [*data["runs"], *data.get("pending", [])]])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return True


def task_scope(repo: Path, issue: int, ids: list[str]) -> tuple[list[dict], list[str]]:
    """Dispatch and wave verification require executable cards, even in older Issues."""
    folder = repo / "docs/specs/features" / f"issue-{issue}"
    if is_fast_track(repo, issue):
        return [], ["Fast Track has no named tasks"] if ids else []
    if not (folder / "plan.md").is_file():
        return [], ["Missing plan.md (only explicit Fast Track is exempt)"]
    errors = validate_planning(repo, issue)
    if errors:
        return [], errors
    text = (folder / "tasks.md").read_text(encoding="utf8")
    cards = _parse_task_cards(text, issue)
    known = {card["id"] for card in cards}
    if len(known) != len(cards):
        errors.append("Duplicate task IDs")
    missing = set(ids) - known
    if missing:
        errors.append(f"Requested task ids not found in tasks.md: {sorted(missing)}")
    owned = set()
    for card in cards:
        errors.extend(_card_errors(card, owned, repo))
    return [c for c in cards if not ids or c["id"] in ids], errors


def _card_errors(card: dict, owned: set, repo: Path) -> list[str]:
    errors = []
    for key in ("Goal", "Files", "Depends", "Criteria", "Contracts", "Verification"):
        if not card["fields"].get(key):
            errors.append(f"Task {card['id']} missing {key}")
    if not card["criteria"] or not card["files"]:
        errors.append(f"Task {card['id']} requires criteria and explicit allowed files")
    for rel in card["files"]:
        key = rel.replace("\\", "/")
        if (not key or key.lower() == "none" or key.startswith("/") or ":" in key
                or any(part in ("", ".", "..", ".git", ".runtime") for part in key.split("/"))
                or any(c in key for c in "*?[]") or not (repo / key).resolve().is_relative_to(repo.resolve())):
            errors.append(f"Invalid task file: {rel}")
        if key.casefold() in owned:
            errors.append(f"Duplicate task file: {rel}")
        owned.add(key.casefold())
    return errors


def _parse_table_cells(line: str) -> list[str]:
    stripped = line.strip()
    if not stripped.startswith("|") or not stripped.endswith("|"):
        return []
    return [cell.strip() for cell in stripped[1:-1].split("|")]


def _unproven_table_indices(header: list[str]) -> tuple[int, int, int, int] | None:
    if len(header) < 4:
        return None
    unk = next((i for i, c in enumerate(header) if "unknown" in c), None)
    own = next((i for i, c in enumerate(header) if "owner" in c), None)
    ver = next((i for i, c in enumerate(header) if "verify" in c), None)
    fb = next((i for i, c in enumerate(header) if "fallback" in c), None)
    if None in (unk, own, ver, fb):
        return None
    return (unk, own, ver, fb)


def _check_unproven_table(plan_text: str, card_ids: set[str] | None = None) -> list[str]:
    if "unproven" not in plan_text.lower():
        return []
    lines = plan_text.splitlines()
    found_tables = 0
    errors: list[str] = []
    pos = 0
    while pos < len(lines):
        header = [c.lower() for c in _parse_table_cells(lines[pos])]
        cols = _unproven_table_indices(header)
        if cols is None or pos + 1 >= len(lines):
            pos += 1
            continue
        sep = _parse_table_cells(lines[pos + 1])
        if not sep or not all(set(c) <= {"-", ":"} and "-" in c for c in sep):
            pos += 1
            continue
        found_tables += 1
        unk_i, own_i, ver_i, fb_i = cols
        req_max = max(cols)
        data_rows: list[list[str]] = []
        cur = pos + 2
        while cur < len(lines):
            row = _parse_table_cells(lines[cur])
            if not row:
                break
            data_rows.append(row)
            cur += 1
        if not data_rows or not all(
            len(r) > req_max and all(r[idx] for idx in (unk_i, own_i, ver_i, fb_i)) for r in data_rows
        ):
            errors.append(
                "plan.md has an incomplete Unproven '| Unknown | Owner | Verify before | Fallback |' table"
            )
        elif card_ids is not None:
            bad_owners = [
                r[own_i].strip("` ") for r in data_rows if r[own_i].strip("` ") not in card_ids
            ]
            if bad_owners:
                errors.append(
                    "plan.md Unproven table Owner(s) not found in tasks.md: " + ", ".join(bad_owners)
                )
        pos = cur

    if found_tables == 0:
        return [
            "plan.md mentions Unproven assumptions without a complete "
            "'| Unknown | Owner | Verify before | Fallback |' table with at least one filled row"
        ]
    return errors


def _unfenced_lines(text: str) -> list[str]:
    """Return lines outside Markdown fenced and indented code blocks."""
    out: list[str] = []
    fence_char = ""
    fence_len = 0
    for line in text.splitlines():
        if not fence_char and re.match(r"^(?: {4,}|\t)", line):
            continue
        stripped = line.strip()
        if not fence_char:
            opening = re.match(r"^(`{3,}|~{3,})", stripped)
            if opening:
                fence_char = opening.group(1)[0]
                fence_len = len(opening.group(1))
                continue
            out.append(line)
        else:
            closing = re.match(rf"^{re.escape(fence_char)}{{{fence_len},}}\s*$", stripped)
            if closing:
                fence_char = ""
                fence_len = 0
    return out


def _normalize_md_line(line: str) -> str:
    """Strip Markdown list, quote, and emphasis wrappers so placeholders cannot hide in formatting."""
    cleaned = line.strip()
    while True:
        updated = re.sub(r"^(?:[>*\-+]|\d+[.)])\s+", "", cleaned)
        if updated == cleaned:
            break
        cleaned = updated
    cleaned = re.sub(r"[*_`~]+", "", cleaned)
    return " ".join(cleaned.split()).strip(" .:;!-")


def _has_atomicity_justification(plan_text: str) -> bool:
    """Return True only when plan.md has a real Atomicity justification heading with substantive text."""
    unfenced = "\n".join(_unfenced_lines(plan_text))
    no_comments = re.sub(r"<!--.*?-->", "", unfenced, flags=re.DOTALL)
    lines = no_comments.splitlines()
    placeholder_re = re.compile(
        r"^(?:none|n/?a|not\s+applicable|tbd|todo|skip(?:ped)?|omitted|"
        r"no\s+(?:atomicity\s+)?justification\b.*)$",
        re.IGNORECASE,
    )
    for idx, line in enumerate(lines):
        if not re.match(r"^#{1,6}\s+Atomicity justification\b", line.strip(), re.IGNORECASE):
            continue
        for body in lines[idx + 1 :]:
            bstrip = body.strip()
            if re.match(r"^#{1,6}\s+", bstrip):
                break
            cleaned = _normalize_md_line(bstrip)
            if (
                cleaned
                and not placeholder_re.match(cleaned)
                and len(re.findall(r"[A-Za-z0-9]{2,}", cleaned)) >= 2
            ):
                return True
    return False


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
    cards = _parse_task_cards(tasks_path.read_text(encoding="utf8"), issue=issue)
    if not cards:
        errors.extend(_check_unproven_table(plan_text))
        errors.append(f"No '### <task-id>' cards found in {tasks_path.relative_to(repo).as_posix()}")
        return errors

    card_ids = {c["id"] for c in cards}
    errors.extend(_check_unproven_table(plan_text, card_ids=card_ids))

    owners: dict[str, str] = {}
    covered: set[int] = set()
    prod_files: set[str] = set()
    for card in cards:
        covered.update(card["criteria"])
        for rel in card["files"]:
            if rel in owners:
                errors.append(f"File '{rel}' listed in both '{owners[rel]}' and '{card['id']}'")
            owners[rel] = card["id"]
            if not _is_test_path(rel) and not _is_doc_path(rel):
                prod_files.add(rel)
        for ref in card["contracts"]:
            if not (repo / ref).exists():
                errors.append(f"Card '{card['id']}' references missing contract artifact '{ref}'")

    has_atomicity = _has_atomicity_justification(plan_text)
    if not has_atomicity:
        if len(cards) > MAX_PLAN_CARDS:
            errors.append(
                f"tasks.md has {len(cards)} Dev cards (budget <= {MAX_PLAN_CARDS}) "
                "without an Atomicity justification in plan.md"
            )
        if len(prod_files) > MAX_PLAN_PROD_FILES:
            errors.append(
                f"tasks.md spans {len(prod_files)} production files (budget <= {MAX_PLAN_PROD_FILES}) "
                "without an Atomicity justification in plan.md"
            )

    if spec_path.is_file():
        spec_text = spec_path.read_text(encoding="utf8")
        criteria_count = len(re.findall(r"^- \[[ xX]\] ", spec_text, re.MULTILINE))
        if not has_atomicity and criteria_count > MAX_PLAN_CRITERIA:
            errors.append(
                f"spec.md has {criteria_count} criteria (budget <= {MAX_PLAN_CRITERIA}) "
                "without an Atomicity justification in plan.md"
            )
        missing = [i for i in range(1, criteria_count + 1) if i not in covered]
        if missing:
            errors.append(f"Criteria not covered by tasks.md: {', '.join(str(i) for i in missing)}")
    return errors


def _kill_process_tree(proc: subprocess.Popen[bytes]) -> None:
    """Terminate a timed-out step and any child processes it started."""
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=_TASKKILL_TIMEOUT,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            pass
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (OSError, ProcessLookupError):
            pass
    try:
        proc.kill()
    except OSError:
        pass
    try:
        proc.wait(timeout=_KILL_GRACE_SECONDS)
    except subprocess.TimeoutExpired:
        pass


def _run_step(repo: Path, name: str, argv: list[str], *, timeout: float = STEP_TIMEOUT) -> dict:
    popen_kwargs: dict = {}
    if os.name == "nt":
        popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        popen_kwargs["start_new_session"] = True
    with tempfile.TemporaryFile() as out_f, tempfile.TemporaryFile() as err_f:
        proc = subprocess.Popen(
            argv,
            cwd=repo,
            stdout=out_f,
            stderr=err_f,
            **popen_kwargs,
        )
        timed_out = False
        try:
            exit_code = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            _kill_process_tree(proc)
            exit_code = TIMEOUT_EXIT_CODE
        except BaseException:
            _kill_process_tree(proc)
            raise
        out_f.seek(0)
        err_f.seek(0)
        stdout = out_f.read().decode("utf8", errors="replace")
        stderr = err_f.read().decode("utf8", errors="replace")
    lines = (stdout + "\n" + stderr).strip().splitlines()
    tail = lines[-6:]
    if exit_code:
        failed = [line[:180] for line in lines[:-6] if line.startswith(("FAIL: ", "ERROR: "))]
        tail = failed[:10] + tail
    if timed_out:
        tail.append(f"Timed out after {timeout:g}s")
    return {"name": name, "exit_code": exit_code, "output": "\n".join(tail)}


def _optional_quality_steps(repo: Path, base: str) -> list[dict]:
    results: list[dict] = []
    if (repo / ".gitleaks.toml").is_file():
        if shutil.which("gitleaks"):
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
        else:
            results.append({"name": "gitleaks", "exit_code": 0, "skipped": True, "output": "not installed"})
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
    else:
        results.append({"name": "xenon", "exit_code": 0, "skipped": True, "output": "not installed"})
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
    else:
        results.append({"name": "vulture", "exit_code": 0, "skipped": True, "output": "not installed"})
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
                timeout=FULL_UNITTEST_TIMEOUT,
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
    if path.suffix != ".py":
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


def _import_targets(repo: Path, changed: list[str]) -> tuple[list[str], list[str]]:
    """Include callers of removed modules so a broken import cannot disappear with its target."""
    files = [f for f in changed if f.endswith(".py") and (repo / f).is_file()]
    deleted = {Path(f).stem for f in changed if f.endswith(".py") and f not in files}
    if deleted:
        tracked = _git(repo, "ls-files", "-z", "--", "*.py")
        if tracked.returncode:
            return files, ["Could not enumerate Python importers"]
        for rel in filter(None, tracked.stdout.split("\0")):
            if rel in files or not (repo / rel).is_file():
                continue
            source = (repo / rel).read_text(encoding="utf8")
            if any(re.search(rf"(?m)^\s*(?:from|import)\s+.*\b{re.escape(name)}\b", source) for name in deleted):
                files.append(rel)
    return files, []


def _check_imports(repo: Path, changed: list[str]) -> list[str]:
    files, errors = _import_targets(repo, changed)
    if not files or errors:
        return errors
    script = """
import importlib, runpy, sys
from pathlib import Path
for name, path in zip(sys.argv[1::2], sys.argv[2::2]):
    if name:
        importlib.import_module(name)
    else:
        sys.path.insert(0, str(Path(path).parent))
        try:
            runpy.run_path(path, run_name='_wave_import')
        finally:
            sys.path.pop(0)
print('wave imports complete')
"""
    args = [arg for path in files for arg in (_module_name_for_path(repo, path) or "", path)]
    step = _run_step(repo, "imports", [sys.executable, "-B", "-c", script, *args])
    if step["exit_code"] or "wave imports complete" not in step["output"]:
        return [f"Import check failed:\n{step['output']}"]
    return []


def _targeted_tests(repo: Path, cards: list[dict], changed: list[str]) -> list[str]:
    tests = {rel for rel in changed if _is_test_path(rel) and (repo / rel).is_file()}
    for card in cards:
        tests.update(rel for rel in card["files"] if _is_test_path(rel) and (repo / rel).is_file())
        tests.update(t.strip().strip(chr(96)) for t in card["fields"].get("Tests", "").split(",") if t.strip())
    errors = []
    for rel in sorted(tests):
        path = repo / rel
        if (not path.is_file() or not path.resolve().is_relative_to(repo.resolve())
                or rel.startswith("-") or not _is_test_path(rel)):
            errors.append(f"Invalid test target: {rel}")
            continue
        if rel.endswith(".py"):
            if importlib.util.find_spec("pytest"):
                cmd = [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", rel]
            else:
                cmd = [sys.executable, "-B", "-m", "unittest", "discover", "-s", str(path.parent), "-p", path.name]
        elif rel.endswith((".js", ".mjs", ".cjs")):
            cmd = ["node", "--test", rel]
        else:
            errors.append(f"No supported targeted test runner for {rel}")
            continue
        result = _run_step(repo, "targeted", cmd)
        if result["exit_code"] or "Ran 0 tests" in result["output"]:
            errors.append(f"Targeted check failed for {rel}:\n{result['output']}")
    return errors


def bb_read(*args: str) -> dict:
    """One bounded read-only bb call, preferring the installed BB_CLI."""
    return policy.command(*args, timeout=15, exe=os.environ.get("BB_CLI") or None)


def local_host_id() -> str:
    data_dir = os.environ.get("BB_DATA_DIR")
    if not data_dir:
        resolved = shutil.which("bb") or os.environ.get("BB_CLI")
        if resolved:
            data_dir = policy._bb_prefix(resolved, os.name == "nt")[1].get("BB_DATA_DIR")
    value = ((Path(data_dir) if data_dir else Path.home() / ".bb") / "host-id").read_text(encoding="utf8").strip()
    if not value or any(char.isspace() for char in value):
        raise ValueError("Malformed local bb host identity")
    return value


def thread_binding(data: dict, thread_id: str) -> dict:
    """Validate `bb thread show` and return the registered local worktree. Raise when unresolved."""
    try:
        thread, environment = data["thread"], data["environment"]
        fields = [thread["projectId"], thread["environmentId"],
                  *(environment[key] for key in ("id", "projectId", "hostId", "path"))]
        if (data.get("ok", True) is not True or thread["id"] != thread_id
                or not all(isinstance(value, str) and value for value in fields)
                or environment["id"] != thread["environmentId"]
                or environment["projectId"] != thread["projectId"]
                or environment["hostId"] != local_host_id()
                or environment["status"] != "ready"):
            raise ValueError("Inconsistent bb thread binding")
        raw = environment["path"]
        if (not os.path.isabs(raw) or not os.path.exists(os.path.join(raw, ".git"))
                or os.path.normcase(os.path.realpath(raw)) != os.path.normcase(os.path.abspath(raw))):
            raise ValueError("Registered environment is not a canonical local Git root")
        return {
            "root": os.path.realpath(raw),
            "project_id": thread["projectId"],
            "environment_id": environment["id"],
            "host_id": environment["hostId"],
            "title": thread.get("title") or "",
            "provider": thread.get("providerId"),
            "model": (data.get("executionOptions") or {}).get("model"),
        }
    except (KeyError, TypeError, AttributeError, OSError, RuntimeError) as exc:
        raise ValueError("Unusable bb thread response") from exc


def component_digest(issue: int, run: dict) -> str:
    """Digest of the canonical dispatch scope. Consistency evidence, never authorization."""
    scope = {"issue": issue, **{key: run.get(key) for key in SCOPE_KEYS}}
    if isinstance(scope["allowed_files"], list):
        scope["allowed_files"] = sorted(scope["allowed_files"], key=str)
    return hashlib.sha256(json.dumps(scope, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def component_title(issue: int, run: dict) -> str:
    return (f"#{issue} {run['role']} {run['task']} component:{run['component_kind']}:{run['component']}:"
            f"{component_digest(issue, run)[:12]}")


def component_run_errors(issue: int, run: dict) -> list[str]:
    """Shape of a component reservation or run, without looking at Git or bb."""
    text = ("role", "task", "component", "component_kind", "project_id", "environment_id", "host_id", "provider",
            "model", "scope_digest")
    files = run.get("allowed_files")
    if (run.get("mode") != "component"
            or not all(isinstance(run.get(key), str) and run[key] for key in text)
            or run["role"] not in DEV_ROLES
            or run["component_kind"] not in COMPONENT_KINDS
            or not SLUG_RE.fullmatch(run["component"])
            or not TASK_RE.fullmatch(run["task"])
            or not all(re.fullmatch("[0-9a-f]{40}", str(run.get(key, ""))) for key in ("baseline_sha", "dispatch_sha"))
            or not isinstance(files, list) or not files
            or not all(isinstance(item, str) and item.startswith(DESIGN_ROOT) and "," not in item for item in files)):
        return ["Malformed component run"]
    if run["scope_digest"] != component_digest(issue, run):
        return ["Component scope digest does not match the ledger"]
    return []


def component_binding_errors(issue: int, run: dict, binding: dict) -> list[str]:
    """Compare a well-formed run with the values of thread_binding()."""
    keys = ("project_id", "environment_id", "host_id", "provider", "model")
    wrong = [key for key in keys if run[key] != binding[key]]
    if binding["title"] != component_title(issue, run):
        wrong.append("title")
    return [f"bb thread does not match the component run: {', '.join(wrong)}"] if wrong else []


def _spec_window_errors(repo: Path, issue: int) -> list[str]:
    """Component work is allowed only for UI Full Track specifications before page planning."""
    folder = repo / "docs/specs/features" / f"issue-{issue}"
    try:
        spec = (folder / "spec.md").read_text(encoding="utf8")
    except (OSError, ValueError):
        return ["Component-only work needs a readable spec.md"]
    errors = []
    for label, wanted in (("Track", "full"), ("UI class", "required")):
        found = re.findall(rf"(?im)^{label}:[ \t]*(.*)$", spec)
        if [value.strip().lower() for value in found] != [wanted]:
            errors.append(f"Component-only work needs exactly one '{label}: {wanted}'")
    for name in ("plan.md", "tasks.md"):
        if os.path.lexists(folder / name):
            errors.append(f"Component-only work is pre-approval only; {name} already exists")
    draft = folder / "ui-spec.md"
    if os.path.lexists(draft):
        try:
            if draft.is_symlink() or not draft.is_file():
                raise ValueError("not a regular file")
            lines = draft.read_text(encoding="utf8").splitlines()
        except (OSError, ValueError):
            return [*errors, "ui-spec.md is unreadable or not a regular file"]
        if any(_normalize_md_line(line).casefold() == "status: approved" for line in lines):
            errors.append("ui-spec.md is already approved; use the planned Dev dispatch")
    return errors


def _path_errors(repo: Path, entry: str) -> list[str]:
    """Reject spellings that could name another file than the one declared."""
    bad = [f"Invalid component path: {entry!r}"]
    if (not entry or entry != entry.strip() or entry.startswith("/")
            or any(ord(char) < 32 or ord(char) == 127 or char in '\\,:*?[]{}<>|"' for char in entry)):
        return bad
    for part in entry.split("/"):
        if (not part or part.startswith(".") or part.endswith((".", " ")) or re.search(r"~\d", part)
                or part.split(".")[0].rstrip().upper() in DEVICE_NAMES):
            return bad
    expected = os.path.join(os.path.realpath(repo), *entry.split("/"))
    if os.path.normcase(os.path.realpath(os.path.join(repo, entry))) != os.path.normcase(expected):
        return [f"Component path goes through a link or escapes the workspace: {entry}"]
    return []


def _pascal(slug: str) -> str:
    return "".join(part.capitalize() for part in slug.split("-"))


def _component_paths(kind: str, slug: str) -> tuple[set[str], set[str], set[str]]:
    """(required, optional, dedicated) paths relative to design-system/."""
    source, css, test = f"src/ui/{_pascal(slug)}.tsx", f"src/styles/{slug}.css", f"tests/{slug}.test.mjs"
    optional = {BARREL, css, STYLE_INDEX, test}
    if kind == "custom":
        required = {source, CATALOG}
        dedicated = {source, css, test}
    else:
        item, port = f"affect/source/{slug}.json", f"src/ui/affect/{slug}.tsx"
        required = {PINNED_FILE, item, port, LOCK_FILE, REGISTRY_CSS, PROVENANCE, CATALOG, VERIFIER}
        optional |= {source, THEME_CSS, THEME_TEST}
        dedicated = {item, port, source, css, test}
    # Reserved shared names are never derived from a slug.
    optional -= {path for path in dedicated if path in RESERVED_SHARED}
    return required, optional, dedicated - RESERVED_SHARED


def _pinned(source: str | None) -> tuple[list[str], str]:
    """Return PINNED and the module text around its array body."""
    found = list(re.finditer(r"export const PINNED = Object\.freeze\(\[([^\]]*)\]\);", source or ""))
    item = r'"[a-z0-9]+(?:-[a-z0-9]+)*"'
    if len(found) != 1 or not re.fullmatch(r"[\s,]*", re.sub(item, "", found[0][1])):
        raise ValueError("Cannot read PINNED")
    return [value[1:-1] for value in re.findall(item, found[0][1])], source[:found[0].start(1)] + source[found[0].end(1):]


def _commit(repo: Path, revision: str) -> str:
    proc = _git(repo, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{revision}^{{commit}}")
    sha = proc.stdout.strip()
    if proc.returncode or not re.fullmatch("[0-9a-f]{40}", sha):
        raise ValueError(f"Cannot resolve revision {revision!r}")
    return sha


def _tree(repo: Path, sha: str) -> set[str]:
    proc = _git(repo, "ls-tree", "-r", "-z", "--name-only", sha, "--", "design-system")
    if proc.returncode:
        raise ValueError("Cannot read the Git tree")
    return {name.casefold() for name in proc.stdout.split("\0") if name}


def component_scope(
    repo: Path,
    issue: int,
    *,
    kind: str | None,
    component: str | None,
    task: str | None,
    files: list[str] | None,
    base: str = "origin/main",
    head: str = "HEAD",
) -> tuple[dict | None, list[str]]:
    """Validate a component-only scope against the baseline and dispatch commits.

    Pass the recorded baseline_sha and dispatch_sha as base and head to recheck frozen inputs.
    """
    slug, files = component or "", files or []
    errors = _spec_window_errors(repo, issue)
    if kind not in COMPONENT_KINDS:
        errors.append("Component kind must be affect or custom")
    if not SLUG_RE.fullmatch(slug):
        errors.append("Invalid component slug")
    if not task or not TASK_RE.fullmatch(task):
        errors.append("Invalid task slug")
    if not files:
        errors.append("Component-only work needs an explicit file list")
    for entry in files:
        errors.extend(_path_errors(repo, entry))
    folded = [entry.casefold() for entry in files]
    if len(set(folded)) != len(folded):
        errors.append("Duplicate component paths")
    if errors:
        return None, errors

    denied = [word for word in DENIED_SUBSTRINGS if word in slug] + sorted(DENIED_SEGMENTS & set(slug.split("-")))
    if denied and not (kind == "affect" and slug == "empty-state" and denied == ["state"]):
        return None, [f"Component slug uses a denied token: {', '.join(denied)}"]
    required, optional, dedicated = _component_paths(kind, slug)
    declared = {entry.removeprefix(DESIGN_ROOT) for entry in files if entry.startswith(DESIGN_ROOT)}
    outside = [entry for entry in files
               if not entry.startswith(DESIGN_ROOT) or entry.removeprefix(DESIGN_ROOT) not in required | optional]
    if outside:
        errors.append(f"Paths outside the component scope: {', '.join(sorted(outside))}")
    if required - declared:
        errors.append(f"Required component paths not declared: {', '.join(sorted(required - declared))}")
    wrapper = f"src/ui/{_pascal(slug)}.tsx"
    for dependent, needed in ((BARREL, wrapper), (STYLE_INDEX, f"src/styles/{slug}.css"), (THEME_TEST, THEME_CSS)):
        if dependent in declared and needed not in declared:
            errors.append(f"{dependent} needs {needed} in the same scope")
    try:
        revisions = {"baseline_sha": _commit(repo, base), "dispatch_sha": _commit(repo, head)}
        for sha in revisions.values():
            tree = _tree(repo, sha)
            present = sorted(path for path in dedicated & declared if (DESIGN_ROOT + path).casefold() in tree)
            if present:
                errors.append(f"Dedicated component files already exist: {', '.join(present)}")
            if kind == "affect" and slug in _pinned(_show_file(repo, sha, DESIGN_ROOT + PINNED_FILE))[0]:
                errors.append(f"'{slug}' is already pinned")
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        errors.append(str(exc))
    if errors:
        return None, errors
    return {
        "mode": "component",
        "component_kind": kind,
        "component": slug,
        "task": task,
        "allowed_files": sorted(files),
        **revisions,
    }, []


def _added_lines(old: str, new: str) -> list[str] | None:
    """Added non-blank lines, or None when an existing line changed, moved or disappeared."""
    before = [line for line in old.split("\n") if line.strip()]
    position, added = 0, []
    for line in new.split("\n"):
        if not line.strip():
            continue
        if position < len(before) and line == before[position]:
            position += 1
        else:
            added.append(line)
    return added if position == len(before) else None


def _strict_json(text: str):
    def pairs(items):
        result = dict(items)
        if len(result) != len(items):
            raise ValueError("Duplicate JSON object key")
        return result

    def constant(value):
        raise ValueError(f"Invalid JSON constant {value}")

    return json.loads(text, object_pairs_hook=pairs, parse_constant=constant)


def _canonical(value) -> str:
    return json.dumps(value, sort_keys=True)


def _lock_errors(old: str, new: str, slug: str) -> list[str]:
    before, after = _strict_json(old), _strict_json(new)
    names = [entry["name"] for entry in after["items"]]
    errors = []
    if _canonical({k: v for k, v in before.items() if k != "items"}) != _canonical(
            {k: v for k, v in after.items() if k != "items"}):
        errors.append("changed top-level metadata")
    if len(set(names)) != len(names):
        errors.append("duplicate item names")
    if slug in [entry["name"] for entry in before["items"]] or names.count(slug) != 1:
        errors.append(f"expected exactly one new '{slug}' item")
    if _canonical([entry for entry in after["items"] if entry["name"] != slug]) != _canonical(before["items"]):
        errors.append("changed, removed, added or reordered retained entries")
    return errors


def _verifier_registry(source: str) -> tuple[list[tuple[str, str]], list[str]]:
    """Return the literal REGISTRY pairs and a dump of every other statement."""
    pairs, rest = [], []
    found = 0
    for node in ast.parse(source).body:
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "REGISTRY"):
            found += 1
            entries = list(zip(node.value.keys, node.value.values)) if isinstance(node.value, ast.Dict) else []
            if not all(isinstance(part, ast.Constant) and isinstance(part.value, str)
                       for entry in entries for part in entry):
                raise ValueError("REGISTRY must be a literal string mapping")
            pairs = [(key.value, value.value) for key, value in entries]
        else:
            rest.append(ast.dump(node, include_attributes=False))
    if found != 1 or not pairs:
        raise ValueError("Expected one literal REGISTRY assignment")
    return pairs, rest


def _verifier_selector(old: str, new: str, slug: str) -> str:
    """Return the new component selector after proving nothing else changed."""
    before, old_rest = _verifier_registry(old)
    after, new_rest = _verifier_registry(new)
    added = [value for key, value in after if key == slug]
    if old_rest != new_rest or len(added) != 1 or [pair for pair in after if pair[0] != slug] != before:
        raise ValueError(f"expected only one new REGISTRY['{slug}'] entry")
    selector = added[0]
    if (not re.fullmatch(r"\.(?:ui|eb)-[a-z0-9][a-z0-9_-]*", selector)
            or any(value.startswith(selector) for _, value in before)):
        raise ValueError(f"invalid or shared component selector {selector!r}")
    return selector


def _css_rules(text: str, context: tuple = ()) -> list[tuple]:
    """Flatten CSS into (conditions, prelude, body). Conditional blocks are entered."""
    rules, depth, start, prelude = [], 0, 0, ""
    for index, char in enumerate(text):
        if char == "{":
            if not depth:
                *statements, prelude = text[start:index].split(";")
                rules.extend((context, " ".join(s.split()), "") for s in statements if s.strip())
                prelude, start = " ".join(prelude.split()), index + 1
            depth += 1
        elif char == "}":
            depth -= 1
            if depth < 0:
                raise ValueError("Unbalanced CSS")
            if not depth:
                body = text[start:index]
                if prelude.startswith(("@media", "@supports", "@container", "@layer")):
                    rules.extend(_css_rules(body, (*context, prelude)))
                else:
                    rules.append((context, prelude, " ".join(body.split())))
                start = index + 1
    if depth:
        raise ValueError("Unbalanced CSS")
    rules.extend((context, " ".join(s.split()), "") for s in text[start:].split(";") if s.strip())
    return rules


def _split_selector(text: str, separators: str) -> list[tuple[str, str]]:
    """Split outside parentheses into (separator before the part, part)."""
    parts, depth, current, before = [], 0, "", ""
    for char in text:
        depth += {"(": 1, ")": -1}.get(char, 0)
        if depth or char not in separators:
            current += char
            continue
        if current:
            parts.append((before, current))
            current, before = "", char
        elif not char.isspace():
            before = char
    return [*parts, (before, current)] if current else parts


def _confined(selector: str, name: str) -> bool:
    """True when every element the selector can match is the component or inside it."""
    inside = anchor = False
    for combinator, compound in _split_selector(selector.strip(), " >+~"):
        top, previous = compound, ""
        while top != previous:
            previous, top = top, re.sub(r"\([^()]*\)", "", top)
        anchored = bool(re.search(rf"\.{name}(?![a-z0-9])", top))
        depth, start = 0, None
        for index, char in enumerate(compound):
            if char == "(":
                if not depth and re.search(r"(?i):(?:is|where)$", compound[:index]):
                    start = index + 1
                depth += 1
            elif char == ")":
                depth -= 1
                if not depth and start is not None:
                    # :not() and :has() never anchor. :is() and :where() need every branch confined.
                    branches = _split_selector(compound[start:index], ",")
                    anchored |= bool(branches) and all(_confined(branch, name) for _, branch in branches)
                    start = None
        if anchored:
            inside = anchor = True
        else:
            # A sibling of the component itself is outside it. A sibling of a descendant is not.
            inside = inside and not (anchor and combinator in ("+", "~"))
            anchor = False
    return inside


def _theme_errors(old: str, new: str, selector: str) -> list[str]:
    if _added_lines(old, new) is None:
        return ["existing lines changed"]
    before, after = (Counter(_css_rules(re.sub(r"(?s)/\*.*?\*/", "", text))) for text in (old, new))
    if before - after:
        return ["existing rules changed"]
    name = re.escape(selector[1:])
    for _context, prelude, body in after - before:
        if prelude.startswith("@keyframes "):
            if not re.match(rf"@keyframes {name}(?![a-z0-9])", prelude):
                return [f"keyframes outside {selector}"]
            continue
        if re.fullmatch(r"from|to|[\d.]+%(?:, ?[\d.]+%)*", prelude):
            continue
        masked = re.sub(r"""\[(?:"[^"]*"|'[^']*'|[^\]"'])*\]""", "[]", prelude)
        for _, part in _split_selector(masked, ","):
            classes = re.findall(r"\.(-?[A-Za-z_][\w-]*)", part)
            # Nested rules and escapes could reach outside the checked selector.
            if (prelude.startswith("@") or "\\" in prelude or "{" in body or not classes
                    or not all(re.match(rf"{name}(?![a-z0-9])", value) for value in classes)
                    or not _confined(part, name)):
                return [f"added rule does not target only {selector}: {part.strip()}"]
    return []


def _jsx_usage(source: str) -> tuple[set[str], set[str]]:
    """Read one JSX element. Return its element names and the identifiers used in its expressions."""
    tags: set[str] = set()
    names: set[str] = set()
    tag_name = re.compile(r"[A-Za-z_$][\w$]*(?:[-.:][\w$]*)*")

    def skip(i):
        while True:
            i = re.compile(r"\s*").match(source, i).end()
            comment = re.compile(r"(?s)/\*.*?\*/|//[^\n]*").match(source, i)
            if not comment:
                return i
            i = comment.end()

    def quoted(i):
        end = re.compile(r"""(?s)"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'""").match(source, i)
        if not end:
            raise ValueError("Unterminated string")
        return end.end()

    def element(i):
        i = skip(i + 1)
        match = tag_name.match(source, i)
        name = match[0] if match else ""
        if name:
            tags.add(name)
            i = skip(match.end())
            while not source.startswith((">", "/>"), i):
                if source.startswith("{", i):
                    i = skip(expression(i + 1))
                    continue
                attribute = tag_name.match(source, i)
                if not attribute:
                    raise ValueError("Unsupported attribute")
                i = skip(attribute.end())
                if source.startswith("=", i):
                    i = skip(i + 1)
                    if source.startswith("{", i):
                        i = skip(expression(i + 1))
                    else:
                        # JSX attribute strings have no escapes.
                        end = source.find(source[i:i + 1], i + 1)
                        if source[i:i + 1] not in ('"', "'") or end < 0:
                            raise ValueError("Unsupported attribute value")
                        i = skip(end + 1)
            if source.startswith("/>", i):
                return i + 2
        if not source.startswith(">", i):
            raise ValueError("Unterminated element")
        i += 1
        while i < len(source):
            if source.startswith("</", i):
                i = skip(i + 2)
                if name:
                    closing = tag_name.match(source, i)
                    if not closing or closing[0] != name:
                        raise ValueError("Mismatched closing tag")
                    i = skip(closing.end())
                if not source.startswith(">", i):
                    raise ValueError("Mismatched closing tag")
                return i + 1
            if source[i] == "<":
                i = element(i)
            elif source[i] == "{":
                i = expression(i + 1)
            else:
                i += 1
        raise ValueError("Unterminated element")

    def template(i):
        while i < len(source):
            if source[i] == "`":
                return i + 1
            if source.startswith("${", i):
                i = expression(i + 2)
            else:
                i += 2 if source[i] == "\\" else 1
        raise ValueError("Unterminated template")

    def expression(i):
        previous = "{"
        while True:
            i = skip(i)
            if i >= len(source):
                raise ValueError("Unterminated expression")
            char = source[i]
            word = re.compile(r"[A-Za-z_$][\w$]*|\d[\w.]*").match(source, i)
            if char == "}":
                return i + 1
            if word:
                names.add(word[0])
                previous, i = "return" if word[0] == "return" else "a", word.end()
                continue
            starts_value = previous in ("(", "{", "[", ",", "?", ":", "&", "|", "=", ">", "return")
            if char in "\"'":
                i, previous = quoted(i), "a"
            elif char == "`":
                i, previous = template(i + 1), "a"
            elif char == "{":
                i, previous = expression(i + 1), "a"
            elif char == "<" and starts_value and re.compile(r"<\s*[A-Za-z_$>]").match(source, i):
                i, previous = element(i), "a"
            elif char == "/" and previous not in ("a", ")", "]"):
                raise ValueError("Regular expressions are not supported")
            else:
                i, previous = i + 1, char

    start = skip(0)
    if not source.startswith("<", start) or source[element(start):].strip():
        raise ValueError("Expected exactly one element")
    return tags, names


def _catalog_errors(old: str, new: str, kind: str, slug: str, exported: set[str]) -> list[str]:
    """Require one new specimen inside Components that renders the one newly imported component."""
    lines = new.split("\n")
    starts = [i for i, line in enumerate(lines) if line.startswith("function Components(")]
    if len(starts) != 1:
        return ["expected one function Components"]
    end = next((i for i in range(starts[0], len(lines)) if lines[i] == "}"), 0)
    returns = [i for i in range(starts[0], end) if lines[i] == "  return ("]
    if len(returns) != 1:
        return ["cannot find the JSX returned by Components"]
    ret = returns[0]
    close = next((i for i in range(ret, end) if lines[i] == "  );"), ret)
    anchors = [i for i in range(ret, close) if lines[i].strip() == '<Specimen title="Hand-built">']
    if len(anchors) != 1:
        return ["cannot find the Hand-built specimen in Components"]

    pascal = _pascal(slug)
    binding = r"\{ (?P<name>[A-Za-z_]\w*)(?: as (?P<alias>[A-Za-z_]\w*))? \}"
    forms = []
    if kind == "affect":
        forms.append(rf'import (?:(?P<default>[A-Za-z_]\w*)|{binding}) from "\.\./ui/affect/{slug}";')
        forms.append(rf'import {binding} from "\.\./ui/{pascal}";')
    else:
        forms.append(rf'import \{{ (?P<name>{pascal}) \}} from "\.\./ui/{pascal}";')
    forms.append(rf'import {binding} from "\.\./ui";')
    known = Counter(old.split("\n"))
    imports = []
    for index, line in enumerate(lines):
        if known[line]:
            known[line] -= 1
            continue
        for form in forms:
            match = re.fullmatch(form, line)
            if not match:
                continue
            found = match.groupdict()
            if not line.endswith('from "../ui";') or found["name"] in exported:
                imports.append((index, found.get("alias") or found.get("name") or found.get("default")))
    if len(imports) != 1:
        return ["expected exactly one import of the new component"]
    import_index, rendered = imports[0]

    tag = "RegistrySpecimen" if kind == "affect" else "Specimen"
    opening = rf'\s*<{tag} name="{slug}"[ >]' if kind == "affect" else rf"\s*<{tag} "
    before = [line for line in old.split("\n") if line.strip()]
    for first in range(ret + 1, anchors[0]):
        if not re.match(opening, lines[first]):
            continue
        depth, last = 0, None
        for index in range(first, anchors[0]):
            depth += len(re.findall(rf"<{tag}\b", lines[index])) - lines[index].count(f"</{tag}>")
            if depth <= 0:
                last = index
                break
        if last is None or not lines[last].rstrip().endswith(f"</{tag}>"):
            continue
        rest = [line for i, line in enumerate(lines) if line.strip() and i != import_index and not first <= i <= last]
        if rest != before:
            continue
        block = "\n".join(lines[first:last + 1])
        preceding = "\n".join(lines[ret:first])
        opened = len(re.findall(r"<(?:Registry)?Specimen\b", preceding))
        closed = len(re.findall(r"</(?:Registry)?Specimen>", preceding))
        if len(re.findall(r"<(?:Registry)?Specimen\b", block)) != 1 or opened != closed or "<Page " not in preceding:
            return ["the new specimen must stand alone inside the Components page"]
        try:
            tags, names = _jsx_usage(block)
        except (ValueError, RecursionError):
            return ["cannot read the new specimen as one JSX element"]
        # A lowercase tag is an HTML element and a name used in code could rebind the import.
        if rendered not in tags or not rendered[0].isupper() or rendered in names:
            return [f"the new specimen does not render {rendered}"]
        if FORBIDDEN_SOURCE_RE.search(block):
            return ["forbidden code in the new specimen"]
        return []
    return [f"expected only one new <{tag}> before the Hand-built specimen and no other change"]


def _component_content_errors(repo: Path, run: dict, changed: set[str]) -> list[str]:
    """Static shared-file and dedicated-file rules of one run against its dispatch commit."""
    kind, slug, head = run["component_kind"], run["component"], run["dispatch_sha"]
    pascal = _pascal(slug)
    wrapper, sheet = f"src/ui/{pascal}.tsx", f"src/styles/{slug}.css"

    def touched(path):
        return DESIGN_ROOT + path in changed

    def read(path):
        return (repo / DESIGN_ROOT / path).read_text(encoding="utf8")

    def original(path):
        text = _show_file(repo, head, DESIGN_ROOT + path)
        if text is None:
            raise ValueError("missing at the dispatch commit")
        return text

    errors: list[str] = []

    def check(path, rule):
        try:
            errors.extend(f"{DESIGN_ROOT}{path}: {message}" for message in rule())
        except (OSError, ValueError, KeyError, TypeError, AttributeError, SyntaxError, RecursionError) as exc:
            errors.append(f"{DESIGN_ROOT}{path}: {exc}")

    exported: set[str] = set()

    def barrel():
        added = _added_lines(original(BARREL), read(BARREL))
        form = rf'export (?:type )?(?:\{{ ([\w ,]+) \}}|\*) from "\./{pascal}";'
        matches = [re.fullmatch(form, line) for line in added or []]
        if added is None or not all(matches):
            return [f"only additional exports from ./{pascal} are allowed"]
        if not touched(wrapper):
            return [f"needs {wrapper}"]
        exported.update(name.split()[-1] for match in matches if match[1] for name in match[1].split(",") if name.strip())
        return []

    def style_index():
        if _added_lines(original(STYLE_INDEX), read(STYLE_INDEX)) != [f'@import "./{slug}.css";']:
            return [f"only the import of {slug}.css may be added"]
        return [] if touched(sheet) else [f"needs {sheet}"]

    def sources():
        text = read(wrapper)
        if FORBIDDEN_SOURCE_RE.search(text):
            return ["forbidden code"]
        export = rf"(?m)^export (?:function|const|class) {pascal}\b|^export \{{[^}}]*\b{pascal}\b"
        if kind == "custom" and not re.search(export, text):
            return [f"must export {pascal}"]
        return []

    if touched(BARREL):
        check(BARREL, barrel)
    if touched(STYLE_INDEX):
        check(STYLE_INDEX, style_index)
    if touched(wrapper):
        check(wrapper, sources)
    check(CATALOG, lambda: _catalog_errors(original(CATALOG), read(CATALOG), kind, slug, exported))
    if kind != "affect":
        return errors

    selector: list[str] = []

    def verifier():
        selector.append(_verifier_selector(original(VERIFIER), read(VERIFIER), slug))
        return []

    def pinned():
        (before, old_rest), (after, new_rest) = _pinned(original(PINNED_FILE)), _pinned(read(PINNED_FILE))
        if old_rest != new_rest or after.count(slug) != 1 or [item for item in after if item != slug] != before:
            return [f"only '{slug}' may be added to PINNED"]
        return []

    check(PINNED_FILE, pinned)
    check(LOCK_FILE, lambda: _lock_errors(original(LOCK_FILE), read(LOCK_FILE), slug))
    check(VERIFIER, verifier)
    if not selector:
        return errors

    def provenance():
        added = _added_lines(original(PROVENANCE), read(PROVENANCE))
        if added is None or not all(line.startswith("|") and line.endswith("|") for line in added):
            return ["only table rows may be added"]
        rows = [line for line in added if line.startswith(f"| `{slug}` |")]
        patches = [line.split("|")[1] for line in added if line not in rows]
        prefix = re.escape(selector[0]) + r"(?![a-z0-9])"
        if len(rows) != 1 or not all(re.search(prefix, cell) for cell in patches):
            return [f"expected one provenance row for {slug} and patch rows for {selector[0]} only"]
        entries = [item for item in _strict_json(read(LOCK_FILE))["items"] if item["name"] == slug]
        cells = [cell.strip() for cell in rows[0][1:-1].split("|")]
        if (len(entries) != 1 or len(cells) != 5
                or cells[1].casefold() != entries[0]["style"].casefold()
                or not re.fullmatch(rf"\[[^\]]*\]\({re.escape(entries[0]['url'])}\)", cells[2])
                or cells[3] != f"`{entries[0]['upstreamSha256']}`"
                or cells[4] != entries[0]["retrieved"]):
            return [f"the provenance row for {slug} does not match its lock entry"]
        return []

    def theme_test():
        added = _added_lines(original(THEME_TEST), read(THEME_TEST))
        if added is None or any(re.search(r"process\.exit|\.(?:skip|only|todo)\b|\bskip\s*:", line) for line in added):
            return ["only new assertions are allowed"]
        return [] if touched(THEME_CSS) else ["needs a theme patch"]

    check(PROVENANCE, provenance)
    if touched(THEME_CSS):
        check(THEME_CSS, lambda: _theme_errors(original(THEME_CSS), read(THEME_CSS), selector[0]))
    if touched(THEME_TEST):
        check(THEME_TEST, theme_test)
    return errors


def _registry_equality_errors(repo: Path) -> list[str]:
    """PINNED, lock names, verifier keys and catalog specimens must name the same items."""
    design = repo / DESIGN_ROOT
    try:
        groups = [
            _pinned((design / PINNED_FILE).read_text(encoding="utf8"))[0],
            [entry["name"] for entry in _strict_json((design / LOCK_FILE).read_text(encoding="utf8"))["items"]],
            [key for key, _ in _verifier_registry((design / VERIFIER).read_text(encoding="utf8"))[0]],
            re.findall(r'<RegistrySpecimen\s+name="([^"]+)"', (design / CATALOG).read_text(encoding="utf8")),
        ]
    except (OSError, ValueError, KeyError, TypeError, SyntaxError) as exc:
        return [f"Cannot compare the affectUI registries: {exc}"]
    if any(len(set(group)) != len(group) or set(group) != set(groups[0]) for group in groups):
        return ["PINNED, lock, verifier REGISTRY and catalog specimens differ"]
    return []


def _staged_paths(repo: Path, *args: str) -> set[str]:
    proc = _git(repo, "diff", *args, "--name-only", "--no-renames", "-z")
    if proc.returncode:
        raise RuntimeError("Cannot verify the index: git diff failed")
    return {name for name in proc.stdout.split("\0") if name}


def _component_wave_errors(repo: Path, issue: int, runs: list[dict], changed: list[str]) -> list[str]:
    """Revalidate scope, revisions, file set and content. Runs before and after the tests."""
    errors: list[str] = []
    names = set(changed)
    head = _git(repo, "rev-parse", "HEAD").stdout.strip()
    allowed = {path for run in runs for path in run["allowed_files"]}
    if names - allowed:
        errors.append(f"Files modified outside the component scope: {', '.join(sorted(names - allowed))}")
    for rel in sorted(names & allowed):
        expected = os.path.join(os.path.realpath(repo), *rel.split("/"))
        if (not os.path.isfile(expected)
                or os.path.normcase(os.path.realpath(repo / rel)) != os.path.normcase(expected)):
            errors.append(f"Not a regular file: {rel}")
    divergent = _staged_paths(repo) & _staged_paths(repo, "--cached")
    if divergent:
        errors.append(f"Staged content differs from the working copy: {', '.join(sorted(divergent))}")
    for run in runs:
        _scope, scope_errors = component_scope(
            repo, issue, kind=run["component_kind"], component=run["component"], task=run["task"],
            files=run["allowed_files"], base=run["baseline_sha"], head=run["dispatch_sha"],
        )
        errors.extend(scope_errors)
        if head != run["dispatch_sha"]:
            errors.append(f"HEAD moved since {run['task']} was dispatched")
        required = {DESIGN_ROOT + path for path in _component_paths(run["component_kind"], run["component"])[0]}
        if required - names:
            errors.append(f"Required component outputs not changed: {', '.join(sorted(required - names))}")
        if not scope_errors and not errors:
            errors.extend(_component_content_errors(repo, run, names))
    if not errors and any(run["component_kind"] == "affect" for run in runs):
        errors.extend(_registry_equality_errors(repo))
    return errors


def workspace_snapshot(repo: Path, files: list[str]) -> str:
    """Bind a receipt to the exact working bytes and index entries of the changed files."""
    digest = hashlib.sha256()
    for rel in sorted(files):
        path = repo / rel
        content = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "absent"
        index = _git(repo, "ls-files", "-s", "--", rel)
        if index.returncode:
            raise RuntimeError("Cannot verify the index: git ls-files failed")
        digest.update(f"{rel}\0{content}\0{index.stdout}\0".encode())
    return digest.hexdigest()


def receipt_errors(repo: Path, issue: int, run: dict, *, current: bool = True) -> list[str]:
    """Check a run's wave receipt. With current=True it must match the present HEAD and worktree."""
    errors = component_run_errors(issue, run)
    receipt = run.get("receipt")
    if errors:
        return errors
    required = {DESIGN_ROOT + path for path in _component_paths(run["component_kind"], run["component"])[0]}
    files = receipt.get("files") if isinstance(receipt, dict) else None
    # The files of a finished wave cannot be re-read, so they must at least be complete and in scope.
    if (not isinstance(receipt, dict) or receipt.get("thread_id") != run.get("thread_id")
            or receipt.get("scope_digest") != run["scope_digest"] or receipt.get("head_sha") != run["dispatch_sha"]
            or not isinstance(files, list) or not all(isinstance(item, str) for item in files)
            or files != sorted(set(files)) or not required <= set(files) <= set(run["allowed_files"])
            or not re.fullmatch("[0-9a-f]{64}", str(receipt.get("snapshot")))):
        return [f"No valid wave receipt for {run['task']}"]
    if not current:
        return []
    files = sorted(_uncommitted_files(repo))
    if (_git(repo, "rev-parse", "HEAD").stdout.strip() != receipt["head_sha"] or files != receipt["files"]
            or workspace_snapshot(repo, files) != receipt["snapshot"]):
        return [f"The worktree or HEAD changed after {run['task']} was verified"]
    return []


def _component_tests(repo: Path, runs: list[dict], changed: list[str]) -> list[str]:
    """Targeted Node tests and the offline affectUI import check, both from design-system/."""
    node = shutil.which("node")
    if not node:
        return ["Mandatory tool 'node' not found on PATH"]
    tests = {rel.removeprefix(DESIGN_ROOT) for rel in changed if rel.startswith(DESIGN_ROOT + "tests/")}
    if DESIGN_ROOT + THEME_CSS in changed:
        tests.add(THEME_TEST)
    steps = [("component tests", [node, "--test", *sorted(tests)])] if tests else []
    if any(run["component_kind"] == "affect" for run in runs):
        steps.append(("affect:check", [node, "scripts/affect-import.mjs", "--check"]))
    errors = []
    for name, argv in steps:
        step = _run_step(repo / DESIGN_ROOT, name, argv)
        if step["exit_code"]:
            errors.append(f"{name} failed:\n{step['output']}")
    return errors


def _component_author_errors(issue: int, run: dict, root: Path, call) -> list[str]:
    try:
        binding = thread_binding(call("thread", "show", run["thread_id"]), run["thread_id"])
    except Exception:
        return [f"Cannot verify bb identity of {run['thread_id']}"]
    errors = component_binding_errors(issue, run, binding)
    if os.path.normcase(binding["root"]) != os.path.normcase(os.path.realpath(root)):
        errors.append(f"{run['thread_id']} is bound to another worktree")
    return errors


def _select_component_runs(repo: Path, issue: int, task_ids: list[str]) -> tuple[list[dict], list[str]]:
    """Under the gate lock: drop earlier receipts of the requested active runs and pick one run per task."""
    from . import dispatch

    with dispatch._gate_lock(repo, issue):
        state = dispatch.load_gate_state(repo, issue)
        # Done, retired and invalid rows are history: a recheck must not touch their audit receipts.
        matching = [run for run in state["runs"] if is_component_row(run) and run.get("task") in task_ids
                    and run.get("status") == "active" and run.get("verdict") != "INVALID"]
        if any(run.pop("receipt", None) is not None for run in matching):
            dispatch.save_gate_state(repo, issue, state)
        errors = []
        if any(is_component_row(row) for row in state.get("pending", [])):
            errors.append("Unresolved component reservation")
        selected = []
        for task in task_ids:
            active = [run for run in matching if run.get("task") == task]
            if len(active) != 1:
                errors.append(f"Expected exactly one active component run for {task}, found {len(active)}")
                continue
            selected.extend(active)
            errors.extend(component_run_errors(issue, active[0]))
        threads = [run.get("thread_id") for run in state["runs"]]
        if any(not run.get("thread_id") or threads.count(run["thread_id"]) != 1 for run in selected):
            errors.append("Missing or repeated thread identity")
    return selected, errors


def _verify_component_wave(repo: Path, issue: int, task_ids: list[str], call, base: str) -> dict:
    from . import dispatch

    changed: list[str] = []

    def result(errors):
        return {"ok": not errors, "changed_files": changed, "errors": errors}

    try:
        changed = sorted(_uncommitted_files(repo))
        if not task_ids or len(set(task_ids)) != len(task_ids):
            return result(["Component wave needs distinct --tasks"])
        runs, errors = _select_component_runs(repo, issue, task_ids)
        if errors:
            return result(errors)
        for run in runs:
            errors.extend(_component_author_errors(issue, run, repo, call))
            if _git(repo, "merge-base", "--is-ancestor", run["baseline_sha"], _commit(repo, base)).returncode:
                errors.append(f"Recorded baseline of {run['task']} is not part of {base}")
        errors = errors or _component_wave_errors(repo, issue, runs, changed)
        if errors:
            return result(errors)
        snapshot = workspace_snapshot(repo, changed)
        errors = _component_tests(repo, runs, changed)
        if errors:
            return result(errors)
        with dispatch._gate_lock(repo, issue):
            state = dispatch.load_gate_state(repo, issue)
            current = [row for row in state["runs"] if row in runs]
            if len(current) != len(runs) or any(is_component_row(row) for row in state.get("pending", [])):
                return result(["Component runs changed during verification"])
            after = sorted(_uncommitted_files(repo))
            errors = _component_wave_errors(repo, issue, current, after)
            if after != changed or workspace_snapshot(repo, after) != snapshot:
                errors.append("Worktree changed during verification")
            if errors:
                return result(errors)
            for run in current:
                run["receipt"] = {
                    "thread_id": run["thread_id"], "scope_digest": run["scope_digest"],
                    "head_sha": run["dispatch_sha"], "files": changed, "snapshot": snapshot,
                }
            dispatch.save_gate_state(repo, issue, state)
        return result([])
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as exc:
        return result([f"Component wave verification failed: {exc}"])


def verify_wave(
    repo: Path,
    issue: int,
    *,
    task_ids: list[str] | None = None,
    component_only: bool = False,
    call=None,
    base: str = "origin/main",
) -> dict:
    """Check ownership before running anything from the wave."""
    if component_only:
        return _verify_component_wave(repo, issue, task_ids or [], call or bb_read, base)
    changed = _uncommitted_files(repo)
    cards, errors = task_scope(repo, issue, task_ids or [])
    if not cards and is_fast_track(repo, issue) and len(changed) > 3:
        errors.append("Fast Track permits at most three files")
    if cards:
        allowed = {f.replace("\\", "/") for card in cards for f in card["files"]}
        outside = sorted(set(changed) - allowed)
        if outside:
            errors.append(f"Files modified outside wave task cards: {', '.join(outside)}")
    if errors:
        return {"ok": False, "changed_files": changed, "errors": errors}

    parsed_py: list[str] = []
    for rel in changed:
        full = repo / rel
        if rel.endswith(".py") and full.is_file():
            try:
                ast.parse(full.read_text(encoding="utf8"), filename=rel)
                parsed_py.append(rel)
            except (OSError, SyntaxError) as exc:
                errors.append(f"Syntax/compile error in {rel}: {exc}")

    if not errors:
        errors.extend(_check_imports(repo, changed))
    if not errors:
        errors.extend(_targeted_tests(repo, cards, changed))
    if parsed_py and shutil.which("ruff"):
        step = _run_step(repo, "ruff", ["ruff", "check", "--isolated", *parsed_py])
        if step["exit_code"] != 0:
            errors.append(f"ruff failed:\n{step['output']}")
    return {"ok": not errors, "changed_files": changed, "errors": errors}


def cleanup_thread(thread_id: str, *, call=policy.command) -> dict:
    """Serialize retirements. On retry, read state again rather than replaying archived work."""
    from . import watchdog

    actions: list[str] = []
    errors: list[str] = []

    def response(*args):
        data = call(*args)
        if not isinstance(data, dict) or not data or data.get("ok", True) is not True:
            raise ValueError("Unconfirmed bb response")
        if data.get("threadId", thread_id) != thread_id:
            raise ValueError("Wrong thread")
        return data

    def info():
        row = response("thread", "show", thread_id)["thread"]
        if row["id"] != thread_id or "archivedAt" not in row:
            raise ValueError("Unknown thread state")
        return row

    def queue_ids():
        items = call("thread", "queue", "list", thread_id)
        if not isinstance(items, list):
            raise ValueError("Unknown queue response")
        return [item["id"] for item in items]

    def retries():
        items = response("provider-retry", "status", thread_id)["retries"]
        if not isinstance(items, list):
            raise ValueError("Unknown retry status")
        return items

    def confirm_idle():
        if retries() != [] or info()["status"] not in ("idle", "error"):
            raise ValueError("Retry or helper still active")

    stage = "lock"
    try:
        if not re.fullmatch(r"thr_[A-Za-z0-9_-]+", thread_id):
            raise ValueError("Invalid thread ID")
        folder = Path.home() / ".earsburning" / "cleanup-locks"
        folder.mkdir(parents=True, exist_ok=True)
        with watchdog._exclusive(folder / f"{thread_id}.lock"):
            stage = "inspect"
            archived = info()["archivedAt"] is not None
            if not archived:
                stage = "cancel-retry"
                if retries():
                    response("provider-retry", "cancel", thread_id)
                    if retries() != []:
                        raise ValueError(stage)
                    actions.append(stage)
                stage = "stop"
                response("thread", "stop", thread_id)
                confirm_idle()
                actions.append(stage)
                stage = "clear queue"
                for msg_id in queue_ids():
                    if not isinstance(msg_id, str) or not msg_id:
                        raise ValueError(stage)
                    response("thread", "queue", "delete", thread_id, msg_id)
                    actions.append(f"delete-queue:{msg_id}")
            stage = "verify idle with empty queue"
            confirm_idle()
            if queue_ids():
                raise ValueError(stage)
            if not archived:
                stage = "archive"
                result = response("thread", "archive", thread_id)
                if result.get("ok") is not True or result.get("threadId") != thread_id:
                    raise ValueError(stage)
                actions.append(stage)
            stage = "verify retirement"
            confirm_idle()
            if not info()["archivedAt"] or queue_ids():
                raise ValueError(stage)
    except Exception:
        errors.append(f"Could not {stage} for {thread_id}; cleanup incomplete.")
    return {"ok": not errors, "thread_id": thread_id, "actions": actions, "errors": errors}


def _latest_role_pass(runs: list[dict], roles: tuple[str, ...], call=policy.command) -> dict | None:
    for run in reversed(runs):
        if run.get("role") not in roles:
            continue
        tid = run.get("thread_id")
        if (not isinstance(tid, str) or not tid or not isinstance(run.get("model"), str)
                or not run["model"] or run.get("verdict") not in (None, "PASS", "PASS WITH NOTES")):
            return None
        try:
            text = _extract_bb_output(call("thread", "output", tid))
        except Exception:
            return None
        verdicts = re.findall(r"^[ \t]*VERDICT:[ \t]*(.*)$", text, re.MULTILINE)
        allowed = ("PASS",) if run["role"] == "qa" else ("PASS", "PASS WITH NOTES")
        if len(verdicts) != 1 or verdicts[0].strip() not in allowed:
            return None
        if run["role"] in ("qa", "final-review") and run.get("sha"):
            label = "Verified" if run["role"] == "qa" else "Reviewed"
            reported = re.findall(rf"^[ \t]*{label} SHA:[ \t]*(.*)$", text, re.MULTILINE)
            if len(reported) != 1 or reported[0].strip() != run["sha"]:
                return None
        return {**run, "verdict": verdicts[0].strip()}
    return None


def _load_gate_runs(repo: Path, issue: int) -> list[dict]:
    from . import dispatch

    try:
        data = dispatch.load_gate_state(repo, issue)
        if data.get("pending"):
            raise ValueError("Unresolved role dispatch")
        runs = data["runs"]
        if any(not isinstance(r, dict) or r.get("role") not in dispatch.ROLE_MAP for r in runs):
            raise ValueError("Unknown gate run")
        return runs
    except (OSError, ValueError, TypeError, AttributeError):
        return []


def _check_thread(run, issue, call):
    """The text alone cannot establish the role, provider or the model used."""
    try:
        raw = call("thread", "show", run["thread_id"])
        thread = raw["thread"]
        expected = f"#{issue} {run['role']}"
        return (raw.get("ok", True) is True and thread["id"] == run["thread_id"]
                and thread["status"] == "idle" and thread["archivedAt"] is None
                and thread["title"].split()[:2] == expected.split()
                and thread["providerId"] == run["provider"]
                and raw["executionOptions"]["model"] == run["model"]
                and (not os.environ.get("BB_PROJECT_ID") or thread["projectId"] == os.environ["BB_PROJECT_ID"]))
    except Exception:
        return False


def _check_author(run, issue, call):
    """A finished or retired author still has to be the model the ledger claims."""
    try:
        raw = call("thread", "show", run["thread_id"])
        thread = raw["thread"]
        return (raw.get("ok", True) is True and thread["id"] == run["thread_id"]
                and thread["title"].split()[:2] == f"#{issue} {run['role']}".split()
                and thread["providerId"] == run["provider"]
                and raw["executionOptions"]["model"] == run["model"]
                and (not os.environ.get("BB_PROJECT_ID") or thread["projectId"] == os.environ["BB_PROJECT_ID"]))
    except Exception:
        return False


def _validate_ledger(runs, errors):
    seen = set()
    for run in runs:
        tid = run.get("thread_id")
        if not isinstance(tid, str) or not tid or tid in seen:
            errors.append("Missing or repeated thread identity")
        else:
            seen.add(tid)
        if not all(isinstance(run.get(k), str) and run[k].strip() for k in ("model", "provider")):
            errors.append(f"Missing role metadata for {run['role']}")
        if not re.fullmatch(r"[0-9a-f]{40}", str(run.get("sha", ""))):
            errors.append(f"{run['role']} entry is missing a verified SHA")


def _check_plan_pass(repo, issue, runs, call, errors):
    from . import dispatch

    folder = repo / "docs/specs/features" / f"issue-{issue}"
    # Direct implementation has neither planning artifacts nor managed Dev runs.
    has_plan_inputs = any((folder / name).exists() for name in ("spec.md", "plan.md", "tasks.md"))
    if not has_plan_inputs and not any(r["role"] in ("dev", "dev-critical", "pm", "plan-review",
                                                      "plan-review-complex") for r in runs):
        return
    if is_fast_track(repo, issue):
        return
    _, card_errors = task_scope(repo, issue, [])
    errors.extend(card_errors)
    plan = _latest_role_pass(runs, ("plan-review", "plan-review-complex"), call=call)
    digest = dispatch.planning_digest(repo, issue)
    if (not digest or not plan or plan.get("planning_hash") != digest or not _check_thread(plan, issue, call)):
        errors.append("Missing current verified plan-review PASS")
    elif any(plan["model"] in dispatch._run_models(r) for r in runs if r["role"] == "pm"):
        errors.append("Plan review model matches PM model")


def _audit_components(repo, issue, call):
    """Component history needs settled ownership, a receipt per completed run and a known author."""
    from . import dispatch

    if not component_history(repo, issue):
        return []
    try:
        state = dispatch.load_gate_state(repo, issue)
        rows = [run for run in state["runs"] if is_component_row(run)]
        pending = [row for row in state.get("pending", []) if is_component_row(row)]
    except (OSError, ValueError, TypeError, AttributeError):
        return ["Cannot read component gate state"]
    errors = ["Unresolved component reservation"] if pending else []
    for run in rows:
        label = f"component run {run.get('thread_id')}"
        shape = component_run_errors(issue, run)
        status = run.get("status")
        if shape:
            errors.extend(f"{label}: {error}" for error in shape)
        elif status == "done":
            if run.get("verdict") != "DONE":
                errors.append(f"{label} has no DONE verdict")
            errors.extend(receipt_errors(repo, issue, run, current=False))
            if _git(repo, "merge-base", "--is-ancestor", run["dispatch_sha"], "HEAD").returncode:
                errors.append(f"{label} was verified on a revision outside HEAD history")
        elif status != "retired":
            errors.append(f"{label} is not complete (status {status})")
    return errors


def _audit_verdicts(repo, issue, head, runs, call):
    from . import dispatch

    errors = []
    authors = [r for r in runs if r["role"] in ("dev", "dev-critical")]
    seen_design_authors: set[str] = set()
    last_design_author_idx = -1
    last_critic_idx = -1
    for idx, run in enumerate(runs):
        role = run["role"]
        if role in ("dev", "dev-critical", "pm", "designer", "designer-senior") and not _check_author(run, issue, call):
            errors.append(f"Cannot verify {role} author thread metadata")
        if role in ("designer", "designer-senior"):
            seen_design_authors.update(dispatch._run_models(run))
            last_design_author_idx = idx
        elif role == "design-critic":
            last_critic_idx = idx
            if not _check_author(run, issue, call):
                errors.append("Cannot verify design-critic thread metadata")
            if run.get("model") in seen_design_authors:
                errors.append(f"design-critic model '{run['model']}' matches a Designer author model")
    if last_critic_idx != -1 and last_design_author_idx > last_critic_idx:
        errors.append("Designer ran after the latest design-critic; run a fresh design-critic on a distinct model")
    deltas = []
    for label in ("qa", "final-review"):
        entry = _latest_role_pass(runs, (label,), call=call)
        if not entry:
            errors.append(f"Missing verified {label} PASS in .runtime/gates/issue-{issue}.json")
            continue
        # The same exclusion as dispatch: requested and observed models, retired runs included.
        if any(entry["model"] in dispatch._run_models(r) for r in authors):
            errors.append(f"{label} model '{entry['model']}' matches a Dev author model")
        if not _check_thread(entry, issue, call):
            errors.append(f"Cannot verify {label} thread metadata")
        sha = entry.get("sha", "")
        if not re.fullmatch("[0-9a-f]{40}", str(sha)) or _git(repo, "merge-base", "--is-ancestor", sha, head).returncode:
            errors.append(f"{label} is missing a verified SHA in HEAD history")
            continue
        delta = "HEAD" if sha == head else classify_delta(repo, sha, head)["delta_class"]
        deltas.append(delta)
        if delta not in ("D0", "D1", "HEAD"):
            errors.append(f"{label} passed on stale SHA {sha[:7]} (D2 change to {head[:7]})")
    if "D1" in deltas and "HEAD" not in deltas:
        errors.append("Across a D1 change at least one role must verify HEAD")
    return errors


def audit_run(repo: Path, issue: int, *, call=policy.command, base: str = "origin/main") -> dict:
    """Confirm planning, evidence and an unchanged HEAD before allowing integration."""
    errors = check_test_quality(repo, base=base) + validate_planning(repo, issue)
    head = _git(repo, "rev-parse", "HEAD").stdout.strip()
    if not re.fullmatch("[0-9a-f]{40}", head):
        errors.append("Cannot resolve HEAD commit SHA.")
    runs = _load_gate_runs(repo, issue)
    _validate_ledger(runs, errors)
    if not errors:
        _check_plan_pass(repo, issue, runs, call, errors)
    errors.extend(_audit_components(repo, issue, call))
    errors.extend(_audit_verdicts(repo, issue, head, runs, call))
    if _uncommitted_files(repo):
        errors.append("Worktree has uncommitted changes.")
    if head != _git(repo, "rev-parse", "HEAD").stdout.strip() or runs != _load_gate_runs(repo, issue):
        errors.append("HEAD or review records changed during audit")
    return {"ok": not errors, "head_sha": head, "errors": errors}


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

    wave = sub.add_parser("verify-wave", help="Verify Dev wave scope, imports, targeted tests and lint")
    wave.add_argument("--issue", type=int, required=True)
    wave.add_argument("--tasks", default="")
    wave.add_argument("--component-only", action="store_true")
    wave.add_argument("--base", default="origin/main")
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
        if item.get("skipped"):
            status = f"SKIP ({item.get('output') or 'skipped'})"
        elif item["exit_code"] == 0:
            status = "PASS"
        else:
            status = f"FAIL ({item['exit_code']})"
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
            verify_wave(root, args.issue, task_ids=task_ids or None,
                        component_only=args.component_only, base=args.base),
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
