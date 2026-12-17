"""Offline coverage for recovery of legacy PM overflow checkpoints."""

from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from . import __main__ as cli
from .graph import Budget, Journal
from .recovery import recover_overflow

OVERFLOW = "PM specification exceeds the storage limit"


class RecoverOverflowTests(TestCase):
    def legacy_run(self, *, state_changes=None, event_changes=None, record_overflow=True):
        directory = Path(self.enterContext(TemporaryDirectory()))
        path = directory / "issue-134.sqlite3"
        journal = self.enterContext(closing(Journal(path)))
        journal.start({"number": 134, "title": "Recover PM overflow", "body": "- [ ] Recover PM",
                       "labels": ["bug"]}, Budget(2000, 0.1), "proof")
        state = journal.load()
        state.update(stage="pm", tokens=200, cost_usd=0.01, summary="intake passed")
        state["outputs"]["intake"] = "Accepted"
        journal.save(state, dict(id="intake", stage="intake", target="pm", reason="intake passed",
                                 started=1, ended=2, tokens=200, cost_usd=0.01))
        state.update(stage="escalate", summary=OVERFLOW, retries=1, tokens=1000, cost_usd=0.05,
                     checks=[{"command": "unittest", "exit_code": 0}], threads=["thr_pm"])
        state.update(state_changes or {})
        event = dict(id="pm", stage="pm", target="escalate", reason=OVERFLOW,
                     started=3, ended=4, tokens=800, cost_usd=0.04)
        event.update(event_changes or {})
        journal.save(state, event if record_overflow else None)
        return path, journal

    def test_recovers_with_a_single_uncharged_event_and_preserves_checkpoint(self):
        _, journal = self.legacy_run()
        original = journal.load()
        history = journal.history()

        recover_overflow(journal)

        recovered = journal.load()
        guidance = recovered["outputs"]["implementation_plan"]
        self.assertIn("12000 characters", guidance)
        self.assertIn("acceptance criteria", guidance)
        self.assertLess(len(guidance), 500)
        self.assertEqual(recovered, dict(
            original, stage="pm", summary="Recovered PM overflow", revision=original["revision"] + 1,
            outputs=dict(original["outputs"], implementation_plan=guidance),
        ))
        events = journal.history()
        self.assertEqual(events[:-1], history)
        event = events[-1]
        self.assertEqual(set(event), {
            "id", "stage", "target", "started", "ended", "reason", "tokens", "cost_usd",
        })
        self.assertTrue(event["id"])
        self.assertNotIn(event["id"], {entry["id"] for entry in history})
        self.assertLessEqual(event["started"], event["ended"])
        self.assertEqual((event["stage"], event["target"], event["reason"], event["tokens"],
                          event["cost_usd"]), ("recover", "pm", "Recovered PM overflow", 0, 0))

    def test_refuses_ineligible_checkpoints_without_writing(self):
        cases = {
            "pending node": {"state_changes": {"pending": {"id": "claim", "stage": "pm"}}},
            "other state stage": {"state_changes": {"stage": "clarify"}},
            "other escalation": {"state_changes": {"summary": "Invalid task plan"}},
            "missing overflow event": {"record_overflow": False},
            "other event stage": {"event_changes": {"stage": "qa"}},
            "other event target": {"event_changes": {"target": "pm"}},
            "other event reason": {"event_changes": {"reason": "Invalid task plan"}},
            "retries exhausted": {"state_changes": {"retries": 2}},
            "tokens exhausted": {"state_changes": {"tokens": 2000}},
            "usd exhausted": {"state_changes": {"cost_usd": 0.1}},
            "usd below minimum": {"state_changes": {"cost_usd": 0.09995}},
        }
        for name, changes in cases.items():
            with self.subTest(name=name):
                path, journal = self.legacy_run(**changes)
                before = path.read_bytes()
                with self.assertRaises(ValueError):
                    recover_overflow(journal)
                self.assertEqual(path.read_bytes(), before)

    def test_allows_the_minimum_remaining_budget(self):
        _, journal = self.legacy_run()
        state = journal.load()
        state["limits"]["usd"] = 0.0002
        state.update(tokens=1999, cost_usd=0.0001)
        journal.save(state)

        recover_overflow(journal)

        self.assertEqual(journal.load()["stage"], "pm")

    def test_second_recovery_writes_nothing_and_refuses_a_saved_claim(self):
        path, journal = self.legacy_run()
        recover_overflow(journal)
        before = path.read_bytes()

        recover_overflow(journal)

        self.assertEqual(path.read_bytes(), before)
        state = journal.load()
        state["pending"] = {"id": "claim", "stage": "pm"}
        journal.save(state)
        before_claim_retry = path.read_bytes()
        with self.assertRaises(ValueError):
            recover_overflow(journal)
        self.assertEqual(path.read_bytes(), before_claim_retry)

    def test_cli_recover_returns_the_trace_report(self):
        path, journal = self.legacy_run()
        with patch.object(cli, "RUNS", path.parent), patch("sys.argv", ["orchestrator", "recover", "134"]):
            result = cli.main()
        self.assertEqual(result, {
            "state": cli.report(journal.load()), "events": journal.history(), "pending": None,
        })
        self.assertEqual(result["state"]["stage"], "pm")

    def test_cli_recover_requires_an_existing_run(self):
        directory = Path(self.enterContext(TemporaryDirectory()))
        with patch.object(cli, "RUNS", directory), patch("sys.argv", ["orchestrator", "recover", "134"]):
            with self.assertRaisesRegex(ValueError, "^Missing run$"):
                cli.main()
        self.assertEqual(list(directory.iterdir()), [])
