"""Offline coverage for CLI diagnostics, phone preflight and preview rechecks."""

import json
from pathlib import Path
import subprocess
import sys
import textwrap
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, call, patch

from orchestrator import __main__ as cli, delivery, diagnostics


class DiagnosticExitTests(unittest.TestCase):
    def run_cli(self, command, setup):
        directory = Path(self.enterContext(TemporaryDirectory()))
        script = textwrap.dedent("""
            import os
            import runpy
            import subprocess
            import sys
            from unittest.mock import patch

            from orchestrator import bb, diagnostics

            state_dir = sys.argv.pop(1)
            configure = diagnostics.configure
            with patch.object(diagnostics, "configure", side_effect=lambda _: configure(state_dir)), \\
                    patch.object(diagnostics, "_windows_private", return_value=True):
                exec(sys.argv.pop(1))
                runpy.run_module("orchestrator", run_name="__main__", alter_sys=True)
        """)
        result = subprocess.run(
            [sys.executable, "-B", "-c", script, str(directory), textwrap.dedent(setup), command],
            cwd=cli.ROOT, capture_output=True, encoding="utf-8", timeout=20,
        )
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        record, message = result.stderr.splitlines()
        self.assertEqual((directory / "diagnostics.log").read_text(encoding="ascii"), record + "\n")
        return json.loads(record), message

    def test_unhandled_error_uses_fixed_message_and_records_once(self):
        record, message = self.run_cli("roles", """
            patch.object(bb, "routes", side_effect=RuntimeError("Incomplete bb private fixture text")).start()
        """)
        self.assertEqual((record["where"], record["code"], record["error_type"]),
                         ("cli:roles", "exception", "RuntimeError"))
        self.assertEqual(message, "Stopped (RuntimeError). Check prerequisites and private trace. "
                                  "Private diagnostic in .runs/diagnostics.log.")

    def test_preflight_command_error_is_recorded_only_at_source(self):
        record, message = self.run_cli("phone", """
            os.environ["EB_CHECK_IMAGE"] = "fixture-image"
            patch.object(bb, "mode", return_value="live").start()
            patch.object(subprocess, "run", return_value=subprocess.CompletedProcess(
                ["docker"], 1, stdout=b"", stderr=b"private fixture text",
            )).start()
        """)
        self.assertEqual((record["where"], record["code"]), ("docker:inspect", "failed"))
        self.assertEqual(message, "Preflight failed: check_image. Private diagnostic in .runs/diagnostics.log.")

    def test_preserves_known_operator_message(self):
        record, message = self.run_cli("roles", """
            patch.object(bb, "routes", side_effect=RuntimeError("Incomplete bb context")).start()
        """)
        self.assertEqual((record["where"], record["code"]), ("cli:roles", "exception"))
        self.assertEqual(message, "Incomplete bb context Private diagnostic in .runs/diagnostics.log.")

    def test_bb_check_incomplete_context_names_the_log(self):
        record, message = self.run_cli("bb-check", """
            os.environ["BB_PROJECT_ID"] = "x"
            os.environ["BB_ENVIRONMENT_ID"] = "y"
            os.environ.pop("BB_THREAD_ID", None)
        """)
        self.assertEqual(record["code"], "exception")
        self.assertEqual(message, "Incomplete bb context Private diagnostic in .runs/diagnostics.log.")


class PhonePreflightTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(diagnostics, "_state_dir", None))
        self.enterContext(patch.object(cli.bb, "mode", return_value="live"))
        self.enterContext(patch.object(sys, "argv", ["orchestrator", "phone", "--seconds", "17"]))
        self.preflight = self.enterContext(patch.object(cli.preflight, "run"))
        self.poll = self.enterContext(patch.object(cli.phone, "poll"))
        self.agent = self.enterContext(patch.object(cli, "agent_for"))

    def test_failed_preflight_stops_before_poll(self):
        self.preflight.side_effect = cli.preflight.PreflightError("ssh_account")
        with self.assertRaises(SystemExit) as caught:
            cli.main()
        self.assertEqual(str(caught.exception),
                         "Preflight failed: ssh_account. Private diagnostic in .runs/diagnostics.log.")
        self.preflight.assert_called_once_with(cli.ROOT, "live", baseline=True, seconds=17)
        self.poll.assert_not_called()
        self.agent.assert_not_called()

    def test_poll_gets_preflight_without_baseline(self):
        preflight_calls = Mock()
        preflight_calls.attach_mock(self.preflight, "preflight")
        preflight_calls.attach_mock(self.poll, "poll")
        self.assertIs(cli.main(), self.poll.return_value)
        self.assertEqual([entry[0] for entry in preflight_calls.mock_calls], ["preflight", "poll"])
        self.assertEqual(diagnostics._state_dir, cli.RUNS)
        self.poll.call_args.kwargs["preflight"]()
        self.assertEqual(self.preflight.call_args_list, [
            call(cli.ROOT, "live", baseline=True, seconds=17),
            call(cli.ROOT, "live", baseline=False, seconds=17),
        ])


class PreviewRecheckTests(unittest.TestCase):
    def test_resume_and_phone_recheck_only_read_deployment(self):
        sha = "a" * 40
        pr_url = "https://github.com/example/project/pull/1"
        dev_url = "https://dev.example.org"
        directory = Path(self.enterContext(TemporaryDirectory()))
        (directory / "issue-286.sqlite3").touch()
        self.enterContext(patch.object(cli, "RUNS", directory))
        self.enterContext(patch.object(cli.bb, "mode", return_value="live"))
        item = self.enterContext(patch.object(cli, "Delivery")).return_value
        journal = self.enterContext(patch.object(cli, "Journal")).return_value
        checks = [dict(name=name, status="completed", conclusion="success") for name in delivery.REQUIRED_CHECKS]
        for stage, preview_only in (("await_dev", False), ("await_human", True)):
            for existing_url in ("", dev_url):
                with self.subTest(stage=stage, existing_url=existing_url):
                    item.reset_mock()
                    item.ci.return_value = checks
                    item.recheck.return_value = existing_url
                    item.preview_for.return_value = dev_url
                    item.superseded.return_value = not existing_url
                    journal.load.return_value = dict(
                        mode="live", issue=286, pending=None, stage=stage, pr_url=pr_url, sha=sha,
                        ci=checks, qa_status="posted", dev_url=dev_url if preview_only else "",
                    )
                    result = cli.live(286, preview_only=preview_only)
                    self.assertEqual((result["stage"], result["dev_url"], result["qa_status"]),
                                     ("await_human", dev_url, "posted"))
                    self.assertIs(result["dev_superseded"], not existing_url)
                    item.recheck.assert_called_once_with(pr_url, sha)
                    if existing_url:
                        item.preview_for.assert_not_called()
                    else:
                        item.preview_for.assert_called_once_with(sha)
                    item.superseded.assert_called_once_with(sha)
                    item.attest.assert_not_called()


if __name__ == "__main__":
    unittest.main()
