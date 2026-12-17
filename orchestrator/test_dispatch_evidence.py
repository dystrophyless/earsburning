import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from . import bb, delivery
from .backend import build_prompt


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CODEX_HOME=str(self.root)))
        self.session = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
        self.file = self.root / "sessions/2026/12/17" / f"rollout-fixture-{self.session}.jsonl"
        self.file.parent.mkdir(parents=True)
        self.answer = json.dumps(dict(verdict="fail", summary="Missing source"))
        self.spec = dict(provider="codex", model="fixture", reasoning="high")
        self.rows = [
            ("session_meta", dict(id=self.session, cwd=str(self.root))),
            ("event_msg", dict(type="task_started", turn_id="one")),
            ("turn_context", dict(model="fixture", effort="high", cwd=str(self.root), turn_id="one")),
            ("response_item", dict(type="message", role="user", content=[dict(text="Dispatch x\nbody")])),
            ("response_item", dict(type="message", role="assistant", phase="final_answer",
                                   content=[dict(text=self.answer)])),
            ("event_msg", dict(type="task_complete", turn_id="one", last_agent_message=self.answer)),
        ]

    def outcome(self):
        self.file.write_text("\n".join(json.dumps(dict(type=t, payload=p)) for t, p in self.rows),
                             encoding="utf8")
        events = [
            ("client/turn/requested", dict(requestId="r", input=[dict(text="Dispatch x\nbody")],
                                          execution=dict(model="fixture", reasoningLevel="high",
                                                         permissionMode="accept-edits", serviceTier="default"))),
            ("turn/input/accepted", dict(clientRequestId="r")),
            ("thread/tokenUsage/updated", dict(tokenUsage=dict(total=dict(totalTokens=42)))),
            ("item/completed", dict(item=dict(type="agentMessage", text=self.answer))),
            ("turn/completed", dict(status="completed")),
        ]
        return bb.outcome([dict(threadId="child", type=t, data=dict(providerThreadId=self.session, **p))
                           for t, p in events], "child", self.spec, "consistency_review", "Dispatch x",
                          tree=self.root)

    def test_codex_preserves_failed_verdict(self):
        result = self.outcome()
        self.assertEqual((result["verdict"], result["tokens"]), ("fail", 42))

    def test_reject_drift_and_retain_usage(self):
        for index, field, value in [(0, "id", "other"), (2, "cwd", str(self.root.parent)),
                                    (2, "model", "other"), (2, "effort", "low"),
                                    (3, "content", [dict(text="wrong")]), (4, "content", []),
                                    (5, "turn_id", "other"), (5, "last_agent_message", "wrong")]:
            with self.subTest(field=field), patch.dict(self.rows[index][1], {field: value}):
                with self.assertRaises(RuntimeError) as err:
                    self.outcome()
                self.assertEqual(err.exception.known_tokens, 42)

    def test_incomplete_or_repeated_turn(self):
        self.rows *= 2
        with self.assertRaises(RuntimeError):
            self.outcome()
        self.rows = self.rows[:5]
        with self.assertRaises(RuntimeError):
            self.outcome()

    def test_source_scope(self):
        adapter = delivery.Delivery(self.root, 70)
        adapter.tree = self.root
        (self.root / "orchestrator").mkdir()
        (self.root / "orchestrator/graph.py").write_text("class Journal: pass")
        (self.root / "untracked.py").write_text("private")
        files = ["orchestrator/phone.py", "untracked.py", ".env", "large.py", "orchestrator/bb.py"]
        changes = {"orchestrator/phone.py": b"def poll(): pass", "large.py": b"x"*96001}
        with patch.object(delivery, "command", return_value="orchestrator/graph.py\0.env\0orchestrator/bb.py"), \
                patch.object(adapter, "changes", return_value=changes):
            sources = adapter.review_sources([dict(files=files)])
        self.assertEqual(set(sources), {"orchestrator/phone.py", "orchestrator/graph.py", "large.py"})
        self.assertIn("omitted", sources["large.py"])
        for stage in ("consistency_review", "qa"):
            prompt = build_prompt(stage, dict(review_sources=sources))
            self.assertIn("class Journal", prompt)
            self.assertIn("def poll", prompt)
        self.assertNotIn("class Journal", build_prompt("intake", dict(review_sources=sources)))
