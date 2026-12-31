"""Behavioral tests for orchestrator dispatch, wave/audit/cleanup gates, and provider hooks."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from orchestrator import dispatch, gates, hooks, policy


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True)
    return proc.stdout.strip()


def _init_repo(root: Path) -> str:
    _git(root, "init", "-b", "main")
    _git(root, "config", "user.name", "Test User")
    _git(root, "config", "user.email", "test@example.com")
    (root / "mod_a.py").write_text("X = 1\n", encoding="utf8")
    _git(root, "add", ".")
    _git(root, "commit", "-m", "Init")
    return _git(root, "rev-parse", "HEAD")


class DispatchAndGatesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        self.base = _init_repo(self.repo)
        self.folder = self.repo / "docs" / "specs" / "features" / "issue-42"
        self.folder.mkdir(parents=True)
        (self.folder / "spec.md").write_text("## Acceptance criteria\n- [ ] One\n", encoding="utf8")
        (self.folder / "plan.md").write_text("UI: none\n", encoding="utf8")
        (self.folder / "fixtures").mkdir()
        (self.folder / "fixtures" / "bb.json").write_text('{"origin":{"kind":"plugin"}}\n', encoding="utf8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_plan_review_and_dev_gates_enforce_tasks_and_pass(self):
        # Missing tasks.md blocks plan-review.
        res_block = dispatch.dispatch_role(self.repo, "plan-review", 42, dry_run=True)
        self.assertFalse(res_block["ok"])
        self.assertTrue(any("tasks.md" in e for e in res_block["errors"]))

        (self.folder / "tasks.md").write_text(
            "### core\n- Goal: update X\n- Depends: none\n- Verification: import module\n- Files: `mod_a.py`\n- Criteria: 1\n"
            "- Contracts: docs/specs/features/issue-42/fixtures/bb.json\n",
            encoding="utf8",
        )
        # Plan-review dry run succeeds and includes fixtures + Do not start Serena.
        res_pr = dispatch.dispatch_role(self.repo, "plan-review-complex", 42, dry_run=True)
        self.assertTrue(res_pr["ok"], res_pr)
        self.assertEqual(res_pr["spec"]["model"], "gpt-6.3-astra")
        self.assertEqual(res_pr["spec"]["reasoning"], "high")
        self.assertIn("fixtures/bb.json", res_pr["prompt"])
        self.assertIn("Do not edit files", res_pr["prompt"])

        # Dev is blocked before plan-review PASS is recorded.
        res_dev_blocked = dispatch.dispatch_role(self.repo, "dev-critical", 42, task="core", dry_run=True)
        self.assertFalse(res_dev_blocked["ok"])
        self.assertTrue(any("Plan Review PASS" in e for e in res_dev_blocked["errors"]))

        # Record a plan-review run without cached verdict -> resolved from real bb --json {"output": ...} dict.
        state = {
            "issue": 42,
            "runs": [
                {
                    "role": "plan-review-complex",
                    "thread_id": "thr_pr1",
                    "provider": "codex",
                    "model": "gpt-6.3-astra",
                    "planning_hash": dispatch.planning_digest(self.repo, 42),
                }
            ],
        }
        dispatch.save_gate_state(self.repo, 42, state)

        def fake_bb(*args):
            if args == ("thread", "show", "thr_pr1"):
                return {"thread": {"id": "thr_pr1", "title": "#42 plan-review-complex", "status": "idle",
                                   "providerId": "codex", "archivedAt": None, "projectId": os.getenv("BB_PROJECT_ID")},
                        "executionOptions": {"model": "gpt-6.3-astra"}}
            if args == ("thread", "output", "thr_pr1"):
                return {"output": "All invariants checked.\nVERDICT: PASS\n"}
            if args == ("thread", "output", "thr_prev"):
                return {"output": "1. [blocker] Fix edge case\n"}
            return {}

        res_dev = dispatch.dispatch_role(
            self.repo, "dev-critical", 42, task="core", prev_thread="thr_prev", dry_run=True, call=fake_bb
        )
        self.assertTrue(res_dev["ok"], res_dev)
        self.assertEqual(res_dev["spec"]["model"], "claude-sonnet-5-6")
        self.assertIn("fixtures/bb.json", res_dev["prompt"])
        self.assertIn("Allowed files: mod_a.py", res_dev["prompt"])
        for name in ("plan.md", "tasks.md"):
            path = self.folder / name
            original = path.read_bytes()
            path.write_bytes(original + b"\nChanged after review\n")
            stale = dispatch.dispatch_role(self.repo, "dev", 42, task="core", dry_run=True, call=fake_bb)
            self.assertFalse(stale["ok"])
            self.assertIn("Plan Review PASS", " ".join(stale["errors"]))
            path.write_bytes(original)
        self.assertIn("1. [blocker] Fix edge case", res_dev["prompt"])
        self.assertNotIn('{"output":', res_dev["prompt"])
        state["runs"].append({**state["runs"][0], "thread_id": "thr_block", "verdict": "BLOCK"})
        dispatch.save_gate_state(self.repo, 42, state)
        rejected = dispatch.dispatch_role(self.repo, "dev", 42, task="core", dry_run=True, call=fake_bb)
        self.assertFalse(rejected["ok"])

    @patch.dict(os.environ, {"BB_PROJECT_ID": "test-project"})
    def test_conflicting_launch_is_rejected_while_reserved(self):
        def launch(*args, **kwargs):
            duplicate = dispatch.dispatch_role(self.repo, "pm", 42, spawn_fn=lambda *a, **kw: "thr_duplicate")
            self.assertFalse(duplicate["ok"])
            self.assertIn("Conflicting dispatch", duplicate["errors"][0])
            return "thr_first"

        first = dispatch.dispatch_role(self.repo, "pm", 42, spawn_fn=launch)
        self.assertTrue(first["ok"])
        state = dispatch.load_gate_state(self.repo, 42)
        self.assertEqual([r["thread_id"] for r in state["runs"]], ["thr_first"])
        self.assertFalse(state["pending"])

    @patch.dict(os.environ, {"BB_PROJECT_ID": "test-project"})
    def test_completed_concurrent_dispatch_invalidates_slow_precheck(self):
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-m", "Prepare review inputs")
        def slow_precheck(*args, **kwargs):
            completed = dispatch.dispatch_role(
                self.repo, "qa", 42, precheck_fn=lambda *a, **kw: {"ok": True},
                spawn_fn=lambda *a, **kw: "thr_first",
            )
            self.assertTrue(completed["ok"])
            return {"ok": True}

        stale = dispatch.dispatch_role(self.repo, "qa", 42, precheck_fn=slow_precheck,
                                       spawn_fn=lambda *a, **kw: "thr_duplicate")
        self.assertFalse(stale["ok"])
        self.assertIn("evidence changed", stale["errors"][0])
        state = dispatch.load_gate_state(self.repo, 42)
        self.assertEqual([r["thread_id"] for r in state["runs"]], ["thr_first"])
        self.assertFalse(state["pending"])

    def test_qa_skips_models_used_by_authors_in_order(self):
        primary, first, last = policy._candidates(policy.policy()["qa"])
        state = {"runs": [{"role": "dev", "model": primary["model"]}]}
        self.assertEqual(dispatch.select_model("qa", state), first)
        state["runs"].append({"role": "dev-critical", "model": first["model"]})
        self.assertEqual(dispatch.select_model("qa", state), last)
        state["runs"].append({"role": "dev", "model": last["model"]})
        with self.assertRaisesRegex(RuntimeError, "No available distinct model"):
            dispatch.select_model("qa", state)

    def test_new_copy_of_an_existing_fake_is_reported_and_old_copies_are_not(self):
        for name in ("test_one.py", "test_two.py"):
            (self.repo / name).write_text("class FakeOld:\n    pass\n", encoding="utf8")
        (self.repo / "test_single.py").write_text("class FakeOne:\n    pass\n", encoding="utf8")
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-m", "Existing harnesses")
        (self.repo / "test_one.py").write_text("class FakeOld:\n    value = 1\n", encoding="utf8")
        self.assertEqual(gates.check_test_quality(self.repo, base="HEAD", include_uncommitted=True), [])
        (self.repo / "test_new.py").write_text("class FakeOne(object):\n    pass\n", encoding="utf8")
        errors = gates.check_test_quality(self.repo, base="HEAD", include_uncommitted=True)
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("test_new.py, test_single.py", errors[0])

    @patch.dict(os.environ, {"BB_PROJECT_ID": "test-project"})
    def test_overlapping_dispatch_keeps_both_roles_for_hook_processes(self):
        def spawn_pm(*args, **kwargs):
            result = dispatch.dispatch_role(
                self.repo, "designer", 42, spawn_fn=lambda *args, **kwargs: "thr_designer",
            )
            self.assertTrue(result["ok"])
            return "thr_planner"

        dispatch.dispatch_role(self.repo, "pm", 42, spawn_fn=spawn_pm)
        runs = dispatch.load_gate_state(self.repo, 42)["runs"]
        self.assertEqual([entry["thread_id"] for entry in runs], ["thr_designer", "thr_planner"])
        design = str(self.repo / "docs/specs/features/issue-42/ui-spec.md")
        for thread, target, expected in (("thr_designer", design, 0), ("thr_designer", "spec.md", 2),
                                         ("thr_planner", "spec.md", 2)):
            payload = {"cwd": str(self.folder), "tool_name": "Write", "tool_input": {"file_path": target}}
            process = subprocess.run(
                [sys.executable, "-B", "-S", str(Path(hooks.__file__).resolve()), "claude", "PreToolUse"],
                env={**os.environ, "BB_THREAD_ID": thread}, cwd=self.repo,
                capture_output=True, text=True, input=json.dumps(payload),
            )
            self.assertEqual(process.returncode, expected, process.stderr)
            if expected:
                self.assertIn("read-only" if thread == "thr_planner" else "outside", process.stderr)
        folder = "docs/specs/features/issue-42/"
        for target, allowed in ((folder + "design/screens/home.png", True), ("app/src/views/HomeView.tsx", True),
                                (folder + "design/notes.md", False), (folder + "design/screens/old/a.png", False),
                                ("app/src/views/old/HomeView.tsx", False)):
            path = str(self.repo / target)
            for provider, call in (
                ("claude", {"tool_name": "Write", "tool_input": {"file_path": path}}),
                ("codex", {"tool_name": "Write", "tool_input": {"file_path": path}}),
                ("antigravity", {"toolCall": {"name": "write_to_file", "args": {"TargetFile": path}}}),
            ):
                reason = hooks.evaluate_pre_tool(provider, {"cwd": str(self.repo), **call},
                                                 env={"BB_THREAD_ID": "thr_designer"})
                self.assertEqual(reason is None, allowed, (provider, target, reason))
        for thread in ("thr_designer", "thr_planner"):
            for provider, call in (
                ("claude", {"tool_name": "Bash", "tool_input": {"command": "git commit -m x"}}),
                ("codex", {"tool_name": "Bash", "tool_input": {"command": "git push"}}),
                ("antigravity", {"toolCall": {"name": "run_command", "args": {"CommandLine": "git commit -m x"}}}),
            ):
                reason = hooks.evaluate_pre_tool(provider, {"cwd": str(self.repo), **call},
                                                 env={"BB_THREAD_ID": thread})
                self.assertIn("does not commit", reason or "", (thread, provider))

    @patch.dict(os.environ, {"BB_PROJECT_ID": "test-project"})
    def test_replacement_requires_confirmed_cleanup(self):
        home = patch.object(Path, "home", return_value=self.repo)
        home.start()
        self.addCleanup(home.stop)
        def unavailable(*args):
            raise RuntimeError("bb unreachable")

        for runs in ([], [{"role": "qa", "thread_id": "thr_old", "task": None}],
                     [{"role": "pm", "thread_id": "thr_other", "task": None}]):
            dispatch.save_gate_state(self.repo, 42, {"issue": 42, "runs": runs})
            result = dispatch.dispatch_role(
                self.repo, "pm", 42, replace_thread="thr_old",
                call=lambda *args: self.fail("touched an unowned thread"),
                spawn_fn=lambda *args, **kwargs: self.fail("spawned"),
            )
            self.assertIn("not a recorded pm run", result["errors"][0])
        dispatch.save_gate_state(self.repo, 42, {"issue": 42, "runs": [
            {"role": "pm", "thread_id": "thr_old", "task": None, "model": "claude-sonnet-5-6"}]})
        own = {"id": "thr_old", "title": "#42 pm", "projectId": os.environ.get("BB_PROJECT_ID")}
        foreign = [{**own, "id": "thr_x"}, {**own, "title": "#93 qa"}, {**own, "title": "#42 qa"}]
        if os.environ.get("BB_PROJECT_ID"):
            foreign.append({**own, "projectId": "proj_other"})

        def only_show(row):
            def call(*args):
                self.assertEqual(args[:2], ("thread", "show"), "acted on a foreign thread")
                return {"thread": row}
            return call

        for row in foreign:
            result = dispatch.dispatch_role(self.repo, "pm", 42, replace_thread="thr_old", call=only_show(row),
                                            spawn_fn=lambda *args, **kwargs: self.fail("spawned"))
            self.assertIn("Cannot confirm", result["errors"][0], row)

        for response in (unavailable, lambda *args: {"ok": True}, lambda *args: [{"id": "retry"}]):
            def answer(*args, response=response):
                return {"thread": own} if args[:2] == ("thread", "show") else response(*args)

            response = answer
            with self.subTest(response=response):
                result = dispatch.dispatch_role(
                    self.repo, "pm", 42, replace_thread="thr_old", call=response,
                    spawn_fn=lambda *args, **kwargs: self.fail("spawned before cleanup"),
                )
                self.assertFalse(result["ok"])
                self.assertIn("cleanup incomplete", result["errors"][0])

    def test_verify_wave_audit_run_and_cleanup_thread(self):
        (self.folder / "tasks.md").write_text(
            "### core\n- Goal: update X\n- Depends: none\n- Verification: import module\n- Files: `mod_a.py`\n- Criteria: 1\n- Contracts: none\n", encoding="utf8"
        )
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-m", "Commit plan for #42")

        unknown = gates.verify_wave(self.repo, 42, task_ids=["core", "missing"])
        self.assertFalse(unknown["ok"])
        self.assertIn("missing", unknown["errors"][0])

        # Out-of-scope file fails verify_wave.
        (self.repo / "stray.py").write_text("Y = 2\n", encoding="utf8")
        bad_wave = gates.verify_wave(self.repo, 42, task_ids=["core"])
        self.assertFalse(bad_wave["ok"])
        self.assertTrue(any("stray.py" in e for e in bad_wave["errors"]))
        (self.repo / "stray.py").unlink()

        # Broken import inside an allowed file fails verify_wave importability check.
        (self.repo / "mod_a.py").write_text("import nonexistent_module_xyz_999\nX = 2\n", encoding="utf8")
        bad_import = gates.verify_wave(self.repo, 42, task_ids=["core"])
        self.assertFalse(bad_import["ok"])
        self.assertTrue(any("Import check failed" in e for e in bad_import["errors"]), bad_import)

        # In-scope valid file passes verify_wave.
        (self.repo / "mod_a.py").write_text("X = 2\n", encoding="utf8")
        ok_wave = gates.verify_wave(self.repo, 42, task_ids=["core"])
        self.assertTrue(ok_wave["ok"], ok_wave)
        _git(self.repo, "add", "mod_a.py")
        _git(self.repo, "commit", "-m", "Update mod_a for #42")
        head = _git(self.repo, "rev-parse", "HEAD")

        def passing_output(*args):
            if args[:2] == ("thread", "show"):
                return metadata[args[-1]]
            if args[-1] == "thr_plan":
                return {"output": "VERDICT: PASS"}
            label = "Verified" if args[-1] == "thr_qa" else "Reviewed"
            return {"output": f"VERDICT: PASS\n{label} SHA: {head}\n"}

        def audit(call=passing_output):
            return gates.audit_run(self.repo, 42, base=self.base, call=call)

        qa = {"role": "qa", "thread_id": "thr_qa", "model": "claude-opus-5-6", "sha": head}
        review = {"role": "final-review", "thread_id": "thr_fr", "model": "gpt-6.3-astra", "sha": head}
        dev = {"role": "dev", "model": "gemini-helium", "sha": head}

        for run, tid, provider in ((qa, "thr_qa", "claude-code"), (review, "thr_fr", "codex"),
                                    (dev, "thr_dev", "acp-antigravity")):
            run.update(thread_id=tid, provider=provider)
        plan = {"role": "plan-review", "thread_id": "thr_plan", "provider": "codex",
                "sha": head, "model": "gpt-6.3-astra", "planning_hash": dispatch.planning_digest(self.repo, 42)}
        metadata = {
            r["thread_id"]: {"thread": {"id": r["thread_id"], "providerId": r["provider"],
                                          "status": "idle", "archivedAt": None,
                                          "projectId": os.environ.get("BB_PROJECT_ID"),
                                          "title": "#42 " + r["role"]},
                              "executionOptions": {"model": r["model"]}}
            for r in (plan, qa, review, dev)
        }

        # audit_run fails without QA/Review PASS and fails closed when sha is missing.
        self.assertFalse(audit()["ok"])
        dispatch.save_gate_state(self.repo, 42, {"issue": 42, "runs": [plan, dev, {**qa, "sha": ""}, review]})
        missing_sha = audit()
        self.assertFalse(missing_sha["ok"])
        self.assertTrue(any("missing a verified SHA" in e for e in missing_sha["errors"]), missing_sha)

        # audit_run resolves uncached PASS verdicts from real bb --json {"output": ...} responses.
        latest = {**qa, "thread_id": "thr_latest", "verdict": "PASS"}
        dispatch.save_gate_state(self.repo, 42, {"issue": 42, "runs": [plan, dev, qa, review, latest]})
        for output in ("VERDICT: FAIL", "", f"VERDICT: PASS\nVerified SHA: {self.base}",
                       f"VERDICT: PASS\nVerified SHA: {head}\nVERDICT: FAIL"):
            with self.subTest(output=output):
                result = audit(lambda *args: {"output": output} if args[-1] == "thr_latest"
                               else passing_output(*args))
                self.assertFalse(result["ok"])
                self.assertTrue(any("qa PASS" in error for error in result["errors"]))
        # audit_run rejects matching dev/qa models, passes once distinct PASS entries exist.
        dispatch.save_gate_state(self.repo, 42, {"issue": 42, "runs": [plan, dev, {**qa, "model": dev["model"]}, review]})
        same_model = audit()
        self.assertFalse(same_model["ok"])
        self.assertTrue(any("matches a Dev author model" in e for e in same_model["errors"]))

        complete = {"issue": 42, "runs": [plan, dev, qa, review]}
        dispatch.save_gate_state(self.repo, 42, complete)
        self.assertTrue(audit()["ok"])
        actual = {**metadata, "thr_dev": {**metadata["thr_dev"], "executionOptions": {"model": review["model"]}}}
        (self.repo / "left_by_reviewer.txt").write_text("x\n", encoding="utf8")
        dirty = audit()
        self.assertIn("Worktree has uncommitted changes.", dirty["errors"])
        (self.repo / "left_by_reviewer.txt").unlink()
        lied = audit(lambda *args: actual[args[-1]] if args[:2] == ("thread", "show") else passing_output(*args))
        self.assertTrue(any("dev author thread" in e for e in lied["errors"]), lied)
        dispatch.save_gate_state(self.repo, 42, {**complete, "pending": [{"role": "qa"}]})
        self.assertFalse(audit()["ok"])
        dispatch.save_gate_state(self.repo, 42, complete)

        # Both qa and final-review stale across a D1 prod change -> fails audit_run.
        (self.repo / "mod_a.py").write_text("X = 3\n", encoding="utf8")
        _git(self.repo, "add", "mod_a.py")
        _git(self.repo, "commit", "-m", "Follow-up fix for #42")
        stale_res = audit()
        self.assertFalse(stale_res["ok"])
        self.assertTrue(any("D1 change" in e for e in stale_res["errors"]))

        # cleanup_thread cancels retry, stops, clears queue, and archives in order.
        calls: list[tuple[str, ...]] = []
        queue = [{"id": "msg_1"}]

        def fake_bb(*args):
            calls.append(args)
            if args[:2] == ("thread", "show"):
                archived = ("thread", "archive", "thr_old") in calls
                return {"thread": {"id": "thr_old", "status": "idle", "archivedAt": 123 if archived else None}}
            if args[:2] == ("provider-retry", "status"):
                cancelled = ("provider-retry", "cancel", "thr_old") in calls
                return {"retries": [] if cancelled else [{"id": "retry_1"}]}
            if args[:3] == ("thread", "queue", "list"):
                return queue
            if args[:3] == ("thread", "queue", "delete"):
                queue.remove({"id": args[-1]})
            return {"ok": True, "threadId": "thr_old"}

        with patch.object(Path, "home", return_value=self.repo):
            res = gates.cleanup_thread("thr_old", call=fake_bb)
        self.assertTrue(res["ok"])
        self.assertEqual(
            [c for c in calls[:-3] if c[:2] not in (("thread", "show"), ("provider-retry", "status"))],
            [
                ("provider-retry", "cancel", "thr_old"),
                ("thread", "stop", "thr_old"),
                ("thread", "queue", "list", "thr_old"),
                ("thread", "queue", "delete", "thr_old", "msg_1"),
                ("thread", "queue", "list", "thr_old"),
                ("thread", "archive", "thr_old"),
            ],
        )


class HooksTests(unittest.TestCase):
    def test_pre_tool_blocks_raw_role_spawn_and_formats_all_three_providers(self):
        raw_cmd = 'bb thread spawn --title "#385 final review" --provider codex'
        for provider, payload in (
            ("claude", {"tool_name": "Bash", "tool_input": {"command": raw_cmd}}),
            ("codex", {"tool_name": "Bash", "tool_input": {"command": raw_cmd}}),
            ("antigravity", {"toolCall": {"name": "run_command", "args": {"CommandLine": raw_cmd}}}),
        ):
            reason = hooks.evaluate_pre_tool(provider, payload, env={})
            self.assertIsNotNone(reason, provider)
            self.assertIn("orchestrator dispatch", reason)
            code, out, err = hooks.format_response(provider, "PreToolUse", reason)
            if provider == "claude":
                self.assertEqual(code, 2)
                self.assertIn("orchestrator dispatch", err)
            elif provider == "codex":
                self.assertEqual(code, 0)
                self.assertEqual(json.loads(out)["decision"], "block")
            else:
                self.assertEqual(code, 0)
                self.assertEqual(json.loads(out)["decision"], "deny")

        # Allowed when EB_DISPATCH_ACTIVE=1 or ordinary command.
        self.assertIsNone(
            hooks.evaluate_pre_tool(
                "claude",
                {"tool_name": "Bash", "tool_input": {"command": raw_cmd}},
                env={"EB_DISPATCH_ACTIVE": "1"},
            )
        )
        self.assertIsNone(
            hooks.evaluate_pre_tool(
                "antigravity",
                {"toolCall": {"name": "run_command", "args": {"CommandLine": "git status"}}},
                env={},
            )
        )

    def test_write_guards_enforce_readonly_and_allowed_files(self):
        payload = {"toolCall": {"name": "edit_file", "args": {"Path": "other.py"}}}
        self.assertIsNotNone(hooks.evaluate_pre_tool("antigravity", payload, env={"EB_ROLE_READONLY": "1"}))
        self.assertIsNotNone(
            hooks.evaluate_pre_tool("antigravity", payload, env={"EB_ALLOWED_FILES": "allowed.py"})
        )
        ok_payload = {"toolCall": {"name": "edit_file", "args": {"Path": "allowed.py"}}}
        self.assertIsNone(
            hooks.evaluate_pre_tool("antigravity", ok_payload, env={"EB_ALLOWED_FILES": "allowed.py"})
        )

    def test_merge_hook_blocks_unverified_gate_state_and_antigravity_cli_runs_from_dot_agents(self):
        with TemporaryDirectory() as tmp_dir:
            repo = Path(tmp_dir)
            _init_repo(repo)
            _git(repo, "checkout", "-b", "issue-42/test-merge")
            payload = {
                "cwd": str(repo),
                "tool_name": "Bash",
                "tool_input": {"command": "gh pr merge 99 --merge"},
            }
            self.assertIn("missing gate state", hooks.evaluate_pre_tool("claude", payload, env={}))
            undo = {**payload, "tool_input": {"command": "gh pr ready 99 --undo"}}
            self.assertIsNone(hooks.evaluate_pre_tool("claude", undo, env={}))
            dispatch.save_gate_state(repo, 42, {"issue": 42, "runs": []})
            reason = hooks.evaluate_pre_tool("claude", payload, env={})
            self.assertIsNotNone(reason)
            self.assertIn("Missing verified qa PASS", reason)

        # Verify Antigravity hook script runs from .agents/ cwd as configured in .agents/hooks.json.
        root = Path(__file__).resolve().parent.parent
        ag_cfg = json.loads((root / ".agents" / "hooks.json").read_text(encoding="utf8"))
        stop_handlers = ag_cfg["orchestrator-workflow-gates"]["Stop"]
        self.assertIsInstance(stop_handlers, list)
        self.assertEqual(stop_handlers[0]["type"], "command")

        raw_payload = json.dumps(
            {
                "cwd": str(root),
                "toolCall": {
                    "name": "run_command",
                    "args": {"CommandLine": 'bb thread spawn --title "#42 dev-critical" --provider claude-code'},
                },
            }
        )
        proc = subprocess.run(
            [sys.executable, "-B", "-S", "../orchestrator/hooks.py", "antigravity", "PreToolUse"],
            cwd=root / ".agents",
            input=raw_payload,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(json.loads(proc.stdout)["decision"], "deny")

    def test_git_push_gitleaks_and_dev_stop_uncommitted_fakes_across_providers(self):
        # git push blocked when gitleaks reports a leak.
        for provider, payload in (
            ("claude", {"tool_name": "Bash", "tool_input": {"command": "git push origin main"}}),
            ("codex", {"tool_name": "Bash", "tool_input": {"command": "git push -u origin issue-42"}}),
            ("antigravity", {"toolCall": {"name": "run_command", "args": {"CommandLine": "git push"}}}),
        ):
            reason = hooks.evaluate_pre_tool(
                provider,
                payload,
                env={},
                gitleaks_fn=lambda _cwd: "Blocked git push: gitleaks detected a potential secret.",
            )
            self.assertIsNotNone(reason, provider)
            self.assertIn("gitleaks", reason)

        # Dev Stop catches uncommitted duplicate Fake* harnesses for dev and dev-critical.
        with TemporaryDirectory() as tmp_dir:
            repo = Path(tmp_dir)
            base = _init_repo(repo)
            (repo / "test_alpha.py").write_text("class FakeClient:\n    pass\n", encoding="utf8")
            (repo / "test_beta.py").write_text("class FakeClient:\n    pass\n", encoding="utf8")
            dispatch.save_gate_state(repo, 42, {
                "issue": 42, "runs": [{"thread_id": "thr_dev", "role": "dev-critical"}],
            })
            reason = hooks.evaluate_stop("codex", {"cwd": str(repo)}, env={"BB_THREAD_ID": "thr_dev"}, base=base)
            self.assertIn("FakeClient", reason)
            (repo / "nested").mkdir()
            reason = hooks.evaluate_stop("codex", {"cwd": str(repo / "nested")},
                                         env={"BB_THREAD_ID": "thr_dev"}, base=base)
            self.assertIn("FakeClient", reason)
            for role_name in ("dev", "dev-critical"):
                reason = hooks.evaluate_stop(
                    "claude", {"cwd": str(repo)}, env={"EB_ROLE": role_name}, base=base
                )
                self.assertIsNotNone(reason, role_name)
                self.assertIn("FakeClient", reason)
            # Stop response formatting across all 3 providers.
            self.assertEqual(hooks.format_response("claude", "Stop", "fix")[0], 2)
            self.assertEqual(json.loads(hooks.format_response("codex", "Stop", "fix")[1])["decision"], "block")
            self.assertEqual(
                json.loads(hooks.format_response("antigravity", "Stop", "fix")[1])["decision"], "continue"
            )
            self.assertEqual(
                json.loads(hooks.format_response("antigravity", "Stop", None)[1])["decision"], "allow"
            )

    def test_policy_includes_nine_roles_with_distinct_pairs(self):
        roles = policy.policy()
        self.assertIn("dev_critical", roles)
        self.assertIn("plan_review_complex", roles)
        self.assertIn("designer_senior", roles)
        self.assertEqual(roles["designer_senior"]["model"], "claude-opus-5-6")
        self.assertEqual(roles["designer_senior"]["reasoning"], "medium")
        self.assertEqual(len(roles), 9)

    @patch.dict(os.environ, {"BB_PROJECT_ID": "test-project"})
    def test_designer_senior_scope_hooks_replacement_and_critic_distinctness(self):
        with TemporaryDirectory() as tmp_dir:
            repo = Path(tmp_dir)
            base = _init_repo(repo)
            folder = repo / "docs" / "specs" / "features" / "issue-42"
            folder.mkdir(parents=True)
            (folder / "spec.md").write_text("## Acceptance criteria\n- [ ] One\n", encoding="utf8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "Add spec for #42")
            head = _git(repo, "rev-parse", "HEAD")

            # Concurrent designer + designer-senior is blocked by _reserve.
            def spawn_senior(*args, **kwargs):
                overlap = dispatch.dispatch_role(
                    repo, "designer", 42, spawn_fn=lambda *a, **kw: "thr_overlap"
                )
                self.assertFalse(overlap["ok"])
                self.assertIn("Conflicting dispatch", overlap["errors"][0])
                return "thr_ds"

            res = dispatch.dispatch_role(repo, "designer-senior", 42, spawn_fn=spawn_senior)
            self.assertTrue(res["ok"], res)
            self.assertEqual(res["spec"]["provider"], "claude-code")
            self.assertEqual(res["spec"]["model"], "claude-opus-5-6")
            self.assertEqual(res["spec"]["reasoning"], "medium")

            # Hooks grant designer-senior write access only to Designer files, never git commit.
            ui_spec = str(repo / "docs/specs/features/issue-42/ui-spec.md")
            spec_md = str(repo / "docs/specs/features/issue-42/spec.md")
            for provider, ok_call, bad_call, commit_call in (
                (
                    "claude",
                    {"tool_name": "Write", "tool_input": {"file_path": ui_spec}},
                    {"tool_name": "Write", "tool_input": {"file_path": spec_md}},
                    {"tool_name": "Bash", "tool_input": {"command": "git commit -m x"}},
                ),
                (
                    "codex",
                    {"tool_name": "Write", "tool_input": {"file_path": ui_spec}},
                    {"tool_name": "Write", "tool_input": {"file_path": spec_md}},
                    {"tool_name": "Bash", "tool_input": {"command": "git push"}},
                ),
                (
                    "antigravity",
                    {"toolCall": {"name": "write_to_file", "args": {"TargetFile": ui_spec}}},
                    {"toolCall": {"name": "write_to_file", "args": {"TargetFile": spec_md}}},
                    {"toolCall": {"name": "run_command", "args": {"CommandLine": "git commit -m x"}}},
                ),
            ):
                env = {"BB_THREAD_ID": "thr_ds"}
                self.assertIsNone(hooks.evaluate_pre_tool(provider, {"cwd": str(repo), **ok_call}, env=env))
                self.assertIsNotNone(hooks.evaluate_pre_tool(provider, {"cwd": str(repo), **bad_call}, env=env))
                self.assertIn("does not commit", hooks.evaluate_pre_tool(provider, {"cwd": str(repo), **commit_call}, env=env) or "")

            # Fallback DESIGNER_ROLES check still grants designer-senior write access when readonly key is omitted.
            legacy_state = dispatch.load_gate_state(repo, 42)
            saved_readonly = legacy_state["runs"][-1].pop("readonly")
            dispatch.save_gate_state(repo, 42, legacy_state)
            self.assertIsNone(
                hooks.evaluate_pre_tool(
                    "claude",
                    {"cwd": str(repo), "tool_name": "Write", "tool_input": {"file_path": ui_spec}},
                    env={"BB_THREAD_ID": "thr_ds"},
                )
            )
            legacy_state["runs"][-1]["readonly"] = saved_readonly
            dispatch.save_gate_state(repo, 42, legacy_state)

            # design-critic automatically avoids claude-opus-5-6 used by designer-senior.
            state = dispatch.load_gate_state(repo, 42)
            self.assertEqual(dispatch.select_model("design-critic", state)["model"], "gpt-6.3-astra")
            self.assertEqual(
                dispatch.select_model("design-critic", state, unavailable_providers={"codex"})["model"],
                "gemini-4-neon",
            )
            with self.assertRaisesRegex(RuntimeError, "No available distinct model"):
                dispatch.select_model("design-critic", state, unavailable_providers={"codex", "acp-antigravity"})

            # replace_thread accepts designer-senior replacing a prior designer run (and vice versa).
            def cleanup_bb(*args):
                if args[:2] == ("thread", "show"):
                    return {"thread": {"id": "thr_ds", "title": "#42 designer-senior", "status": "idle",
                                       "archivedAt": 123, "projectId": "test-project"}}
                if args[:2] == ("provider-retry", "status"):
                    return {"retries": []}
                if args[:3] == ("thread", "queue", "list"):
                    return []
                return {"ok": True, "threadId": "thr_ds"}

            with patch.object(Path, "home", return_value=repo):
                replaced = dispatch.dispatch_role(
                    repo, "designer", 42, replace_thread="thr_ds", call=cleanup_bb,
                    spawn_fn=lambda *a, **kw: "thr_d2",
                )
            self.assertTrue(replaced["ok"], replaced)

            # audit_run catches design-critic matching designer-senior model and passes when distinct.
            runs_same = [
                {"role": "designer-senior", "thread_id": "thr_ds", "provider": "claude-code",
                 "model": "claude-opus-5-6", "sha": head},
                {"role": "design-critic", "thread_id": "thr_dc", "provider": "claude-code",
                 "model": "claude-opus-5-6", "sha": head},
                {"role": "qa", "thread_id": "thr_qa", "provider": "claude-code",
                 "model": "claude-opus-5-6", "sha": head},
                {"role": "final-review", "thread_id": "thr_fr", "provider": "codex",
                 "model": "gpt-6.3-astra", "sha": head},
            ]
            # Fast track spec so plan-review isn't required for this focused audit probe.
            (folder / "spec.md").write_text("Track: fast\n- [ ] One\n", encoding="utf8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "Mark fast track for #42")
            head = _git(repo, "rev-parse", "HEAD")
            for r in runs_same:
                r["sha"] = head

            def make_call(runs_list):
                meta = {
                    r["thread_id"]: {
                        "thread": {"id": r["thread_id"], "providerId": r["provider"], "status": "idle",
                                   "archivedAt": None, "projectId": "test-project",
                                   "title": f"#42 {r['role']}"},
                        "executionOptions": {"model": r["model"]},
                    }
                    for r in runs_list
                }

                def _call(*args):
                    if args[:2] == ("thread", "show"):
                        return meta[args[-1]]
                    label = "Verified" if args[-1] == "thr_qa" else "Reviewed"
                    return {"output": f"VERDICT: PASS\n{label} SHA: {head}\n"}

                return _call

            dispatch.save_gate_state(repo, 42, {"issue": 42, "runs": runs_same})
            bad_audit = gates.audit_run(repo, 42, base=base, call=make_call(runs_same))
            self.assertFalse(bad_audit["ok"])
            self.assertTrue(any("matches a Designer author model" in e for e in bad_audit["errors"]), bad_audit)

            # Earlier critic matching designer-senior model is still caught even when a later critic is distinct.
            runs_two_critics = [
                *runs_same,
                {"role": "design-critic", "thread_id": "thr_dc2", "provider": "codex",
                 "model": "gpt-6.3-astra", "sha": head},
            ]
            dispatch.save_gate_state(repo, 42, {"issue": 42, "runs": runs_two_critics})
            bad_two = gates.audit_run(repo, 42, base=base, call=make_call(runs_two_critics))
            self.assertFalse(bad_two["ok"])
            self.assertTrue(any("matches a Designer author model" in e for e in bad_two["errors"]), bad_two)

            runs_ok = [
                {**r, "provider": "codex", "model": "gpt-6.3-astra"} if r["role"] == "design-critic" else r
                for r in runs_same
            ]
            dispatch.save_gate_state(repo, 42, {"issue": 42, "runs": runs_ok})
            good_audit = gates.audit_run(repo, 42, base=base, call=make_call(runs_ok))
            self.assertTrue(good_audit["ok"], good_audit)

    @patch.dict(os.environ, {"BB_PROJECT_ID": "test-project"})
    def test_owner_model_override_validation_distinctness_and_ledger(self):
        with TemporaryDirectory() as tmp_dir:
            repo = Path(tmp_dir)
            _init_repo(repo)
            folder = repo / "docs" / "specs" / "features" / "issue-42"
            folder.mkdir(parents=True)
            (folder / "spec.md").write_text("Track: fast\n- [ ] One\n", encoding="utf8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "Spec for #42")

            # Valid owner override works on dry-run and real spawn, recording owner_override=True.
            dry = dispatch.dispatch_role(
                repo, "designer", 42, owner_model="claude-code/claude-opus-5-6:medium", dry_run=True
            )
            self.assertTrue(dry["ok"], dry)
            self.assertTrue(dry["owner_override"])
            self.assertEqual(
                dry["spec"], {"provider": "claude-code", "model": "claude-opus-5-6", "reasoning": "medium"}
            )

            live = dispatch.dispatch_role(
                repo, "designer", 42, owner_model="claude-code/claude-opus-5-6:medium",
                spawn_fn=lambda *a, **kw: "thr_override",
            )
            self.assertTrue(live["ok"], live)
            self.assertTrue(live["owner_override"])
            saved = dispatch.load_gate_state(repo, 42)["runs"][-1]
            self.assertTrue(saved["owner_override"])
            self.assertEqual(saved["model"], "claude-opus-5-6")
            self.assertIn("docs/specs/features/issue-42/ui-spec.md", saved["allowed_files"])

            # CLI parser accepts --owner-model and prints [owner-override].
            import io
            buf = io.StringIO()
            with patch("sys.stdout", buf):
                rc = dispatch.main(
                    ["designer", "--issue", "42", "--owner-model", "codex/gpt-6.3-astra:medium", "--dry-run"],
                    repo=repo,
                )
            self.assertEqual(rc, 0)
            self.assertIn("[owner-override]", buf.getvalue())

            # Malformed specs are rejected cleanly.
            for bad in (
                "claude-opus-5-6",
                "unknown/claude-opus-5-6:medium",
                "claude-code/claude-opus-5-6:extreme",
                " claude-code/claude-opus-5-6:medium",
                "claude-code/Bad_Model:medium",
                "claude-code/a/b:medium",
            ):
                res = dispatch.dispatch_role(repo, "designer", 42, owner_model=bad, dry_run=True)
                self.assertFalse(res["ok"], bad)
                self.assertIn("Invalid --owner-model", res["errors"][0])

            # Unavailable provider is rejected.
            unavail = dispatch.dispatch_role(
                repo, "designer", 42, owner_model="claude-code/claude-opus-5-6:medium",
                unavailable_providers={"claude-code"}, dry_run=True,
            )
            self.assertFalse(unavail["ok"])
            self.assertIn("unavailable", unavail["errors"][0])

            # Paired-role collision is strictly blocked for reviewers even with --owner-model.
            critic_clash = dispatch.dispatch_role(
                repo, "design-critic", 42, owner_model="claude-code/claude-opus-5-6:low", dry_run=True
            )
            self.assertFalse(critic_clash["ok"])
            self.assertIn("conflicts with paired", critic_clash["errors"][0])

            dispatch.save_gate_state(repo, 42, {"issue": 42, "runs": [
                {"role": "dev", "thread_id": "thr_d", "provider": "claude-code", "model": "claude-opus-5-6"},
                {"role": "pm", "thread_id": "thr_pm", "provider": "codex", "model": "gpt-6.3-astra"},
            ]})
            for role, override in (
                ("qa", "claude-code/claude-opus-5-6:low"),
                ("final-review", "claude-code/claude-opus-5-6:medium"),
            ):
                clash = dispatch.dispatch_role(
                    repo, role, 42, owner_model=override, dry_run=True,
                    precheck_fn=lambda *a, **kw: {"ok": True, "checks": []},
                )
                self.assertFalse(clash["ok"], (role, override))
                self.assertIn("conflicts with paired", clash["errors"][0])

            pm_state = dispatch.load_gate_state(repo, 42)
            for role, override in (
                ("plan-review", "codex/gpt-6.3-astra:medium"),
                ("plan-review-complex", "codex/gpt-6.3-astra:high"),
            ):
                with self.assertRaisesRegex(RuntimeError, "conflicts with paired"):
                    dispatch.select_model(role, pm_state, owner_model=override)

            # Author --owner-model MAY reuse a prior completed reviewer's model when a distinct
            # subsequent reviewer model remains available, and forces the next critic onto a distinct model.
            head = _git(repo, "rev-parse", "HEAD")
            prior_design_state = {
                "issue": 42,
                "runs": [
                    {"role": "designer", "thread_id": "thr_d1", "provider": "claude-code",
                     "model": "claude-sonnet-5-6", "sha": head},
                    {"role": "design-critic", "thread_id": "thr_c1", "provider": "codex",
                     "model": "gpt-6.3-astra", "sha": head},
                ],
            }
            dispatch.save_gate_state(repo, 42, prior_design_state)
            # Without --owner-model, normal selection still avoids prior critic model.
            # With --owner-model, designer-senior on gpt-6.3-astra:high succeeds.
            allowed_author = dispatch.dispatch_role(
                repo, "designer-senior", 42, owner_model="codex/gpt-6.3-astra:high",
                spawn_fn=lambda *a, **kw: "thr_ds_astra",
            )
            self.assertTrue(allowed_author["ok"], allowed_author)
            self.assertEqual(allowed_author["spec"]["model"], "gpt-6.3-astra")
            self.assertEqual(allowed_author["spec"]["reasoning"], "high")

            # Subsequent design-critic automatically avoids gpt-6.3-astra and picks claude-opus-5-6.
            after_senior = dispatch.load_gate_state(repo, 42)
            next_critic = dispatch.select_model("design-critic", after_senior)
            self.assertEqual(next_critic["model"], "claude-opus-5-6")
            # Reviewer --owner-model matching the new designer-senior is strictly blocked.
            self_review = dispatch.dispatch_role(
                repo, "design-critic", 42, owner_model="codex/gpt-6.3-astra:medium", dry_run=True
            )
            self.assertFalse(self_review["ok"])
            self.assertIn("conflicts with paired", self_review["errors"][0])

            # Author --owner-model is blocked if it conflicts with a pending paired reviewer,
            # --avoid-model, or would exhaust all distinct models of a paired reviewer.
            dispatch.save_gate_state(repo, 42, {
                "issue": 42,
                "runs": [],
                "pending": [{"role": "design-critic", "model": "gpt-6.3-astra"}],
            })
            pending_clash = dispatch.dispatch_role(
                repo, "designer-senior", 42, owner_model="codex/gpt-6.3-astra:high", dry_run=True
            )
            self.assertFalse(pending_clash["ok"])
            self.assertIn("conflicts with paired", pending_clash["errors"][0])

            dispatch.save_gate_state(repo, 42, {
                "issue": 42,
                "runs": [
                    {"role": "designer", "thread_id": "thr_x1", "provider": "codex",
                     "model": "gpt-6.3-astra", "sha": head},
                    {"role": "designer-senior", "thread_id": "thr_x2", "provider": "claude-code",
                     "model": "claude-opus-5-6", "sha": head},
                ],
            })
            exhaust = dispatch.dispatch_role(
                repo, "designer-senior", 42, owner_model="acp-antigravity/gemini-4-neon:medium", dry_run=True
            )
            self.assertFalse(exhaust["ok"])
            self.assertIn("leave no distinct model for design-critic", exhaust["errors"][0])

            # Concurrent disjoint Dev overrides from the same snapshot cannot jointly exhaust QA/final-review.
            base_dev_state = {
                "issue": 42,
                "runs": [
                    {"role": "dev", "thread_id": "thr_dev_opus", "provider": "claude-code",
                     "model": "claude-opus-5-6", "sha": head},
                ],
            }
            dispatch.save_gate_state(repo, 42, base_dev_state)
            snap = dispatch._snapshot(repo, 42)
            entry_t1 = {**snap, "role": "dev", "task": "t1", "provider": "codex",
                        "model": "gpt-6.3-astra", "reasoning": "high", "owner_override": True}
            entry_t2 = {**snap, "role": "dev", "task": "t2", "provider": "acp-antigravity",
                        "model": "gemini-4-neon", "reasoning": "medium", "owner_override": True}
            self.assertIsNone(dispatch._reserve(repo, 42, base_dev_state, entry_t1, "t1"))
            raced = dispatch._reserve(repo, 42, base_dev_state, entry_t2, "t2")
            self.assertIsNotNone(raced)
            self.assertIn("leave no distinct model for", raced)
            # Release entry_t1 and verify both qa and final-review still have a distinct model (gemini-4-neon).
            dispatch._release(repo, 42, entry_t1, "thr_dev_astra")
            after_race = dispatch.load_gate_state(repo, 42)
            self.assertEqual(dispatch.select_model("qa", after_race)["model"], "gemini-4-neon")
            self.assertEqual(dispatch.select_model("final-review", after_race)["model"], "gemini-4-neon")

            avoid_clash = dispatch.dispatch_role(
                repo, "pm", 42, owner_model="claude-code/claude-opus-5-6:medium",
                avoid_models={"claude-opus-5-6"}, dry_run=True,
            )
            self.assertFalse(avoid_clash["ok"])
            self.assertIn("conflicts with paired", avoid_clash["errors"][0])

            # Chronological audit_run: prior critic on astra -> designer-senior on astra -> new critic on opus PASSES;
            # missing subsequent critic after designer-senior FAILS.
            base = _git(repo, "rev-parse", "HEAD~1")
            qa_run = {"role": "qa", "thread_id": "thr_qa", "provider": "claude-code",
                      "model": "claude-opus-5-6", "sha": head}
            fr_run = {"role": "final-review", "thread_id": "thr_fr", "provider": "codex",
                      "model": "gpt-6.3-astra", "sha": head}
            chrono_unreviewed = [
                {"role": "designer", "thread_id": "thr_d1", "provider": "claude-code",
                 "model": "claude-sonnet-5-6", "sha": head},
                {"role": "design-critic", "thread_id": "thr_c1", "provider": "codex",
                 "model": "gpt-6.3-astra", "sha": head},
                {"role": "designer-senior", "thread_id": "thr_ds_astra", "provider": "codex",
                 "model": "gpt-6.3-astra", "sha": head},
                qa_run,
                fr_run,
            ]
            chrono_reviewed = [
                *chrono_unreviewed[:3],
                {"role": "design-critic", "thread_id": "thr_c2", "provider": "claude-code",
                 "model": "claude-opus-5-6", "sha": head},
                qa_run,
                fr_run,
            ]

            def make_chrono_call(runs_list):
                meta = {
                    r["thread_id"]: {
                        "thread": {"id": r["thread_id"], "providerId": r["provider"], "status": "idle",
                                   "archivedAt": None, "projectId": "test-project",
                                   "title": f"#42 {r['role']}"},
                        "executionOptions": {"model": r["model"]},
                    }
                    for r in runs_list
                }

                def _call(*args):
                    if args[:2] == ("thread", "show"):
                        return meta[args[-1]]
                    label = "Verified" if args[-1] == "thr_qa" else "Reviewed"
                    return {"output": f"VERDICT: PASS\n{label} SHA: {head}\n"}

                return _call

            dispatch.save_gate_state(repo, 42, {"issue": 42, "runs": chrono_unreviewed})
            unrev_audit = gates.audit_run(repo, 42, base=base, call=make_chrono_call(chrono_unreviewed))
            self.assertFalse(unrev_audit["ok"])
            self.assertTrue(
                any("Designer ran after the latest design-critic" in e for e in unrev_audit["errors"]),
                unrev_audit,
            )

            dispatch.save_gate_state(repo, 42, {"issue": 42, "runs": chrono_reviewed})
            rev_audit = gates.audit_run(repo, 42, base=base, call=make_chrono_call(chrono_reviewed))
            self.assertTrue(rev_audit["ok"], rev_audit)


if __name__ == "__main__":
    unittest.main()
