"""Offline coverage of the phone runner's prerequisite checks."""

from contextlib import redirect_stderr
from io import StringIO
import json
import os
from pathlib import Path
from subprocess import CompletedProcess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from orchestrator import bb, checks, delivery, diagnostics, preflight


IMAGE = "sha256:" + "a" * 64
LOGIN = "fixture-agent"
EMAIL = "fixture@example.test"
IDENTITY = f"{LOGIN} <{EMAIL}>"
HEAD = "b" * 40
INSPECT = ("docker", "image", "inspect", IMAGE)
FETCH = ("git", "fetch", "origin", "refs/heads/main:refs/remotes/origin/main")
STATUS = ("git", "status", "--porcelain")
API_USER = ("gh", "api", "user", "--jq", ".login")


class PreflightTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.gate = self.root / "infra" / "standing" / "deploy.py"
        self.gate.parent.mkdir(parents=True)
        self.gate_line = f'status["creator"]["login"] != "{LOGIN}"\n'
        self.gate.write_text(self.gate_line, encoding="utf-8")
        self.enterContext(patch.dict(os.environ, EB_CHECK_IMAGE=IMAGE, EB_AGENT_LOGIN=LOGIN,
                                     EB_AGENT_IDENT=IDENTITY, EB_GIT_TRANSPORT="ssh",
                                     EB_REPOSITORY=delivery.REPO))
        self.ssh_login = LOGIN
        self.responses = {
            INSPECT: "[]",
            API_USER: LOGIN,
            ("git", "remote", "get-url", "--all", "origin"): delivery.REMOTE,
            ("git", "remote", "get-url", "--push", "--all", "origin"): delivery.REMOTE,
            ("git", "var", "GIT_AUTHOR_IDENT"): f"{IDENTITY} 1700000000 +0000",
            ("git", "var", "GIT_COMMITTER_IDENT"): f"{IDENTITY} 1700000000 +0000",
            STATUS: "",
            FETCH: "",
            ("git", "rev-parse", "HEAD"): HEAD,
            ("git", "rev-parse", "refs/remotes/origin/main"): HEAD,
        }
        self.failure = None
        self.process = self.enterContext(patch.object(delivery.subprocess, "run",
                                                      side_effect=self.command_result))
        self.verify = self.enterContext(patch.object(checks, "verify", return_value=[{"exit_code": 0}]))
        self.policy = {"intake": {}}
        self.live_routes = self.enterContext(patch.object(bb, "live_routes", return_value=self.policy))
        self.routes = self.enterContext(patch.object(bb, "routes", return_value=self.policy))
        self.catalog = self.enterContext(patch.object(bb, "check_catalog"))
        self.stderr = self.enterContext(redirect_stderr(StringIO()))
        self.log = self.root / "diagnostics.log"
        self.enterContext(patch.object(diagnostics, "_state_dir", self.root))
        # Exercise the log writer with the Windows ACL check replaced by a fixture.
        self.enterContext(patch.object(diagnostics, "_windows_private", return_value=True))
        self.missing_tool = None
        self.tool_lookups = []

    def command_result(self, args, **kwargs):
        if args == self.failure:
            return CompletedProcess(args, 1, b"", b"private fixture output")
        if args == (*delivery.SSH, "-T", "git@github.com"):
            greeting = f"Hi {self.ssh_login}! You've successfully authenticated, but shell access is unavailable."
            return CompletedProcess(args, 1, b"", greeting.encode())
        return CompletedProcess(args, 0, self.responses[args].encode(), b"")

    def which(self, tool):
        self.tool_lookups.append(tool)
        return None if tool == self.missing_tool else tool

    def run_preflight(self, *, baseline=True, mode="live", **kwargs):
        return preflight.run(self.root, mode, baseline=baseline, seconds=17, which=self.which, **kwargs)

    def assert_failure(self, check, **kwargs):
        with self.assertRaises(preflight.PreflightError) as caught:
            self.run_preflight(**kwargs)
        self.assertEqual(caught.exception.check, check)
        self.assertEqual(str(caught.exception), f"Preflight failed: {check}")

    def assert_record(self, where, code):
        lines = self.stderr.getvalue().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(self.log.read_text(encoding="utf-8").splitlines(), lines)
        record = json.loads(lines[0])
        self.assertEqual((record["where"], record["code"]), (where, code))
        self.assertNotIn("private fixture output", lines[0])

    def test_fixed_check_names(self):
        self.assertEqual(preflight.CHECKS, (
            "check_image", "tools", "roles", "agent_identity", "github_account",
            "ssh_account", "clean_checkout", "baseline",
        ))
        self.assertLessEqual(set(preflight.CHECKS), diagnostics.CODES)
        self.assertLessEqual({f"preflight:{check}" for check in preflight.CHECKS}, diagnostics.OPERATIONS)

    def test_startup_runs_checks_and_verifies_current_main(self):
        commands = []

        def call(root, *args):
            commands.append(args)
            return delivery.command(root, *args)

        self.assertIsNone(self.run_preflight(call=call))
        self.assertEqual(commands, [
            INSPECT, API_USER, STATUS, FETCH, ("git", "rev-parse", "HEAD"),
            ("git", "rev-parse", "refs/remotes/origin/main"),
        ])
        self.assertEqual(self.tool_lookups, ["docker", "gitleaks", "claude"])
        self.live_routes.assert_called_once_with()
        self.catalog.assert_not_called()
        self.verify.assert_called_once_with(self.root, IMAGE, 17)
        self.assertEqual(self.stderr.getvalue(), "")
        self.assertFalse(self.log.exists())

    def test_per_issue_uses_bb_catalog_and_skips_baseline(self):
        self.assertIsNone(self.run_preflight(mode="bb", baseline=False))
        self.routes.assert_called_once_with()
        self.catalog.assert_called_once_with(self.policy)
        self.live_routes.assert_not_called()
        self.assertEqual(self.tool_lookups, ["docker", "gitleaks"])
        self.assertNotIn(FETCH, [entry.args[0] for entry in self.process.call_args_list])
        self.verify.assert_not_called()

    def test_missing_image_blocks_before_commands(self):
        del os.environ["EB_CHECK_IMAGE"]
        self.assert_failure("check_image")
        self.process.assert_not_called()

    def test_image_option_blocks_before_commands(self):
        os.environ["EB_CHECK_IMAGE"] = "--help"
        self.assert_failure("check_image")
        self.process.assert_not_called()

    def test_image_command_failure_is_recorded_once(self):
        self.failure = INSPECT
        self.assert_failure("check_image")
        self.assert_record("docker:inspect", "failed")
        self.assertEqual([entry.args[0] for entry in self.process.call_args_list], [INSPECT])

    def test_missing_tool_is_recorded_once(self):
        self.missing_tool = "gitleaks"
        self.assert_failure("tools")
        self.assert_record("preflight:tools", "tools")

    def test_missing_claude(self):
        self.missing_tool = "claude"
        self.assert_failure("roles")

    def test_bb_catalog_failure(self):
        self.catalog.side_effect = RuntimeError("fixture role unavailable")
        self.assert_failure("roles", mode="bb")

    def test_missing_agent_identity(self):
        del os.environ["EB_AGENT_IDENT"]
        self.assert_failure("agent_identity")

    def test_wrong_agent_login(self):
        os.environ["EB_AGENT_LOGIN"] = "other-agent"
        self.assert_failure("agent_identity")

    def test_missing_or_ambiguous_gate(self):
        self.gate.unlink()
        self.assert_failure("agent_identity")
        self.gate.write_text(self.gate_line * 2, encoding="utf-8")
        self.assert_failure("agent_identity")

    def test_wrong_github_login(self):
        self.responses[API_USER] = "other-agent"
        self.assert_failure("github_account")

    def test_wrong_ssh_greeting(self):
        self.ssh_login = "other-agent"
        self.assert_failure("ssh_account")

    def test_product_transport_is_refused(self):
        with (patch.dict(os.environ, EB_GIT_TRANSPORT="product-https", GH_TOKEN="fixture"),
              patch.object(delivery, "PRODUCT_LOGIN", LOGIN),
              patch.object(delivery, "PRODUCT_EMAIL", EMAIL)):
            self.assert_failure("ssh_account")
        self.assertEqual([entry.args[0] for entry in self.process.call_args_list], [INSPECT, API_USER])

    def test_dirty_checkout(self):
        self.responses[STATUS] = "?? untracked"
        self.assert_failure("clean_checkout")

    def test_stale_checkout_does_not_run_baseline_verification(self):
        self.responses[("git", "rev-parse", "refs/remotes/origin/main")] = "c" * 40
        self.assert_failure("baseline")
        self.verify.assert_not_called()

    def test_nonzero_baseline_result(self):
        self.verify.return_value.append({"exit_code": 1})
        self.assert_failure("baseline")
