"""Task plans, parallel waves, file ownership and QA reopening, without models or network."""
import hashlib
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest

from . import tasks
from .graph import Budget, Journal, run

CRITERIA = ["Users can save a draft.", "Drafts survive a restart."]


def card(tid, files, depends=(), criteria=(1,)):
    return dict(id=tid, goal=f"Deliver {tid}", files=list(files), depends=list(depends),
                criteria=list(criteria), tests=[])


def block(*cards):
    return "Plan\n```json tasks\n" + json.dumps(list(cards)) + "\n```"


class PlanTests(unittest.TestCase):
    def test_valid_plan(self):
        plan = tasks.parse(block(card("api", ["api.py"]), card("ui", ["ui.ts"], ["api"], [2])), CRITERIA)
        self.assertEqual([t["id"] for t in plan], ["api", "ui"])

    def test_rejections(self):
        cases = {
            "no block": "Plan without tasks",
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
        wave = [card("a", ["a.py"])]
        self.assertEqual(tasks.outside(wave, {}, {"a.py": "1"}), [])
        self.assertEqual(tasks.outside(wave, {}, {"a.py": "1", "b.py": "2"}), ["b.py"])
        self.assertEqual(tasks.outside(wave, {"b.py": "1"}, {"b.py": "1"}), [])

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

    def files(self):
        return {p.name: p.read_text() for p in self.root.glob("*.py")}

    def tree_path(self):
        return self.root

    def snapshot(self):
        return hashlib.sha256(json.dumps(self.files(), sort_keys=True).encode()).hexdigest()

    def checks(self):
        return [{"command": "fake", "exit_code": 0}]

    def publish(self, summary, digest):
        return dict(pr_url="", dev_url="", sha="")

    def __call__(self, stage, context, usd, tokens, timeout):
        summary = "ok"
        if stage == "pm":
            summary = ("## Goal\nDrafts\n## Acceptance criteria\n" + "\n".join(f"- [ ] {c}" for c in CRITERIA)
                       + "\n## Out of scope\nNone\n## Constraints\nNone")
        if stage == "eng_review":
            summary = block(*self.plan)
        if stage == "dev":
            self.contexts.append(context)
            with self.lock:
                self.running += 1
                self.peak = max(self.peak, self.running)
            time.sleep(0.05)
            for name in context["task"]["files"]:
                (self.root / name).write_text(f"{context['task']['id']} {len(self.contexts)}")
            if self.stray:
                (self.root / "stray.py").write_text("x")
            with self.lock:
                self.running -= 1
        if stage == "qa":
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

    def test_task_writing_another_file_escalates(self):
        workspace = Workspace(self.root, [card("a", ["a.py"], criteria=(1, 2))], stray=True)
        _, state = self.start(workspace)
        self.assertEqual((state["stage"], state["summary"]), ("escalate", "A task changed files it does not own"))

    def test_qa_failure_reruns_only_the_failed_task(self):
        rows = [dict(criterion=CRITERIA[0], verdict="PASS", evidence="ok"),
                dict(criterion=CRITERIA[1], verdict="FAIL", evidence="lost on restart")]
        plan = [card("a", ["a.py"]), card("b", ["b.py"], criteria=(2,))]
        workspace = Workspace(self.root, plan, qa=["FAIL:" + json.dumps(rows)])
        journal, state = self.start(workspace)
        self.assertEqual(state["stage"], "await_dev")
        self.assertEqual([e.get("tasks") for e in journal.history() if e["stage"] == "dev"],
                         [["a", "b"], ["b"]])

    def test_invalid_plan_returns_to_architect(self):
        workspace = Workspace(self.root, [card("a", ["a.py"])])  # criterion 2 uncovered
        journal, state = self.start(workspace)
        self.assertEqual(state["stage"], "escalate")
        self.assertEqual([e["target"] for e in journal.history()],
                         ["pm", "eng_review", "eng_review", "eng_review", "escalate"])
        self.assertEqual(state["summary"], "Invalid task plan")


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

                def agent(stage, context, *args, workspace=workspace, reuse=reuse):
                    result = workspace(stage, context, *args)
                    thread = "thr_same" if reuse and stage == "dev" else f"thr_{next(counter)}"
                    spec = bb.candidates(bb.routes()[stage])[0]
                    return dict(result, estimated=True, execution=dict(spec, thread=thread, route="primary"))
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
