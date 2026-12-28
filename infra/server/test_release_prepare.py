"""Offline tests for release.py recorded-release reset and prepare hook."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

import common
import release
from test_release import _compose_action, _write_examples, _write_full_config

RECORDED_SHA = "1" * 40
TARGET_SHA = "2" * 40
INTERRUPTED_SHA = "9" * 40


class ReleasePrepareTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.repo_dir = self.root / "repo"
        self.config_dir = self.root / "config"
        self.state_dir = self.root / "state"
        self.example_dir = self.root / "examples"
        (self.repo_dir / ".git").mkdir(parents=True)
        self.state_dir.mkdir(parents=True)
        _write_examples(self.example_dir)
        _write_full_config(self.config_dir)
        self.settings = common.Settings(
            repo_dir=self.repo_dir,
            config_dir=self.config_dir,
            state_dir=self.state_dir,
            domain="earsburning.test",
            image_repo="ghcr.io/example/earsburning",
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

    def _record_release(self, sha: str = RECORDED_SHA) -> None:
        (self.state_dir / "release.env").write_text(f"EB_IMAGE_TAG={sha}\n", encoding="utf-8")

    def _run_release(self, sha: str, **kwargs) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            rc = release.release(sha, self.settings, **kwargs)
        return rc, stdout.getvalue(), stderr.getvalue()

    def test_success_calls_prepare_once_after_backup_and_before_postgres_and_migrate(self) -> None:
        self._record_release()
        lock_file = self.repo_dir / ".git" / "index.lock"
        lock_file.write_text("stale", encoding="utf-8")
        events: list[str] = []

        def fake_run(cmd, **kwargs):
            if cmd[:4] == ["git", "-C", str(self.repo_dir), "checkout"]:
                if "--force" in cmd:
                    self.assertFalse(lock_file.exists(), "index.lock must be removed before force checkout")
                    events.append(f"force-checkout:{cmd[-1]}")
                else:
                    events.append(f"checkout:{cmd[-1]}")
            elif "compose" in cmd:
                action = _compose_action(cmd)
                if action == ["pull", "app", "proxy"]:
                    events.append("pull")
                elif action == ["up", "-d", "--wait", "postgres"]:
                    events.append("postgres")
                elif action == ["run", "--rm", "--no-deps", "migrate"]:
                    events.append("migrate")
                elif action == ["up", "-d", "app", "proxy", "certbot"]:
                    events.append("up")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        def fake_backup(*args, **kwargs):
            events.append("backup")
            return "db/ok.dump"

        def fake_prepare() -> None:
            events.append("prepare")

        rc, _out, _err = self._run_release(
            TARGET_SHA,
            run=fake_run,
            check=lambda *a, **k: True,
            take_backup=fake_backup,
            prepare=fake_prepare,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(events.count("prepare"), 1)
        self.assertEqual(
            events,
            [
                f"force-checkout:{RECORDED_SHA}",
                f"checkout:{TARGET_SHA}",
                "pull",
                "backup",
                "prepare",
                "postgres",
                "migrate",
                "up",
            ],
        )
        self.assertFalse(lock_file.exists())

    def test_first_release_calls_prepare_once_without_force_checkout(self) -> None:
        lock_file = self.repo_dir / ".git" / "index.lock"
        lock_file.write_text("keep-me", encoding="utf-8")
        events: list[str] = []
        calls: list[list[str]] = []

        def fake_run(cmd, **kwargs):
            calls.append(list(cmd))
            if "symbolic-ref" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout="main\n", stderr="")
            if "compose" in cmd:
                action = _compose_action(cmd)
                if action == ["pull", "app", "proxy"]:
                    events.append("pull")
                elif action == ["up", "-d", "--wait", "postgres"]:
                    events.append("postgres")
                elif action == ["run", "--rm", "--no-deps", "migrate"]:
                    events.append("migrate")
                elif action == ["up", "-d", "app", "proxy", "certbot"]:
                    events.append("up")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        rc, _out, _err = self._run_release(
            TARGET_SHA,
            run=fake_run,
            check=lambda *a, **k: True,
            take_backup=lambda *a, **k: self.fail("should not back up on first release"),
            prepare=lambda: events.append("prepare"),
        )
        self.assertEqual(rc, 0)
        self.assertTrue(lock_file.exists())
        self.assertFalse(any("--force" in c for c in calls))
        self.assertEqual(events, ["pull", "prepare", "postgres", "migrate", "up"])

    def test_failed_backup_calls_no_prepare_postgres_migrate_or_up(self) -> None:
        self._record_release()
        prepare_calls = 0
        calls: list[list[str]] = []

        def fake_run(cmd, **kwargs):
            calls.append(list(cmd))
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        def fake_prepare() -> None:
            nonlocal prepare_calls
            prepare_calls += 1

        def fail_backup(*args, **kwargs):
            raise RuntimeError("dump failed")

        rc, _out, err = self._run_release(
            TARGET_SHA,
            run=fake_run,
            check=lambda *a, **k: True,
            take_backup=fail_backup,
            prepare=fake_prepare,
        )
        self.assertEqual(rc, 2)
        self.assertIn("pre-release backup failed", err)
        self.assertEqual(prepare_calls, 0)
        actions = [_compose_action(c) for c in calls if "compose" in c]
        self.assertEqual(actions, [["pull", "app", "proxy"]])
        self.assertIn(["git", "-C", str(self.repo_dir), "checkout", "--detach", RECORDED_SHA], calls)

    def test_earlier_refusals_never_call_prepare(self) -> None:
        self._record_release()
        prepare_calls = 0

        def fake_prepare() -> None:
            nonlocal prepare_calls
            prepare_calls += 1

        # Not on origin/main
        rc, _out, _err = self._run_release(
            TARGET_SHA,
            run=lambda cmd, **k: subprocess.CompletedProcess(
                cmd,
                1 if "merge-base" in cmd else 0,
                stdout="",
                stderr="",
            ),
            check=lambda *a, **k: True,
            prepare=fake_prepare,
        )
        self.assertEqual(rc, 2)
        self.assertEqual(prepare_calls, 0)

        # Pull failure
        rc, _out, _err = self._run_release(
            TARGET_SHA,
            run=lambda cmd, **k: subprocess.CompletedProcess(
                cmd,
                1 if "compose" in cmd and _compose_action(cmd) == ["pull", "app", "proxy"] else 0,
                stdout="",
                stderr="",
            ),
            check=lambda *a, **k: True,
            prepare=fake_prepare,
        )
        self.assertEqual(rc, 2)
        self.assertEqual(prepare_calls, 0)

        # Invalid SHA
        rc, _out, _err = self._run_release(
            "bad-sha",
            run=lambda cmd, **k: subprocess.CompletedProcess(cmd, 0, stdout="", stderr=""),
            check=lambda *a, **k: True,
            prepare=fake_prepare,
        )
        self.assertEqual(rc, 2)
        self.assertEqual(prepare_calls, 0)

    def test_failed_recorded_checkout_returns_2(self) -> None:
        self._record_release()
        lock_file = self.repo_dir / ".git" / "index.lock"
        lock_file.write_text("stale", encoding="utf-8")
        calls: list[list[str]] = []
        prepare_calls = 0

        def fake_run(cmd, **kwargs):
            calls.append(list(cmd))
            if "checkout" in cmd and "--force" in cmd:
                return subprocess.CompletedProcess(cmd, 128, stdout="", stderr="dirty error")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        def fake_prepare() -> None:
            nonlocal prepare_calls
            prepare_calls += 1

        rc, _out, _err = self._run_release(
            TARGET_SHA,
            run=fake_run,
            check=lambda *a, **k: True,
            prepare=fake_prepare,
        )
        self.assertEqual(rc, 2)
        self.assertFalse(lock_file.exists())
        self.assertEqual(prepare_calls, 0)
        self.assertFalse(any("compose" in c for c in calls))
        self.assertFalse(
            any(c == ["git", "-C", str(self.repo_dir), "checkout", "--detach", TARGET_SHA] for c in calls)
        )

    def test_interrupted_head_with_failing_health_rolls_back_to_recorded_and_reruns_prepare(self) -> None:
        self._record_release(RECORDED_SHA)
        events: list[str] = []
        calls: list[list[str]] = []
        head = INTERRUPTED_SHA

        def fake_run(cmd, **kwargs):
            nonlocal head
            calls.append(list(cmd))
            if cmd[:4] == ["git", "-C", str(self.repo_dir), "symbolic-ref"]:
                return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")
            if cmd[:4] == ["git", "-C", str(self.repo_dir), "rev-parse"]:
                return subprocess.CompletedProcess(cmd, 0, stdout=f"{head}\n", stderr="")
            if cmd[:4] == ["git", "-C", str(self.repo_dir), "checkout"]:
                head = cmd[-1]
                mode = "force-checkout" if "--force" in cmd else "checkout"
                events.append(f"{mode}:{head}")
            elif "compose" in cmd:
                action = _compose_action(cmd)
                if action == ["up", "-d", "app", "proxy", "certbot"]:
                    tag = cmd[1].removeprefix("EB_IMAGE_TAG=")
                    events.append(f"up:{tag}")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        def fake_check(settings, tag, run=None):
            events.append(f"check:{tag}")
            return tag == RECORDED_SHA

        rc, _out, err = self._run_release(
            TARGET_SHA,
            run=fake_run,
            check=fake_check,
            take_backup=lambda *a, **k: "db/ok.dump",
            prepare=lambda: events.append("prepare"),
        )
        self.assertEqual(rc, 1)
        self.assertEqual(head, RECORDED_SHA)
        self.assertIn("restored and healthy", err)
        self.assertEqual(events.count("prepare"), 2)
        self.assertEqual(
            events,
            [
                f"force-checkout:{RECORDED_SHA}",
                f"checkout:{TARGET_SHA}",
                "prepare",
                f"up:{TARGET_SHA}",
                f"check:{TARGET_SHA}",
                f"checkout:{RECORDED_SHA}",
                f"up:{RECORDED_SHA}",
                f"check:{RECORDED_SHA}",
                "prepare",
            ],
        )
        self.assertFalse(any(INTERRUPTED_SHA in " ".join(c) for c in calls))

    def test_failed_rollback_reruns_prepare_and_keeps_exit_3(self) -> None:
        self._record_release(RECORDED_SHA)
        events: list[str] = []

        def fake_run(cmd, **kwargs):
            if cmd[:4] == ["git", "-C", str(self.repo_dir), "checkout"]:
                events.append(f"checkout:{cmd[-1]}")
            elif "compose" in cmd and _compose_action(cmd) == ["up", "-d", "app", "proxy", "certbot"]:
                tag = cmd[1].removeprefix("EB_IMAGE_TAG=")
                events.append(f"up:{tag}")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        def fake_prepare() -> None:
            events.append("prepare")
            if events.count("prepare") == 2:
                raise RuntimeError("SECRET_COMMAND_OUTPUT_LEAK")

        rc, _out, err = self._run_release(
            TARGET_SHA,
            run=fake_run,
            check=lambda settings, tag, run=None: (events.append(f"check:{tag}"), False)[1],
            take_backup=lambda *a, **k: "db/ok.dump",
            prepare=fake_prepare,
        )
        self.assertEqual(rc, 3)
        self.assertIn("also failed", err)
        self.assertNotIn("SECRET_COMMAND_OUTPUT_LEAK", err)
        self.assertEqual(events.count("prepare"), 2)
        self.assertEqual(events[-2:], [f"check:{RECORDED_SHA}", "prepare"])

    def test_failed_prepare_restore_after_healthy_rollback_returns_3(self) -> None:
        self._record_release(RECORDED_SHA)
        events: list[str] = []

        def fake_run(cmd, **kwargs):
            if cmd[:4] == ["git", "-C", str(self.repo_dir), "checkout"]:
                events.append(f"checkout:{cmd[-1]}")
            elif "compose" in cmd and _compose_action(cmd) == ["up", "-d", "app", "proxy", "certbot"]:
                tag = cmd[1].removeprefix("EB_IMAGE_TAG=")
                events.append(f"up:{tag}")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        def fake_prepare() -> None:
            events.append("prepare")
            if events.count("prepare") == 2:
                raise RuntimeError("SECRET_HOST_RESTORE_LEAK")

        rc, _out, err = self._run_release(
            TARGET_SHA,
            run=fake_run,
            check=lambda settings, tag, run=None: (events.append(f"check:{tag}"), tag == RECORDED_SHA)[1],
            take_backup=lambda *a, **k: "db/ok.dump",
            prepare=fake_prepare,
        )
        self.assertEqual(rc, 3)
        self.assertIn("restoring host configuration also failed", err)
        self.assertNotIn("restored and healthy", err)
        self.assertNotIn("SECRET_HOST_RESTORE_LEAK", err)
        self.assertEqual(events.count("prepare"), 2)
        self.assertEqual(events[-2:], [f"check:{RECORDED_SHA}", "prepare"])

    def test_failed_prepare_restore_after_first_release_stop_returns_3(self) -> None:
        calls = 0

        def fake_prepare() -> None:
            nonlocal calls
            calls += 1
            if calls == 2:
                raise RuntimeError("SECRET_FIRST_RESTORE_LEAK")

        rc, _out, err = self._run_release(
            TARGET_SHA,
            run=lambda cmd, **k: subprocess.CompletedProcess(cmd, 0, stdout="", stderr=""),
            check=lambda settings, tag, run=None: False,
            take_backup=lambda *a, **k: self.fail("should not back up on first release"),
            prepare=fake_prepare,
        )
        self.assertEqual(rc, 3)
        self.assertEqual(calls, 2)
        self.assertIn("restoring host configuration also failed", err)
        self.assertNotIn("SECRET_FIRST_RESTORE_LEAK", err)

    def test_raising_first_prepare_restores_reruns_and_returns_2(self) -> None:
        self._record_release(RECORDED_SHA)
        events: list[str] = []

        def fake_run(cmd, **kwargs):
            if cmd[:4] == ["git", "-C", str(self.repo_dir), "checkout"]:
                events.append(f"checkout:{cmd[-1]}")
            elif "compose" in cmd:
                events.append("compose:" + " ".join(_compose_action(cmd)))
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        def fake_prepare() -> None:
            events.append("prepare")
            if events.count("prepare") == 1:
                raise common.Refused("bootstrap failed")

        rc, _out, err = self._run_release(
            TARGET_SHA,
            run=fake_run,
            check=lambda *a, **k: True,
            take_backup=lambda *a, **k: "db/ok.dump",
            prepare=fake_prepare,
        )
        self.assertEqual(rc, 2)
        self.assertIn("bootstrap failed", err)
        self.assertEqual(
            events,
            [
                f"checkout:{RECORDED_SHA}",
                f"checkout:{TARGET_SHA}",
                "compose:pull app proxy",
                "prepare",
                f"checkout:{RECORDED_SHA}",
                "prepare",
            ],
        )

    def test_second_prepare_failure_prints_no_output_and_keeps_exit_code(self) -> None:
        self._record_release(RECORDED_SHA)
        calls = 0

        def fake_prepare() -> None:
            nonlocal calls
            calls += 1
            if calls == 1:
                raise common.Refused("first failed")
            raise RuntimeError("RAW_STDERR_SECRET_12345")

        rc, _out, err = self._run_release(
            TARGET_SHA,
            run=lambda cmd, **k: subprocess.CompletedProcess(cmd, 0, stdout="", stderr=""),
            check=lambda *a, **k: True,
            take_backup=lambda *a, **k: "db/ok.dump",
            prepare=fake_prepare,
        )
        self.assertEqual(rc, 2)
        self.assertEqual(calls, 2)
        self.assertIn("first failed", err)
        self.assertNotIn("RAW_STDERR_SECRET_12345", err)

    def test_failed_migration_restores_checkout_and_reruns_prepare(self) -> None:
        self._record_release(RECORDED_SHA)
        events: list[str] = []

        def fake_run(cmd, **kwargs):
            if cmd[:4] == ["git", "-C", str(self.repo_dir), "checkout"]:
                events.append(f"checkout:{cmd[-1]}")
            elif "compose" in cmd and _compose_action(cmd) == ["run", "--rm", "--no-deps", "migrate"]:
                events.append("migrate-fail")
                return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        rc, _out, err = self._run_release(
            TARGET_SHA,
            run=fake_run,
            check=lambda *a, **k: True,
            take_backup=lambda *a, **k: "db/ok.dump",
            prepare=lambda: events.append("prepare"),
        )
        self.assertEqual(rc, 2)
        self.assertIn("migration failed", err)
        self.assertEqual(
            events,
            [
                f"checkout:{RECORDED_SHA}",
                f"checkout:{TARGET_SHA}",
                "prepare",
                "migrate-fail",
                f"checkout:{RECORDED_SHA}",
                "prepare",
            ],
        )

    def test_failed_postgres_and_cert_restore_and_rerun_prepare(self) -> None:
        self._record_release(RECORDED_SHA)
        for name, fail_predicate, expected_msg in (
            (
                "postgres",
                lambda cmd: "compose" in cmd and _compose_action(cmd) == ["up", "-d", "--wait", "postgres"],
                "postgres startup failed",
            ),
            (
                "cert",
                lambda cmd: "compose" in cmd and ("test" in cmd or "certonly" in cmd),
                "TLS certificate check or issuance failed",
            ),
        ):
            with self.subTest(stage=name):
                events: list[str] = []

                def fake_run(cmd, _pred=fail_predicate, _events=events, **kwargs):
                    if cmd[:4] == ["git", "-C", str(self.repo_dir), "checkout"]:
                        _events.append(f"checkout:{cmd[-1]}")
                    if _pred(cmd):
                        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")
                    return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

                rc, _out, err = self._run_release(
                    TARGET_SHA,
                    run=fake_run,
                    check=lambda *a, **k: True,
                    take_backup=lambda *a, **k: "db/ok.dump",
                    prepare=lambda _events=events: _events.append("prepare"),
                )
                self.assertEqual(rc, 2)
                self.assertIn(expected_msg, err)
                self.assertEqual(events.count("prepare"), 2)
                self.assertEqual(events[-2:], [f"checkout:{RECORDED_SHA}", "prepare"])

    def test_index_lock_unlink_oserror_returns_2(self) -> None:
        self._record_release(RECORDED_SHA)
        prepare_calls = 0

        def fake_prepare() -> None:
            nonlocal prepare_calls
            prepare_calls += 1

        with mock.patch.object(Path, "unlink", side_effect=OSError("permission denied")):
            rc, _out, err = self._run_release(
                TARGET_SHA,
                run=lambda cmd, **k: subprocess.CompletedProcess(cmd, 0, stdout="", stderr=""),
                check=lambda *a, **k: True,
                prepare=fake_prepare,
            )
        self.assertEqual(rc, 2)
        self.assertIn("index.lock", err)
        self.assertEqual(prepare_calls, 0)

    def _failing_restore_run(self, events: list[str], fail_action: list[str] | None = None):
        """Every checkout back to the recorded commit fails after the target checkout."""
        at_target = False

        def fake_run(cmd, **kwargs):
            nonlocal at_target
            if cmd[:4] == ["git", "-C", str(self.repo_dir), "checkout"]:
                events.append(f"checkout:{cmd[-1]}")
                if cmd[-1] == TARGET_SHA:
                    at_target = True
                elif at_target:
                    return subprocess.CompletedProcess(cmd, 128, stdout="", stderr="SECRET_GIT")
            elif "compose" in cmd and _compose_action(cmd) == fail_action:
                return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        return fake_run

    def test_failed_rollback_checkout_returns_3_without_rerunning_target_bootstrap(self) -> None:
        self._record_release(RECORDED_SHA)
        events: list[str] = []
        rc, _out, err = self._run_release(
            TARGET_SHA,
            run=self._failing_restore_run(events),
            check=lambda settings, tag, run=None: tag == RECORDED_SHA,
            take_backup=lambda *a, **k: "db/ok.dump",
            prepare=lambda: events.append("prepare"),
        )
        self.assertEqual(rc, 3)
        self.assertEqual(events.count("prepare"), 1)
        self.assertNotIn("restored and healthy", err)
        self.assertNotIn("SECRET_GIT", err)

    def test_failed_checkout_restore_after_prepare_on_refusal_returns_3(self) -> None:
        self._record_release(RECORDED_SHA)
        events: list[str] = []
        rc, _out, _err = self._run_release(
            TARGET_SHA,
            run=self._failing_restore_run(events, ["run", "--rm", "--no-deps", "migrate"]),
            check=lambda *a, **k: True,
            take_backup=lambda *a, **k: "db/ok.dump",
            prepare=lambda: events.append("prepare"),
        )
        self.assertEqual(rc, 3)
        self.assertEqual(events.count("prepare"), 1)

    def test_failed_checkout_restore_before_prepare_warns_and_returns_2(self) -> None:
        self._record_release(RECORDED_SHA)
        rc, _out, err = self._run_release(
            TARGET_SHA,
            run=self._failing_restore_run([], ["pull", "app", "proxy"]),
            check=lambda *a, **k: True,
        )
        self.assertEqual(rc, 2)
        self.assertIn("git checkout of the previous commit failed", err)

    def test_first_release_that_cannot_stop_app_returns_3(self) -> None:
        def fake_run(cmd, **kwargs):
            failed = "compose" in cmd and _compose_action(cmd) == ["stop", "app"]
            return subprocess.CompletedProcess(cmd, int(failed), stdout="", stderr="")

        rc, _out, err = self._run_release(
            TARGET_SHA,
            run=fake_run,
            check=lambda *a, **k: False,
        )
        self.assertEqual(rc, 3)
        self.assertNotIn("app stopped", err)


if __name__ == "__main__":
    unittest.main()
