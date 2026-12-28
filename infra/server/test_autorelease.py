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
        (self.state_dir / "public").mkdir()  # created by bootstrap.sh on the server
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
                self.assertIn("--no-renames", cmd)
                self.assertIn("-z", cmd)
                stdout = "".join(f"{path}\0" for path in files)
                return subprocess.CompletedProcess(cmd, diff_rc, stdout=stdout, stderr="diff err")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        return fake_run

    def _init_real_repo(self) -> tuple[Path, str]:
        repo = self.root / "real-repo"
        repo.mkdir()
        def git(*args: str) -> str:
            proc = subprocess.run(
                ["git", "-C", str(repo), *args],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=True,
            )
            return proc.stdout.strip()

        git("init", "-b", "main")
        git("config", "user.name", "Test")
        git("config", "user.email", "test@earsburning.test")
        git("config", "core.quotePath", "true")
        (repo / "infra" / "server").mkdir(parents=True)
        (repo / "docs").mkdir(parents=True)
        (repo / "infra" / "server" / "eb-release.service").write_text("[Unit]\n", encoding="utf-8")
        (repo / "docs" / "note.md").write_text("hello\n", encoding="utf-8")
        git("add", ".")
        git("commit", "-m", "initial")
        return repo, git("rev-parse", "HEAD")

    def _commit_real_repo(self, repo: Path, message: str) -> str:
        subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
        subprocess.run(
            ["git", "-C", str(repo), "commit", "-m", message],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        return subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        ).stdout.strip()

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

    def test_every_new_target_released_once_including_docs_aws_and_empty_diff(self) -> None:
        self._record_release(RUNNING_SHA)
        releases: list[tuple[str, object]] = []
        alerts: list[tuple[str, str]] = []

        def fake_release(sha, settings, run=None, prepare=None):
            releases.append((sha, prepare))
            self._record_release(sha)
            return 0

        # Docs / aws / test changes are released too (no path filter).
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
        self.assertEqual(len(releases), 1)
        self.assertEqual(releases[0][0], TARGET_SHA)
        self.assertIsNone(releases[0][1])
        status = self._read_status()
        self.assertEqual(status["state"], "live")
        self.assertEqual(status["live"], TARGET_SHA)
        self.assertEqual(status["target"], TARGET_SHA)
        self.assertEqual(status["reason"], "released")
        self.assertEqual(alerts, [])

        # New target with empty diff also releases once.
        rc = autorelease.tick(
            self.settings,
            run=self._git_runner(target=THIRD_SHA, diff_files=[]),
            release_fn=fake_release,
            notify=lambda s, subj, text: (alerts.append((subj, text)), True)[1],
        )
        self.assertEqual(rc, 0)
        self.assertEqual(len(releases), 2)
        self.assertEqual(releases[1][0], THIRD_SHA)
        self.assertIsNone(releases[1][1])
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
        self.assertEqual(len(releases), 2)
        self.assertEqual(alerts, [])

    def test_real_git_diff_detects_moved_host_file_and_non_ascii_name(self) -> None:
        repo, base_sha = self._init_real_repo()
        # Move a host unit file out of infra/server/ (identical content, rename detection would hide old path).
        subprocess.run(
            ["git", "-C", str(repo), "mv", "infra/server/eb-release.service", "docs/moved-unit.txt"],
            check=True,
        )
        moved_sha = self._commit_real_repo(repo, "move service file")
        moved_files = autorelease._diff_files(repo, base_sha, moved_sha, subprocess.run)
        self.assertIsNotNone(moved_files)
        self.assertIn("infra/server/eb-release.service", moved_files)
        self.assertIn("docs/moved-unit.txt", moved_files)
        self.assertTrue(any(autorelease._needs_prepare(p) for p in moved_files))

        # Add a non-ASCII host service file and a non-ASCII doc file.
        non_ascii_service = "infra/server/café.service"
        non_ascii_doc = "docs/naïve.md"
        (repo / non_ascii_service).write_text("[Unit]\n", encoding="utf-8")
        (repo / non_ascii_doc).write_text("bonjour\n", encoding="utf-8")
        non_ascii_sha = self._commit_real_repo(repo, "add non-ascii files")
        non_ascii_files = autorelease._diff_files(repo, moved_sha, non_ascii_sha, subprocess.run)
        self.assertIsNotNone(non_ascii_files)
        self.assertIn(non_ascii_service, non_ascii_files)
        self.assertIn(non_ascii_doc, non_ascii_files)
        self.assertTrue(any(autorelease._needs_prepare(p) for p in non_ascii_files))

        # Non-host move does not trigger prepare.
        subprocess.run(
            ["git", "-C", str(repo), "mv", "docs/note.md", "docs/renamed.md"],
            check=True,
        )
        doc_move_sha = self._commit_real_repo(repo, "move doc file")
        doc_move_files = autorelease._diff_files(repo, non_ascii_sha, doc_move_sha, subprocess.run)
        self.assertIsNotNone(doc_move_files)
        self.assertIn("docs/note.md", doc_move_files)
        self.assertIn("docs/renamed.md", doc_move_files)
        self.assertFalse(any(autorelease._needs_prepare(p) for p in doc_move_files))

        # End-to-end tick using the real git diff for the moved host file passes prepare.
        real_settings = common.Settings(
            repo_dir=repo,
            config_dir=self.config_dir,
            state_dir=self.state_dir,
            domain="earsburning.test",
            image_repo="ghcr.io/example/earsburning",
        )
        self._record_release(base_sha)
        seen_prepare = []

        def run_with_real_diff(cmd, **kwargs):
            if cmd[:4] == ["git", "-C", str(repo), "fetch"]:
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
            if cmd[:4] == ["git", "-C", str(repo), "rev-parse"]:
                return subprocess.CompletedProcess(cmd, 0, stdout=f"{moved_sha}\n", stderr="")
            return subprocess.run(cmd, **kwargs)

        rc = autorelease.tick(
            real_settings,
            run=run_with_real_diff,
            release_fn=lambda sha, s, run=None, prepare=None: (seen_prepare.append(prepare), 0)[1],
            notify=lambda *a: True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(len(seen_prepare), 1)
        self.assertIsNotNone(seen_prepare[0])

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
        self.assertEqual(len(self._read_state()["pending_alerts"]), 1)

        # Second tick retries and clears the unsent alert.
        autorelease.tick(
            self.settings,
            run=run,
            release_fn=lambda *a, **k: self.fail("should not retry handled target"),
            notify=flaky_notify,
        )
        self.assertEqual(calls, 2)
        self.assertEqual(self._read_state()["pending_alerts"], [])

        # Third tick sends nothing.
        autorelease.tick(
            self.settings,
            run=run,
            release_fn=lambda *a, **k: self.fail("should not retry handled target"),
            notify=flaky_notify,
        )
        self.assertEqual(calls, 2)

    def test_pending_alerts_queue_preserves_every_undelivered_alert(self) -> None:
        self._record_release(RUNNING_SHA)
        delivered: list[tuple[str, str]] = []
        allow_send = False

        def controlled_notify(settings, subject, text):
            if allow_send:
                delivered.append((subject, text))
                return True
            return False

        # Tick 1: first target fails (rc=1), alert 1 cannot be sent.
        autorelease.tick(
            self.settings,
            run=self._git_runner(target=TARGET_SHA, diff_files=["app/a.py"]),
            release_fn=lambda *a, **k: 1,
            notify=controlled_notify,
        )
        # Tick 2: second target fails rollback (rc=3), alert 2 cannot be sent either.
        autorelease.tick(
            self.settings,
            run=self._git_runner(target=THIRD_SHA, diff_files=["app/b.py"]),
            release_fn=lambda *a, **k: 3,
            notify=controlled_notify,
        )
        queued = self._read_state()["pending_alerts"]
        self.assertEqual(len(queued), 2)
        self.assertEqual(queued[0]["subject"], "earsburning release failed")
        self.assertIn(TARGET_SHA[:12], queued[0]["text"])
        self.assertEqual(queued[1]["subject"], "earsburning site needs attention")
        self.assertIn(THIRD_SHA[:12], queued[1]["text"])

        # Tick 3: delivery recovers, both alerts are delivered in order and cleared.
        allow_send = True
        autorelease.tick(
            self.settings,
            run=self._git_runner(target=THIRD_SHA, diff_files=["app/b.py"]),
            release_fn=lambda *a, **k: self.fail("should not retry handled target"),
            notify=controlled_notify,
        )
        self.assertEqual(len(delivered), 2)
        self.assertEqual(delivered[0], (queued[0]["subject"], queued[0]["text"]))
        self.assertEqual(delivered[1], (queued[1]["subject"], queued[1]["text"]))
        self.assertEqual(self._read_state()["pending_alerts"], [])

    def test_later_delivered_alert_does_not_drop_earlier_undelivered_alert(self) -> None:
        self._record_release(RUNNING_SHA)
        delivered: list[tuple[str, str]] = []
        fail_first_target = True

        def selective_notify(settings, subject, text):
            if fail_first_target and TARGET_SHA[:12] in text:
                return False
            delivered.append((subject, text))
            return True

        # Tick 1: TARGET_SHA alert fails and stays queued.
        autorelease.tick(
            self.settings,
            run=self._git_runner(target=TARGET_SHA, diff_files=["app/a.py"]),
            release_fn=lambda *a, **k: 1,
            notify=selective_notify,
        )
        # Tick 2: retry of TARGET_SHA still fails, but THIRD_SHA attention alert succeeds.
        autorelease.tick(
            self.settings,
            run=self._git_runner(target=THIRD_SHA, diff_files=["app/b.py"]),
            release_fn=lambda *a, **k: 3,
            notify=selective_notify,
        )
        self.assertEqual(len(delivered), 1)
        self.assertIn(THIRD_SHA[:12], delivered[0][1])
        queued = self._read_state()["pending_alerts"]
        self.assertEqual(len(queued), 1)
        self.assertIn(TARGET_SHA[:12], queued[0]["text"])

        # Tick 3: delivery of TARGET_SHA now succeeds and empties queue.
        fail_first_target = False
        autorelease.tick(
            self.settings,
            run=self._git_runner(target=THIRD_SHA, diff_files=["app/b.py"]),
            release_fn=lambda *a, **k: self.fail("should not retry handled target"),
            notify=selective_notify,
        )
        self.assertEqual(len(delivered), 2)
        self.assertIn(TARGET_SHA[:12], delivered[1][1])
        self.assertEqual(self._read_state()["pending_alerts"], [])

    def test_legacy_pending_alert_migrates_into_queue(self) -> None:
        self._record_release(RUNNING_SHA)
        state = autorelease._default_state()
        state.pop("pending_alerts")
        state["pending_alert"] = {"subject": "old alert", "text": "still undelivered"}
        state["handled"] = TARGET_SHA
        state["handled_state"] = "failed"
        state["handled_reason"] = "previous version restored"
        autorelease._save_state(self.settings, state)

        delivered: list[tuple[str, str]] = []
        autorelease.tick(
            self.settings,
            run=self._git_runner(target=TARGET_SHA, diff_files=["app/a.py"]),
            release_fn=lambda *a, **k: self.fail("should not retry handled target"),
            notify=lambda s, subj, text: (delivered.append((subj, text)), True)[1],
        )
        self.assertEqual(delivered, [("old alert", "still undelivered")])
        saved = self._read_state()
        self.assertNotIn("pending_alert", saved)
        self.assertEqual(saved["pending_alerts"], [])

    def test_failed_prepare_restore_after_rollback_triggers_attention_alert(self) -> None:
        self._record_release(RUNNING_SHA)
        alerts: list[tuple[str, str]] = []
        bash_calls = 0

        def fake_run(cmd, **kwargs):
            nonlocal bash_calls
            if cmd[:4] == ["git", "-C", str(self.repo_dir), "rev-parse"]:
                return subprocess.CompletedProcess(cmd, 0, stdout=f"{TARGET_SHA}\n", stderr="")
            if cmd[:4] == ["git", "-C", str(self.repo_dir), "diff"]:
                return subprocess.CompletedProcess(
                    cmd,
                    0,
                    stdout="infra/server/bootstrap.sh\0",
                    stderr="",
                )
            if cmd[0] == "bash":
                bash_calls += 1
                rc = 0 if bash_calls == 1 else 1
                return subprocess.CompletedProcess(cmd, rc, stdout="", stderr="SECRET_BOOTSTRAP_ERR")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        def real_release(sha, settings, run=None, prepare=None):
            with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
                return release.release(
                    sha,
                    settings,
                    run=run,
                    check=lambda s, tag, run=None: tag == RUNNING_SHA,
                    take_backup=lambda *a, **k: "db/ok.dump",
                    prepare=prepare,
                )

        rc = autorelease.tick(
            self.settings,
            run=fake_run,
            release_fn=real_release,
            notify=lambda s, subj, text: (alerts.append((subj, text)), True)[1],
        )
        self.assertEqual(rc, 0)
        self.assertEqual(bash_calls, 2)
        self.assertEqual(self._read_state()["recover"], "broken")
        self.assertEqual(self._read_status()["state"], "broken")
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0][0], "earsburning site needs attention")
        self.assertIn("attention", alerts[0][1].lower())
        self.assertNotIn("is back", alerts[0][1].lower())
        self.assertNotIn("SECRET_BOOTSTRAP_ERR", alerts[0][1])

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
                self.assertIn("--no-renames", cmd)
                self.assertIn("-z", cmd)
                return subprocess.CompletedProcess(cmd, 0, stdout="app/main.py\0", stderr="")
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

    def test_status_file_is_readable_and_public_dir_mode_is_left_to_bootstrap(self) -> None:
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
                release_fn=lambda *a, **k: 0,
                notify=lambda *a: True,
            )

        public_dir = self.state_dir / "public"
        self.assertNotIn(public_dir, [path for path, _ in chmod_calls])
        status_modes = [
            mode
            for path, mode in chmod_calls
            if path.parent == public_dir and path.name.startswith(".release-status.")
        ]
        self.assertEqual(status_modes, [0o644])
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE((public_dir / "release.json").stat().st_mode), 0o644)

    def test_missing_public_dir_skips_status_and_keeps_releasing(self) -> None:
        self._record_release(RUNNING_SHA)
        public_dir = self.state_dir / "public"
        public_dir.rmdir()
        stderr = io.StringIO()

        with redirect_stderr(stderr):
            rc = autorelease.tick(
                self.settings,
                run=self._git_runner(target=TARGET_SHA),
                release_fn=lambda *a, **k: 0,
                notify=lambda *a: True,
            )

        self.assertEqual(rc, 0)
        self.assertFalse(public_dir.exists())
        self.assertEqual(self._read_state()["handled"], TARGET_SHA)
        self.assertIn("release.json not written", stderr.getvalue())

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

    def test_broken_survives_unexpected_exception_with_passing_health_check(self) -> None:
        self._record_release(RUNNING_SHA)
        alerts: list[str] = []

        def notify(s, subj, text):
            alerts.append(subj)
            return True

        autorelease.tick(
            self.settings,
            run=self._git_runner(target=TARGET_SHA),
            release_fn=lambda *a, **k: 3,
            notify=notify,
        )

        def boom(*args, **kwargs):
            raise RuntimeError("boom")

        with mock.patch.object(common, "healthy", return_value=True):
            autorelease.tick(
                self.settings,
                run=self._git_runner(target=THIRD_SHA),
                release_fn=boom,
                notify=notify,
            )
        self.assertEqual(self._read_state()["recover"], "broken")
        self.assertEqual(self._read_status()["state"], "broken")
        self.assertEqual(alerts[-1], "earsburning site needs attention")

    def test_repeatedly_killed_runs_count_attempts_email_once_and_back_off(self) -> None:
        self._record_release(RUNNING_SHA)
        attempts = 0
        alerts: list[str] = []

        def killed(*args, **kwargs):
            nonlocal attempts
            attempts += 1
            raise SystemExit(143)

        def notify(s, subj, text):
            alerts.append(subj)
            return True

        def tick() -> None:
            try:
                autorelease.tick(
                    self.settings,
                    run=self._git_runner(target=TARGET_SHA),
                    release_fn=killed,
                    notify=notify,
                )
            except SystemExit:
                pass

        for _ in range(7):
            tick()
        self.assertEqual(alerts, ["earsburning release waiting"])
        self.assertEqual(attempts, 6)
        for _ in range(11):
            tick()
        self.assertEqual(attempts, 7)
        self.assertEqual(len(alerts), 1)

    def test_failed_host_restore_with_result_2_keeps_unsettled_marker(self) -> None:
        self._record_release(RUNNING_SHA)

        def fake_run(cmd, **kwargs):
            if cmd[0] == "bash":
                return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")
            return self._git_runner(diff_files=["infra/server/bootstrap.sh"])(cmd, **kwargs)

        def real_release(sha, settings, run=None, prepare=None):
            with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
                return release.release(
                    sha,
                    settings,
                    run=run,
                    check=lambda *a, **k: True,
                    take_backup=lambda *a, **k: "db/ok.dump",
                    prepare=prepare,
                )

        autorelease.tick(
            self.settings,
            run=fake_run,
            release_fn=real_release,
            notify=lambda *a: True,
        )
        self.assertEqual(self._read_status()["state"], "waiting")
        self.assertEqual(self._read_state()["recover"], "interrupted")


if __name__ == "__main__":
    unittest.main()
