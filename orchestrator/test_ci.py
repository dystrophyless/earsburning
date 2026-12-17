"""CI results of the published head SHA, with stubbed GitHub responses."""
from contextlib import closing
import os
from pathlib import Path
import tempfile
import unittest
import unittest.mock
from unittest.mock import patch

from . import __main__ as main, delivery, phone
from .graph import Budget, Journal, run
from .proof import Fixture

SHA = "a" * 40


def row(name, status="completed", conclusion="success", id=1):
    return dict(name=name, status=status, conclusion=conclusion, id=id)


class Clock:
    def __init__(self):
        self.now = 0
        self.sleeps = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


class PollTests(unittest.TestCase):
    def setUp(self):
        self.item = delivery.Delivery(Path(tempfile.gettempdir()), 74)
        self.clock = Clock()

    def poll(self, replies, seconds=60):
        with patch.object(self.item, "_api", side_effect=[dict(check_runs=r) for r in replies]) as api:
            checks = self.item.ci(SHA, seconds=seconds, clock=self.clock, sleep=self.clock.sleep)
        return checks, api

    def test_records_name_status_and_conclusion_and_reads_only(self):
        checks, api = self.poll([[row("verify"), row("Issue workflow"), row("lint", conclusion="neutral")]])
        self.assertEqual(checks, [dict(name="Issue workflow", status="completed", conclusion="success"),
                                  dict(name="lint", status="completed", conclusion="neutral"),
                                  dict(name="verify", status="completed", conclusion="success")])
        api.assert_called_once_with(f"commits/{SHA}/check-runs?per_page=100")
        self.assertEqual(delivery.ci_outcome(checks), ("pass", []))

    def test_waits_until_required_checks_finish(self):
        pending = [row("verify", "in_progress", None)]
        checks, api = self.poll([pending, [row("verify"), row("Issue workflow")]])
        self.assertEqual(api.call_count, 2)
        self.assertEqual(self.clock.sleeps, [15])
        self.assertEqual(delivery.ci_outcome(checks)[0], "pass")

    def test_stops_at_deadline_with_pending(self):
        checks, api = self.poll([[row("verify", "queued", None)]] * 10, seconds=30)
        self.assertEqual(sum(self.clock.sleeps), 30)
        self.assertEqual(delivery.ci_outcome(checks)[0], "pending")
        self.assertEqual(checks[0]["conclusion"], "pending")

    def test_missing_required_check_is_pending(self):
        checks, _ = self.poll([[row("verify")]], seconds=0)
        self.assertEqual(delivery.ci_outcome(checks)[0], "pending")

    def test_failure_returns_immediately_with_names(self):
        checks, api = self.poll([[row("verify", conclusion="failure"), row("Issue workflow", "queued", None)]])
        api.assert_called_once()
        self.assertEqual(delivery.ci_outcome(checks), ("fail", ["verify"]))

    def test_latest_run_of_a_name_wins_and_odd_values_are_neutralized(self):
        checks, _ = self.poll([[row("verify", conclusion="failure", id=1), row("verify", id=2),
                                row("Issue workflow"), row("<script>\nlogs", conclusion="weird", id=3)]])
        self.assertEqual(delivery.ci_outcome(checks)[0], "pass")
        self.assertIn(dict(name="other", status="completed", conclusion="unknown"), checks)

    def test_rejects_invalid_sha_and_env_is_bounded(self):
        with self.assertRaises(RuntimeError):
            self.item.ci("main")
        for value, expected in (("5", 5), ("bad", 120), ("-4", 0), ("99999", 1800)):
            with patch.dict(os.environ, EB_CI_SECONDS=value):
                self.assertEqual(delivery.ci_seconds(), expected)


class PublishingFixture(Fixture):
    ci = []

    def publish(self, summary, expected_digest):
        return dict(super().publish(summary, expected_digest), pr_url="https://github.com/x/y/pull/1",
                    sha=SHA, ci=self.ci)


class GraphTests(unittest.TestCase):
    def finish(self, checks):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fixture = PublishingFixture(Path(tmp.name))
        fixture.ci = checks
        journal = Journal(Path(tmp.name) / "run.sqlite3")
        self.addCleanup(journal.close)
        journal.start(fixture.read_issue(), Budget(100, 1), "fixture")
        state = run(journal, fixture, fixture, fixture.checks, "fixture")
        return state, journal.history()[-1]

    def test_failed_required_check_escalates_with_names(self):
        checks = [dict(name="verify", status="completed", conclusion="failure"),
                  dict(name="Issue workflow", status="completed", conclusion="success")]
        state, event = self.finish(checks)
        self.assertEqual(state["stage"], "escalate")
        self.assertEqual(state["summary"], "CI failed: verify")
        self.assertEqual((state["ci"], event["ci"]), (checks, checks))

    def test_pending_checks_are_recorded_and_wait(self):
        checks = [dict(name="verify", status="queued", conclusion="pending")]
        state, event = self.finish(checks)
        self.assertEqual((state["stage"], state["ci"], event["ci"]), ("await_dev", checks, checks))


class ResumeTests(unittest.TestCase):
    def resume(self, checks, url=""):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        file = Path(tmp.name) / "issue-74.sqlite3"
        fixture = PublishingFixture(Path(tmp.name))
        with closing(Journal(file)) as journal:
            journal.start(fixture.read_issue() | dict(number=74), Budget(100, 1), "fixture")
            state = journal.load()
            state.update(stage="await_dev", pr_url="https://github.com/x/y/pull/1", sha=SHA, ci=[])
            journal.save(state)
        item = unittest.mock.Mock()
        item.ci.return_value = checks
        item.recheck.return_value = url
        with patch.object(main, "Delivery", return_value=item), patch.object(main, "RUNS", Path(tmp.name)), \
                patch.object(main.bb, "mode", return_value="fixture"):
            result = main.live(74)
        with closing(Journal(file)) as journal:
            return result, journal.history()[-1]

    def test_resume_rereads_ci_and_escalates_on_failure(self):
        checks = [dict(name="Issue workflow", status="completed", conclusion="timed_out")]
        result, event = self.resume(checks)
        self.assertEqual((result["stage"], result["ci"], event["ci"]), ("escalate", checks, checks))
        self.assertEqual(result["summary"], "CI failed: Issue workflow")

    def test_resume_stays_pending_until_checks_and_dev_pass(self):
        checks = [dict(name="verify", status="in_progress", conclusion="pending")]
        result, event = self.resume(checks, url="https://dev.earsburning.app")
        self.assertEqual((result["stage"], event["target"]), ("await_dev", "await_dev"))
        passed = [dict(name=n, status="completed", conclusion="success") for n in delivery.REQUIRED_CHECKS]
        result, _ = self.resume(passed, url="https://dev.earsburning.app")
        self.assertEqual(result["stage"], "await_human")


class ReportTests(unittest.TestCase):
    def test_fixed_format_lines_only(self):
        checks = [dict(name="verify", status="completed", conclusion="failure"),
                  dict(name="evil\nlog line", status="completed", conclusion="success"),
                  dict(name="Issue workflow", status="completed", conclusion="success")]
        text = phone._report(74, dict(stage="escalate", ci=checks))
        self.assertIn("CI fail\nCI verify: completed/failure\nCI Issue workflow: completed/success", text)
        self.assertNotIn("evil", text)
        self.assertIn("CI pending", phone._report(74, dict(stage="await_dev", ci=[])))
        self.assertNotIn("CI", phone._report(74, dict(stage="await_dev")))


if __name__ == "__main__":
    unittest.main()
