"""Behavioral tests for orchestrator.gates against real temporary Git repositories."""
from __future__ import annotations

import contextlib
import ctypes
import io
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest import mock

from orchestrator import gates


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def _init_repo(root: Path) -> str:
    _git(root, "init", "-b", "main")
    _git(root, "config", "user.name", "Test User")
    _git(root, "config", "user.email", "test@example.com")
    (root / "docs").mkdir(parents=True, exist_ok=True)
    (root / "docs" / "HANDOFF.md").write_text("# Handoff\nrow1\n", encoding="utf8")
    (root / "app_mod.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf8")
    (root / "test_app.py").write_text(
        "import unittest\n\nclass AppTest(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(1 + 1, 2)\n",
        encoding="utf8",
    )
    _git(root, "add", ".")
    _git(root, "commit", "-m", "Initial commit")
    return _git(root, "rev-parse", "HEAD")


def _commit(repo: Path, message: str) -> str:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


class DeltaClassifierTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        self.base = _init_repo(self.repo)

    def tearDown(self):
        self.tmp.cleanup()

    def test_d0_for_handoff_and_ast_identical_formatting(self):
        (self.repo / "docs" / "HANDOFF.md").write_text("# Handoff\nrow1\nrow2\n", encoding="utf8")
        (self.repo / "app_mod.py").write_text(
            "# comment only\ndef add(a,  b):\n    return (a + b)\n", encoding="utf8"
        )
        head = _commit(self.repo, "Format and update handoff")
        result = gates.classify_delta(self.repo, self.base, head)
        self.assertEqual(result["delta_class"], "D0")

    def test_d1_for_small_prod_fix_and_test_only_change(self):
        (self.repo / "test_app.py").write_text(
            "import unittest\n\nclass AppTest(unittest.TestCase):\n"
            "    def test_add(self):\n        self.assertEqual(2 + 2, 4)\n",
            encoding="utf8",
        )
        head1 = _commit(self.repo, "Adjust test literal")
        self.assertEqual(gates.classify_delta(self.repo, self.base, head1)["delta_class"], "D1")

        (self.repo / "app_mod.py").write_text("def add(a, b):\n    return a + b + 0\n", encoding="utf8")
        head2 = _commit(self.repo, "Small prod fix")
        self.assertEqual(gates.classify_delta(self.repo, self.base, head2)["delta_class"], "D1")

    def test_d2_for_sensitive_path_or_deleted_test_or_many_files(self):
        (self.repo / ".github" / "workflows").mkdir(parents=True)
        (self.repo / ".github" / "workflows" / "ci.yml").write_text("name: ci\n", encoding="utf8")
        head_ci = _commit(self.repo, "Touch CI")
        self.assertEqual(gates.classify_delta(self.repo, self.base, head_ci)["delta_class"], "D2")

        _git(self.repo, "reset", "--hard", self.base)
        (self.repo / "test_app.py").write_text(
            "import unittest\n\nclass AppTest(unittest.TestCase):\n    pass\n", encoding="utf8"
        )
        head_del = _commit(self.repo, "Delete test method")
        res_del = gates.classify_delta(self.repo, self.base, head_del)
        self.assertEqual(res_del["delta_class"], "D2")
        self.assertTrue(any("deleted" in r for r in res_del["reasons"]))

        _git(self.repo, "reset", "--hard", self.base)
        for idx in range(4):
            (self.repo / f"mod_{idx}.py").write_text(f"X = {idx}\n", encoding="utf8")
        head_many = _commit(self.repo, "Touch 4 prod files")
        self.assertEqual(gates.classify_delta(self.repo, self.base, head_many)["delta_class"], "D2")

        # Invalid SHA must fail closed as D2 with an error (never D0), and CLI exits 1.
        bad = gates.classify_delta(self.repo, "deadbeef" * 5, "HEAD")
        self.assertEqual(bad["delta_class"], "D2")
        self.assertIn("error", bad)
        out_bad = io.StringIO()
        with contextlib.redirect_stdout(out_bad):
            self.assertEqual(gates.main(["delta", "deadbeef" * 5, "HEAD"], repo=self.repo), 1)

        # Merge commit touching production files between passed_sha and head_sha -> D2.
        _git(self.repo, "reset", "--hard", self.base)
        _git(self.repo, "checkout", "-b", "side")
        (self.repo / "side_mod.py").write_text("S = 1\n", encoding="utf8")
        _commit(self.repo, "Side prod commit")
        _git(self.repo, "checkout", "main")
        (self.repo / "app_mod.py").write_text("def add(a, b):\n    return a + b + 1\n", encoding="utf8")
        passed_main = _commit(self.repo, "Main prod commit")
        _git(self.repo, "merge", "--no-ff", "side", "-m", "Merge side")
        merged_head = _git(self.repo, "rev-parse", "HEAD")
        self.assertEqual(gates.classify_delta(self.repo, passed_main, merged_head)["delta_class"], "D2")
        self.assertIsNone(gates.SAFE_REF_RE.fullmatch("--leading-dash"))

        # Deleting a non-Python test line and deleting one duplicate-named Python method in a second class -> D2.
        _git(self.repo, "reset", "--hard", self.base)
        (self.repo / "foo.test.mjs").write_text("test('a', () => {});\ntest('b', () => {});\n", encoding="utf8")
        (self.repo / "test_dup.py").write_text(
            "class A:\n    def test_x(self):\n        pass\nclass B:\n    def test_x(self):\n        pass\n",
            encoding="utf8",
        )
        mid = _commit(self.repo, "Add JS and dual-class Python tests")
        (self.repo / "foo.test.mjs").write_text("test('a', () => {});\n", encoding="utf8")
        head_js = _commit(self.repo, "Delete JS test line")
        self.assertEqual(gates.classify_delta(self.repo, mid, head_js)["delta_class"], "D2")

        _git(self.repo, "reset", "--hard", mid)
        (self.repo / "test_dup.py").write_text("class A:\n    def test_x(self):\n        pass\n", encoding="utf8")
        head_cls = _commit(self.repo, "Delete class B duplicate test name")
        self.assertEqual(gates.classify_delta(self.repo, mid, head_cls)["delta_class"], "D2")

        # AST-identical change to verification/watchdog/bridge safety code is D2, never D0.
        _git(self.repo, "reset", "--hard", self.base)
        (self.repo / "orchestrator" / "bridge").mkdir(parents=True, exist_ok=True)
        (self.repo / "orchestrator" / "checks.py").write_text("X = 1\n", encoding="utf8")
        (self.repo / "orchestrator" / "watchdog.py").write_text("W = 1\n", encoding="utf8")
        (self.repo / "orchestrator" / "bridge" / "textsafety.py").write_text("T = 1\n", encoding="utf8")
        (self.repo / "orchestrator" / "test_telegram_state.py").write_text("def test_ok():\n    pass\n", encoding="utf8")
        c1 = _commit(self.repo, "Add checks, watchdog, textsafety, and state test")
        (self.repo / "orchestrator" / "checks.py").write_text("# comment\nX = 1\n", encoding="utf8")
        c2 = _commit(self.repo, "Comment checks.py")
        self.assertEqual(gates.classify_delta(self.repo, c1, c2)["delta_class"], "D2")

        _git(self.repo, "reset", "--hard", c1)
        (self.repo / "orchestrator" / "watchdog.py").write_text("W = 2\n", encoding="utf8")
        c_wd = _commit(self.repo, "Edit watchdog.py")
        self.assertEqual(gates.classify_delta(self.repo, c1, c_wd)["delta_class"], "D2")

        _git(self.repo, "reset", "--hard", c1)
        (self.repo / "orchestrator" / "bridge" / "textsafety.py").write_text("T = 2\n", encoding="utf8")
        c_ts = _commit(self.repo, "Edit textsafety.py")
        self.assertEqual(gates.classify_delta(self.repo, c1, c_ts)["delta_class"], "D2")

        # Test file containing 'state' in its name must NOT be falsely marked sensitive D2.
        _git(self.repo, "reset", "--hard", c1)
        (self.repo / "orchestrator" / "test_telegram_state.py").write_text(
            "def test_ok():\n    pass\n\ndef test_more():\n    pass\n", encoding="utf8"
        )
        c_test_state = _commit(self.repo, "Extend test_telegram_state.py")
        self.assertEqual(gates.classify_delta(self.repo, c1, c_test_state)["delta_class"], "D1")


class TestQualityAndPlanningGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        self.base = _init_repo(self.repo)

    def tearDown(self):
        self.tmp.cleanup()

    def test_ast_quality_catches_duplicate_fakes_and_safety_constant_tautology(self):
        (self.repo / "test_one.py").write_text(
            "from mod import SOURCE_MARK as SM\nclass FakeBb:\n    pass\n\n"
            "def test_a(self):\n"
            "    self.assertIn(mod.SOURCE_MARK, msg)\n"
            "    self.assertIn(SM, msg)\n"
            "    self.assertTrue(msg.startswith((SM, 'b')))\n"
            "    self.assertTrue(msg.endswith(mod.SOURCE_MARK))\n"
            "    self.assertFalse(hasattr(obj, '_private_helper'))\n"
            "    self.assertNotIn('x', fn.__code__.co_consts)\n",
            encoding="utf8",
        )
        (self.repo / "test_two.py").write_text("class FakeBb:\n    pass\n", encoding="utf8")
        _commit(self.repo, "Add duplicate fakes and tautologies")
        errors = gates.check_test_quality(self.repo, base=self.base)
        self.assertTrue(any("Duplicate fake class 'FakeBb'" in e for e in errors), errors)
        self.assertGreaterEqual(sum("SOURCE_MARK" in e for e in errors), 4, errors)
        self.assertTrue(any("startswith" in e for e in errors), errors)
        self.assertTrue(any("endswith" in e for e in errors), errors)
        self.assertTrue(any("hasattr" in e and "_private_helper" in e for e in errors), errors)
        self.assertTrue(any("co_consts" in e for e in errors), errors)
        # Unresolvable base must fail closed (never silently pass).
        bad_base = gates.check_test_quality(self.repo, base="nonexistent-ref")
        self.assertTrue(bad_base)

    def test_planning_validator_catches_missing_tasks_overlap_uncovered_and_unowned_unproven(self):
        folder = self.repo / "docs" / "specs" / "features" / "issue-999"
        folder.mkdir(parents=True)
        (folder / "spec.md").write_text(
            "## Goal\nG\n## Acceptance criteria\n- [ ] One\n- [ ] Two\n", encoding="utf8"
        )
        # Header-only Unproven table with no filled row must still fail.
        (folder / "plan.md").write_text(
            "UI: none\n## Unproven\n| Unknown | Owner | Verify before | Fallback |\n| --- | --- | --- | --- |\n",
            encoding="utf8",
        )
        # Missing tasks.md
        errs_missing = gates.validate_planning(self.repo, 999)
        self.assertTrue(any("tasks.md" in e for e in errs_missing), errs_missing)

        # Overlapping files, uncovered criterion 2, relative missing fixture, incomplete Unproven table
        (folder / "tasks.md").write_text(
            "### a\n- Files: `x.py`\n- Criteria: 1\n- Contracts: `fixtures/missing.json`\n"
            "### b\n- Files: `x.py`\n- Criteria: 1\n- Contracts: none\n",
            encoding="utf8",
        )
        errs = gates.validate_planning(self.repo, 999)
        self.assertTrue(any("Unproven" in e for e in errs), errs)
        self.assertTrue(any("both 'a' and 'b'" in e for e in errs), errs)
        self.assertTrue(any("missing contract artifact" in e for e in errs), errs)
        self.assertTrue(any("not covered" in e for e in errs), errs)

        # Row 2 missing a fallback cell in Unproven table must still fail.
        (folder / "fixtures").mkdir()
        (folder / "fixtures" / "missing.json").write_text("{}\n", encoding="utf8")
        (folder / "plan.md").write_text(
            "UI: none\n## Unproven\n| Unknown | Owner | Verify before | Fallback |\n"
            "| --- | --- | --- | --- |\n| x | a | wave 1 | reject |\n| y | b | wave 1 |  |\n",
            encoding="utf8",
        )
        self.assertTrue(any("Unproven" in e for e in gates.validate_planning(self.repo, 999)))

        # Unproven table Owner in reordered columns and in a second table must be validated.
        (folder / "plan.md").write_text(
            "UI: none\n## Unproven\n| Fallback | Unknown | Verify before | Owner |\n"
            "| --- | --- | --- | --- |\n| reject | x | wave 1 | ghost-card |\n",
            encoding="utf8",
        )
        (folder / "tasks.md").write_text(
            "### a\n- Files: `x.py`\n- Criteria: 1\n- Contracts: `fixtures/missing.json`\n"
            "### b\n- Files: `y.py`\n- Criteria: 2\n- Contracts: none\n",
            encoding="utf8",
        )
        bad_owner = gates.validate_planning(self.repo, 999)
        self.assertTrue(any("ghost-card" in e for e in bad_owner), bad_owner)

        (folder / "plan.md").write_text(
            "UI: none\n## Unproven\n| Unknown | Owner | Verify before | Fallback |\n"
            "| --- | --- | --- | --- |\n| x | a | wave 1 | reject |\n\n"
            "| Unknown | Owner | Verify before | Fallback |\n"
            "| --- | --- | --- | --- |\n| y | second-ghost | wave 1 | reject |\n",
            encoding="utf8",
        )
        second_bad = gates.validate_planning(self.repo, 999)
        self.assertTrue(any("second-ghost" in e for e in second_bad), second_bad)

        # Complexity budgets: >6 cards, >16 criteria, >15 prod files fail; prose/empty Atomicity does NOT bypass.
        many_cards = "\n".join(
            f"### c{i}\n- Files: `f{i}.py`\n- Criteria: {1 if i == 1 else 2}\n- Contracts: none"
            for i in range(1, 8)
        )
        (folder / "tasks.md").write_text(many_cards + "\n", encoding="utf8")
        for invalid_plan in (
            "UI: none\nThis plan has no Atomicity justification.\n",
            "UI: none\n## Atomicity justification\n",
            "UI: none\n## Atomicity justification\nNone\n",
            "UI: none\n## Atomicity justification\nNot applicable.\n",
            "UI: none\n## Atomicity justification\n**Not applicable**\n",
            "UI: none\n## Atomicity justification\n1. **Not applicable**\n",
            "UI: none\n## Atomicity justification\n<!-- placeholder comment -->\n",
            "UI: none\n    ## Atomicity justification\n    Indented code block example.\n",
            "UI: none\n```md\n## Atomicity justification\nExample fenced heading.\n```\n",
            "UI: none\n````md\n```txt\ninner\n```\n## Atomicity justification\nStill inside 4-tick fence.\n````\n",
        ):
            (folder / "plan.md").write_text(invalid_plan, encoding="utf8")
            budget_errs = gates.validate_planning(self.repo, 999)
            self.assertTrue(any("budget <= 6" in e for e in budget_errs), (invalid_plan, budget_errs))

        # Exact 16 vs 17 criteria and 15 vs 16 production file boundaries tested independently.
        (folder / "plan.md").write_text("UI: none\n", encoding="utf8")
        (folder / "spec.md").write_text(
            "## Goal\nG\n## Acceptance criteria\n"
            + "\n".join(f"- [ ] Crit {i}" for i in range(1, 17))
            + "\n",
            encoding="utf8",
        )
        (folder / "tasks.md").write_text(
            "### a\n- Files: "
            + ", ".join(f"`p{i}.py`" for i in range(1, 16))
            + "\n- Criteria: "
            + ", ".join(str(i) for i in range(1, 17))
            + "\n- Contracts: none\n",
            encoding="utf8",
        )
        self.assertEqual(gates.validate_planning(self.repo, 999), [])

        # 17 criteria with 15 prod files -> only criteria budget fails.
        (folder / "spec.md").write_text(
            "## Goal\nG\n## Acceptance criteria\n"
            + "\n".join(f"- [ ] Crit {i}" for i in range(1, 18))
            + "\n",
            encoding="utf8",
        )
        (folder / "tasks.md").write_text(
            "### a\n- Files: "
            + ", ".join(f"`p{i}.py`" for i in range(1, 16))
            + "\n- Criteria: "
            + ", ".join(str(i) for i in range(1, 18))
            + "\n- Contracts: none\n",
            encoding="utf8",
        )
        over_crit = gates.validate_planning(self.repo, 999)
        self.assertTrue(any("budget <= 16" in e for e in over_crit), over_crit)
        self.assertFalse(any("budget <= 15" in e for e in over_crit), over_crit)

        # 16 criteria with 16 prod files -> only production file budget fails.
        (folder / "spec.md").write_text(
            "## Goal\nG\n## Acceptance criteria\n"
            + "\n".join(f"- [ ] Crit {i}" for i in range(1, 17))
            + "\n",
            encoding="utf8",
        )
        (folder / "tasks.md").write_text(
            "### a\n- Files: "
            + ", ".join(f"`p{i}.py`" for i in range(1, 17))
            + "\n- Criteria: "
            + ", ".join(str(i) for i in range(1, 17))
            + "\n- Contracts: none\n",
            encoding="utf8",
        )
        over_files = gates.validate_planning(self.repo, 999)
        self.assertTrue(any("budget <= 15" in e for e in over_files), over_files)
        self.assertFalse(any("budget <= 16" in e for e in over_files), over_files)

        # Real Atomicity justification heading with substantive text unlocks the budget.
        (folder / "plan.md").write_text(
            "UI: none\n## Atomicity justification\nSingle schema migration cannot ship partially.\n",
            encoding="utf8",
        )
        self.assertEqual(gates.validate_planning(self.repo, 999), [])

        # Restore 2-criterion spec and fix everything -> clean pass
        (folder / "spec.md").write_text(
            "## Goal\nG\n## Acceptance criteria\n- [ ] One\n- [ ] Two\n", encoding="utf8"
        )

        # Fix everything -> clean pass
        (folder / "plan.md").write_text(
            "UI: none\n## Unproven\n| Unknown | Owner | Verify before | Fallback |\n| --- | --- | --- | --- |\n| x | a | wave 1 | reject |\n",
            encoding="utf8",
        )
        (folder / "tasks.md").write_text(
            "### a\n- Files: `x.py`\n- Criteria: 1\n- Contracts: `fixtures/missing.json`\n"
            "### b\n- Files: `y.py`\n- Criteria: 2\n- Contracts: none\n",
            encoding="utf8",
        )
        self.assertEqual(gates.validate_planning(self.repo, 999), [])

    def test_optional_quality_steps_report_skipped_when_not_installed(self):
        (self.repo / ".gitleaks.toml").write_text("[allowlist]\n", encoding="utf8")
        from unittest import mock

        with (
            mock.patch.object(gates.shutil, "which", return_value=None),
            mock.patch.object(gates.importlib.util, "find_spec", return_value=None),
        ):
            steps = gates._optional_quality_steps(self.repo, self.base)
        by_name = {s["name"]: s for s in steps}
        for tool in ("gitleaks", "xenon", "vulture"):
            self.assertIn(tool, by_name)
            self.assertTrue(by_name[tool].get("skipped"))
            self.assertEqual(by_name[tool]["exit_code"], 0)

    def test_cli_check_pr_json_reports_failure_and_success(self):
        folder = self.repo / "docs" / "specs" / "features" / "issue-777"
        folder.mkdir(parents=True)
        (folder / "spec.md").write_text("## Acceptance criteria\n- [ ] A\n", encoding="utf8")
        (folder / "plan.md").write_text("UI: none\n", encoding="utf8")
        _commit(self.repo, "Add plan without tasks")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = gates.main(["check-pr", "--base", self.base, "--json"], repo=self.repo)
        self.assertEqual(code, 1)
        data = json.loads(out.getvalue())
        self.assertFalse(data["ok"])
        self.assertEqual(data["checked_issues"], [777])

        # Unresolvable base fails closed with exit 1.
        out2 = io.StringIO()
        with contextlib.redirect_stdout(out2):
            code2 = gates.main(["check-pr", "--base", "origin/does-not-exist", "--json"], repo=self.repo)
        self.assertEqual(code2, 1)
        self.assertFalse(json.loads(out2.getvalue())["ok"])


