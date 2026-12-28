"""Offline tests for autorelease.py."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest
from unittest import mock
import urllib.error

import autorelease
import backup
import common
import release
from test_release import _compose_action, _write_examples, _write_full_config

RUNNING_SHA = "1" * 40
TARGET_SHA = "2" * 40
THIRD_SHA = "3" * 40
INTERRUPTED_SHA = "9" * 40


class _FakeHttpResponse:
    def __init__(self, status: int = 200, body: bytes = b"{}") -> None:
        self.status = status
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> _FakeHttpResponse:
        return self

    def __exit__(self, *args) -> None:
        return None


class AutoreleaseTests(unittest.TestCase):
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
        self._now_patch = mock.patch.object(
            backup,
            "utc_now",
            return_value=datetime(2026, 12, 28, 12, 0, 0, tzinfo=timezone.utc),
        )
        self._now_patch.start()
        self._env_patch = mock.patch.dict(
            os.environ,
            {"EB_COMPOSE_EXTRA": "", "EB_ACME_SERVER": ""},
            clear=False,
        )
        self._env_patch.start()

    def tearDown(self) -> None:
        self._env_patch.stop()
        self._now_patch.stop()
        self._example_patch.stop()
        self._tmp.cleanup()

    def _record_release(self, sha: str = RUNNING_SHA) -> None:
        (self.state_dir / "release.env").write_text(f"EB_IMAGE_TAG={sha}\n", encoding="utf-8")

    def _read_state(self) -> dict:
        return json.loads((self.state_dir / "autorelease.json").read_text(encoding="utf-8"))

    def _read_status(self) -> dict:
        return json.loads((self.state_dir / "public" / "release.json").read_text(encoding="utf-8"))

    def _snapshot_env_files(self) -> dict[str, bytes]:
        return {
            path.name: path.read_bytes()
            for path in sorted(self.config_dir.glob("*.env"))
        }

    def _git_runner(
        self,
        target: str = TARGET_SHA,
        diff_files: list[str] | None = None,
        fetch_rc: int = 0,
        diff_rc: int = 0,
    ):
        files = ["app/src/main.py"] if diff_files is None else diff_files

        def fake_run(cmd, **kwargs):
            if cmd[:4] == ["git", "-C", str(self.repo_dir), "fetch"]:
                return subprocess.CompletedProcess(cmd, fetch_rc, stdout="", stderr="fetch err")
            if cmd[:4] == ["git", "-C", str(self.repo_dir), "rev-parse"]:
                return subprocess.CompletedProcess(cmd, 0, stdout=f"{target}\n", stderr="")
            if cmd[:4] == ["git", "-C", str(self.repo_dir), "diff"]:
                stdout = "\n".join(files) + ("\n" if files else "")
                return subprocess.CompletedProcess(cmd, diff_rc, stdout=stdout, stderr="diff err")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        return fake_run

    def test_unreleased_server_does_nothing(self) -> None:
        called = False

        def fake_run(cmd, **kwargs):
            nonlocal called
            called = True
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        rc = autorelease.tick(
            self.settings,
            run=fake_run,
            release_fn=lambda *a, **k: self.fail("should not release"),
            notify=lambda *a, **k: self.fail("should not notify"),
        )
        self.assertEqual(rc, 0)
        self.assertFalse(called)
        self.assertFalse((self.state_dir / "autorelease.json").exists())
        self.assertFalse((self.state_dir / "public" / "release.json").exists())

    def test_new_target_released_once_and_unrelated_changes_skip_release(self) -> None:
        self._record_release(RUNNING_SHA)
        releases: list[tuple[str, object]] = []
        alerts: list[tuple[str, str]] = []

        def fake_release(sha, settings, run=None, prepare=None):
            releases.append((sha, prepare))
            self._record_release(sha)
            return 0

        # Unrelated docs change releases nothing.
        rc = autorelease.tick(
            self.settings,
            run=self._git_runner(
                target=TARGET_SHA,
                diff_files=[
                    "docs/README.md",
                    "README.md",
                    "infra/server/aws/main.tf",
                    "infra/server/test_autorelease.py",
                    "infra/server/sub/test_helper.py",
                ],
            ),
            release_fn=fake_release,
            notify=lambda s, subj, text: (alerts.append((subj, text)), True)[1],
        )
        self.assertEqual(rc, 0)
        self.assertEqual(releases, [])
        status = self._read_status()
        self.assertEqual(status["state"], "live")
        self.assertEqual(status["live"], RUNNING_SHA)
        self.assertEqual(status["target"], TARGET_SHA)
        self.assertEqual(status["reason"], "no site changes")
        self.assertEqual(status["at"], "2026-12-28T12:00:00Z")
        self.assertEqual(alerts, [])

        # New site-affecting target releases once.
        rc = autorelease.tick(
            self.settings,
            run=self._git_runner(target=THIRD_SHA, diff_files=["app/src/index.ts"]),
            release_fn=fake_release,
            notify=lambda s, subj, text: (alerts.append((subj, text)), True)[1],
        )
        self.assertEqual(rc, 0)
        self.assertEqual(len(releases), 1)
        self.assertEqual(releases[0][0], THIRD_SHA)
        self.assertIsNone(releases[0][1])
        status = self._read_status()
        self.assertEqual(status["state"], "live")
        self.assertEqual(status["live"], THIRD_SHA)
        self.assertEqual(status["target"], THIRD_SHA)
        self.assertEqual(status["reason"], "released")
        self.assertIsNone(self._read_state()["recover"])

        # Same target again does not release a second time.
        rc = autorelease.tick(
            self.settings,
            run=self._git_runner(target=THIRD_SHA, diff_files=["app/src/index.ts"]),
            release_fn=fake_release,
            notify=lambda s, subj, text: (alerts.append((subj, text)), True)[1],
        )
        self.assertEqual(rc, 0)
        self.assertEqual(len(releases), 1)
        self.assertEqual(alerts, [])

    def test_diff_filter_includes_site_and_server_files_and_dockerignore(self) -> None:
        included = [
            "app/file.py",
            "design-system/tokens.css",
            "discover/migrations/001.sql",
            "pilot/run.py",
            "infra/server/compose.yaml",
            "infra/server/release.py",
            "infra/server/migrations/002.sql",
            "infra/server/Dockerfile.dockerignore",
            "some/dir/.dockerignore",
            ".dockerignore",
        ]
        excluded = [
            "",
            "docs/infra/server.md",
            "orchestrator/watcher.py",
            "infra/server/aws/main.tf",
            "infra/server/test_release.py",
            "infra/server/nested/test_foo.py",
            ".github/workflows/ci.yml",
        ]
        for path in included:
            with self.subTest(included=path):
                self.assertTrue(autorelease._affects_site(path))
        for path in excluded:
            with self.subTest(excluded=path):
                self.assertFalse(autorelease._affects_site(path))

    def test_prepare_passed_for_bootstrap_service_and_timer_files(self) -> None:
        for path in (
            "infra/server/bootstrap.sh",
            "infra/server/eb-release.service",
            "infra/server/eb-release.timer",
        ):
            with self.subTest(path=path):
                self.state_dir.mkdir(parents=True, exist_ok=True)
                state_file = self.state_dir / "autorelease.json"
                if state_file.exists():
                    state_file.unlink()
                self._record_release(RUNNING_SHA)
                seen_prepare = []
                ran_cmds = []

                base_run = self._git_runner(target=TARGET_SHA, diff_files=[path])

                def fake_run(cmd, _base=base_run, _cmds=ran_cmds, **kwargs):
                    _cmds.append(list(cmd))
                    if cmd[0] == "bash":
                        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
                    return _base(cmd, **kwargs)

                def fake_release(sha, settings, run=None, prepare=None, _seen=seen_prepare):
                    _seen.append(prepare)
                    self.assertIsNotNone(prepare)
                    prepare()
                    return 0

                autorelease.tick(
                    self.settings,
                    run=fake_run,
                    release_fn=fake_release,
                    notify=lambda *a: True,
                )
                self.assertEqual(len(seen_prepare), 1)
                self.assertIn(
                    ["bash", str(self.repo_dir / "infra" / "server" / "bootstrap.sh")],
                    ran_cmds,
                )

    def test_prepare_raises_refused_on_nonzero_exit_without_output(self) -> None:
        def fail_run(cmd, **kwargs):
            return subprocess.CompletedProcess(cmd, 127, stdout="LEAK_OUT", stderr="LEAK_ERR")

        prepare = autorelease._make_prepare(self.settings, fail_run)
        with self.assertRaises(common.Refused) as ctx:
            prepare()
        self.assertNotIn("LEAK_OUT", str(ctx.exception))
        self.assertNotIn("LEAK_ERR", str(ctx.exception))
        self.assertIn("127", str(ctx.exception))

    def test_result_1_sets_failed_emails_once_and_does_not_retry(self) -> None:
        self._record_release(RUNNING_SHA)
        releases = 0
        alerts: list[tuple[str, str]] = []

        def fake_release(sha, settings, run=None, prepare=None):
            nonlocal releases
            releases += 1
            return 1

        run = self._git_runner(target=TARGET_SHA, diff_files=["app/a.py"])
        def notify(s, subj, text):
            alerts.append((subj, text))
            return True

        autorelease.tick(self.settings, run=run, release_fn=fake_release, notify=notify)
        autorelease.tick(self.settings, run=run, release_fn=fake_release, notify=notify)

        self.assertEqual(releases, 1)
        self.assertEqual(len(alerts), 1)
        self.assertIn("previous version", alerts[0][1].lower())
        status = self._read_status()
        self.assertEqual(status["state"], "failed")
        self.assertEqual(status["live"], RUNNING_SHA)
        self.assertEqual(status["target"], TARGET_SHA)
        self.assertIsNone(self._read_state()["recover"])

    def test_result_3_sets_broken_emails_same_tick_and_does_not_retry(self) -> None:
        self._record_release(RUNNING_SHA)
        releases = 0
        alerts: list[tuple[str, str]] = []

        def fake_release(sha, settings, run=None, prepare=None):
            nonlocal releases
            releases += 1
            self.assertEqual(alerts, [])
            return 3

        run = self._git_runner(target=TARGET_SHA, diff_files=["app/a.py"])
        def notify(s, subj, text):
            alerts.append((subj, text))
            return True

        autorelease.tick(self.settings, run=run, release_fn=fake_release, notify=notify)
        self.assertEqual(len(alerts), 1)
        self.assertIn("attention", alerts[0][1].lower())
        self.assertEqual(self._read_state()["recover"], "broken")
        self.assertEqual(self._read_status()["state"], "broken")

        # Next tick with same target refreshes status and does not retry or re-email.
        autorelease.tick(self.settings, run=run, release_fn=fake_release, notify=notify)
        self.assertEqual(releases, 1)
        self.assertEqual(len(alerts), 1)
        self.assertEqual(self._read_status()["state"], "broken")

    def test_unsent_email_is_retried_on_next_tick(self) -> None:
        self._record_release(RUNNING_SHA)
        calls = 0

        def flaky_notify(settings, subject, text):
            nonlocal calls
            calls += 1
            return calls >= 2

        run = self._git_runner(target=TARGET_SHA, diff_files=["app/a.py"])
        autorelease.tick(
            self.settings,
            run=run,
            release_fn=lambda *a, **k: 1,
            notify=flaky_notify,
        )
        self.assertEqual(calls, 1)
        self.assertIsNotNone(self._read_state()["pending_alert"])

        # Second tick retries and clears the unsent alert.
        autorelease.tick(
            self.settings,
            run=run,
            release_fn=lambda *a, **k: self.fail("should not retry handled target"),
            notify=flaky_notify,
        )
        self.assertEqual(calls, 2)
        self.assertIsNone(self._read_state()["pending_alert"])

        # Third tick sends nothing.
        autorelease.tick(
            self.settings,
            run=run,
            release_fn=lambda *a, **k: self.fail("should not retry handled target"),
            notify=flaky_notify,
        )
        self.assertEqual(calls, 2)

    def test_after_result_3_empty_diff_releases_waiting_stays_broken_until_0(self) -> None:
        self._record_release(RUNNING_SHA)
        alerts: list[tuple[str, str]] = []
        def notify(s, subj, text):
            alerts.append((subj, text))
            return True

        autorelease.tick(
            self.settings,
            run=self._git_runner(target=TARGET_SHA, diff_files=["app/a.py"]),
            release_fn=lambda *a, **k: 3,
            notify=notify,
        )
        self.assertEqual(self._read_status()["state"], "broken")

        # New target with empty diff still releases with prepare; exit 2 keeps state broken.
        seen_prepare = []

        def wait_release(sha, settings, run=None, prepare=None):
            seen_prepare.append(prepare)
            return 2

        autorelease.tick(
            self.settings,
            run=self._git_runner(target=THIRD_SHA, diff_files=[]),
            release_fn=wait_release,
            notify=notify,
        )
        self.assertEqual(len(seen_prepare), 1)
        self.assertIsNotNone(seen_prepare[0])
        self.assertEqual(self._read_state()["recover"], "broken")
        self.assertEqual(self._read_status()["state"], "broken")

        # Exit 0 clears broken and reports live.
        def ok_release(sha, settings, run=None, prepare=None):
            seen_prepare.append(prepare)
            self._record_release(sha)
            return 0

        autorelease.tick(
            self.settings,
            run=self._git_runner(target=THIRD_SHA, diff_files=[]),
            release_fn=ok_release,
            notify=notify,
        )
        self.assertEqual(len(seen_prepare), 2)
        self.assertIsNotNone(seen_prepare[1])
        self.assertIsNone(self._read_state()["recover"])
        status = self._read_status()
        self.assertEqual(status["state"], "live")
        self.assertEqual(status["live"], THIRD_SHA)

    def test_after_result_3_result_1_clears_broken_to_failed(self) -> None:
        self._record_release(RUNNING_SHA)
        autorelease.tick(
            self.settings,
            run=self._git_runner(target=TARGET_SHA, diff_files=["app/a.py"]),
            release_fn=lambda *a, **k: 3,
            notify=lambda *a: True,
        )
        self.assertEqual(self._read_state()["recover"], "broken")

        autorelease.tick(
            self.settings,
            run=self._git_runner(target=THIRD_SHA, diff_files=[]),
            release_fn=lambda *a, **k: 1,
            notify=lambda *a: True,
        )
        self.assertIsNone(self._read_state()["recover"])
        self.assertEqual(self._read_status()["state"], "failed")

    def test_cutoff_during_release_leaves_recover_and_next_tick_releases_empty_diff_with_prepare(
        self,
    ) -> None:
        self._record_release(RUNNING_SHA)

        def crash_process(sha, settings, run=None, prepare=None):
            # Simulate hard kill after recover was persisted.
            state = self._read_state()
            self.assertEqual(state["recover"], "interrupted")
            self.assertIsNone(state["handled"])
            raise SystemExit(137)

        with self.assertRaises(SystemExit):
            autorelease.tick(
                self.settings,
                run=self._git_runner(target=TARGET_SHA, diff_files=["app/a.py"]),
                release_fn=crash_process,
                notify=lambda *a: True,
            )

        self.assertEqual(self._read_state()["recover"], "interrupted")

        # Next tick has empty diff and still releases with prepare.
        seen_prepare = []

        def recover_release(sha, settings, run=None, prepare=None):
            seen_prepare.append(prepare)
            self._record_release(sha)
            return 0

        rc = autorelease.tick(
            self.settings,
            run=self._git_runner(target=TARGET_SHA, diff_files=[]),
            release_fn=recover_release,
            notify=lambda *a: True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(len(seen_prepare), 1)
        self.assertIsNotNone(seen_prepare[0])
        self.assertIsNone(self._read_state()["recover"])
        self.assertEqual(self._read_status()["state"], "live")

    def test_waiting_backs_off_emails_once_at_sixth_and_resets_for_new_target(self) -> None:
        self._record_release(RUNNING_SHA)
        attempts = 0
        alerts: list[tuple[str, str]] = []

        def wait_release(sha, settings, run=None, prepare=None):
            nonlocal attempts
            attempts += 1
            return 2

        run = self._git_runner(target=TARGET_SHA, diff_files=["app/a.py"])
        def notify(s, subj, text):
            alerts.append((subj, text))
            return True

        # Ticks 1..6 try every tick; email fires on tick 6.
        for i in range(1, 7):
            autorelease.tick(self.settings, run=run, release_fn=wait_release, notify=notify)
            self.assertEqual(attempts, i)
            self.assertEqual(len(alerts), 1 if i == 6 else 0)
            self.assertEqual(self._read_status()["state"], "waiting")

        # Ticks 7..17 skip release_fn.
        for _ in range(7, 18):
            autorelease.tick(self.settings, run=run, release_fn=wait_release, notify=notify)
        self.assertEqual(attempts, 6)
        self.assertEqual(len(alerts), 1)

        # Tick 18 retries (7th attempt, no second email).
        autorelease.tick(self.settings, run=run, release_fn=wait_release, notify=notify)
        self.assertEqual(attempts, 7)
        self.assertEqual(len(alerts), 1)

        # Different target resets the counter and tries immediately.
        autorelease.tick(
            self.settings,
            run=self._git_runner(target=THIRD_SHA, diff_files=["app/a.py"]),
            release_fn=wait_release,
            notify=notify,
        )
        self.assertEqual(attempts, 8)
        self.assertEqual(self._read_state()["wait_attempts"], 1)

    def test_failed_fetch_and_failed_diff_wait_and_backoff(self) -> None:
        self._record_release(RUNNING_SHA)
        fetch_calls = 0
        alerts: list[tuple[str, str]] = []

        def fail_fetch(cmd, **kwargs):
            nonlocal fetch_calls
            if "fetch" in cmd:
                fetch_calls += 1
                return subprocess.CompletedProcess(cmd, 128, stdout="", stderr="SECRET_FETCH_ERR")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        def notify(s, subj, text):
            alerts.append((subj, text))
            return True
        for _ in range(6):
            autorelease.tick(self.settings, run=fail_fetch, notify=notify)
        self.assertEqual(fetch_calls, 6)
        self.assertEqual(len(alerts), 1)
        self.assertNotIn("SECRET_FETCH_ERR", self._read_status()["reason"])

        for _ in range(11):
            autorelease.tick(self.settings, run=fail_fetch, notify=notify)
        self.assertEqual(fetch_calls, 6)

        autorelease.tick(self.settings, run=fail_fetch, notify=notify)
        self.assertEqual(fetch_calls, 7)
        self.assertEqual(len(alerts), 1)

        # Failed diff enters waiting for that target.
        self.state_dir.joinpath("autorelease.json").unlink()
        autorelease.tick(
            self.settings,
            run=self._git_runner(target=TARGET_SHA, diff_rc=1),
            release_fn=lambda *a, **k: self.fail("should not release when diff fails"),
            notify=notify,
        )
        self.assertEqual(self._read_status()["state"], "waiting")
        self.assertEqual(self._read_state()["wait_target"], TARGET_SHA)

    def test_failed_pull_in_release_takes_no_backup_returns_2_and_waits(self) -> None:
        self._record_release(RUNNING_SHA)
        backup_called = False

        def fake_run(cmd, **kwargs):
            if cmd[:4] == ["git", "-C", str(self.repo_dir), "rev-parse"]:
                return subprocess.CompletedProcess(cmd, 0, stdout=f"{TARGET_SHA}\n", stderr="")
            if cmd[:4] == ["git", "-C", str(self.repo_dir), "diff"]:
                return subprocess.CompletedProcess(cmd, 0, stdout="app/main.py\n", stderr="")
            if "compose" in cmd and _compose_action(cmd) == ["pull", "app", "proxy"]:
                return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        def fake_backup(*args, **kwargs):
            nonlocal backup_called
            backup_called = True
            return "db/should-not-happen.dump"

        def real_release(sha, settings, run=None, prepare=None):
            with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
                return release.release(
                    sha,
                    settings,
                    run=run,
                    check=lambda *a, **k: True,
                    take_backup=fake_backup,
                    prepare=prepare,
                )

        rc = autorelease.tick(
            self.settings,
            run=fake_run,
            release_fn=real_release,
            notify=lambda *a: True,
        )
        self.assertEqual(rc, 0)
        self.assertFalse(backup_called)
        self.assertEqual(self._read_status()["state"], "waiting")
        self.assertEqual(self._read_status()["live"], RUNNING_SHA)
        self.assertIsNone(self._read_state()["recover"])

    def test_recovery_from_interrupted_checkout_with_invalid_compose_yaml(self) -> None:
        self._record_release(RUNNING_SHA)
        # Seed interrupted state left on disk with invalid compose.yaml.
        state = autorelease._default_state()
        state["recover"] = "interrupted"
        autorelease._save_state(self.settings, state)

        compose_valid = False
        head = INTERRUPTED_SHA
        events: list[str] = []

        def fake_run(cmd, **kwargs):
            nonlocal compose_valid, head
            if cmd[:4] == ["git", "-C", str(self.repo_dir), "fetch"]:
                events.append("fetch")
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
            if cmd[:4] == ["git", "-C", str(self.repo_dir), "rev-parse"]:
                return subprocess.CompletedProcess(cmd, 0, stdout=f"{TARGET_SHA}\n", stderr="")
            if cmd[:4] == ["git", "-C", str(self.repo_dir), "checkout"]:
                head = cmd[-1]
                mode = "force-checkout" if "--force" in cmd else "checkout"
                events.append(f"{mode}:{head}")
                compose_valid = head in (RUNNING_SHA, TARGET_SHA)
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
            if cmd[0] == "bash":
                events.append("prepare")
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
            if "compose" in cmd:
                if not compose_valid:
                    raise AssertionError("compose ran before checkout restored a valid compose.yaml")
                events.append("compose:" + " ".join(_compose_action(cmd)))
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        def real_release(sha, settings, run=None, prepare=None):
            events.append("enter-release")
            with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
                return release.release(
                    sha,
                    settings,
                    run=run,
                    check=lambda *a, **k: True,
                    take_backup=lambda *a, **k: (events.append("backup"), "db/ok.dump")[1],
                    prepare=prepare,
                )

        rc = autorelease.tick(
            self.settings,
            run=fake_run,
            release_fn=real_release,
            notify=lambda *a: True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(head, TARGET_SHA)
        self.assertEqual(self._read_status()["state"], "live")
        self.assertEqual(self._read_status()["live"], TARGET_SHA)
        enter_idx = events.index("enter-release")
        self.assertFalse(any(e.startswith("compose:") for e in events[:enter_idx]))
        self.assertLess(
            events.index(f"force-checkout:{RUNNING_SHA}"),
            events.index(f"checkout:{TARGET_SHA}"),
        )
        self.assertLess(
            events.index(f"checkout:{TARGET_SHA}"),
            events.index("compose:pull app proxy"),
        )
        self.assertIn("prepare", events)

    def test_unexpected_exception_healthy_and_unhealthy(self) -> None:
        self._record_release(RUNNING_SHA)
        alerts: list[tuple[str, str]] = []
        def notify(s, subj, text):
            alerts.append((subj, text))
            return True

        def boom(*args, **kwargs):
            raise RuntimeError("SECRET_BOOM_TRACE")

        # Healthy -> failed, recover=interrupted, email once, handled.
        with mock.patch.object(common, "healthy", return_value=True):
            rc = autorelease.tick(
                self.settings,
                run=self._git_runner(target=TARGET_SHA, diff_files=["app/a.py"]),
                release_fn=boom,
                notify=notify,
            )
        self.assertEqual(rc, 0)
        self.assertEqual(self._read_state()["recover"], "interrupted")
        self.assertEqual(self._read_state()["handled"], TARGET_SHA)
        self.assertEqual(self._read_status()["state"], "failed")
        self.assertNotIn("SECRET_BOOM_TRACE", self._read_status()["reason"])
        self.assertEqual(len(alerts), 1)

        # Unhealthy on next target -> broken, recover=broken, email once, handled.
        with mock.patch.object(common, "healthy", return_value=False):
            rc = autorelease.tick(
                self.settings,
                run=self._git_runner(target=THIRD_SHA, diff_files=[]),
                release_fn=boom,
                notify=notify,
            )
        self.assertEqual(rc, 0)
        self.assertEqual(self._read_state()["recover"], "broken")
        self.assertEqual(self._read_state()["handled"], THIRD_SHA)
        self.assertEqual(self._read_status()["state"], "broken")
        self.assertNotIn("SECRET_BOOM_TRACE", self._read_status()["reason"])
        self.assertEqual(len(alerts), 2)
        self.assertIn("attention", alerts[1][1].lower())

    def test_env_files_unchanged_after_backup_refusal_and_rollback(self) -> None:
        self._record_release(RUNNING_SHA)
        before = self._snapshot_env_files()

        # Backup refusal (exit 2).
        def backup_fail_release(sha, settings, run=None, prepare=None):
            with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
                return release.release(
                    sha,
                    settings,
                    run=run,
                    check=lambda *a, **k: True,
                    take_backup=lambda *a, **k: (_ for _ in ()).throw(RuntimeError("dump fail")),
                    prepare=prepare,
                )

        autorelease.tick(
            self.settings,
            run=self._git_runner(target=TARGET_SHA, diff_files=["app/a.py"]),
            release_fn=backup_fail_release,
            notify=lambda *a: True,
        )
        self.assertEqual(self._snapshot_env_files(), before)

        # Rollback (exit 1).
        def rollback_release(sha, settings, run=None, prepare=None):
            with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
                return release.release(
                    sha,
                    settings,
                    run=run,
                    check=lambda s, tag, run=None: tag == RUNNING_SHA,
                    take_backup=lambda *a, **k: "db/ok.dump",
                    prepare=prepare,
                )

        autorelease.tick(
            self.settings,
            run=self._git_runner(target=THIRD_SHA, diff_files=["app/a.py"]),
            release_fn=rollback_release,
            notify=lambda *a: True,
        )
        self.assertEqual(self._snapshot_env_files(), before)

    def test_status_permissions_set_explicitly_for_public_dir_and_file(self) -> None:
        self._record_release(RUNNING_SHA)
        chmod_calls: list[tuple[Path, int]] = []
        real_chmod = os.chmod

        def spy_chmod(path, mode, *args, **kwargs):
            chmod_calls.append((Path(path), mode))
            return real_chmod(path, mode, *args, **kwargs)

        with mock.patch("os.chmod", side_effect=spy_chmod):
            autorelease.tick(
                self.settings,
                run=self._git_runner(target=TARGET_SHA, diff_files=["docs/note.md"]),
                notify=lambda *a: True,
            )

        public_dir = self.state_dir / "public"
        self.assertIn((public_dir, 0o755), chmod_calls)
        status_modes = [
            mode
            for path, mode in chmod_calls
            if path.parent == public_dir and path.name.startswith(".release-status.")
        ]
        self.assertEqual(status_modes, [0o644])
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(public_dir.stat().st_mode), 0o755)
            self.assertEqual(stat.S_IMODE((public_dir / "release.json").stat().st_mode), 0o644)

    def test_send_alert_posts_expected_request_and_never_raises_or_leaks_secrets(self) -> None:
        captured: list = []

        def fake_urlopen(req, timeout=30):
            captured.append((req, timeout))
            return _FakeHttpResponse(status=200)

        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            ok = autorelease.send_alert(self.settings, "Test Subject", "Test Body")

        self.assertTrue(ok)
        self.assertEqual(len(captured), 1)
        req, timeout = captured[0]
        self.assertEqual(timeout, 30)
        self.assertEqual(req.full_url, "https://api.resend.com/emails")
        self.assertEqual(req.get_method(), "POST")
        headers = {k.lower(): v for k, v in req.header_items()}
        self.assertEqual(headers["user-agent"], "earsburning-release")
        self.assertEqual(headers["authorization"], "Bearer secret-resend-value-xyz")
        self.assertEqual(headers["content-type"], "application/json")
        payload = json.loads(req.data.decode("utf-8"))
        self.assertEqual(
            payload,
            {
                "from": "earsburning <noreply@earsburning.app>",
                "to": ["ops@earsburning.test"],
                "subject": "Test Subject",
                "text": "Test Body",
            },
        )

        # HTTP error returns False without raising or printing secrets.
        stdout = io.StringIO()
        stderr = io.StringIO()
        with (
            mock.patch(
                "urllib.request.urlopen",
                side_effect=urllib.error.HTTPError(
                    "https://api.resend.com/emails",
                    500,
                    "secret-resend-value-xyz",
                    {},
                    None,
                ),
            ),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            self.assertFalse(autorelease.send_alert(self.settings, "Subj", "Body"))
        self.assertNotIn("secret-resend-value-xyz", stdout.getvalue() + stderr.getvalue())

        # Missing env files return False without raising.
        empty_settings = common.Settings(
            repo_dir=self.repo_dir,
            config_dir=self.root / "missing-config",
            state_dir=self.state_dir,
            domain="earsburning.test",
            image_repo="ghcr.io/example/earsburning",
        )
        self.assertFalse(autorelease.send_alert(empty_settings, "Subj", "Body"))

    def test_main_uses_live_repo_dir(self) -> None:
        with (
            mock.patch.object(common, "load_settings", return_value=self.settings),
            mock.patch.object(autorelease, "tick", return_value=0) as mock_tick,
        ):
            rc = autorelease.main()

        self.assertEqual(rc, 0)
        self.assertEqual(mock_tick.call_count, 1)
        passed_settings = mock_tick.call_args.args[0]
        self.assertEqual(passed_settings.repo_dir, Path("/opt/earsburning"))
        self.assertEqual(passed_settings.config_dir, self.settings.config_dir)
        self.assertEqual(passed_settings.state_dir, self.settings.state_dir)


if __name__ == "__main__":
    unittest.main()
