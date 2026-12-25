"""Unit tests for release.py and common.py (fake runner, cross-platform)."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
import io
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from unittest import mock

import backup
import common
import release

OLD_SHA = "1" * 40
NEW_SHA = "2" * 40
PRUNE_SHA = "3" * 40

SECRETS = {
    "RESEND_API_KEY": "secret-resend-value-xyz",
    "EB_MAIL_FROM": "earsburning <noreply@earsburning.app>",
    "OPENROUTER_API_KEY": "secret-openrouter-value-xyz",
    "PGPASSWORD": "secret-pgpassword-value-xyz",
    "EB_LOG_KEY": "secret-logkey-value-xyz",
    "POSTGRES_PASSWORD": "secret-postgres-value-xyz",
    "AWS_ACCESS_KEY_ID": "secret-aws-key-id-xyz",
    "AWS_SECRET_ACCESS_KEY": "secret-aws-secret-xyz",
    "AWS_DEFAULT_REGION": "ap-south-1",
    "EB_BACKUP_BUCKET": "secret-bucket-name-xyz",
    "EB_BACKUP_PING_URL": "https://heartbeat.example.test/secret-ping-token-xyz",
    "EB_DOMAIN": "earsburning.test",
    "EB_ACME_EMAIL": "ops@earsburning.test",
    "EB_IMAGE_REPO": "ghcr.io/example/earsburning",
}


def _write_full_config(config_dir: Path, overrides: dict[str, str] | None = None) -> None:
    values = dict(SECRETS)
    if overrides:
        values.update(overrides)
    files = {
        "app.env": [
            "RESEND_API_KEY",
            "EB_MAIL_FROM",
            "OPENROUTER_API_KEY",
            "PGPASSWORD",
            "EB_LOG_KEY",
        ],
        "db.env": ["POSTGRES_PASSWORD"],
        "backup.env": [
            "AWS_ACCESS_KEY_ID",
            "AWS_SECRET_ACCESS_KEY",
            "AWS_DEFAULT_REGION",
            "EB_BACKUP_BUCKET",
            "EB_BACKUP_PING_URL",
        ],
        "server.env": [
            "EB_DOMAIN",
            "EB_ACME_EMAIL",
            "EB_IMAGE_REPO",
            "EB_ACME_SERVER",
        ],
    }
    config_dir.mkdir(parents=True, exist_ok=True)
    for filename, keys in files.items():
        lines = [f"{k}={values.get(k, '')}" for k in keys]
        (config_dir / filename).write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_examples(example_dir: Path) -> None:
    example_dir.mkdir(parents=True, exist_ok=True)
    (example_dir / "app.env.example").write_text(
        "RESEND_API_KEY=\n"
        "EB_MAIL_FROM=earsburning <noreply@earsburning.app>\n"
        "OPENROUTER_API_KEY=\n"
        "PGPASSWORD=\n"
        "EB_LOG_KEY=\n",
        encoding="utf-8",
    )
    (example_dir / "db.env.example").write_text(
        "POSTGRES_PASSWORD=\n",
        encoding="utf-8",
    )
    (example_dir / "backup.env.example").write_text(
        "AWS_ACCESS_KEY_ID=\n"
        "AWS_SECRET_ACCESS_KEY=\n"
        "AWS_DEFAULT_REGION=ap-south-1\n"
        "EB_BACKUP_BUCKET=\n"
        "EB_BACKUP_PING_URL=\n",
        encoding="utf-8",
    )
    (example_dir / "server.env.example").write_text(
        "EB_DOMAIN=earsburning.app\n"
        "EB_ACME_EMAIL=\n"
        "EB_IMAGE_REPO=\n"
        "EB_ACME_SERVER=\n",
        encoding="utf-8",
    )


def _compose_action(cmd: list[str]) -> list[str]:
    if "compose" not in cmd:
        return cmd
    idx = cmd.index("compose") + 1
    while idx < len(cmd) and cmd[idx] in ("--env-file", "-f"):
        idx += 2
    return cmd[idx:]


def _assert_no_secrets(testcase: unittest.TestCase, text: str) -> None:
    for key in (
        "RESEND_API_KEY",
        "OPENROUTER_API_KEY",
        "PGPASSWORD",
        "EB_LOG_KEY",
        "POSTGRES_PASSWORD",
        "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY",
        "EB_BACKUP_PING_URL",
    ):
        testcase.assertNotIn(SECRETS[key], text, f"secret {key} leaked in output")


class ReleaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.repo_dir = self.root / "repo"
        self.config_dir = self.root / "config"
        self.state_dir = self.root / "state"
        self.example_dir = self.root / "examples"
        self.repo_dir.mkdir(parents=True)
        self.state_dir.mkdir(parents=True)
        _write_examples(self.example_dir)
        _write_full_config(self.config_dir)
        self.settings = common.Settings(
            repo_dir=self.repo_dir,
            config_dir=self.config_dir,
            state_dir=self.state_dir,
            domain=SECRETS["EB_DOMAIN"],
            image_repo=SECRETS["EB_IMAGE_REPO"],
        )
        self._example_patch = mock.patch.object(common, "SERVER_DIR", self.example_dir)
        self._example_patch.start()
        self._env_patch = mock.patch.dict(
            os.environ,
            {"EB_COMPOSE_EXTRA": "", "EB_ACME_SERVER": ""},
            clear=False,
        )
        self._env_patch.start()

    def tearDown(self) -> None:
        self._env_patch.stop()
        self._example_patch.stop()
        self._tmp.cleanup()

    def _run_release(self, sha: str, run, check, take_backup=None):
        stdout = io.StringIO()
        stderr = io.StringIO()
        kwargs = {"run": run, "check": check}
        if take_backup is not None:
            kwargs["take_backup"] = take_backup
        with redirect_stdout(stdout), redirect_stderr(stderr):
            rc = release.release(sha, self.settings, **kwargs)
        combined = stdout.getvalue() + stderr.getvalue()
        _assert_no_secrets(self, combined)
        return rc, stdout.getvalue(), stderr.getvalue()

    def test_missing_keys_exit_2_without_compose_change(self) -> None:
        _write_full_config(
            self.config_dir,
            {
                "RESEND_API_KEY": "",
                "OPENROUTER_API_KEY": "",
                "EB_MAIL_FROM": "",
            },
        )
        calls: list[list[str]] = []

        def fake_run(cmd, **kwargs):
            calls.append(list(cmd))
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        rc, _out, err = self._run_release(
            NEW_SHA,
            run=fake_run,
            check=lambda *a, **k: True,
        )
        self.assertEqual(rc, 2)
        self.assertEqual(calls, [])
        self.assertIn("app.env: RESEND_API_KEY", err)
        self.assertIn("app.env: OPENROUTER_API_KEY", err)
        self.assertIn("app.env: EB_MAIL_FROM", err)
        self.assertNotIn("EB_ACME_SERVER", err)

    def test_invalid_sha_and_non_main_commit_exit_2(self) -> None:
        calls: list[list[str]] = []

        def fake_run(cmd, **kwargs):
            calls.append(list(cmd))
            if "merge-base" in cmd:
                return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        rc, _out, _err = self._run_release("not-a-sha", fake_run, lambda *a, **k: True)
        self.assertEqual(rc, 2)
        self.assertEqual(calls, [])

        rc, _out, err = self._run_release(NEW_SHA, fake_run, lambda *a, **k: True)
        self.assertEqual(rc, 2)
        self.assertIn("origin/main", err)
        self.assertFalse(any("compose" in c for c in calls))

    def test_failed_backup_exits_2_and_restores_checkout(self) -> None:
        (self.state_dir / "release.env").write_text(f"EB_IMAGE_TAG={OLD_SHA}\n", encoding="utf-8")
        calls: list[list[str]] = []

        def fake_run(cmd, **kwargs):
            calls.append(list(cmd))
            if cmd[:4] == ["git", "-C", str(self.repo_dir), "symbolic-ref"]:
                return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")
            if cmd[:4] == ["git", "-C", str(self.repo_dir), "rev-parse"]:
                return subprocess.CompletedProcess(cmd, 0, stdout=f"{OLD_SHA}\n", stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        def fail_backup(*args, **kwargs):
            raise RuntimeError("dump failed")

        rc, _out, err = self._run_release(
            NEW_SHA,
            run=fake_run,
            check=lambda *a, **k: True,
            take_backup=fail_backup,
        )
        self.assertEqual(rc, 2)
        self.assertIn("pre-release backup failed", err)
        self.assertIn(["git", "-C", str(self.repo_dir), "checkout", "--detach", OLD_SHA], calls)
        actions = [_compose_action(c) for c in calls if "compose" in c]
        self.assertEqual(actions, [["pull", "app", "proxy"]])
        self.assertEqual(common.current_release(self.settings), OLD_SHA)

    def test_failed_migration_exits_2_and_restores_checkout(self) -> None:
        (self.state_dir / "release.env").write_text(f"EB_IMAGE_TAG={OLD_SHA}\n", encoding="utf-8")
        calls: list[list[str]] = []

        def fake_run(cmd, **kwargs):
            calls.append(list(cmd))
            if "symbolic-ref" in cmd:
                return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")
            if "rev-parse" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=f"{OLD_SHA}\n", stderr="")
            if _compose_action(cmd) == ["run", "--rm", "--no-deps", "migrate"]:
                return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        rc, _out, err = self._run_release(
            NEW_SHA,
            run=fake_run,
            check=lambda *a, **k: True,
            take_backup=lambda *a, **k: "db/ok.dump",
        )
        self.assertEqual(rc, 2)
        self.assertIn("migration failed", err)
        self.assertIn(["git", "-C", str(self.repo_dir), "checkout", "--detach", OLD_SHA], calls)
        actions = [_compose_action(c) for c in calls if "compose" in c]
        self.assertFalse(any(a[:2] == ["up", "-d"] and "app" in a for a in actions))
        self.assertEqual(common.current_release(self.settings), OLD_SHA)

    def test_failed_health_restores_previous_version(self) -> None:
        (self.state_dir / "release.env").write_text(f"EB_IMAGE_TAG={OLD_SHA}\n", encoding="utf-8")
        calls: list[list[str]] = []
        checked: list[str] = []

        def fake_run(cmd, **kwargs):
            calls.append(list(cmd))
            if "symbolic-ref" in cmd:
                return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")
            if "rev-parse" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=f"{OLD_SHA}\n", stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        def fake_check(settings, tag, run=None):
            checked.append(tag)
            return tag == OLD_SHA

        rc, _out, err = self._run_release(
            NEW_SHA,
            run=fake_run,
            check=fake_check,
            take_backup=lambda *a, **k: "db/ok.dump",
        )
        self.assertEqual(rc, 1)
        self.assertEqual(checked, [NEW_SHA, OLD_SHA])
        self.assertIn("restored and healthy", err)
        self.assertEqual(common.current_release(self.settings), OLD_SHA)
        restore_cmd = common.compose(self.settings, OLD_SHA, "up", "-d", "app", "proxy", "certbot")
        self.assertIn(restore_cmd, calls)

    def test_failed_first_release_stops_app(self) -> None:
        calls: list[list[str]] = []

        def fake_run(cmd, **kwargs):
            calls.append(list(cmd))
            if "symbolic-ref" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout="main\n", stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        rc, _out, err = self._run_release(
            NEW_SHA,
            run=fake_run,
            check=lambda *a, **k: False,
            take_backup=lambda *a, **k: self.fail("should not back up on first release"),
        )
        self.assertEqual(rc, 1)
        self.assertIn("app stopped", err)
        self.assertIn(common.compose(self.settings, NEW_SHA, "stop", "app"), calls)
        self.assertIsNone(common.current_release(self.settings))

    def test_failed_restore_of_previous_version_exits_3(self) -> None:
        (self.state_dir / "release.env").write_text(f"EB_IMAGE_TAG={OLD_SHA}\n", encoding="utf-8")

        def fake_run(cmd, **kwargs):
            if "symbolic-ref" in cmd:
                return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")
            if "rev-parse" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=f"{OLD_SHA}\n", stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        rc, _out, err = self._run_release(
            NEW_SHA,
            run=fake_run,
            check=lambda *a, **k: False,
            take_backup=lambda *a, **k: "db/ok.dump",
        )
        self.assertEqual(rc, 3)
        self.assertIn("also failed", err)
        self.assertEqual(common.current_release(self.settings), OLD_SHA)

    def test_held_lock_exits_2(self) -> None:
        calls: list[list[str]] = []

        def fake_run(cmd, **kwargs):
            calls.append(list(cmd))
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        with common.operations_lock(self.settings):
            rc, _out, err = self._run_release(
                NEW_SHA,
                run=fake_run,
                check=lambda *a, **k: True,
            )
        self.assertEqual(rc, 2)
        self.assertIn("operations.lock", err)
        self.assertEqual(calls, [])

    def test_pre_release_backup_runs_without_deadlock(self) -> None:
        (self.state_dir / "release.env").write_text(f"EB_IMAGE_TAG={OLD_SHA}\n", encoding="utf-8")
        calls: list[list[str]] = []
        pings: list[str] = []

        def fake_run(cmd, **kwargs):
            calls.append(list(cmd))
            if "symbolic-ref" in cmd:
                return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")
            if "rev-parse" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=f"{OLD_SHA}\n", stderr="")
            if "pg_dump" in cmd:
                kwargs["stdout"].write(b"PGDMP-bytes")
                return subprocess.CompletedProcess(cmd, 0, stderr=b"")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        with (
            mock.patch.object(backup, "http_ping", side_effect=pings.append),
            mock.patch.object(
                backup,
                "utc_now",
                return_value=datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc),
            ),
        ):
            rc, _out, _err = self._run_release(
                NEW_SHA,
                run=fake_run,
                check=lambda *a, **k: True,
                take_backup=backup.backup,
            )
        self.assertEqual(rc, 0)
        self.assertEqual(pings, [SECRETS["EB_BACKUP_PING_URL"]])
        self.assertTrue(any("pg_dump" in c for c in calls))
        self.assertTrue(any("awscli" in c for c in calls))
        self.assertEqual(common.current_release(self.settings), NEW_SHA)
        self.assertEqual(list((self.state_dir / "backups").glob("*.dump")), [])

    def test_success_writes_release_env_issues_cert_and_prunes_own_images(self) -> None:
        (self.state_dir / "release.env").write_text(f"EB_IMAGE_TAG={OLD_SHA}\n", encoding="utf-8")
        calls: list[list[str]] = []
        removed: list[str] = []
        app_repo = f"{self.settings.image_repo}-app"
        proxy_repo = f"{self.settings.image_repo}-proxy"

        def fake_run(cmd, **kwargs):
            calls.append(list(cmd))
            if "symbolic-ref" in cmd:
                return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")
            if "rev-parse" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=f"{OLD_SHA}\n", stderr="")
            if cmd[:3] == ["run", "--rm", "--no-deps"] or _compose_action(cmd)[:4] == [
                "run",
                "--rm",
                "--no-deps",
                "--entrypoint",
            ]:
                if "test" in cmd:
                    return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")
            if cmd[:2] == ["docker", "images"]:
                repo = cmd[-1]
                return subprocess.CompletedProcess(
                    cmd,
                    0,
                    stdout=(
                        f"{repo}:{NEW_SHA}\n"
                        f"{repo}:{OLD_SHA}\n"
                        f"{repo}:{PRUNE_SHA}\n"
                        f"{repo}:<none>\n"
                        "other.example/keep:old\n"
                    ),
                    stderr="",
                )
            if cmd[:2] == ["docker", "rmi"]:
                removed.append(cmd[2])
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        with mock.patch.dict(os.environ, {"EB_ACME_SERVER": "https://acme.test/dir"}):
            rc, out, _err = self._run_release(
                NEW_SHA,
                run=fake_run,
                check=lambda *a, **k: True,
                take_backup=lambda *a, **k: "db/ok.dump",
            )
        self.assertEqual(rc, 0)
        self.assertIn(f"released {NEW_SHA}", out)
        self.assertEqual(common.current_release(self.settings), NEW_SHA)
        self.assertEqual(removed, [f"{app_repo}:{PRUNE_SHA}", f"{proxy_repo}:{PRUNE_SHA}"])
        cert_calls = [c for c in calls if "certonly" in c]
        self.assertEqual(len(cert_calls), 1)
        self.assertIn("--server", cert_calls[0])
        self.assertIn("https://acme.test/dir", cert_calls[0])

    def test_compose_includes_extra_files(self) -> None:
        extra = str(self.repo_dir / "infra" / "server" / "compose.test.yaml")
        with mock.patch.dict(os.environ, {"EB_COMPOSE_EXTRA": extra}):
            cmd = common.compose(self.settings, NEW_SHA, "ps")
        self.assertEqual(cmd[:2], ["env", f"EB_IMAGE_TAG={NEW_SHA}"])
        self.assertIn(extra, cmd)
        self.assertEqual(cmd[-1], "ps")

    def test_backup_env_example_defaults_to_ap_south_1(self) -> None:
        example = Path(__file__).with_name("backup.env.example")
        self.assertEqual(common.read_env(example).get("AWS_DEFAULT_REGION"), "ap-south-1")

    def test_aws_provider_uses_var_region(self) -> None:
        versions_tf = Path(__file__).with_name("aws") / "versions.tf"
        text = versions_tf.read_text(encoding="utf-8")
        match = re.search(r'(?m)^provider\s+"aws"\s*\{(.*?)^\}', text, re.DOTALL)
        self.assertIsNotNone(match, 'missing provider "aws" block in versions.tf')
        self.assertRegex(match.group(1), r"(?m)^\s*region\s*=\s*var\.region\s*$")


if __name__ == "__main__":
    unittest.main()