def _pid_alive(pid: int) -> bool:
    if os.name == "nt":
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    if Path("/proc").is_dir():
        try:
            stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf8")
        except (FileNotFoundError, ProcessLookupError):
            return False
        except OSError:
            return True
        rparen = stat.rfind(")")
        if rparen == -1:
            return True
        parts = stat[rparen + 1 :].split(None, 1)
        # In minimal containers where PID 1 (e.g. `timeout`) does not reap
        # orphaned grandchildren, a killed child remains a zombie (state Z).
        if parts and parts[0] == "Z":
            return False
    return True


def _force_kill_pid(pid: int) -> None:
    if not _pid_alive(pid):
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(pid)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    else:
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass


class PrecheckTimeoutTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        self.base = _init_repo(self.repo)

    def tearDown(self):
        self.tmp.cleanup()

    def _write_hanging_script(self, path: Path, pid_file: Path) -> None:
        path.write_text(
            "import subprocess, sys, time\n"
            f"child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
            f"open({str(pid_file)!r}, 'w', encoding='utf8').write(str(child.pid))\n"
            "print('started child', flush=True)\n"
            "time.sleep(60)\n",
            encoding="utf8",
        )

    def _cleanup_pid_file(self, pid_file: Path) -> None:
        if pid_file.is_file():
            raw = pid_file.read_text(encoding="utf8").strip()
            if raw.isdigit():
                _force_kill_pid(int(raw))

    def _wait_pid_exit(self, pid: int, grace: float = 3.0) -> bool:
        deadline = time.monotonic() + grace
        while time.monotonic() < deadline:
            if not _pid_alive(pid):
                return True
            time.sleep(0.05)
        return not _pid_alive(pid)

    def test_timeout_limits_give_headroom_only_to_full_unittest(self):
        self.assertTrue(math.isfinite(gates.STEP_TIMEOUT))
        self.assertTrue(math.isfinite(gates.FULL_UNITTEST_TIMEOUT))
        self.assertEqual(gates.STEP_TIMEOUT, 300)
        self.assertGreaterEqual(gates.FULL_UNITTEST_TIMEOUT, 1358)

        (self.repo / ".github" / "scripts").mkdir(parents=True, exist_ok=True)
        (self.repo / ".github" / "scripts" / "issue-workflow.test.mjs").write_text("", encoding="utf8")
        (self.repo / ".gitleaks.toml").write_text("[allowlist]\n", encoding="utf8")

        seen: dict[str, float | None] = {}

        def fake_step(_repo: Path, name: str, _argv: list[str], *, timeout: float = gates.STEP_TIMEOUT) -> dict:
            seen[name] = timeout
            return {"name": name, "exit_code": 0, "output": ""}

        with (
            mock.patch.object(gates, "_run_step", side_effect=fake_step),
            mock.patch.object(gates.shutil, "which", side_effect=lambda name: f"/fake/{name}"),
            mock.patch.object(gates.importlib.util, "find_spec", return_value=object()),
        ):
            result = gates.run_precheck(self.repo, base=self.base, fast=False)
        self.assertTrue(result["ok"])
        self.assertEqual(
            set(seen),
            {"ruff", "roles", "issue-workflow", "unittest-orchestrator", "gitleaks", "xenon", "vulture"},
        )
        self.assertEqual(seen["unittest-orchestrator"], gates.FULL_UNITTEST_TIMEOUT)
        for name, timeout in seen.items():
            if name != "unittest-orchestrator":
                self.assertEqual(timeout, gates.STEP_TIMEOUT, name)

    def test_run_step_timeout_kills_child_holding_output_open(self):
        pid_file = self.repo / "child.pid"
        script = self.repo / "hang.py"
        self._write_hanging_script(script, pid_file)
        self.addCleanup(self._cleanup_pid_file, pid_file)

        start = time.monotonic()
        result = gates._run_step(self.repo, "unittest-orchestrator", [sys.executable, "-B", str(script)], timeout=1.5)
        elapsed = time.monotonic() - start

        self.assertLess(elapsed, 15.0)
        self.assertEqual(result["name"], "unittest-orchestrator")
        self.assertNotEqual(result["exit_code"], 0)
        self.assertIn("started child", result["output"])
        self.assertIn("timed out", result["output"].lower())
        self.assertTrue(pid_file.is_file(), "child process PID file was not written before timeout")
        child_pid = int(pid_file.read_text(encoding="utf8").strip())
        self.assertTrue(self._wait_pid_exit(child_pid), f"child process {child_pid} still alive after timeout")

    def test_precheck_cli_reports_timeout_in_json_and_text(self):
        orch_dir = self.repo / "orchestrator"
        orch_dir.mkdir(parents=True, exist_ok=True)
        (orch_dir / "__init__.py").write_text("", encoding="utf8")
        pid_file_json = self.repo / "child_json.pid"
        pid_file_text = self.repo / "child_text.pid"
        self.addCleanup(self._cleanup_pid_file, pid_file_json)
        self.addCleanup(self._cleanup_pid_file, pid_file_text)

        def write_hang_test(pid_file: Path) -> None:
            (orch_dir / "test_hang.py").write_text(
                "import subprocess, sys, time, unittest\n\n"
                "class HangTest(unittest.TestCase):\n"
                "    def test_hang(self):\n"
                "        child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
                f"        open({str(pid_file)!r}, 'w', encoding='utf8').write(str(child.pid))\n"
                "        print('hanging child started', flush=True)\n"
                "        time.sleep(60)\n",
                encoding="utf8",
            )

        with mock.patch.object(gates, "FULL_UNITTEST_TIMEOUT", 1.5):
            write_hang_test(pid_file_json)
            out_json, err_json = io.StringIO(), io.StringIO()
            start = time.monotonic()
            with contextlib.redirect_stdout(out_json), contextlib.redirect_stderr(err_json):
                code_json = gates.main(["precheck", "--json", "--base", self.base], repo=self.repo)
            self.assertLess(time.monotonic() - start, 20.0)
            self.assertEqual(code_json, 1)
            data = json.loads(out_json.getvalue())
            self.assertFalse(data["ok"])
            step = next(c for c in data["checks"] if c["name"] == "unittest-orchestrator")
            self.assertNotEqual(step["exit_code"], 0)
            self.assertIn("timed out", step["output"].lower())
            if pid_file_json.is_file():
                self.assertTrue(self._wait_pid_exit(int(pid_file_json.read_text(encoding="utf8").strip())))

            write_hang_test(pid_file_text)
            out_text, err_text = io.StringIO(), io.StringIO()
            start = time.monotonic()
            with contextlib.redirect_stdout(out_text), contextlib.redirect_stderr(err_text):
                code_text = gates.main(["precheck", "--base", self.base], repo=self.repo)
            self.assertLess(time.monotonic() - start, 20.0)
            self.assertEqual(code_text, 1)
            self.assertIn("unittest-orchestrator: FAIL (", out_text.getvalue())
            self.assertIn("timed out", err_text.getvalue().lower())
            if pid_file_text.is_file():
                self.assertTrue(self._wait_pid_exit(int(pid_file_text.read_text(encoding="utf8").strip())))


if __name__ == "__main__":
    unittest.main()
