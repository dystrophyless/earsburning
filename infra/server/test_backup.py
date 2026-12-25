"""Unit tests for backup.py (fake runner, cross-platform)."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
import io
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from unittest import mock

import backup
import common

TEST_BUCKET = "test-backup-bucket"
TEST_PING_URL = "https://heartbeat.example.test/secret-token-value"
FIXED_TIME = datetime(2026, 12, 25, 20, 0, 5, tzinfo=timezone.utc)
EXPECTED_NAME = "earsburning-20261225T200005Z.dump"
EXPECTED_KEY = f"db/{EXPECTED_NAME}"


class BackupTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.config_dir = self.root / "config"
        self.state_dir = self.root / "state"
        self.config_dir.mkdir(parents=True)
        self.state_dir.mkdir(parents=True)
        (self.config_dir / "backup.env").write_text(
            "AWS_ACCESS_KEY_ID=fake-id\n"
            "AWS_SECRET_ACCESS_KEY=fake-secret\n"
            "AWS_DEFAULT_REGION=eu-central-1\n"
            f"EB_BACKUP_BUCKET={TEST_BUCKET}\n"
            f"EB_BACKUP_PING_URL={TEST_PING_URL}\n",
            encoding="utf-8",
        )
        (self.config_dir / "server.env").write_text(
            "EB_DOMAIN=earsburning.test\n"
            "EB_ACME_EMAIL=ops@earsburning.test\n"
            "EB_IMAGE_REPO=eb\n",
            encoding="utf-8",
        )
        self.settings = common.Settings(
            repo_dir=self.root / "repo",
            config_dir=self.config_dir,
            state_dir=self.state_dir,
            domain="earsburning.test",
            image_repo="eb",
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _dump_files(self) -> list[Path]:
        backups_dir = self.state_dir / "backups"
        return list(backups_dir.glob("*")) if backups_dir.exists() else []

    def test_success_pings_after_upload_and_removes_local_file(self) -> None:
        events: list[str] = []

        def fake_run(cmd, **kwargs):
            if "pg_dump" in cmd:
                events.append("dump")
                kwargs["stdout"].write(b"PGDMP-data")
                return subprocess.CompletedProcess(cmd, 0, stderr=b"")
            if "pg_restore" in cmd:
                events.append("check")
                self.assertEqual(kwargs["stdin"].read(), b"PGDMP-data")
                return subprocess.CompletedProcess(cmd, 0, stderr=b"")
            if "awscli" in cmd:
                events.append("upload")
                self.assertEqual(
                    cmd[-4:],
                    [
                        "s3",
                        "cp",
                        f"/backups/{EXPECTED_NAME}",
                        f"s3://{TEST_BUCKET}/{EXPECTED_KEY}",
                    ],
                )
                return subprocess.CompletedProcess(cmd, 0, stderr=b"")
            self.fail(f"unexpected command: {cmd}")

        key = backup.backup(
            self.settings,
            run=fake_run,
            ping=lambda url: events.append(f"ping:{url == TEST_PING_URL}"),
            now=lambda: FIXED_TIME,
        )
        self.assertEqual(key, EXPECTED_KEY)
        self.assertEqual(events, ["dump", "check", "upload", "ping:True"])
        self.assertEqual(self._dump_files(), [])

    def test_failed_dump_skips_check_upload_ping_and_cleans_up(self) -> None:
        events: list[str] = []

        def fake_run(cmd, **kwargs):
            if "pg_dump" in cmd:
                events.append("dump")
                kwargs["stdout"].write(b"partial")
                return subprocess.CompletedProcess(cmd, 1, stderr=b"")
            self.fail(f"unexpected command: {cmd}")

        with self.assertRaisesRegex(RuntimeError, "pg_dump failed"):
            backup.backup(
                self.settings,
                run=fake_run,
                ping=lambda _url: events.append("ping"),
                now=lambda: FIXED_TIME,
            )
        self.assertEqual(events, ["dump"])
        self.assertEqual(self._dump_files(), [])

    def test_empty_dump_skips_check_upload_ping_and_cleans_up(self) -> None:
        events: list[str] = []

        def fake_run(cmd, **kwargs):
            if "pg_dump" in cmd:
                events.append("dump")
                return subprocess.CompletedProcess(cmd, 0, stderr=b"")
            self.fail(f"unexpected command: {cmd}")

        with self.assertRaisesRegex(RuntimeError, "empty backup"):
            backup.backup(
                self.settings,
                run=fake_run,
                ping=lambda _url: events.append("ping"),
                now=lambda: FIXED_TIME,
            )
        self.assertEqual(events, ["dump"])
        self.assertEqual(self._dump_files(), [])

    def test_failed_check_skips_upload_ping_and_cleans_up(self) -> None:
        events: list[str] = []

        def fake_run(cmd, **kwargs):
            if "pg_dump" in cmd:
                events.append("dump")
                kwargs["stdout"].write(b"bad-dump")
                return subprocess.CompletedProcess(cmd, 0, stderr=b"")
            if "pg_restore" in cmd:
                events.append("check")
                return subprocess.CompletedProcess(cmd, 1, stderr=b"")
            self.fail(f"unexpected command: {cmd}")

        with self.assertRaisesRegex(RuntimeError, "pg_restore --list failed"):
            backup.backup(
                self.settings,
                run=fake_run,
                ping=lambda _url: events.append("ping"),
                now=lambda: FIXED_TIME,
            )
        self.assertEqual(events, ["dump", "check"])
        self.assertEqual(self._dump_files(), [])

    def test_failed_upload_skips_ping_and_cleans_up(self) -> None:
        events: list[str] = []

        def fake_run(cmd, **kwargs):
            if "pg_dump" in cmd:
                events.append("dump")
                kwargs["stdout"].write(b"good-dump")
                return subprocess.CompletedProcess(cmd, 0, stderr=b"")
            if "pg_restore" in cmd:
                events.append("check")
                return subprocess.CompletedProcess(cmd, 0, stderr=b"")
            if "awscli" in cmd:
                events.append("upload")
                return subprocess.CompletedProcess(cmd, 1, stderr=b"")
            self.fail(f"unexpected command: {cmd}")

        with self.assertRaisesRegex(RuntimeError, "upload failed"):
            backup.backup(
                self.settings,
                run=fake_run,
                ping=lambda _url: events.append("ping"),
                now=lambda: FIXED_TIME,
            )
        self.assertEqual(events, ["dump", "check", "upload"])
        self.assertEqual(self._dump_files(), [])

    def test_failed_ping_cleans_up_and_hides_url(self) -> None:
        def fake_run(cmd, **kwargs):
            if "pg_dump" in cmd:
                kwargs["stdout"].write(b"good-dump")
            return subprocess.CompletedProcess(cmd, 0, stderr=b"")

        with mock.patch("urllib.request.urlopen", side_effect=OSError(TEST_PING_URL)):
            with self.assertRaises(RuntimeError) as ctx:
                backup.backup(
                    self.settings,
                    run=fake_run,
                    ping=backup.http_ping,
                    now=lambda: FIXED_TIME,
                )
        self.assertNotIn(TEST_PING_URL, str(ctx.exception))
        self.assertEqual(self._dump_files(), [])

    def test_missing_backup_env_keys_refused_without_values(self) -> None:
        (self.config_dir / "backup.env").write_text(
            "EB_BACKUP_BUCKET=\n"
            f"EB_BACKUP_PING_URL={TEST_PING_URL}\n",
            encoding="utf-8",
        )
        with self.assertRaises(common.Refused) as ctx:
            backup.backup(
                self.settings,
                run=lambda *a, **k: self.fail("should not run commands"),
                ping=lambda _url: self.fail("should not ping"),
                now=lambda: FIXED_TIME,
            )
        self.assertIn("backup.env: EB_BACKUP_BUCKET", str(ctx.exception))
        self.assertNotIn(TEST_PING_URL, str(ctx.exception))

    def test_held_lock_makes_main_wait_and_succeed(self) -> None:
        acquired = threading.Event()
        called: list[str] = []

        def holder() -> None:
            with common.operations_lock(self.settings):
                acquired.set()
                threading.Event().wait(0.35)

        thread = threading.Thread(target=holder)
        thread.start()
        self.assertTrue(acquired.wait(timeout=2.0))

        stdout = io.StringIO()
        stderr = io.StringIO()
        with (
            mock.patch.dict(
                os.environ,
                {
                    "EB_CONFIG_DIR": str(self.config_dir),
                    "EB_STATE_DIR": str(self.state_dir),
                    "EB_BACKUP_LOCK_WAIT": "3",
                },
            ),
            mock.patch.object(backup, "backup", side_effect=lambda _s: (called.append("ran"), EXPECTED_KEY)[1]),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            rc = backup.main()
        thread.join(timeout=2.0)
        self.assertEqual(rc, 0)
        self.assertEqual(called, ["ran"])
        self.assertIn(EXPECTED_KEY, stdout.getvalue())

    def test_held_lock_timeout_exits_nonzero_without_dump_or_ping(self) -> None:
        acquired = threading.Event()
        release_event = threading.Event()

        def holder() -> None:
            with common.operations_lock(self.settings):
                acquired.set()
                release_event.wait(timeout=3.0)

        thread = threading.Thread(target=holder)
        thread.start()
        self.assertTrue(acquired.wait(timeout=2.0))

        stdout = io.StringIO()
        stderr = io.StringIO()
        try:
            with (
                mock.patch.dict(
                    os.environ,
                    {
                        "EB_CONFIG_DIR": str(self.config_dir),
                        "EB_STATE_DIR": str(self.state_dir),
                        "EB_BACKUP_LOCK_WAIT": "0.15",
                    },
                ),
                mock.patch.object(backup, "backup", side_effect=AssertionError("must not run backup")),
                redirect_stdout(stdout),
                redirect_stderr(stderr),
            ):
                rc = backup.main()
        finally:
            release_event.set()
            thread.join(timeout=2.0)
        self.assertNotEqual(rc, 0)
        self.assertIn("operations.lock", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
