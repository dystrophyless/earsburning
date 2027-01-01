"""Tests for parallel-feature orchestration rules, modular docs and link integrity."""
from __future__ import annotations

from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import unittest

from orchestrator import test_watchdog

ROOT = Path(__file__).resolve().parents[1]

PROCESS_MD = ROOT / "docs" / "agents" / "PROCESS.md"
PARALLEL_MD = ROOT / "docs" / "agents" / "PARALLEL.md"
DESIGN_MD = ROOT / "docs" / "agents" / "DESIGN.md"
VERIFICATION_MD = ROOT / "docs" / "agents" / "VERIFICATION.md"
PHONE_MD = ROOT / "docs" / "agents" / "PHONE.md"
AGENTS_MD = ROOT / "AGENTS.md"
BB_AGENTS_MD = ROOT / ".bb" / "AGENTS.md"
SKILL_MD = ROOT / ".bb" / "skills" / "eb-workflow" / "SKILL.md"
BB_MD = ROOT / "docs" / "agents" / "BB.md"
WATCHDOG_MD = ROOT / "docs" / "agents" / "WATCHDOG.md"

FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$")
LINK_RE = re.compile(r"(?<!!)\[[^\]]+\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
INLINE_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")


def _collapse_ws(text: str) -> str:
    return " ".join(text.split())


def _section(text: str, heading: str, next_heading: str) -> str:
    start = text.index(heading)
    end = text.index(next_heading, start)
    return text[start:end]


def _strip_fenced_code(text: str) -> list[str]:
    lines: list[str] = []
    fence_char = ""
    fence_len = 0
    for line in text.splitlines():
        match = FENCE_RE.match(line)
        if match:
            token = match.group(1)
            if not fence_char:
                fence_char = token[0]
                fence_len = len(token)
                continue
            if token[0] == fence_char and len(token) >= fence_len and line.strip() == token:
                fence_char = ""
                fence_len = 0
                continue
        if not fence_char:
            lines.append(line)
    return lines


def _strip_inline_code(line: str) -> str:
    """Replace CommonMark inline code spans left-to-right with 'X'."""
    out: list[str] = []
    i = 0
    n = len(line)
    while i < n:
        if line[i] != "`":
            out.append(line[i])
            i += 1
            continue
        j = i
        while j < n and line[j] == "`":
            j += 1
        tick_len = j - i
        k = j
        found = -1
        while k < n:
            if line[k] == "`":
                m = k
                while m < n and line[m] == "`":
                    m += 1
                if m - k == tick_len:
                    found = m
                    break
                k = m
            else:
                k += 1
        if found != -1:
            out.append("X")
            i = found
        else:
            out.append(line[i:j])
            i = j
    return "".join(out)


def _find_broken_links(sources: list[Path], root: Path) -> list[str]:
    anchor_cache: dict[Path, set[str]] = {}
    broken: list[str] = []
    for source in sources:
        for line in _strip_fenced_code(source.read_text(encoding="utf8")):
            scrubbed = _strip_inline_code(line)
            for target in LINK_RE.findall(scrubbed):
                if target.startswith(("http://", "https://", "mailto:")):
                    continue
                rel_part, _, anchor = target.partition("#")
                resolved = source if not rel_part else (source.parent / rel_part).resolve()
                label = source.relative_to(root).as_posix()
                if not resolved.exists():
                    broken.append(f"{label} -> {target} (missing target)")
                    continue
                if anchor and resolved.is_file() and resolved.suffix.lower() == ".md":
                    anchors = anchor_cache.setdefault(resolved, _heading_anchors(resolved))
                    if anchor not in anchors:
                        broken.append(f"{label} -> {target} (missing anchor #{anchor})")
    return broken


def _github_slug(heading: str) -> str:
    plain = INLINE_LINK_RE.sub(r"\1", heading)
    plain = plain.replace("`", "").strip().lower()
    out: list[str] = []
    for ch in plain:
        if ch.isalnum() or ch in ("-", "_"):
            out.append(ch)
        elif ch == " ":
            out.append("-")
    return "".join(out)


def _heading_anchors(path: Path) -> set[str]:
    counts: dict[str, int] = {}
    anchors: set[str] = set()
    for line in _strip_fenced_code(path.read_text(encoding="utf8")):
        match = HEADING_RE.match(line)
        if not match:
            continue
        base = _github_slug(match.group(1))
        idx = counts.get(base, 0)
        counts[base] = idx + 1
        anchors.add(base if idx == 0 else f"{base}-{idx}")
    return anchors


class ParallelRulesTests(unittest.TestCase):
    def test_parallel_features_rules_and_references(self):
        process = PROCESS_MD.read_text(encoding="utf8")
        parallel = PARALLEL_MD.read_text(encoding="utf8")

        for needle in (
            "--parent-notifications stuck",
            "--level muted",
            "STATUS <slug> issue=<N|none> state=",
            "Owner:",
            "Coordination:",
            "Next:",
            "waiting:<order|slug|#N>",
            "ORDER <slug>",
            "OWNER ANSWER",
            ".runtime/features/",
            "open questions",
            "waiting:order",
            "queued",
            "working",
            "blocking question dialog",
            "needs-owner",
            "cannot-continue",
            "1 heavy feature",
            "2 Gemini Dev",
            "1 Sonnet Dev",
            "1 Opus QA",
            "one fresh feature orchestrator per substantial feature",
        ):
            self.assertIn(needle, parallel, f"PARALLEL.md missing {needle!r}")

        process_parallel = _section(process, "## Parallel features", "## Phone requests")
        self.assertIn("PARALLEL.md", process_parallel)
        self.assertIn("<=1` heavy feature", process_parallel)
        self.assertIn("one fresh feature orchestrator per substantial feature", process_parallel)

        starting_a_role = _section(
            process, "### Starting a role", "### Recovery, marking and supersession"
        )
        self.assertNotIn("bb thread wait", starting_a_role)

        recovery = _section(
            process, "### Recovery, marking and supersession", "## Lifecycle"
        )
        self.assertIn("Feature orchestrators", recovery)
        self.assertNotIn("Background orchestrators", recovery)

        bb_agents = BB_AGENTS_MD.read_text(encoding="utf8")
        self.assertIn("Parallel features", bb_agents)
        self.assertIn("feature orchestrator", bb_agents)

        skill = SKILL_MD.read_text(encoding="utf8")
        self.assertIn("Parallel features", skill)
        self.assertIn("feature orchestrator", skill)
        self.assertNotIn("bb thread wait", skill)

        agents = _collapse_ws(AGENTS_MD.read_text(encoding="utf8"))
        self.assertIn("receiving chat", agents)
        self.assertIn("feature orchestrator", agents)
        self.assertIn("role threads", agents)
        self.assertIn("#parallel-features", agents)

        bb_doc = _collapse_ws(BB_MD.read_text(encoding="utf8"))
        self.assertIn("Feature orchestrators", bb_doc)
        self.assertNotIn("Background orchestrators", bb_doc)

        watchdog_doc = _collapse_ws(WATCHDOG_MD.read_text(encoding="utf8"))
        self.assertIn("feature orchestrators", watchdog_doc)
        self.assertNotIn("background orchestrators", watchdog_doc)
        self.assertIn("feature list", watchdog_doc)
        self.assertIn(".runtime/features/", watchdog_doc)
        self.assertIn("retry cleanup did not finish", watchdog_doc)

    def test_modular_process_budgets_sequential_qa_and_metrics(self):
        process_text = PROCESS_MD.read_text(encoding="utf8")
        self.assertLessEqual(
            len(process_text.splitlines()),
            250,
            "docs/agents/PROCESS.md must stay a concise core (<=250 lines)",
        )
        for module in ("PARALLEL.md", "DESIGN.md", "VERIFICATION.md"):
            self.assertIn(module, process_text)
            self.assertTrue((ROOT / "docs" / "agents" / module).is_file())

        skill_bytes = len(SKILL_MD.read_bytes())
        self.assertLessEqual(
            skill_bytes,
            5120,
            f"SKILL.md must stay <=5 KB (5120 bytes), got {skill_bytes}",
        )

        verification_text = VERIFICATION_MD.read_text(encoding="utf8")
        design_text = DESIGN_MD.read_text(encoding="utf8")
        phone_text = PHONE_MD.read_text(encoding="utf8")
        self.assertIn("COMPONENT REQUEST", design_text)
        self.assertIn("needs no owner approval", design_text)
        self.assertIn("Design Critic inputs", design_text)
        design_ws = _collapse_ws(design_text)
        for needle in (
            "python -B -m orchestrator dispatch dev --issue N --component-only --component-kind <affect|custom> --component <slug> --task <slug> --files <paths>",
            "python -B -m orchestrator gate verify-wave --issue N --component-only --tasks <slug>",
            "python -B -m orchestrator dispatch record --issue N --thread <tid> --verdict DONE",
            "ready registered bb environment",
            "bb environment list",
            "bb environment show",
            "bb thread show <BB_THREAD_ID> --json",
            "BB_DATA_DIR/host-id",
            "active` ledger row",
            "RegistrySpecimen",
            "function Components",
            "affect/registry.lock.json",
            'immediately before `"badge"`',
            "tests/affect-port.test.mjs",
            "tests/affect-transform.test.mjs",
            "updated.items.at(-1).upstreamSha256",
            "completion receipt",
            "npm test",
            "npm run build",
            "npm run verify",
            "npm run affect:check",
            "npm run build && python verify_affect.py",
            "git stash apply --index <object-id>",
            "retain the stash and pause",
            "outside the local authorization boundary",
            "blocks Fast Track reclassification",
        ):
            self.assertIn(needle, design_ws, f"DESIGN.md missing {needle!r}")
        for needle in (
            "dispatch dev|dev-critical --component-only",
            "gate verify-wave --component-only",
            "dispatch record --verdict DONE",
            "DESIGN.md#component-requests-during-design",
        ):
            self.assertIn(needle, process_text, f"PROCESS.md missing {needle!r}")
        self.assertIn("Metrics: rounds=QA:", process_text)
        self.assertIn("Metrics: rounds=QA:", verification_text)
        self.assertIn("80 characters", process_text)
        self.assertIn("180", process_text)
        self.assertIn("archiving a thread also archives its children", process_text)
        for needle in (
            "repeat the reported wording exactly",
            '"multiSelect":bool',
            "bridge report message",
            "--outcome finished|stopped|not-live",
            '"should I"',
            "never causes a computer chat to be refused, stopped or archived",
        ):
            self.assertIn(needle, phone_text, f"PHONE.md missing preserved rule {needle!r}")

        for path in (PROCESS_MD, VERIFICATION_MD, AGENTS_MD, SKILL_MD):
            collapsed = _collapse_ws(path.read_text(encoding="utf8")).casefold()
            self.assertIn("only after qa passes", collapsed, f"{path.relative_to(ROOT)} missing sequential QA -> Final Review")
            self.assertIn("blocking role first", collapsed, f"{path.relative_to(ROOT)} missing round 2+ blocking-role-first rule")
            self.assertNotIn("round 1 runs both in parallel", collapsed, f"{path.relative_to(ROOT)} still mentions parallel round 1")
            self.assertNotIn("round 1 in parallel", collapsed, f"{path.relative_to(ROOT)} still mentions parallel round 1")

    def test_relative_markdown_links_and_anchors(self):
        sources = sorted((ROOT / "docs" / "agents").glob("*.md"))
        sources.extend(sorted((ROOT / "docs" / "agents" / "team").glob("*.md")))
        sources.extend([AGENTS_MD, BB_AGENTS_MD, SKILL_MD, ROOT / "docs" / "specs" / "README.md"])
        broken = _find_broken_links(sources, ROOT)
        self.assertEqual(broken, [], "Broken Markdown links/anchors:\n" + "\n".join(broken))

    def test_link_checker_catches_broken_links_between_inline_code_spans(self):
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "target.md"
            target.write_text("# Valid Heading\n", encoding="utf8")
            doc = root / "doc.md"
            doc.write_text(
                "\n".join([
                    "See `code` and [broken target](missing.md) and `more`.",
                    "See `code` and [broken anchor](target.md#missing-anchor) and `more`.",
                    "See `` `nested` `` and [`backticked`](missing2.md) and `end`.",
                    "Example `[ignored](nonexistent.md)` inside inline code.",
                    "Valid `a` and [ok](target.md#valid-heading) and `b`.",
                ]) + "\n",
                encoding="utf8",
            )
            broken = _find_broken_links([doc], root)
        self.assertEqual(
            broken,
            [
                "doc.md -> missing.md (missing target)",
                "doc.md -> target.md#missing-anchor (missing anchor #missing-anchor)",
                "doc.md -> missing2.md (missing target)",
            ],
        )


class ParallelWatchdogTests(test_watchdog.Base):
    def test_child_thread_check_exits_four(self):
        self.mark(issue=383)
        self.bb.add("thr_feature", parentThreadId="thr_main")
        self.assertEqual(self.run_cli("check", thread="thr_feature"), 4)

    def test_record_with_two_issues_stays_open_after_done_issue(self):
        self.mark(issue=383)
        self.assertEqual(self.run_cli("mark", "--issue", "384"), 0)
        self.assertEqual(sorted(self.record()["issues"]), [383, 384])

        self.assertEqual(self.run_cli("done", "--issue", "383"), 0)
        record = self.record()
        self.assertFalse(record["closed"])
        self.assertEqual(record["issues"], [384])

        self.assertEqual(self.run_cli("done", "--issue", "384"), 0)
        record = self.record()
        self.assertFalse(record["closed"])
        self.assertEqual(record["issues"], [])

        self.assertEqual(self.run_cli("done"), 0)
        self.assertTrue(self.record()["closed"])


class ComponentStashTests(unittest.TestCase):
    @staticmethod
    def _git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *args],
            cwd=cwd,
            text=True,
            capture_output=True,
            check=check,
        )

    def test_stash_object_id_restores_across_linked_worktrees_and_survives_conflict(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            main_wt = root / "main"
            other_wt = root / "other"
            main_wt.mkdir()

            self._git(main_wt, "init", "-b", "main")
            self._git(main_wt, "config", "user.email", "test@example.com")
            self._git(main_wt, "config", "user.name", "Test User")
            design_file = main_wt / "design.tsx"
            design_file.write_text("export const View = () => 'base';\n", encoding="utf8")
            self._git(main_wt, "add", "design.tsx")
            self._git(main_wt, "commit", "-m", "Initial commit")
            self._git(main_wt, "worktree", "add", "-b", "other", str(other_wt), "main")

            # Designer pauses with WIP in main_wt; stash only that path and record exact object ID.
            design_file.write_text("export const View = () => 'designer-wip';\n", encoding="utf8")
            self._git(main_wt, "stash", "push", "-u", "-m", "issue-51-design-wip", "--", "design.tsx")
            stash_oid = self._git(main_wt, "rev-parse", "stash@{0}").stdout.strip()

            # A newer stash from another linked worktree shifts stash@{0}.
            other_file = other_wt / "design.tsx"
            other_file.write_text("export const View = () => 'other-worktree';\n", encoding="utf8")
            self._git(other_wt, "stash", "push", "-u", "-m", "other-wip", "--", "design.tsx")
            self.assertNotEqual(self._git(main_wt, "rev-parse", "stash@{0}").stdout.strip(), stash_oid)

            # Applying the recorded object ID restores the exact Designer WIP, not the newer stash.
            self._git(main_wt, "stash", "apply", "--index", stash_oid)
            self.assertEqual(
                design_file.read_text(encoding="utf8"),
                "export const View = () => 'designer-wip';\n",
            )

            # A restore conflict fails while keeping the saved stash entry intact.
            self._git(main_wt, "checkout", "--", "design.tsx")
            design_file.write_text("export const View = () => 'component-commit';\n", encoding="utf8")
            self._git(main_wt, "add", "design.tsx")
            self._git(main_wt, "commit", "-m", "Land component change")

            conflict = self._git(main_wt, "stash", "apply", "--index", stash_oid, check=False)
            self.assertNotEqual(conflict.returncode, 0)
            self._git(main_wt, "cat-file", "-e", stash_oid)
            stash_oids = [
                self._git(main_wt, "rev-parse", ref).stdout.strip()
                for ref in self._git(main_wt, "stash", "list", "--format=%gd").stdout.splitlines()
                if ref
            ]
            self.assertIn(stash_oid, stash_oids)


if __name__ == "__main__":
    unittest.main()
