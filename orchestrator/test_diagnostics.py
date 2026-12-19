"""Offline checks for the diagnostic vocabulary and private log."""

from contextlib import redirect_stderr
from datetime import datetime, timedelta
import io
import json
import os
from pathlib import Path
import stat
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import call, patch

from orchestrator import diagnostics


class DiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory()))
        self.path = self.directory / "diagnostics.log"
        self.enterContext(patch.object(diagnostics, "_state_dir", None))
        self.stderr = self.enterContext(redirect_stderr(io.StringIO()))

    def stub_icacls(self, *extra_entries):
        principal = r"EXAMPLE\operator"
        self.enterContext(patch.object(diagnostics, "_WINDOWS", True))
        self.enterContext(patch.dict(os.environ, USERDOMAIN="EXAMPLE", USERNAME="operator",
                                     EB_TELEGRAM_BOT_TOKEN="fixture-secret"))

        def icacls(args, **_):
            if "/grant:r" in args:
                return subprocess.CompletedProcess(args, 0, stdout=b"")
            entries = [f"{args[1]} {principal}:(F)", *extra_entries, "", "Summary"]
            return subprocess.CompletedProcess(args, 0, stdout="\n".join(entries))

        return self.enterContext(patch.object(diagnostics.subprocess, "run", side_effect=icacls))

    def stub_icacls_on_windows(self):
        if os.name == "nt":
            self.stub_icacls()

    def log(self):
        text = self.path.read_text(encoding="ascii")
        self.assertEqual(text, self.stderr.getvalue())
        return [json.loads(line) for line in text.splitlines()]

    def test_writes_one_allowlisted_line_to_configured_directory(self):
        self.stub_icacls_on_windows()
        diagnostics.configure(self.directory)
        result = diagnostics.record("github:issue", "failed", error_type="RuntimeError",
                                    status=404, detail="Not Found")
        self.assertEqual(result, self.path)
        row, = self.log()
        self.assertEqual(datetime.fromisoformat(row.pop("time")).utcoffset(), timedelta(0))
        self.assertEqual(row, dict(where="github:issue", code="failed", error_type="RuntimeError",
                                   status=404, detail="Not Found"))

    def test_state_dir_override_and_default_directory(self):
        self.stub_icacls_on_windows()
        diagnostics.configure(self.directory / "configured")
        self.assertEqual(diagnostics.record("dispatch", "failed", state_dir=self.directory),
                         self.path)
        self.assertFalse((self.directory / "configured").exists())
        self.assertEqual(diagnostics.default_dir(), Path(__file__).resolve().parents[1] / ".runs")

    def test_drops_unknown_values(self):
        self.stub_icacls_on_windows()
        for value in ("sk-abcdefgh", "ghp_abcdefghij", "hello", "password123", "ownerword"):
            diagnostics.record(value, value, detail="free text", state_dir=self.directory)
        for value in ("ghp_abcdefghij", "hello", "ownerword"):
            error = type(value, (Exception,), {})("unfiltered message")
            diagnostics.record_once(error, "dispatch", "failed", state_dir=self.directory)
        entries = self.log()
        self.assertEqual(len(entries), 8)
        for entry in entries[:5]:
            self.assertEqual(set(entry), {"where", "code", "time"})
            self.assertEqual((entry["where"], entry["code"]), ("invalid", "invalid"))
        for entry in entries[5:]:
            self.assertEqual(set(entry), {"where", "code", "error_type", "time"})
            self.assertEqual(entry["error_type"], "other")

    def test_status_must_be_an_integer_in_range(self):
        self.stub_icacls_on_windows()
        for status in (100, 599, 99, 600, 400.0, "400", True):
            diagnostics.record("dispatch", "failed", status=status, state_dir=self.directory)
        self.assertEqual([row.get("status") for row in self.log()],
                         [100, 599, None, None, None, None, None])

    def test_record_once_and_carry(self):
        self.stub_icacls_on_windows()
        diagnostics.configure(self.directory)
        original = RuntimeError("private text")
        self.assertFalse(diagnostics.marked(original))
        self.assertEqual(diagnostics.record_once(original, "dispatch", "failed"), self.path)
        self.assertTrue(diagnostics.marked(original))
        self.assertIsNone(diagnostics.record_once(original, "cli:phone", "exception"))
        wrapper = ValueError()
        self.assertIs(diagnostics.carry(original, wrapper), wrapper)
        self.assertTrue(diagnostics.marked(wrapper))
        self.assertIsNone(diagnostics.record_once(wrapper, "cli:phone", "exception"))
        row, = self.log()
        self.assertEqual(row["where"], "dispatch")
        self.assertEqual(row["error_type"], "RuntimeError")

    def test_rotation_drops_oldest_complete_lines_at_one_mib(self):
        self.stub_icacls_on_windows()
        first = diagnostics.record("dispatch", "failed", state_dir=self.directory)
        self.assertEqual(first, self.path)
        old_line = self.path.read_bytes()
        oldest = old_line.replace(b'"failed"', b'"exception"')
        new_line = old_line.replace(b'"failed"', b'"unauthorized"')
        cap = 1024 * 1024
        count = (cap - len(oldest)) // len(old_line)
        self.path.write_bytes(oldest + old_line * count)
        diagnostics.record("dispatch", "unauthorized", state_dir=self.directory)
        expected = old_line * ((cap - len(new_line)) // len(old_line))
        contents = self.path.read_bytes()
        self.assertLessEqual(len(contents), cap)
        latest = self.stderr.getvalue().splitlines(keepends=True)[-1].encode()
        self.assertEqual(contents, expected + latest)

    @unittest.skipUnless(os.name == "posix", "POSIX file modes")
    def test_posix_mode_and_refusal_of_public_file(self):
        result = diagnostics.record("dispatch", "failed", state_dir=self.directory)
        self.assertEqual(result, self.path)
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.path.chmod(0o644)
        self.stderr.truncate(0)
        self.stderr.seek(0)
        self.assertIsNone(diagnostics.record("dispatch", "failed", state_dir=self.directory))
        self.assertFalse(self.path.exists())
        self.assertEqual(len(self.stderr.getvalue().splitlines()), 1)

    def test_windows_acl_grant_then_verify_and_reverify_on_append(self):
        icacls = self.stub_icacls()
        for _ in range(2):
            self.assertEqual(diagnostics.record("dispatch", "failed", state_dir=self.directory),
                             self.path)
        args = ["icacls", str(self.path)]
        env = {key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ}
        verify = call(args, capture_output=True, text=True, errors="replace",
                      check=True, timeout=10, env=env)
        self.assertEqual(icacls.call_args_list, [
            call([*args, "/inheritance:r", "/grant:r", r"EXAMPLE\operator:(F)"],
                 capture_output=True, check=True, timeout=10, env=env),
            verify,
            verify,
        ])
        self.assertEqual(len(self.log()), 2)

    def test_windows_acl_with_another_principal_leaves_only_stderr(self):
        self.stub_icacls(r"    BUILTIN\Administrators:(F)")
        self.assertIsNone(diagnostics.record("dispatch", "failed", state_dir=self.directory))
        self.assertFalse(self.path.exists())
        row, = self.stderr.getvalue().splitlines()
        self.assertEqual(json.loads(row)["where"], "dispatch")


class OperationTests(unittest.TestCase):
    def test_github_endpoint_mapping(self):
        sha = "a" * 40
        endpoints = {
            "user": "user",
            "repos/example/project": "repo",
            "repos/example/project/": "repo",
            "repos/example/project/issues": "issues",
            "repos/example/project/issues/286": "issue",
            "pulls": "pulls",
            "pulls/12": "pull",
            f"statuses/{sha}": "statuses",
            f"commits/{sha}/statuses": "statuses",
            "deployments": "deployments",
            "deployments/13/statuses": "deployment_statuses",
            f"commits/{sha}/check-runs": "check_runs",
            "git/ref/heads/issue-286/diagnostics": "git_ref",
            "issues/unknown": "other",
            "pulls/1/files": "other",
            "statuses/abc123": "other",
            "repos/example/project/unknown": "other",
            "": "repo",
        }
        for endpoint, name in endpoints.items():
            with self.subTest(endpoint=endpoint):
                self.assertEqual(diagnostics.operation(["gh", "api", f"{endpoint}?per_page=100"]),
                                 f"github:{name}")
        self.assertEqual(diagnostics.operation(["gh", "api", "--hostname", "github.com", "user"]),
                         "github:user")
        self.assertEqual(diagnostics.operation(["gh", "api"]), "github:other")

    def test_other_command_mapping(self):
        for subcommand in ("fetch", "push", "ls-remote", "rev-parse", "worktree", "status", "commit"):
            self.assertEqual(diagnostics.operation(("git", subcommand)), f"git:{subcommand}")
        for args, expected in (
            (("git", "reset"), "git:other"),
            (("git",), "git:other"),
            (("git", "-c", "credential.helper=", "--config-env=a=B", "fetch"), "git:fetch"),
            (("ssh", "-T"), "ssh:auth"),
            (("docker", "image", "inspect"), "docker:inspect"),
            (("docker", "run"), "docker:run"),
            (("docker", "pull"), "command:other"),
            (("gitleaks", "dir"), "gitleaks:scan"),
            (("gh", "auth", "status"), "command:other"),
            (("unknown",), "command:other"),
            ((), "command:other"),
        ):
            with self.subTest(args=args):
                self.assertEqual(diagnostics.operation(args), expected)

    def test_github_detail_extracts_only_status_and_known_label(self):
        self.assertEqual(diagnostics.github_detail(b"gh: Not Found (HTTP 404)\nHTTP 502\xff"),
                         (404, "Not Found"))
        for label in diagnostics.GITHUB_LABELS:
            self.assertEqual(diagnostics.github_detail(f"gh: {label}\n".encode()), (None, label))
        self.assertEqual(diagnostics.github_detail(b"gh: unfiltered message HTTP 502"),
                         (502, "other"))
