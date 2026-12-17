"""Task plans, parallel waves, file ownership and QA reopening, without models or network."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import threading
import time
import unittest

from . import tasks
from .backend import ROLE_PROMPTS, build_prompt
from .graph import Budget, Journal, run

CRITERIA = ["Users can save a draft.", "Drafts survive a restart."]


def card(tid, files, depends=(), criteria=(1,)):
    return dict(id=tid, goal=f"Deliver {tid}", files=list(files), depends=list(depends),
                criteria=list(criteria), tests=[f"Verify {tid}"])


def block(*cards):
    return "Plan\n```json tasks\n" + json.dumps(list(cards)) + "\n```"


class PlanTests(unittest.TestCase):
    def test_valid_plan(self):
        plan = tasks.parse(block(card("api", ["api.py"]), card("ui", ["ui.ts"], ["api"], [2])), CRITERIA)
        self.assertEqual([t["id"] for t in plan], ["api", "ui"])

    def test_rejections(self):
        cases = {
            "no block": "Plan without tasks",
            "no technical plan": block(card("a", ["a.py"], criteria=(1, 2)))[5:],
            "no tests": block(dict(card("a", ["a.py"], criteria=(1, 2)), tests=[])),
            "no criteria": block(card("a", ["a.py"], criteria=(1, 2)), card("b", ["b.py"], criteria=())),
            "two blocks": block(card("a", ["a.py"], criteria=(1, 2))) * 2,
            "shared file": block(card("a", ["x.py"]), card("b", ["X.py"], criteria=(2,))),
            "cycle": block(card("a", ["a.py"], ["b"]), card("b", ["b.py"], ["a"], [2])),
            "unknown dependency": block(card("a", ["a.py"], ["z"], [1, 2])),
            "uncovered criterion": block(card("a", ["a.py"])),
            "escaping path": block(card("a", ["../a.py"], criteria=(1, 2))),
            "absolute path": block(card("a", ["/etc/passwd"], criteria=(1, 2))),
            "too many files": block(card("a", [f"f{i}.py" for i in range(9)], criteria=(1, 2))),
            "bad criterion": block(card("a", ["a.py"], criteria=(1, 3))),
            "extra key": block(dict(card("a", ["a.py"], criteria=(1, 2)), owner="me")),
        }
        for name, summary in cases.items():
            with self.subTest(name), self.assertRaises(ValueError):
                tasks.parse(summary, CRITERIA)

    def test_rejections_name_the_field_and_length(self):
        cases = {
            "a: test 2 has 501 characters, max 500": dict(tests=["ok", "y" * 501]),
            "a: test 1 must be a non-empty string": dict(tests=[" "]),
            "a: tests must be a non-empty list": dict(tests=[]),
            "a: goal has 2001 characters, max 2000": dict(goal="g" * 2001),
            "a: goal must be a non-empty string": dict(goal=""),
        }
        for message, change in cases.items():
            with self.subTest(message), self.assertRaisesRegex(ValueError, "^" + message):
                tasks.parse(block(dict(card("a", ["a.py"], criteria=(1, 2)), **change)), CRITERIA)

    def test_task_too_large_for_one_context(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "big.py").write_bytes(b"x" * (tasks.CONTEXT_TOKENS * 4 + 4))
            with self.assertRaises(ValueError):
                tasks.parse(block(card("a", ["big.py"], criteria=(1, 2))), CRITERIA, Path(tmp))

    def test_waves_respect_dependencies_and_width(self):
        plan = [card(f"t{i}", [f"f{i}.py"]) for i in range(4)] + [card("last", ["z.py"], ["t0"])]
        status = {t["id"]: "pending" for t in plan}
        self.assertEqual([t["id"] for t in tasks.ready(plan, status)], ["t0", "t1", "t2"])
        status.update(t0="done", t1="done", t2="done")
        self.assertEqual([t["id"] for t in tasks.ready(plan, status)], ["t3", "last"])

    def test_outside_ownership(self):
        task = card("a", ["a.py"])
        self.assertEqual(tasks.outside(task, tasks.delta({}, {"a.py": b"1"})), [])
        self.assertEqual(tasks.outside(task, tasks.delta({}, {"a.py": b"1", "b.py": b"2"})), ["b.py"])
        self.assertEqual(tasks.outside(task, tasks.delta({"b.py": b"1"}, {"b.py": b"1"})), [])
        self.assertEqual(tasks.outside(task, tasks.delta({}, {"A.py": b"1"})), ["A.py"])

    def test_wave_never_shares_a_file(self):
        plan = [card("a", ["x.py"]), card("fix-1", ["x.py", "y.py"])]
        self.assertEqual([t["id"] for t in tasks.ready(plan, {"a": "pending", "fix-1": "pending"})], ["a"])

    def test_plan_rejects_protected_linked_and_existing_test_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tests").mkdir()
            (root / "tests" / "test_old.py").write_text("")
            for name in ("orchestrator/checks.py", ".github/workflows/x.yml", ".env", "tests/test_old.py"):
                with self.subTest(name), self.assertRaises(ValueError):
                    tasks.parse(block(card("a", [name], criteria=(1, 2))), CRITERIA, root)
            tasks.parse(block(card("a", ["tests/test_new.py"], criteria=(1, 2))), CRITERIA, root)

    @unittest.skipUnless(hasattr(__import__("_winapi") if __import__("os").name == "nt" else object,
                             "CreateJunction"), "Windows junctions only")
    def test_plan_rejects_paths_through_a_junction(self):
        import _winapi
        with tempfile.TemporaryDirectory() as inside, tempfile.TemporaryDirectory() as outside:
            _winapi.CreateJunction(outside, str(Path(inside) / "vendor"))
            with self.assertRaises(ValueError):
                tasks.parse(block(card("a", ["vendor/file.py"], criteria=(1, 2))), CRITERIA, Path(inside))

    def test_plan_rejects_file_directory_collisions_and_fix_ids(self):
        with self.assertRaises(ValueError):
            tasks.parse(block(card("a", ["pkg/item.py"]), card("b", ["pkg"], criteria=(2,))), CRITERIA)
        with self.assertRaises(ValueError):
            tasks.parse(block(card("fix-api", ["a.py"], criteria=(1, 2))), CRITERIA)
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "pkg").write_text("")
            with self.assertRaises(ValueError):
                tasks.parse(block(card("a", ["pkg/item.py"], criteria=(1, 2))), CRITERIA, Path(tmp))

    def test_restored_file_keeps_its_base_contents(self):
        changes = tasks.delta({"feature.py": b"changed"}, {}, read=lambda name: b"base")
        self.assertEqual(changes, {"feature.py": b"base"})

    def test_report_with_a_malformed_row_uses_the_fix_path(self):
        plan = [card("api", ["api.py"]), card("ui", ["ui.ts"], criteria=(2,))]
        status = {"api": "done", "ui": "done"}
        rows = [dict(criterion=CRITERIA[0], verdict="FAIL", evidence="x"), dict(verdict="PASS", evidence="y")]
        self.assertEqual(tasks.reopen(plan, status, CRITERIA, json.dumps(rows), 1), ["fix-1"])

    def test_rows_without_evidence_use_the_fix_path(self):
        plan = [card("api", ["api.py"]), card("ui", ["ui.ts"], criteria=(2,))]
        status = {"api": "done", "ui": "done"}
        rows = [dict(criterion=CRITERIA[0], verdict="FAIL", evidence="x"), dict(criterion=CRITERIA[1], verdict="PASS")]
        self.assertEqual(tasks.reopen(plan, status, CRITERIA, json.dumps(rows), 1), ["fix-1"])

    def test_reopened_task_gets_its_own_finding_even_after_long_evidence(self):
        report = [dict(criterion=CRITERIA[0], verdict="PASS", evidence="x" * 20000),
                  dict(criterion=CRITERIA[1], verdict="FAIL", evidence="lost on restart")]
        text = tasks.findings(report, CRITERIA, card("ui", ["ui.ts"], criteria=(2,)))
        self.assertEqual(json.loads(text), [dict(criterion=2, evidence="lost on restart")])
        self.assertEqual(json.loads(tasks.findings(report, CRITERIA, card("api", ["api.py"]))), [])

    def test_findings_keep_every_row_and_valid_json(self):
        criteria = ["one", "two", "three"]
        report = [dict(criterion=c, verdict="FAIL", evidence='"a"\n' * 950) for c in criteria[:2]]
        report.append(dict(criterion="three", verdict="FAIL", evidence="MARKER"))
        text = tasks.findings(report, criteria, card("t", ["t.py"], criteria=(1, 2, 3)))
        rows = json.loads(text)
        self.assertEqual([r["criterion"] for r in rows], [1, 2, 3])
        self.assertEqual(rows[2]["evidence"], "MARKER")
        self.assertLessEqual(len(text), tasks.QA_CHARS + 2)
        huge = ["short criterion", '"' * 6100]
        report = [dict(criterion=c, verdict="FAIL", evidence="e" * 5000) for c in huge]
        text = tasks.findings(report, huge, card("t", ["t.py"], criteria=(1, 2)))
        self.assertLessEqual(len(text), tasks.QA_CHARS + 2)
        self.assertTrue(all(r["evidence"] for r in json.loads(text)))

    def test_fit_always_stays_within_the_limit(self):
        many = [dict(criterion=i, evidence="e") for i in range(400)]
        self.assertLessEqual(len(tasks.fit(many, 1000)), 1000)
        rows = [dict(criterion=i, verdict="FAIL", evidence="x" * 2000) for i in range(7)]
        text = tasks.fit(rows, 12000)
        self.assertLessEqual(len(text), 12000)
        self.assertTrue(all(r["evidence"] for r in json.loads(text)))

    def test_fit_fallback_lists_only_failed_rows(self):
        rows = [dict(criterion=f"Check {i:03}", verdict="PASS" if i else "FAIL", evidence="ok") for i in range(250)]
        data = json.loads(tasks.fit(rows, 12000))
        self.assertEqual(data["failed"], ["Check 000"])
        self.assertEqual(len(data["passed"]), 249)
        passing = [dict(row, verdict="PASS") for row in rows]
        data = json.loads(tasks.fit(passing, 12000))
        self.assertEqual((data["failed"], len(data["passed"])), ([], 250))

    def test_fit_fallback_uses_numbers_for_long_criteria(self):
        long = ['"' * 3100 + "a", '"' * 3100 + "b"]
        rows = [dict(criterion=c, verdict="PASS", evidence="ok") for c in long]
        data = json.loads(tasks.fit(rows, 12000, long))
        self.assertEqual((data["failed"], data["passed"]), ([], [1, 2]))
        names = [f"Check {i:03} " + "x" * 103 for i in range(100)]
        names[-1] += "x" * 225
        rows = [dict(criterion=c, verdict="FAIL", evidence="checked") for c in names]
        text = tasks.fit(rows, 12000, names)
        self.assertLessEqual(len(text), 12000)
        self.assertEqual(len(json.loads(text)["failed"]), 100)

    def test_escaped_quote_does_not_leak_a_secret_tail(self):
        from orchestrator.graph import SECRET
        for text in ('{"password":"alpha\\"SYNTHETIC_TAIL"}', "{'token': 'a\\'SYNTHETIC_TAIL'}",
                     '{"key": "unterminated SYNTHETIC_TAIL', 'password: "alpha\\\nSYNTHETIC_TAIL"'):
            self.assertNotIn("SYNTHETIC_TAIL", SECRET.sub("[redacted]", text), text)

    def test_plan_path_must_match_existing_case(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "phone.py").write_text("")
            if (Path(tmp) / "Phone.py").exists():  # only a case-insensitive filesystem can collide
                with self.assertRaises(ValueError):
                    tasks.parse(block(card("a", ["Phone.py"], criteria=(1, 2))), CRITERIA, Path(tmp))
            tasks.parse(block(card("a", ["phone.py"], criteria=(1, 2))), CRITERIA, Path(tmp))

    def test_malformed_dependency_is_a_plan_error(self):
        with self.assertRaises(ValueError):
            tasks.parse(block(card("a", ["a.py"], criteria=(1, 2)), card("b", ["b.py"], [["a"]])), CRITERIA)

    def test_partially_unknown_failures_use_the_fix_path(self):
        plan = [card("api", ["api.py"]), card("ui", ["ui.ts"], criteria=(2,))]
        status = {"api": "done", "ui": "done"}
        rows = [dict(criterion=CRITERIA[0], verdict="FAIL", evidence="x"),
                dict(criterion="misspelled", verdict="FAIL", evidence="y")]
        self.assertEqual(tasks.reopen(plan, status, CRITERIA, json.dumps(rows), 1), ["fix-1"])

    def test_oversized_fix_reopens_every_planned_task(self):
        plan = [card("api", ["api.py"]), card("ui", ["ui.ts"], criteria=(2,))]
        status = {"api": "done", "ui": "done"}
        again = tasks.reopen(plan, status, CRITERIA, None, 1, fits=lambda task: False)
        self.assertEqual((again, len(plan)), (["api", "ui"], 2))

    def test_reopen_only_failed_criteria(self):
        plan = [card("api", ["api.py"]), card("ui", ["ui.ts"], criteria=(2,))]
        status = {"api": "done", "ui": "done"}
        rows = [dict(criterion=CRITERIA[0], verdict="PASS", evidence="ok"),
                dict(criterion=CRITERIA[1], verdict="FAIL", evidence="lost on restart")]
        self.assertEqual(tasks.reopen(plan, status, CRITERIA, json.dumps(rows), 1), ["ui"])
        self.assertEqual(status, {"api": "done", "ui": "pending"})

    def test_unmapped_failure_adds_one_fix_task(self):
        plan = [card("api", ["api.py"]), card("ui", ["ui.ts"], criteria=(2,))]
        status = {"api": "done", "ui": "done"}
        self.assertEqual(tasks.reopen(plan, status, CRITERIA, "Failed automated checks", 1), ["fix-1"])
        self.assertEqual(plan[-1]["files"], ["api.py", "ui.ts"])
        self.assertEqual(status["fix-1"], "pending")


class Workspace:
    """A fake checkout and scripted roles. Dev agents write the files their task names."""

    def __init__(self, root, plan, *, stray=False, qa=None):
        self.root, self.plan, self.stray = root, plan, stray
        self.qa = qa or []
        self.running = 0
        self.peak = 0
        self.lock = threading.Lock()
        self.contexts = []

    def read_issue(self):
        body = "## Acceptance criteria\n" + "\n".join(f"- [ ] {c}" for c in CRITERIA)
        return dict(number=7, title="Drafts", labels=["feature"], body=body)

    def changes(self, tree=None):
        return {p.name: p.read_bytes() for p in (tree or self.root).glob("*.py")}

    def tree_path(self):
        return self.root

    @contextmanager
    def isolate(self):
        with tempfile.TemporaryDirectory() as tmp:
            for path in self.root.glob("*.py"):
                shutil.copyfile(path, Path(tmp) / path.name)
            yield Path(tmp)

    def apply(self, files):
        for name, data in files.items():
            if data is None:
                (self.root / name).unlink()
            else:
                (self.root / name).write_bytes(data)

    def at(self, tree):
        def agent(*args):
            return self(*args, tree=tree)
        return agent

    def snapshot(self):
        data = {k: v.decode() for k, v in self.changes().items()}
        return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()

    def checks(self):
        return [{"command": "fake", "exit_code": 0}]

    def publish(self, summary, digest):
        return dict(pr_url="", dev_url="", sha="")

    def __call__(self, stage, context, usd, tokens, timeout, tree=None):
        summary = "OK"
        if stage == "pm":
            summary = ("## Goal\nDrafts\n## Acceptance criteria\n" + "\n".join(f"- [ ] {c}" for c in CRITERIA)
                       + "\n## Out of scope\nNone\n## Constraints\nNone")
            summary += "\n## Implementation plan\nUI: none\n" + block(*self.plan)
        if stage == "dev":
            self.contexts.append(context)
            with self.lock:
                self.running += 1
                self.peak = max(self.peak, self.running)
            time.sleep(0.05)
            for name in context["task"]["files"]:
                (tree / name).write_text(f"{context['task']['id']} {len(self.contexts)}")
            if self.stray:
                (tree / self.stray).write_text("x")
            with self.lock:
                self.running -= 1
        if stage == "qa":
            self.qa_context = context
            summary = self.qa.pop(0) if self.qa else json.dumps(
                [dict(criterion=c, verdict="PASS", evidence="tested") for c in CRITERIA])
            if summary.startswith("FAIL:"):
                return dict(verdict="fail", summary=summary[5:], tokens=1, cost_usd=0)
        return dict(verdict="pass", summary=summary, tokens=1, cost_usd=0)


class GraphWaveTests(unittest.TestCase):
    def start(self, workspace):
        journal = Journal(workspace.root / "run.db")
        self.addCleanup(journal.close)
        journal.start(workspace.read_issue(), Budget(1000, 5), "fixture")
        return journal, run(journal, workspace, workspace, workspace.checks, "fixture")

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_independent_tasks_run_in_parallel_with_only_their_card(self):
        plan = [card("a", ["a.py"]), card("b", ["b.py"], criteria=(2,)), card("c", ["c.py"], ["a", "b"])]
        workspace = Workspace(self.root, plan)
        journal, state = self.start(workspace)
        self.assertEqual(state["stage"], "await_dev")
        self.assertEqual(workspace.peak, 2)
        self.assertEqual([e.get("tasks") for e in journal.history() if e["stage"] == "dev"],
                         [["a", "b"], ["c"]])
        for context in workspace.contexts:
            self.assertEqual(set(context["outputs"]), {"pm"})
            self.assertEqual(context["issue"], {"number": 7, "title": "Drafts"})
            prompt = build_prompt("dev", context)
            n, = context["task"]["criteria"]
            self.assertIn(f"{n}. {CRITERIA[n-1]}", prompt)
            self.assertNotIn(CRITERIA[2-n], prompt)
            for heading in ("Goal", "Constraints", "Out of scope"):
                self.assertIn("## " + heading, prompt)
        self.assertEqual(state["technical_plan"], "Plan")
        self.assertEqual(state["tasks"], plan)
        for criterion in CRITERIA:
            self.assertIn(criterion, workspace.qa_context["outputs"]["pm"])

    def test_missing_shared_section_blocks_dev(self):
        with self.assertRaises(ValueError):
            tasks.shared_sections("## Goal\nDrafts\n## Acceptance criteria\n- [ ] Save")

    def test_unmapped_fix_gets_whole_spec(self):
        workspace = Workspace(self.root, [card("a", ["a.py"], criteria=(1, 2))], qa=["FAIL:broken"])
        _, state = self.start(workspace)
        fix = workspace.contexts[-1]
        self.assertEqual(fix["task"]["id"], "fix-1")
        self.assertEqual(fix["outputs"]["pm"], state["outputs"]["pm"])

    def test_task_writing_another_file_escalates(self):
        workspace = Workspace(self.root, [card("a", ["a.py"], criteria=(1, 2))], stray="stray.py")
        _, state = self.start(workspace)
        self.assertEqual((state["stage"], state["summary"]), ("escalate", "Task a changed files it does not own"))
        self.assertFalse((self.root / "stray.py").exists())

    def test_parallel_task_cannot_overwrite_a_sibling(self):
        plan = [card("a", ["a.py"]), card("b", ["b.py"], criteria=(2,))]
        workspace = Workspace(self.root, plan, stray="b.py")
        _, state = self.start(workspace)
        self.assertEqual(state["stage"], "escalate")
        self.assertFalse((self.root / "b.py").exists())

    def test_deleting_an_unowned_file_is_caught(self):
        self.assertEqual(tasks.outside(card("a", ["a.py"]), tasks.delta({"old.py": b"x"}, {})), ["old.py"])
        self.assertEqual(tasks.delta({}, {"gone.py": None}), {"gone.py": None})

    def test_qa_failure_reruns_only_the_failed_task(self):
        rows = [dict(criterion=CRITERIA[0], verdict="PASS", evidence="ok"),
                dict(criterion=CRITERIA[1], verdict="FAIL", evidence="lost on restart")]
        plan = [card("a", ["a.py"]), card("b", ["b.py"], criteria=(2,))]
        workspace = Workspace(self.root, plan, qa=["FAIL:" + json.dumps(rows)])
        journal, state = self.start(workspace)
        self.assertEqual(state["stage"], "await_dev")
        self.assertEqual([e.get("tasks") for e in journal.history() if e["stage"] == "dev"],
                         [["a", "b"], ["b"]])
        retry = workspace.contexts[-1]
        self.assertNotIn(CRITERIA[0], build_prompt("dev", retry))
        self.assertEqual(json.loads(retry["outputs"]["qa"]), [dict(criterion=2, evidence="lost on restart")])

    def test_invalid_plan_returns_to_planner(self):
        workspace = Workspace(self.root, [card("a", ["a.py"])])  # criterion 2 uncovered
        journal, state = self.start(workspace)
        self.assertEqual(state["stage"], "escalate")
        # One free format repair, then two counted retries.
        self.assertEqual([e["target"] for e in journal.history()],
                         ["pm", "pm", "pm", "pm", "escalate"])
        self.assertEqual(state["summary"], "Invalid task plan")

    def test_rejected_plan_is_repaired_without_a_retry(self):
        long = dict(card("a", ["a.py"], criteria=(1, 2)), tests=["x" * 547])
        seen = []

        class Repairing(Workspace):
            def __call__(self, stage, context, *args, **kwargs):
                if stage == "pm":
                    seen.append(dict(context["outputs"]))
                    if len(seen) == 4:
                        self.plan = [card("a", ["a.py"], criteria=(1, 2))]
                return super().__call__(stage, context, *args, **kwargs)
        workspace = Repairing(self.root, [long])
        _, state = self.start(workspace)
        self.assertEqual(state["stage"], "await_dev")
        self.assertEqual(state["retries"], 0)
        feedback = seen[3]["implementation_plan"]
        self.assertIn("a: test 1 has 547 characters, max 500", feedback)
        self.assertIn("Fix only this error", feedback)
        self.assertIn('"x' + "x" * 546 + '"', feedback)
        prompt = " ".join(ROLE_PROMPTS["pm"].split())
        self.assertIn("at most 500 characters", prompt)
        self.assertIn("at most 2000 characters", prompt)


class BbWaveTests(unittest.TestCase):
    def test_every_parallel_dev_is_verified(self):
        import itertools
        import os
        from unittest.mock import patch
        from . import bb
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, EB_BB_USD_PER_MTOK="1"))
        counter = itertools.count()
        for reuse in (False, True):
            with self.subTest(reuse=reuse):
                workspace = Workspace(root, [card("a", ["a.py"]), card("b", ["b.py"], criteria=(2,))])

                class Agent:
                    def __call__(self, stage, context, *args, tree=None, workspace=workspace, reuse=reuse):
                        result = workspace(stage, context, *args, tree=tree)
                        thread = "thr_same" if reuse and stage == "dev" else f"thr_{next(counter)}"
                        spec = bb.candidates(bb.routes()[stage])[0]
                        return dict(result, estimated=True, execution=dict(spec, thread=thread, route="primary"))

                    def at(self, tree):
                        return lambda *args: self(*args, tree=tree)
                agent = Agent()
                journal = Journal(root / f"bb-{reuse}.db")
                self.addCleanup(journal.close)
                journal.start(workspace.read_issue(), Budget(1000, 5), "bb")
                state = run(journal, workspace, agent, workspace.checks, "bb", max_steps=4)
                dev = [e for e in journal.history() if e["stage"] == "dev"][0]
                if reuse:
                    self.assertEqual(state["stage"], "escalate")
                else:
                    self.assertEqual(state["stage"], "qa")
                    self.assertEqual(len(dev["execution"]), 2)
                    for context in workspace.contexts:
                        self.assertNotIn("body", context["issue"])
                        prompt = build_prompt("dev", context)
                        for n, criterion in enumerate(CRITERIA, 1):
                            self.assertEqual(criterion in prompt, n in context["task"]["criteria"])

    def test_wave_charges_every_result_before_failing(self):
        import os
        from unittest.mock import patch
        from . import bb
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, EB_BB_USD_PER_MTOK="1"))
        plan = [card("a", ["a.py"]), card("b", ["b.py"], criteria=(2,)), card("c", ["c.py"])]
        workspace = Workspace(root, plan)
        seen = iter(range(100))

        class Agent:
            def __call__(self, stage, context, *args, tree=None):
                result = workspace(stage, context, *args, tree=tree)
                tid = context.get("task", {}).get("id")
                if tid == "c":
                    error = RuntimeError("limit")
                    error.known_tokens = 5
                    raise error
                thread = "thr_old" if tid == "a" else f"thr_{next(seen)}"
                spec = bb.candidates(bb.routes()[stage])[0]
                return dict(result, tokens=10, estimated=True,
                            execution=dict(spec, thread=thread, route="primary"))

            def at(self, tree):
                return lambda *args: self(*args, tree=tree)
        journal = Journal(root / "charge.db")
        self.addCleanup(journal.close)
        journal.start(workspace.read_issue(), Budget(1000, 5), "bb")
        state = journal.load()
        state["threads"].append("thr_old")
        journal.save(state)
        state = run(journal, workspace, Agent(), workspace.checks, "bb", max_steps=4)
        dev = [e for e in journal.history() if e["stage"] == "dev"][0]
        self.assertEqual(state["stage"], "escalate")
        # a and b are charged 10 each even though a reused a thread; c's known 5 tokens are kept.
        self.assertEqual(dev["tokens"], 25)


    def test_rejected_changes_keep_the_task_usage(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        workspace = Workspace(root, [card("a", ["a.py"], criteria=(1, 2))])
        changes = workspace.changes

        def failing(tree=None):
            if tree is not None and tree != root and workspace.contexts:
                raise RuntimeError("Protected verification path")
            return changes(tree)
        workspace.changes = failing
        journal = Journal(root / "usage.db")
        self.addCleanup(journal.close)
        journal.start(workspace.read_issue(), Budget(1000, 5), "fixture")
        state = run(journal, workspace, workspace, workspace.checks, "fixture", max_steps=4)
        dev = [e for e in journal.history() if e["stage"] == "dev"][0]
        self.assertEqual((state["stage"], dev["tokens"]), ("escalate", 1))

    def test_task_that_outgrew_a_context_is_not_dispatched(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        workspace = Workspace(root, [card("a", ["a.py"], criteria=(1, 2))])
        journal = Journal(root / "size.db")
        self.addCleanup(journal.close)
        journal.start(workspace.read_issue(), Budget(1000, 5), "fixture")
        run(journal, workspace, workspace, workspace.checks, "fixture", max_steps=3)
        (root / "a.py").write_bytes(b"x" * (tasks.CONTEXT_TOKENS * 4 + 4))
        state = run(journal, workspace, workspace, workspace.checks, "fixture", max_steps=1)
        self.assertEqual(state["summary"], "A task outgrew one context window")


    def test_stored_report_drops_extra_fields_and_needs_a_failed_row(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        extra = [dict(criterion=CRITERIA[0], verdict="PASS", evidence="ok", debug={"password": "synthetic-example"}),
                 dict(criterion=CRITERIA[1], verdict="FAIL", evidence="lost")]
        all_pass = [dict(criterion=c, verdict="PASS", evidence="blocker noted") for c in CRITERIA]
        for name, report, expect in (("extra", extra, ["criterion", "evidence", "verdict"]), ("pass", all_pass, None)):
            with self.subTest(name):
                workspace = Workspace(root, [card("a", ["a.py"]), card("b", ["b.py"], criteria=(2,))],
                                      qa=["FAIL:" + json.dumps(report)])
                journal = Journal(root / f"{name}.db")
                self.addCleanup(journal.close)
                journal.start(workspace.read_issue(), Budget(1000, 5), "fixture")
                state = run(journal, workspace, workspace, workspace.checks, "fixture", max_steps=5)
                self.assertNotIn("synthetic-example", json.dumps(state))
                self.assertNotIn("debug", state["outputs"]["qa"])
                stored = state.get("qa_report")
                self.assertEqual(sorted(stored[0]) if stored else None, expect)


    def test_passing_qa_output_stays_within_the_cap(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        rows = [dict(criterion=c, verdict="PASS", evidence="\x01" * 3000) for c in CRITERIA]
        workspace = Workspace(root, [card("a", ["a.py"]), card("b", ["b.py"], criteria=(2,))],
                              qa=[json.dumps(rows)])
        journal = Journal(root / "cap.db")
        self.addCleanup(journal.close)
        journal.start(workspace.read_issue(), Budget(1000, 5, retries=0), "fixture")
        state = run(journal, workspace, workspace, workspace.checks, "fixture")
        self.assertLessEqual(len(state["outputs"]["qa"]), 12000)
        self.assertEqual(len(json.loads(state["outputs"]["qa"])), len(CRITERIA))

    def test_qa_output_is_sanitized_even_at_the_retry_limit(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        rows = [dict(criterion=CRITERIA[0], verdict="FAIL", debug="extra marker",
                     evidence='config {"password": "synthetic value"}'),
                dict(criterion=CRITERIA[1], verdict="PASS", evidence="ok")]
        workspace = Workspace(root, [card("a", ["a.py"]), card("b", ["b.py"], criteria=(2,))],
                              qa=["FAIL:" + json.dumps(rows)] * 3)
        journal = Journal(root / "limit.db")
        self.addCleanup(journal.close)
        journal.start(workspace.read_issue(), Budget(1000, 5, retries=0), "fixture")
        state = run(journal, workspace, workspace, workspace.checks, "fixture")
        self.assertEqual(state["stage"], "escalate")
        dump = json.dumps(state)
        self.assertNotIn("extra marker", dump)
        self.assertNotIn("synthetic value", dump)
        self.assertNotIn("value", json.loads(state["outputs"]["qa"])[0]["evidence"])
