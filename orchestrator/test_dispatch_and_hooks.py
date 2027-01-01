"""Behavioral tests for orchestrator dispatch, wave/audit/cleanup gates, and provider hooks."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shlex
import shutil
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


SOURCE_ROOT = Path(__file__).resolve().parent.parent
ENVIRONMENT_FIXTURE = SOURCE_ROOT / "docs/specs/features/issue-51/fixtures/thread-environment.json"
IDLE_FIXTURE = SOURCE_ROOT / "docs/specs/features/issue-4/fixtures/thread-show.json"
CATALOG_PATH = "design-system/src/catalog/Catalog.tsx"
HAND_BUILT = '      <Specimen title="Hand-built">'
CUSTOM_FILES = ["design-system/src/ui/RatingChip.tsx", CATALOG_PATH, "design-system/tests/rating-chip.test.mjs"]
AFFECT_FILES = ["design-system/" + path for path in (
    "scripts/affect-registry.mjs", "affect/source/rating-chip.json", "src/ui/affect/rating-chip.tsx",
    "affect/registry.lock.json", "src/styles/affect-registry.css", "affect/README.md",
    "src/catalog/Catalog.tsx", "verify_affect.py")]
# The real importer, with only the upstream HTTP request replaced.
IMPORT_SCRIPT = """
import { pathToFileURL } from "node:url";
const root = process.argv[2];
const { runImport } = await import(pathToFileURL(root + "/scripts/affect-import.mjs"));
const content = [
  "export function RatingChip() {",
  "  return (",
  '    <span className="ui-rtg">',
  '      <style href="ui-rtg" precedence="default">{css}</style>',
  "    </span>",
  "  );",
  "}",
  "const css = /* css */ `",
  ".ui-rtg { display: inline-flex; }",
  "`;",
].join("\\n");
const body = Buffer.from(JSON.stringify({ files: [{ path: "registry/rating-chip/rating-chip.tsx", content }] }));
process.exitCode = await runImport(root, ["import", "rating-chip"], async () => ({
  ok: true, arrayBuffer: async () => body,
}));
"""


BASELINE_ENV = "EB_COMPONENT_BASELINE"


def _edit(repo: Path, rel: str, old: str, new: str) -> None:
    path = repo / rel
    text = path.read_text(encoding="utf8")
    assert text.count(old) >= 1, (rel, old)
    path.write_bytes(text.replace(old, new, 1).encode())


class ComponentBb:
    """Recorded bb 0.52 response shapes, substituted only at the CLI boundary."""

    def __init__(self, root: Path):
        self.root = root
        self.recorded = json.loads(ENVIRONMENT_FIXTURE.read_text(encoding="utf8"))
        self.threads: dict[str, dict] = {}
        self.calls: list[tuple[str, ...]] = []
        self.rows = [self.environment()]
        self.spawn_override: dict = {}
        self.thread_override: dict = {}
        self.spawn_error: Exception | None = None
        self.on_spawn = None

    def environment(self, **changes):
        return {**self.recorded["environmentShow"], "id": "env_issue", "projectId": "proj",
                "hostId": "host_local", "path": str(self.root), **changes}

    def thread(self, thread_id, title, provider, model):
        data = json.loads(json.dumps(self.recorded["threadShow"]))
        data["thread"].update(id=thread_id, title=title, providerId=provider, projectId="proj",
                              environmentId="env_issue")
        data["executionOptions"]["model"] = model
        data["environment"] = self.environment()
        return data

    def __call__(self, *args, **kwargs):
        self.calls.append(args)
        if args[:2] == ("environment", "list"):
            offset = int(args[args.index("--offset") + 1])
            return self.rows[offset:offset + int(args[args.index("--limit") + 1])]
        if args[:2] == ("environment", "show"):
            return self.environment()
        if args[:2] == ("thread", "spawn"):
            if self.spawn_error:
                raise self.spawn_error
            option = {name: args[args.index(name) + 1] for name in ("--title", "--provider", "--model")}
            thread_id = f"thr_{len(self.threads) + 1}"
            self.threads[thread_id] = self.thread(thread_id, option["--title"], option["--provider"],
                                                  option["--model"])
            for section, values in self.thread_override.items():
                self.threads[thread_id][section].update(values)
            if self.on_spawn:
                self.on_spawn()
            return {"id": thread_id, "projectId": "proj", "environmentId": "env_issue", **self.spawn_override}
        if args[:2] == ("thread", "show"):
            return json.loads(json.dumps(self.threads[args[2]]))
        if args[:2] == ("provider-retry", "status"):
            return {"retries": []}
        if args[:3] == ("thread", "queue", "list"):
            return []
        if args[:2] == ("thread", "archive"):
            self.threads[args[2]]["thread"]["archivedAt"] = 123
        elif args[:2] == ("thread", "stop"):
            self.threads[args[2]]["thread"]["status"] = "idle"
        return {"ok": True, "threadId": args[-1]}


def _component_baseline(root: Path) -> None:
    """The immutable repository that every component scenario clones."""
    ignored = shutil.ignore_patterns("node_modules", "dist", "research", "__pycache__")
    for name in ("design-system", "orchestrator"):
        shutil.copytree(SOURCE_ROOT / name, root / name, ignore=ignored)
    folder = root / "docs/specs/features/issue-42"
    folder.mkdir(parents=True)
    (folder / "spec.md").write_text(ComponentDispatchTests.SPEC, encoding="utf8")
    (root / ".gitignore").write_text(".runtime/\n__pycache__/\n", encoding="utf8")
    _git(root, "init", "-b", "main")
    for setting in ComponentDispatchTests.GIT_CONFIG:
        _git(root, "config", *setting.split("=", 1))
    _git(root, "add", "-A")
    _git(root, "commit", "-m", "Baseline for #42")


class ComponentDispatchTests(unittest.TestCase):
    SPEC = "## Acceptance criteria\n- [ ] One\n\nTrack: full\nUI class: required\n"
    GIT_CONFIG = ("core.autocrlf=false", "user.name=Test", "user.email=t@example.com")

    @classmethod
    def setUpClass(cls):
        """Build the baseline once, or reuse the one that load_tests built for its scenarios."""
        shared = os.environ.get(BASELINE_ENV)
        if shared:
            cls.template = Path(shared)
            return
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.template = Path(os.path.realpath(tmp.name))
        _component_baseline(cls.template)

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        top = Path(os.path.realpath(self.tmp.name))
        self.top, self.repo, self.other = top, top / "a", top / "b"
        # The clone's origin/main is the committed baseline.
        settings = [part for setting in self.GIT_CONFIG for part in ("-c", setting)]
        _git(top, "clone", "--quiet", *settings, str(self.template), str(self.repo))
        self.folder = self.repo / "docs/specs/features/issue-42"
        self.spec = self.SPEC
        (top / "bb-data").mkdir()
        (top / "bb-data" / "host-id").write_text("host_local\n", encoding="utf8")
        env = patch.dict(os.environ, {"BB_PROJECT_ID": "proj", "BB_THREAD_ID": "thr_parent",
                                      "BB_DATA_DIR": str(top / "bb-data")})
        env.start()
        self.addCleanup(env.stop)
        home = patch.object(Path, "home", return_value=top)
        home.start()
        self.addCleanup(home.stop)
        self.bb = ComponentBb(self.repo)

    def second_checkout(self):
        _git(self.repo, "worktree", "add", "-b", "other", str(self.other))

    def commit(self, message):
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-m", f"{message} for #42")

    def baseline(self):
        _git(self.repo, "update-ref", "refs/remotes/origin/main", "HEAD")

    def dispatch(self, **changes):
        options = {"task": "chip", "component_only": True, "component_kind": "custom",
                   "component": "rating-chip", "files": CUSTOM_FILES, **changes}
        return dispatch.dispatch_role(self.repo, options.pop("role", "dev"), 42, call=self.bb, **options)

    def state(self):
        return dispatch.load_gate_state(self.repo, 42)

    def reset(self):
        dispatch.save_gate_state(self.repo, 42, {"issue": 42, "runs": []})

    def verify(self, task="chip"):
        return gates.verify_wave(self.repo, 42, task_ids=[task], component_only=True, call=self.bb)

    def done(self, thread_id):
        return dispatch.record_verdict(self.repo, 42, thread_id, "DONE", call=self.bb)

    def write_custom(self, node_test=""):
        (self.repo / CUSTOM_FILES[0]).write_bytes(
            b'export function RatingChip() {\n  return <span className="eb-rating-chip">5</span>;\n}\n')
        (self.repo / CUSTOM_FILES[2]).write_bytes((
            'import assert from "node:assert";\nimport { appendFileSync, writeFileSync } from "node:fs";\n'
            'import test from "node:test";\n'
            f'test("chip", () => {{ assert.ok(process.cwd().endsWith("design-system")); {node_test} }});\n').encode())
        _edit(self.repo, CATALOG_PATH, 'from "../ui/ChoiceMenu";\n',
              'from "../ui/ChoiceMenu";\nimport { RatingChip } from "../ui/RatingChip";\n')
        _edit(self.repo, CATALOG_PATH, HAND_BUILT,
              '      <Specimen title="Rating chip">\n        <RatingChip />\n      </Specimen>\n\n' + HAND_BUILT)

    def restore(self):
        _git(self.repo, "reset", "--hard", "HEAD")
        _git(self.repo, "clean", "-fd")

    def test_scope_window_and_flags_are_validated_before_any_bb_call(self):
        def blocked(**changes):
            result = self.dispatch(dry_run=True, **changes)
            self.assertFalse(result["ok"], changes)
            return " ".join(result["errors"])

        draft = self.folder / "ui-spec.md"
        for text in (None, "# Draft\n"):
            if text:
                draft.write_text(text, encoding="utf8")
                self.commit("Draft")
            for changes in ({}, {"component_kind": "affect", "files": AFFECT_FILES, "role": "dev-critical"}):
                result = self.dispatch(dry_run=True, **changes)
                self.assertTrue(result["ok"], result)
                self.assertEqual("unapproved draft" in result["prompt"], bool(text))
                self.assertIn("npm run verify", result["prompt"])
        self.assertIn("already pinned", blocked(
            component_kind="affect", component="empty-state",
            files=[path.replace("rating-chip", "empty-state") for path in AFFECT_FILES]))
        for changes in ({"role": "qa"}, {"task": None}, {"task": "Bad Task"}, {"component": None},
                        {"component_kind": None}, {"files": None}, {"files": [*CUSTOM_FILES, ""]},
                        {"files": [*CUSTOM_FILES, CATALOG_PATH.upper()]}, {"files": CUSTOM_FILES[:1]},
                        {"component_only": False}):
            blocked(**changes)
        for extra in ("app/src/views/HomeView.tsx", "design-system/src/styles/affect-theme.css",
                      "design-system/src/styles/affect-registry.css", "design-system/src/ui/Button.tsx",
                      "design-system/src/ui/../ui/index.ts", str(self.repo / CATALOG_PATH), "design-system/src/*",
                      "design-system\\src\\ui\\index.ts", "design-system/src/ui/CON.ts",
                      "design-system/src/ui/index.ts.", "design-system/src/ui/RATING~1.TSX"):
            blocked(files=[*CUSTOM_FILES, extra])

        outside = self.top / "outside"
        outside.mkdir()
        linked = self.repo / "design-system/tests"
        linked.rename(self.top / "kept-tests")
        if os.name == "nt":
            subprocess.run(["cmd", "/c", "mklink", "/J", str(linked), str(outside)], check=True, capture_output=True)
        else:
            os.symlink(outside, linked, target_is_directory=True)
        self.assertIn("link or escapes", blocked())
        os.rmdir(linked) if os.name == "nt" else os.unlink(linked)
        (self.top / "kept-tests").rename(linked)

        for spec in (None, self.spec.replace("full", "fast"), self.spec + "UI class: required\n",
                     self.spec.replace("required", "none")):
            if spec is None:
                (self.folder / "spec.md").unlink()
            else:
                (self.folder / "spec.md").write_text(spec, encoding="utf8")
            blocked()
            (self.folder / "spec.md").write_text(self.spec, encoding="utf8")
        for content in (b"Status: Approved\n", b"\xff\xfe\x00"):
            draft.write_bytes(content)
            blocked()
        draft.unlink()
        draft.mkdir()
        blocked()
        draft.rmdir()
        self.restore()
        for name in ("plan.md", "tasks.md"):
            (self.folder / name).write_text("x\n", encoding="utf8")
            self.assertIn("already exists", blocked())
            (self.folder / name).unlink()
        (self.repo / "stray.txt").write_text("x\n", encoding="utf8")
        self.assertIn("clean worktree", blocked())
        self.restore()

        # A dedicated asset or a pin at only one of the two recorded revisions still blocks.
        start = _git(self.repo, "rev-parse", "HEAD")
        _edit(self.repo, "design-system/scripts/affect-registry.mjs", '"badge",', '"badge", "rating-chip",')
        (self.repo / CUSTOM_FILES[0]).write_text("export const RatingChip = 1;\n", encoding="utf8")
        self.commit("Later assets")
        self.assertIn("already pinned", blocked(component_kind="affect", files=AFFECT_FILES))
        self.assertIn("already exist", blocked())
        self.baseline()
        _git(self.repo, "reset", "--hard", start)
        self.assertIn("already exist", blocked())
        self.assertEqual(self.bb.calls, [])

    def test_dispatch_binds_one_registered_environment_from_bounded_pages(self):
        self.second_checkout()
        match = self.bb.environment()
        filler = [self.bb.environment(id=f"env_{n}", path=str(self.top / f"x{n}")) for n in range(450)]
        self.bb.rows = [*filler, match]
        result = self.dispatch()
        self.assertTrue(result["ok"], result)
        offsets = [call[call.index("--offset") + 1] for call in self.bb.calls if call[:2] == ("environment", "list")]
        self.assertEqual(offsets, ["0", "200", "400"])
        spawn = next(call for call in self.bb.calls if call[:2] == ("thread", "spawn"))
        self.assertEqual(spawn[spawn.index("--environment") + 1], "env_issue")
        run = self.state()["runs"][0]
        self.assertEqual((run["status"], run["environment_id"], run["host_id"]), ("active", "env_issue", "host_local"))
        self.assertEqual(result["title"], gates.component_title(42, run))
        self.assertFalse(self.state()["pending"])
        again = self.dispatch()
        self.assertIn("overlaps", again["errors"][0])

        def refused(rows, **patches):
            self.reset()
            self.bb.calls.clear()
            self.bb.rows = rows
            with patch.multiple(dispatch, **patches) if patches else patch.object(dispatch, "ROLE_MAP",
                                                                                 dispatch.ROLE_MAP):
                result = self.dispatch()
            self.assertIn("Cannot resolve the registered bb environment", result["errors"][0])
            self.assertFalse(self.state().get("pending"))
            self.assertFalse(any(call[:2] == ("thread", "spawn") for call in self.bb.calls))

        refused([match, *filler, {**match, "id": "env_twin"}])
        refused([])
        refused([{**match, "path": str(self.other)}])
        refused([{**match, "path": None}])
        refused([*filler[:200], filler[0]])
        refused([*filler, match], ENVIRONMENT_MAX_PAGES=2)
        refused([match], ENVIRONMENT_BUDGET_SECONDS=-1)
        refused([{**match, "id": "env_other"}])  # list and show disagree
        self.bb.environment = lambda **changes: (_ for _ in ()).throw(subprocess.TimeoutExpired("bb", 30))
        refused([match])

    def test_unknown_outcome_keeps_reservation_and_conflicting_child_is_recoverable(self):
        self.second_checkout()
        self.bb.spawn_error = subprocess.TimeoutExpired("bb", 60)
        result = self.dispatch()
        self.assertIn("Unknown spawn outcome", result["errors"][0])
        self.assertEqual(len(self.state()["pending"]), 1)
        self.assertIn("progress", self.dispatch()["errors"][0])
        self.bb.spawn_error = None

        for spawned, shown in (({"projectId": "other"}, {}), ({"environmentId": "env_other"}, {}),
                               ({}, {"environment": {"path": str(self.other)}}),
                               ({}, {"environment": {"hostId": "elsewhere"}}),
                               ({}, {"thread": {"providerId": "other"}})):
            self.reset()
            self.bb.spawn_override, self.bb.thread_override = spawned, shown
            result = self.dispatch()
            self.assertFalse(result["ok"], (spawned, shown))
            run = self.state()["runs"][0]
            self.assertEqual((run["status"], run["verdict"], run["readonly"]), ("invalid", "INVALID", True))
        self.bb.spawn_override, self.bb.thread_override = {}, {}
        self.reset()
        spec = self.folder / "spec.md"
        self.bb.on_spawn = lambda: spec.write_text(self.spec + "changed\n", encoding="utf8")
        self.assertIn("Inputs changed", self.dispatch()["errors"][0])
        self.bb.on_spawn = None
        self.restore()

        # A child in another project is retired only when its title proves it is the reserved one.
        self.reset()
        self.bb.thread_override = {"thread": {"projectId": "other"}}
        stray = self.dispatch()["thread_id"]
        self.bb.thread_override = {}
        title = self.bb.threads[stray]["thread"]["title"]
        self.bb.threads[stray]["thread"]["title"] = "#42 dev chip"
        self.assertIn("Cannot confirm", self.dispatch(replace_thread=stray)["errors"][0])
        self.bb.threads[stray]["thread"]["title"] = title
        recovered = self.dispatch(replace_thread=stray)
        self.assertTrue(recovered["ok"], recovered)
        self.assertEqual([r["status"] for r in self.state()["runs"]], ["retired", "active"])

        # bb reports another model: the row keeps both, and replacement clears the block.
        self.reset()
        self.bb.thread_override = {"executionOptions": {"model": "gpt-6.3-astra"}}
        bad = self.dispatch()
        self.bb.thread_override = {}
        run = self.state()["runs"][0]
        self.assertEqual(run["model"], "gpt-6.3-astra")
        self.assertTrue(run["requested_model"])
        self.assertFalse(self.done(bad["thread_id"]))
        self.assertIn("--replace-thread", self.dispatch()["errors"][0])
        qa = dispatch.select_model("qa", self.state())["model"]
        self.assertNotIn(qa, (run["model"], run["requested_model"]))
        for wrong in ({"task": "other"}, {"component": "other-chip", "files": [
                p.replace("RatingChip", "OtherChip").replace("rating-chip", "other-chip") for p in CUSTOM_FILES]}):
            self.assertIn("not a replaceable", self.dispatch(replace_thread=bad["thread_id"], **wrong)["errors"][0])
        replaced = self.dispatch(replace_thread=bad["thread_id"])
        self.assertTrue(replaced["ok"], replaced)
        self.assertEqual([r["status"] for r in self.state()["runs"]], ["retired", "active"])

    def test_replacement_needs_confirmed_identity_and_cleanup(self):
        first = self.dispatch()["thread_id"]
        self.write_custom()
        self.assertTrue(self.verify()["ok"])
        self.restore()
        self.bb.threads[first]["thread"]["title"] = "#42 dev chip"
        self.assertIn("Cannot confirm", self.dispatch(replace_thread=first)["errors"][0])
        self.bb.threads[first]["thread"]["title"] = gates.component_title(42, self.state()["runs"][0])
        with patch.object(gates, "cleanup_thread", return_value={"ok": False, "errors": ["cleanup incomplete"]}):
            self.assertIn("cleanup incomplete", self.dispatch(replace_thread=first)["errors"][0])
        self.assertEqual((self.state()["runs"][0]["status"], self.state()["pending"]), ("active", []))
        second = self.dispatch(replace_thread=first)
        self.assertTrue(second["ok"], second)
        old, new = self.state()["runs"]
        self.assertEqual((old["status"], new["status"]), ("retired", "active"))
        self.assertNotIn("receipt", old)
        self.assertFalse(self.done(first))

    def hook(self, provider, payload, *, thread="thr_1"):
        """Run the configured entrypoint. Codex and Antigravity start it in checkout B."""
        config = {"codex": ".codex/hooks.json", "antigravity": ".agents/hooks.json",
                  "claude": ".claude/settings.json"}[provider]
        data = json.loads((SOURCE_ROOT / config).read_text(encoding="utf8"))
        group = data["orchestrator-workflow-gates"] if provider == "antigravity" else data["hooks"]
        argv = shlex.split(group["PreToolUse"][0]["hooks"][0]["command"])
        argv = [sys.executable, *(part.replace("${CLAUDE_PROJECT_DIR}", self.repo.as_posix()) for part in argv[1:])]
        env = {k: v for k, v in os.environ.items() if not k.startswith(("EB_", "BB_ENVIRONMENT", "BB_PROJECT"))}
        script = self.top / "bb"
        env.update(BB_THREAD_ID=thread, BB_CLI=str(script))
        if not os.access(script, os.X_OK):
            # The isolated verifier mounts /tmp noexec: the installed node preloads the same fake instead.
            env.update(BB_CLI=shutil.which("node"), NODE_OPTIONS=f'--require "{script.as_posix()}"')
        proc = subprocess.run(argv, cwd=self.repo if provider == "claude" else self.other, env=env,
                              input=json.dumps(payload), capture_output=True, text=True, timeout=120)
        if provider == "claude":
            self.assertIn(proc.returncode, (0, 2), proc.stderr)
            return proc.returncode == 2
        self.assertEqual(proc.returncode, 0, proc.stderr)
        decision = json.loads(proc.stdout or "{}").get("decision")
        return decision in ("block", "deny")

    def publish(self, responses):
        (self.top / "responses.json").write_text(json.dumps(responses), encoding="utf8")

    def test_configured_hooks_authorize_only_the_registered_worktree(self):
        self.second_checkout()
        self.assertTrue(self.dispatch()["ok"])
        script = self.top / "bb"
        script.write_text(
            "#!/usr/bin/env node\n"
            'const fs = require("node:fs"), path = require("node:path");\n'
            # Preloaded, node has already turned the first argument into a path.
            "const preloaded = require.main !== module;\n"
            "const args = process.argv.slice(preloaded ? 1 : 2);\n"
            "args[0] = path.basename(args[0]);\n"
            'fs.appendFileSync(path.join(__dirname, "calls.log"), args.join(" ") + "\\n");\n'
            'const all = JSON.parse(fs.readFileSync(path.join(__dirname, "responses.json"), "utf8"));\n'
            "if (!all[args[2]]) { console.log(JSON.stringify({ ok: false })); process.exit(1); }\n"
            "console.log(JSON.stringify(all[args[2]]));\n"
            "if (preloaded) process.exit(0);\n", encoding="utf8", newline="\n")
        script.chmod(0o755)
        self.publish(self.bb.threads)
        inside, foreign = str(self.repo / CUSTOM_FILES[0]), str(self.other / CUSTOM_FILES[0])
        cases = ((self.repo, CUSTOM_FILES[0], False), (self.repo, inside, False), (self.other, CUSTOM_FILES[0], True),
                 (self.other, inside, True), (self.repo, foreign, True), (self.repo, "mod.py", True))
        expected = []  # (label, provider, payload, blocked)
        for cwd, target, blocked in cases:
            for provider, call in (
                ("claude", {"tool_name": "Write", "tool_input": {"file_path": target}}),
                ("codex", {"tool_name": "apply_patch",
                           "tool_input": {"command": f"*** Update File: {target}\n"}}),
                ("antigravity", {"toolCall": {"name": "write_to_file", "args": {"TargetFile": target}}}),
            ):
                if provider == "claude" and cwd == self.other:
                    continue
                expected.append(((provider, cwd, target), provider, {"cwd": str(cwd), **call}, blocked))
        for source, destination in ((CUSTOM_FILES[0], "mod.py"), ("mod.py", CUSTOM_FILES[0]), (CUSTOM_FILES[0], foreign)):
            patch_text = f"*** Update File: {source}\n*** Move to: {destination}\n"
            expected.append((patch_text, "codex", {"cwd": str(self.repo), "tool_name": "apply_patch",
                                                   "tool_input": {"command": patch_text}}, True))
        write = {"cwd": str(self.repo), "tool_name": "Write", "tool_input": {"file_path": inside}}
        for command in ("git commit -m x", "git push", "bb thread archive thr_1",
                        'bb thread spawn --title "#42 qa" --provider codex', "bb thread update thr_1 --title x"):
            expected.append((command, "codex", {"cwd": str(self.repo), "tool_name": "Bash",
                                                "tool_input": {"command": command}}, True))
        with ThreadPoolExecutor(max_workers=4) as pool:
            decisions = list(pool.map(lambda case: self.hook(case[1], case[2]), expected))
        for (label, _provider, _payload, blocked), decision in zip(expected, decisions):
            self.assertEqual(decision, blocked, label)

        (self.top / "calls.log").write_text("", encoding="utf8")
        self.assertFalse(self.hook("codex", {"cwd": str(self.other), "tool_name": "Bash",
                                             "tool_input": {"command": "git status"}}))
        self.assertEqual((self.top / "calls.log").read_text(encoding="utf8"), "")
        self.assertFalse(self.hook("codex", write))
        self.assertEqual((self.top / "calls.log").read_text(encoding="utf8").count("thread show"), 1)

        good = self.bb.threads["thr_1"]
        for section, values in (("thread", {"id": "thr_x"}), ("thread", {"projectId": "x"}),
                                ("thread", {"environmentId": "x"}), ("environment", {"hostId": "x"}),
                                ("environment", {"path": str(self.other)}), ("environment", {"path": None}),
                                ("environment", {"status": "error"}), ("thread", {"title": "#42 dev chip"})):
            self.publish({"thr_1": {**good, section: {**good[section], **values}}})
            self.assertTrue(self.hook("codex", write), (section, values))
        for response in ({}, {"thr_1": {"ok": False, "error": {"code": "thread_not_found"}}}):
            self.publish(response)
            self.assertTrue(self.hook("codex", write), response)
        self.publish(self.bb.threads)
        self.assertIsNotNone(hooks.evaluate_pre_tool(
            "codex", write, env={"BB_THREAD_ID": "thr_1"},
            bb_call=lambda *args: (_ for _ in ()).throw(subprocess.TimeoutExpired("bb", 15))))

        # A confirmed ordinary thread keeps normal authorization; ambiguous or broken ledgers do not.
        ordinary = {**good, "thread": {**good["thread"], "id": "thr_chat", "title": "Chat"}}
        self.publish({**self.bb.threads, "thr_chat": ordinary})
        self.assertFalse(self.hook("codex", write, thread="thr_chat"))
        state = self.state()
        dispatch.save_gate_state(self.repo, 42, {**state, "runs": state["runs"] * 2})
        self.assertTrue(self.hook("codex", write))
        dispatch.save_gate_state(self.repo, 42, {**state, "runs": [], "pending": state["runs"]})
        self.assertTrue(self.hook("codex", write))
        (self.repo / ".runtime/gates/issue-42.json").write_text("{", encoding="utf8")
        self.assertTrue(self.hook("codex", write))

    def test_custom_wave_completion_and_audit_lifecycle(self):
        # An invalid first author stays in history through the final audit.
        self.bb.thread_override = {"executionOptions": {"model": "gpt-6.3-astra"}}
        bad = self.dispatch()["thread_id"]
        self.bb.thread_override = {}
        # Only the retired row names this model: its replacement must request another one.
        requested = self.state()["runs"][0]["requested_model"]
        thread = self.dispatch(replace_thread=bad, avoid_models={requested})["thread_id"]
        self.assertNotIn(requested, (self.state()["runs"][-1]["model"], self.state()["runs"][0]["model"]))
        self.assertFalse(self.verify()["ok"])  # no outputs yet
        self.assertFalse(self.done(thread))
        for mutation in ('appendFileSync("src/ui/index.ts", "// x\\n");', 'writeFileSync("stray.txt", "x");',
                         'appendFileSync("src/ui/RatingChip.tsx", "// x\\n");'):
            self.write_custom(mutation)
            self.assertFalse(self.verify()["ok"], mutation)
            self.assertNotIn("receipt", self.state()["runs"][-1])
            self.restore()
        self.write_custom()
        _git(self.repo, "add", CUSTOM_FILES[0])
        (self.repo / CUSTOM_FILES[0]).write_bytes((self.repo / CUSTOM_FILES[0]).read_bytes() + b"\n")
        self.assertIn("Staged content", " ".join(self.verify()["errors"]))
        self.assertFalse(gates.verify_wave(self.repo, 42, task_ids=[], component_only=True, call=self.bb)["ok"])
        _git(self.repo, "add", CUSTOM_FILES[0])
        good = self.state()
        for broken in ({**good, "runs": [*good["runs"], {**good["runs"][-1], "thread_id": "thr_twin"}]},
                       {**good, "pending": [good["runs"][-1]]}):
            dispatch.save_gate_state(self.repo, 42, broken)
            self.assertFalse(self.verify()["ok"])
        dispatch.save_gate_state(self.repo, 42, good)
        result = self.verify()
        self.assertTrue(result["ok"], result)

        show = self.bb.threads[thread]["thread"]
        for values in ({"status": "active"}, {"status": "error", "archivedAt": 5}, {"status": "unknown"},
                       {"status": "idle", "archivedAt": True}, {"status": "idle", "archivedAt": "5"},
                       {"status": "idle", "title": "other"}):
            before = dict(show)
            show.update(values)
            self.assertFalse(self.done(thread), values)
            show.update(before)
        receipted = self.state()
        other_run = json.loads(json.dumps(receipted))
        other_run["runs"][-1]["receipt"]["thread_id"] = bad
        dispatch.save_gate_state(self.repo, 42, other_run)
        self.assertFalse(self.done(thread))
        dispatch.save_gate_state(self.repo, 42, receipted)
        (self.repo / "stray.txt").write_text("x\n", encoding="utf8")
        self.assertFalse(self.done(thread))
        (self.repo / "stray.txt").unlink()
        self.assertFalse(dispatch.record_verdict(self.repo, 42, thread, "PASS", call=self.bb))
        # Issue #4's recorded idle response (archivedAt null), bound to this run; then an archived idle one.
        recorded = json.loads(IDLE_FIXTURE.read_text(encoding="utf8"))["thread"]
        self.assertEqual((recorded["status"], recorded["archivedAt"]), ("idle", None))
        identity = {key: show[key] for key in ("id", "projectId", "environmentId", "providerId", "title")}
        for response in ({**recorded, **identity, "archivedAt": 5}, {**recorded, **identity}):
            dispatch.save_gate_state(self.repo, 42, receipted)
            self.bb.threads[thread]["thread"] = response
            self.assertTrue(self.done(thread), response)
        completed = self.state()["runs"][-1]
        self.assertEqual((completed["verdict"], completed["status"]), ("DONE", "done"))
        # A repeated wave check of a finished task fails and leaves its audit receipt alone.
        self.assertFalse(self.verify()["ok"])
        self.assertEqual(self.state()["runs"][-1], completed)
        self.assertEqual(gates.receipt_errors(self.repo, 42, completed, current=False), [])
        receipt = completed["receipt"]
        files = receipt["files"]
        for broken in ({"files": []}, {"snapshot": ""}, {"files": files[1:]}, {"files": [*files, "mod.py"]},
                       {"files": [files[0], *files]}):
            row = {**completed, "receipt": {**receipt, **broken}}
            self.assertEqual(gates.receipt_errors(self.repo, 42, row, current=False),
                             ["No valid wave receipt for chip"], broken)

        def denied():
            return hooks.evaluate_pre_tool(
                "codex", {"cwd": str(self.repo), "tool_name": "Write", "tool_input": {"file_path": CUSTOM_FILES[0]}},
                env={"BB_THREAD_ID": thread}, bb_call=self.bb)

        self.assertIn("read-only", denied())
        self.commit("Component")
        self.bb.rows = [self.bb.environment()]
        later = self.dispatch(component="meter-chip", files=[
            p.replace("RatingChip", "MeterChip").replace("rating-chip", "meter-chip") for p in CUSTOM_FILES])
        self.assertTrue(later["ok"], later)
        self.assertIn("read-only", denied())
        self.assertIn("No valid wave receipt", " ".join(gates.receipt_errors(self.repo, 42, self.state()["runs"][-1])))

        def audit():
            return gates.audit_run(self.repo, 42, base="origin/main", call=self.bb)

        self.assertIn("is not complete", " ".join(audit()["errors"]))
        dispatch.save_gate_state(self.repo, 42, {**self.state(), "runs": self.state()["runs"][:-1]})

        # Planning remains mandatory after component work, and Fast Track cannot replace it.
        (self.folder / "spec.md").write_text(self.spec.replace("full", "fast"), encoding="utf8")
        fast = dispatch.dispatch_role(self.repo, "dev", 42, dry_run=True, call=self.bb)
        self.assertIn("Missing plan.md", " ".join(fast["errors"]))
        (self.folder / "spec.md").write_text(self.spec, encoding="utf8")
        self.assertIn("Missing plan.md", " ".join(audit()["errors"]))
        (self.folder / "plan.md").write_text("UI: none\n", encoding="utf8")
        (self.folder / "tasks.md").write_text(
            "### core\n- Goal: page\n- Depends: none\n- Verification: tests\n- Files: `app.py`\n- Criteria: 1\n"
            "- Contracts: none\n", encoding="utf8")
        self.commit("Plan")
        head = _git(self.repo, "rev-parse", "HEAD")
        errors = " ".join(audit()["errors"])
        for missing in ("plan-review PASS", "qa PASS", "final-review PASS"):
            self.assertIn(missing, errors)
        rows = [{"role": role, "thread_id": f"thr_{role}", "provider": provider, "model": model, "sha": head,
                 "planning_hash": dispatch.planning_digest(self.repo, 42)}
                for role, provider, model in (("plan-review", "codex", "model-plan"),
                                              ("qa", "claude-code", "model-qa"),
                                              ("final-review", "codex", "model-final"))]
        for row in rows:
            data = self.bb.thread(row["thread_id"], f"#42 {row['role']}", row["provider"], row["model"])
            data["thread"]["status"] = "idle"
            self.bb.threads[row["thread_id"]] = data
        complete = {"issue": 42, "runs": [*self.state()["runs"], *rows]}
        dispatch.save_gate_state(self.repo, 42, complete)

        def with_output(*args):
            if args[:2] == ("thread", "output"):
                label = "Verified" if args[2] == "thr_qa" else "Reviewed"
                return {"output": f"VERDICT: PASS\n{label} SHA: {head}\n"}
            return self.bb(*args)

        clean = gates.audit_run(self.repo, 42, base="origin/main", call=with_output)
        self.assertTrue(clean["ok"], clean)
        emptied = json.loads(json.dumps(complete))
        emptied["runs"][1]["receipt"].update(files=[], snapshot="")
        dispatch.save_gate_state(self.repo, 42, emptied)
        result = gates.audit_run(self.repo, 42, base="origin/main", call=with_output)
        self.assertIn("No valid wave receipt", " ".join(result["errors"]))
        # QA on the model the retired author was asked to use, although bb reported another one.
        self.bb.threads["thr_qa"]["executionOptions"]["model"] = requested
        reused = [{**r, "model": requested} if r["role"] == "qa" else r for r in complete["runs"]]
        dispatch.save_gate_state(self.repo, 42, {"issue": 42, "runs": reused})
        result = gates.audit_run(self.repo, 42, base="origin/main", call=with_output)
        self.assertIn("matches a Dev author model", " ".join(result["errors"]))
        for author in complete["runs"][:2]:  # retired invalid author and completed author
            data = self.bb.threads["thr_qa"]["executionOptions"]
            data["model"] = author["model"]
            reused = [{**r, "model": author["model"]} if r["role"] == "qa" else r for r in complete["runs"]]
            dispatch.save_gate_state(self.repo, 42, {"issue": 42, "runs": reused})
            result = gates.audit_run(self.repo, 42, base="origin/main", call=with_output)
            self.assertIn("matches a Dev author model", " ".join(result["errors"]))

    def test_affect_wave_preserves_registry_provenance(self):
        theme = "design-system/src/styles/affect-theme.css"
        self.assertTrue(self.dispatch(component_kind="affect", files=[*AFFECT_FILES, theme])["ok"])
        design = self.repo / "design-system"
        _edit(self.repo, "design-system/scripts/affect-registry.mjs", '"badge",', '"badge", "rating-chip",')
        script = self.top / "import.mjs"
        script.write_text(IMPORT_SCRIPT, encoding="utf8")
        subprocess.run(["node", str(script), design.as_posix()], check=True, capture_output=True)
        lock_path = design / "affect/registry.lock.json"
        entry = json.loads(lock_path.read_text(encoding="utf8"))["items"][-1]
        _edit(self.repo, "design-system/affect/README.md", "| `text-field` |",
              f"| `rating-chip` | Classic | [Registry item]({entry['url']}) | `{entry['upstreamSha256']}` | "
              f"{entry['retrieved']} |\n| `text-field` |")
        _edit(self.repo, "design-system/verify_affect.py", '    "badge": ".ui-bdg",\n',
              '    "badge": ".ui-bdg",\n    "rating-chip": ".ui-rtg",\n')
        _edit(self.repo, CATALOG_PATH, 'from "../ui/ChoiceMenu";\n',
              'from "../ui/ChoiceMenu";\nimport { RatingChip } from "../ui/affect/rating-chip";\n')
        specimen = ('      <RegistrySpecimen name="rating-chip" title="Rating chip">\n        <RatingChip />\n'
                    '      </RegistrySpecimen>\n\n')
        _edit(self.repo, CATALOG_PATH, HAND_BUILT, specimen + HAND_BUILT)
        result = self.verify()
        self.assertTrue(result["ok"], result)

        catalog = (self.repo / CATALOG_PATH).read_bytes()
        for old, new in (("<RatingChip />", "<SelectField />"), (specimen, ""),
                         ("<RatingChip />", '{"<RatingChip />"}'), ("<RatingChip />", "<RatingChip-demo />"),
                         ("function Components(", "function Other(")):
            _edit(self.repo, CATALOG_PATH, old, new)
            self.assertFalse(self.verify()["ok"], (old, new))
            (self.repo / CATALOG_PATH).write_bytes(catalog)
        styles = (self.repo / theme).read_bytes()
        (self.repo / theme).write_bytes(styles + b"\n:root:not(.ui-rtg) { display: none; }\n")
        self.assertIn("does not target only .ui-rtg", " ".join(self.verify()["errors"]))
        (self.repo / theme).write_bytes(styles)
        readme = (design / "affect/README.md").read_bytes()
        for old, new in (("| Classic |", "| Other |"), (f"({entry['url']})", f"({entry['url']}.bak)"),
                         (entry["upstreamSha256"], "0" * 64), (f"| {entry['retrieved']} |", "| 2020-01-01 |")):
            row = next(line for line in readme.decode().splitlines() if line.startswith("| `rating-chip` |"))
            self.assertIn(old, row)
            _edit(self.repo, "design-system/affect/README.md", row, row.replace(old, new))
            self.assertIn("does not match its lock entry", " ".join(self.verify()["errors"]), (old, new))
            (design / "affect/README.md").write_bytes(readme)
        lock = lock_path.read_bytes()
        # The offline import check and name equality accept this; only preservation rejects it.
        _edit(self.repo, "design-system/affect/registry.lock.json", "2026-12-20", "2020-01-01")
        subprocess.run(["node", "scripts/affect-import.mjs", "--check"], cwd=design, check=True, capture_output=True)
        self.assertEqual(gates._registry_equality_errors(self.repo), [])
        self.assertIn("registry.lock.json", " ".join(self.verify()["errors"]))
        parsed = json.loads(lock)
        items = parsed["items"]
        for changed in ({**parsed, "registry": "x"}, {**parsed, "items": items[1:]},
                        {**parsed, "items": [items[1], items[0], *items[2:]]},
                        {**parsed, "items": [*items, items[-1]]}):
            lock_path.write_text(json.dumps(changed), encoding="utf8")
            self.assertFalse(self.verify()["ok"])
        lock_path.write_bytes(lock.replace(b'"items"', b'"stylesheet": "x",\n  "items"'))
        self.assertFalse(self.verify()["ok"])
        lock_path.write_bytes(lock)
        self.assertTrue(self.verify()["ok"])


class ComponentContentTests(unittest.TestCase):
    """Reported bypasses of the shared-file rules, applied to the real catalog and theme."""

    def test_specimen_must_render_the_imported_element(self):
        old = (SOURCE_ROOT / CATALOG_PATH).read_text(encoding="utf8")
        imported = old.replace('from "../ui/ChoiceMenu";\n',
                               'from "../ui/ChoiceMenu";\nimport { RatingChip } from "../ui/RatingChip";\n', 1)

        def errors(body):
            specimen = f'      <Specimen title="Rating chip">\n        {body}\n      </Specimen>\n\n'
            new = imported.replace(HAND_BUILT, specimen + HAND_BUILT, 1)
            return gates._catalog_errors(old, new, "custom", "rating-chip", set())

        for body in ("<RatingChip />", "{[1].map(n => <RatingChip key={n} />)}"):
            self.assertEqual(errors(body), [], body)
        for body in ('{"<RatingChip />"}', "<RatingChip-demo />", "<RatingChip.Demo />", "{/* <RatingChip /> */}",
                     "{`<RatingChip />`}", "{((RatingChip) => <RatingChip />)(Card)}"):
            self.assertEqual(errors(body), ["the new specimen does not render RatingChip"], body)

    def test_theme_rules_cannot_reach_outside_the_component(self):
        old = (SOURCE_ROOT / "design-system/src/styles/affect-theme.css").read_text(encoding="utf8")

        def errors(rule):
            return gates._theme_errors(old, f"{old}\n{rule}\n", ".ui-rtg")

        for selector in ('[data-theme="dark"] .ui-rtg', ".ui-rtg > span", ".ui-rtg span + em"):
            self.assertEqual(errors(f"{selector} {{ display: none; }}"), [], selector)
        for rule in (*(f"{selector} {{ display: none; }}" for selector in (
                ":root:not(.ui-rtg)", ".ui-rtg ~ *", ".ui-rtg + p", "body:has(> .ui-rtg)", ":is(.ui-rtg, :root)")),
                ".ui-rtg { :root & { display: none; } }"):
            self.assertIn("does not target only .ui-rtg", " ".join(errors(rule)), rule)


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


def load_tests(loader, standard_tests, pattern):
    """Run each component scenario in its own interpreter, several at once.

    Every scenario has its own clone and mostly waits on subprocesses. Threads cannot share them,
    because they patch the process environment and modules. A test selected by name runs in process.
    """
    names = loader.getTestCaseNames(ComponentDispatchTests)
    running, unread, cleanups = {}, set(names), []

    def child(name, env):
        target = f"orchestrator.test_dispatch_and_hooks.ComponentDispatchTests.{name}"
        return subprocess.run([sys.executable, "-B", "-m", "unittest", target], cwd=SOURCE_ROOT, env=env,
                              capture_output=True, text=True, encoding="utf8", errors="replace", timeout=280)

    def start():
        tmp = TemporaryDirectory()
        cleanups.append(tmp.cleanup)
        root = Path(os.path.realpath(tmp.name))
        _component_baseline(root)
        env = {**os.environ, BASELINE_ENV: str(root)}
        pool = ThreadPoolExecutor(max_workers=min(4, os.cpu_count() or 1))
        running.update({name: pool.submit(child, name, env) for name in names})
        pool.shutdown(wait=False)

    def scenario(name):
        def run():
            try:
                proc = running[name].result()
            finally:
                unread.discard(name)
                if not unread:
                    cleanups.pop()()
            if proc.returncode or "Ran 1 test" not in proc.stderr:
                raise AssertionError(f"{name} failed in its interpreter:\n{proc.stdout}\n{proc.stderr}")

        run.__name__ = f"ComponentDispatchTests.{name}"
        return unittest.FunctionTestCase(run)

    class Suite(unittest.TestSuite):
        def run(self, result, debug=False):
            if names:
                start()  # The scenarios run while the tests below run in this process.
            return super().run(result, debug)

    suite = Suite(loader.loadTestsFromTestCase(case) for case in (DispatchAndGatesTests, ComponentContentTests, HooksTests))
    suite.addTests(scenario(name) for name in names)
    return suite
