"""Offline tests for exact-commit QA attestation and delivery diagnostics."""

from contextlib import redirect_stderr
from copy import deepcopy
from io import StringIO
import json
import os
from pathlib import Path
from subprocess import CompletedProcess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from orchestrator import delivery, diagnostics


class AttestTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.login = "fixture-agent"
        self.identity = "Fixture Agent <fixture@example.test>"
        self.enterContext(patch.dict(os.environ, EB_REPOSITORY=delivery.REPO, EB_GIT_TRANSPORT="ssh",
                                     EB_AGENT_LOGIN=self.login, EB_AGENT_IDENT=self.identity))
        self.gate = self.root / "infra" / "standing" / "deploy.py"
        self.gate.parent.mkdir(parents=True)
        self.gate_line = f'status["creator"]["login"] != "{self.login}"\n'
        self.gate.write_text(self.gate_line, encoding="utf-8")
        self.item = delivery.Delivery(self.root, 286)
        self.sha = "a" * 40
        self.pr_url = f"https://github.com/{delivery.REPO}/pull/287"
        self.pr = {"state": "open", "draft": False, "base": {"ref": "main"}, "head": {
            "ref": self.item.branch, "sha": self.sha, "repo": {"full_name": delivery.REPO},
        }}
        self.api_login = self.ssh_login = self.login
        self.git_ident = self.identity
        self.push_origin = delivery.REMOTE
        self.branch_sha = self.sha
        self.pages = [[]]
        self.failure = ()
        self.posts = []
        self.log = self.root / "diagnostics.log"
        self.stderr = self.enterContext(redirect_stderr(StringIO()))
        self.enterContext(patch.object(diagnostics, "_state_dir", self.root))
        # Exercise diagnostic writing without depending on the host's ACL tools.
        self.enterContext(patch.object(diagnostics, "_WINDOWS", True))
        self.enterContext(patch.object(diagnostics, "_windows_private", return_value=True))
        self.run_command = self.enterContext(patch.object(delivery.subprocess, "run", side_effect=self.process))

    def process(self, args, **kwargs):
        repo = f"repos/{delivery.REPO}"
        if args == ("gh", "api", f"{repo}/statuses/{self.sha}", "--method", "POST", "--input", "-"):
            self.posts.append(json.loads(kwargs["input"]))
        if args == self.failure:
            return CompletedProcess(args, 1, b"unpublished response", b"gh: Not Found (HTTP 404)\nprivate text")
        if args == (*delivery.SSH, "-T", "git@github.com"):
            greeting = f"Hi {self.ssh_login}! You've successfully authenticated, but shell access is unavailable."
            return CompletedProcess(args, 1, b"", greeting.encode())
        responses = {
            ("git", "remote", "get-url", "--all", "origin"): delivery.REMOTE,
            ("git", "remote", "get-url", "--push", "--all", "origin"): self.push_origin,
            ("git", "var", "GIT_AUTHOR_IDENT"): f"{self.identity} 1700000000 +0000",
            ("git", "var", "GIT_COMMITTER_IDENT"): f"{self.git_ident} 1700000000 +0000",
            ("gh", "api", "user", "--jq", ".login"): self.api_login,
            ("gh", "api", f"{repo}/pulls/287"): json.dumps(self.pr),
            ("gh", "api", f"{repo}/git/ref/heads/{self.item.branch}"): json.dumps({
                "object": {"sha": self.branch_sha},
            }),
            ("gh", "api", f"{repo}/commits/{self.sha}/statuses?per_page=100", "--paginate", "--slurp"):
                json.dumps(self.pages),
            ("gh", "api", f"{repo}/statuses/{self.sha}", "--method", "POST", "--input", "-"): "{}",
        }
        return CompletedProcess(args, 0, responses[args].encode(), b"")

    def assert_record(self, where, code, **fields):
        lines = self.stderr.getvalue().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(self.log.read_text(encoding="utf-8").splitlines(), lines)
        row = json.loads(lines[0])
        self.assertTrue(row.pop("time"))
        self.assertEqual(row, dict(where=where, code=code, **fields))
        self.stderr.seek(0)
        self.stderr.truncate()
        self.log.unlink()

    def assert_unauthorized(self, check):
        with self.assertRaises(delivery.Unauthorized) as caught:
            delivery.verify_authorized(self.root)
        self.assertEqual(caught.exception.check, check)
        self.assertEqual(self.item.attest(self.pr_url, self.sha), "refused")
        self.assertEqual(self.posts, [])
        self.assert_record("github:attest", "unauthorized", error_type="Unauthorized")

    def test_authorized_exact_head_posts_fixed_status_once(self):
        self.assertEqual(self.item.attest(self.pr_url, self.sha), "posted")
        self.assertEqual(self.posts, [{"state": "success", "context": "earsburning/independent-qa",
                                       "description": "Graph QA passed on this exact commit"}])
        self.assertEqual(self.stderr.getvalue(), "")

    def test_wrong_api_login(self):
        self.api_login = "other-agent"
        self.assert_unauthorized("api_login")

    def test_wrong_ssh_login(self):
        self.ssh_login = "other-agent"
        self.assert_unauthorized("ssh_login")

    def test_product_transport(self):
        with patch.dict(os.environ, EB_GIT_TRANSPORT="product-https", GH_TOKEN="fixture",
                        EB_AGENT_LOGIN=delivery.PRODUCT_LOGIN,
                        EB_AGENT_IDENT=f"{delivery.PRODUCT_LOGIN} <{delivery.PRODUCT_EMAIL}>"):
            self.assert_unauthorized("transport")
        self.run_command.assert_not_called()

    def test_wrong_agent_login(self):
        with patch.dict(os.environ, EB_AGENT_LOGIN="other-agent"):
            self.assert_unauthorized("agent_login")

    def test_wrong_committer_identity(self):
        self.git_ident = "Other Agent <other@example.test>"
        self.assert_unauthorized("commit_identity")

    def test_wrong_push_origin(self):
        self.push_origin = "git@github.com:example/other.git"
        self.assert_unauthorized("origin")

    def test_missing_ambiguous_or_invalid_gate(self):
        self.gate.unlink()
        self.assert_unauthorized("gate_login")
        for source in ("", self.gate_line * 2, self.gate_line.replace(self.login, "-invalid"),
                       self.gate_line.replace(self.login, "a" * 40)):
            with self.subTest(source=source):
                self.gate.write_text(source, encoding="utf-8")
                self.assert_unauthorized("gate_login")
        self.run_command.assert_not_called()

    def test_invalid_pr_url_or_sha_refused_before_commands(self):
        for url, sha in ((self.pr_url + "?x=1", self.sha), (self.pr_url, self.sha[:7]), (None, self.sha)):
            with self.subTest(url=url, sha=sha):
                self.assertEqual(self.item.attest(url, sha), "refused")
                self.assert_record("github:attest", "pr_url")
        self.run_command.assert_not_called()

    def test_api_login_exit_failure_is_operational_and_recorded_once(self):
        self.failure = ("gh", "api", "user", "--jq", ".login")
        self.assertEqual(self.item.attest(self.pr_url, self.sha), "failed")
        self.assertEqual(self.posts, [])
        self.assert_record("github:user", "failed", error_type="RuntimeError", status=404, detail="Not Found")

    def test_pr_and_branch_ref_mismatches(self):
        original = deepcopy(self.pr)
        for code, path, value in (
            ("state", ("state",), "closed"), ("draft", ("draft",), True),
            ("base", ("base", "ref"), "develop"), ("head_repo", ("head", "repo"), None),
            ("head_repo", ("head", "repo", "full_name"), "example/fork"),
            ("head_ref", ("head", "ref"), "issue-286/other"), ("head_sha", ("head", "sha"), "b" * 40),
        ):
            with self.subTest(code=code, value=value):
                self.pr = deepcopy(original)
                node = self.pr
                for key in path[:-1]:
                    node = node[key]
                node[path[-1]] = value
                self.assertEqual(self.item.attest(self.pr_url, self.sha), "refused")
                self.assert_record("github:attest", code)
        self.pr = original
        self.branch_sha = "b" * 40
        self.assertEqual(self.item.attest(self.pr_url, self.sha), "refused")
        self.assert_record("github:attest", "branch_ref")
        self.assertEqual(self.posts, [])

    def test_existing_authorized_success_on_page_two(self):
        authorized = {"state": "success", "context": "earsburning/independent-qa",
                      "creator": {"login": self.login}}
        self.pages = [[authorized | {"creator": {"login": "other-agent"}}], [authorized]]
        self.assertEqual(self.item.attest(self.pr_url, self.sha), "exists")
        self.assertEqual(self.posts, [])
        self.assertEqual(self.stderr.getvalue(), "")

    def test_failed_post_attempt_is_recorded_once(self):
        self.failure = ("gh", "api", f"repos/{delivery.REPO}/statuses/{self.sha}",
                        "--method", "POST", "--input", "-")
        self.assertEqual(self.item.attest(self.pr_url, self.sha), "failed")
        self.assertEqual(len(self.posts), 1)
        self.assert_record("github:statuses", "failed", error_type="RuntimeError", status=404, detail="Not Found")

    def test_failed_command_raises_original_marked_error(self):
        self.failure = ("gh", "api", f"repos/{delivery.REPO}/pulls/287")
        with self.assertRaisesRegex(RuntimeError, "^gh failed during delivery$") as caught:
            delivery.command(self.root, *self.failure)
        self.assertTrue(diagnostics.marked(caught.exception))
        self.assert_record("github:pull", "failed", error_type="RuntimeError", status=404, detail="Not Found")
