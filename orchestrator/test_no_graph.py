"""Guard against reintroducing the removed deterministic graph and legacy QA skills."""
from pathlib import Path
import re
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]

REMOVED_FILES = (
    "orchestrator/backend.py",
    "orchestrator/bb.py",
    "orchestrator/delivery.py",
    "orchestrator/graph.py",
    "orchestrator/phone.py",
    "orchestrator/preflight.py",
    "orchestrator/project_map.py",
    "orchestrator/proof.py",
    "orchestrator/reasons.py",
    "orchestrator/recovery.py",
    "orchestrator/sdd.py",
    "orchestrator/tasks.py",
    "docs/agents/GRAPH.md",
    "docs/agents/offline-trace.json",
    "docs/agents/BACKEND.md",
    "docs/agents/DELIVERY.md",
    "docs/agents/FINOPS.md",
)

REMOVED_DIRS = (
    ".agents/skills/eb-groom-issue",
    ".agents/skills/eb-qa-evidence",
    ".claude/skills/eb-groom-issue",
    ".claude/skills/eb-qa-evidence",
)

PATTERNS = (
    re.compile(r"orchestrator (proof|start|resume|trace|retire|recover|alert|phone)"),
    re.compile(r"-m orchestrator (start|resume|trace|retire|recover|alert|proof|phone)"),
    re.compile(r"GRAPH\.md"),
    re.compile(r"offline-trace"),
    re.compile(r"BACKEND\.md"),
    re.compile(r"DELIVERY\.md"),
    re.compile(r"FINOPS\.md"),
    re.compile(
        r"orchestrator/(graph|phone|backend|delivery|proof|bb|preflight|tasks|sdd|recovery|reasons|project_map)\.py"
    ),
    re.compile(r"eb-groom-issue"),
    re.compile(r"eb-qa-evidence"),
    re.compile(r"legacy (Python )?graph"),
)

ALLOWED_EXACT = frozenset({
    "CHANGELOG.md",
    "docs/adr/0001-managed-graph.md",
    "docs/adr/0002-markdown-orchestrator.md",
    "docs/adr/0012-designer-and-blind-design-critic.md",
    "docs/adr/0015-remove-deterministic-graph.md",
    "docs/agents/HISTORY.md",
    "docs/agents/bootstrap-review.md",
    "docs/product/eng-review.md",
    "orchestrator/test_no_graph.py",
})

ALLOWED_PREFIXES = ("docs/specs/features/",)

COMMIT_URL_RE = re.compile(
    r"https://github\.com/dystrophyless/earsburning/commit/([0-9a-f]{40})\b"
)

HISTORICAL_ARTIFACTS = (
    "orchestrator/graph.py",
    "orchestrator/phone.py",
    "orchestrator/proof.py",
    "docs/agents/offline-trace.json",
)


def _git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-c", f"safe.directory={ROOT.as_posix()}", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )


def _tracked_files() -> list[str]:
    proc = _git("ls-files")
    if proc.returncode == 0:
        return [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    raise RuntimeError(f"git ls-files failed: {proc.stderr.strip()}")


def _allowed(rel: str) -> bool:
    return rel in ALLOWED_EXACT or rel.startswith(ALLOWED_PREFIXES)


class NoGraphGuardTests(unittest.TestCase):
    def test_removed_files_and_skills_are_absent(self):
        for rel in REMOVED_FILES:
            self.assertFalse((ROOT / rel).exists(), f"Removed file still exists: {rel}")
        for rel in REMOVED_DIRS:
            self.assertFalse((ROOT / rel).exists(), f"Removed skill dir still exists: {rel}")

    def test_no_incident_code_in_orchestrator_modules(self):
        for path in sorted((ROOT / "orchestrator").glob("*.py")):
            if path.name.startswith("test_"):
                continue
            text = path.read_text(encoding="utf8")
            self.assertNotIn("incident", text.lower(), f"Incident reference in {path.name}")

    def test_no_stale_graph_references_in_tracked_files(self):
        hits = []
        for rel in _tracked_files():
            if _allowed(rel):
                continue
            path = ROOT / rel
            if not path.is_file():
                continue
            try:
                text = path.read_text(encoding="utf8")
            except UnicodeDecodeError:
                continue
            for pattern in PATTERNS:
                match = pattern.search(text)
                if match:
                    hits.append(f"{rel}: {match.group(0)}")
        self.assertEqual(hits, [], "Found stale graph/legacy references:\n" + "\n".join(hits))

    def test_history_and_adrs_record_consistent_last_graph_commit(self):
        history = (ROOT / "docs/agents/HISTORY.md").read_text(encoding="utf8")
        adr1 = (ROOT / "docs/adr/0001-managed-graph.md").read_text(encoding="utf8")
        adr15 = (ROOT / "docs/adr/0015-remove-deterministic-graph.md").read_text(encoding="utf8")

        self.assertIn("Superseded by ADR 0015", adr1)
        self.assertNotIn("<LAST_GRAPH_COMMIT>", history)
        self.assertNotIn("<LAST_GRAPH_COMMIT>", adr15)

        history_match = COMMIT_URL_RE.search(history)
        adr15_match = COMMIT_URL_RE.search(adr15)
        self.assertIsNotNone(history_match, "HISTORY.md must link to the full 40-char commit SHA")
        self.assertIsNotNone(adr15_match, "ADR 0015 must link to the full 40-char commit SHA")
        sha = history_match.group(1)
        self.assertEqual(adr15_match.group(1), sha, "HISTORY.md and ADR 0015 SHAs must match")

        if _git("cat-file", "-e", f"{sha}^{{commit}}").returncode == 0:
            for artifact in HISTORICAL_ARTIFACTS:
                check = _git("cat-file", "-e", f"{sha}:{artifact}")
                self.assertEqual(
                    check.returncode,
                    0,
                    f"Recorded commit {sha} does not contain {artifact}",
                )


if __name__ == "__main__":
    unittest.main()
