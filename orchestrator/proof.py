"""Offline fault injection. Scripted roles, real subprocess verification, no network."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from .graph import Budget, Journal, run


class Fixture:
    criterion = "Duplicate observations must not reopen a handled conversation."

    def __init__(self, directory: Path):
        self.path = directory / "decision.py"

    def read_issue(self):
        return dict(number=37, title="Offline graph exercise", labels=["ai-agent"],
                    body="## Description\nDuplicates\n## Acceptance criteria\n- [ ] " + self.criterion)

    def snapshot(self):
        return hashlib.sha256(self.path.read_bytes()).hexdigest() if self.path.exists() else "absent"

    def changes(self, tree=None):
        path = (tree or self.path.parent) / self.path.name
        return {self.path.name: path.read_bytes()} if path.exists() else {}

    def tree_path(self):
        return self.path.parent

    @contextmanager
    def isolate(self):
        with TemporaryDirectory() as tmp:
            copy = Path(tmp)
            if self.path.exists():
                shutil.copyfile(self.path, copy / self.path.name)
            yield copy

    def apply(self, files):
        for name, data in files.items():
            (self.path.parent / name).write_bytes(data)

    def at(self, tree):
        return Fixture(tree)

    def checks(self):
        check = "from decision import reopen\nassert not reopen(2,2)\nassert reopen(2,3)"
        # Only execute the fixed fixture below. Never load live agent changes here.
        proc = subprocess.run([sys.executable, "-B", "-S", "-c", check],
                              cwd=self.path.parent, capture_output=True, timeout=10)
        return [{"command": "python fixture assertions", "exit_code": proc.returncode}]

    def __call__(self, stage, context, remaining_usd, remaining_tokens, timeout):
        summary = "Simulated approval"
        if stage == "consistency_review":
            summary = "OK"
        if stage == "pm":
            summary = (f"## Goal\nSurface changes once\n## Acceptance criteria\n- [ ] {self.criterion}"
                       "\n## Out of scope\nIngestion\n## Constraints\nNo external calls")
        if stage == "eng_review":
            task = dict(id="decision", goal="Compare revisions strictly", files=[self.path.name],
                        depends=[], criteria=[1], tests=["repeated revision does not reopen"])
            summary = "Plan: change decision.py\n```json tasks\n" + json.dumps([task]) + "\n```"
        if stage == "dev":
            operator = ">" if "qa" in context["outputs"] else ">="
            self.path.write_text(f"def reopen(old, new): return new {operator} old\n", encoding="utf8")
        if stage == "qa":
            # Intentionally optimistic model. The independent subprocess can veto it.
            summary = json.dumps([dict(criterion=self.criterion, verdict="PASS",
                                       evidence="Checked old and new revision numbers")])
        return dict(verdict="pass", summary=summary, tokens=0, cost_usd=0)

    def publish(self, summary, expected_digest):
        if self.snapshot() != expected_digest:
            raise RuntimeError("Stale review")
        return dict(pr_url="", dev_url="", sha="", summary=summary)


def proof():
    with TemporaryDirectory() as tmp:
        fixture = Fixture(Path(tmp))
        journal = Journal(Path(tmp) / "proof.sqlite3")
        try:
            journal.start(fixture.read_issue(), Budget(100, 1), "fixture")
            state = run(journal, fixture, fixture, fixture.checks, "fixture")
            events = journal.history()
            if (state["stage"] != "await_dev" or [e["target"] for e in events] != [
                    "pm", "eng_review", "consistency_review", "dev", "qa", "dev", "qa", "deploy_dev", "await_dev"]):
                raise RuntimeError("Unexpected proof path")
            return {"mode": "offline fixture, scripted agents and delivery", "events": events}
        finally:
            journal.close()
