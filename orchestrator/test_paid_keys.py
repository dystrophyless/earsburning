"""Offline tests for orchestrator.paid_keys."""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import urllib.error

from orchestrator import __main__ as cli_main
from orchestrator import paid_keys, watchdog

FAKE_KEY = "sk-or-v1-secret-test-key-do-not-print-987654"


def _key_response(
    *,
    usage: float | int = 0,
    limit: float | int | None = 0.5,
    limit_remaining: float | int = 0.5,
    limit_reset: str | None = "daily",
    is_management_key: bool = False,
    byok_usage: float | int = 0,
) -> tuple[int, dict]:
    return (
        200,
        {
            "data": {
                "limit": limit,
                "limit_remaining": limit_remaining,
                "limit_reset": limit_reset,
                "usage": usage,
                "byok_usage": byok_usage,
                "is_management_key": is_management_key,
            }
        },
    )


class _FakeProcess:
    def __init__(self, polls: list[int | None]):
        self._polls = list(polls)
        self.stopped = False

    def poll(self) -> int | None:
        if not self._polls:
            return 0
        return self._polls.pop(0)

    def stop(self) -> None:
        self.stopped = True


def _run_captured(argv: list[str], **kwargs) -> tuple[int, str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = paid_keys.run(argv, **kwargs)
    return code, stdout.getvalue(), stderr.getvalue()


class PaidKeysTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.state = Path(self.tmp.name) / "paid"
        self.ledger = self.state / paid_keys.LEDGER_NAME
        self.base_env = {"PATH": "/bin", "EB_DEV_OPENROUTER_API_KEY": FAKE_KEY}

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _assert_no_secret(self, *texts: str) -> None:
        for text in texts:
            self.assertNotIn(FAKE_KEY, text)
            self.assertNotIn(FAKE_KEY[:12], text)
            self.assertNotIn(FAKE_KEY[-8:], text)

    def test_valid_key_spawns_with_key_only_in_child_and_records_before_start(self) -> None:
        responses = iter([_key_response(usage=0.10, limit=0.50, limit_remaining=0.40),
                          _key_response(usage=0.15, limit=0.50, limit_remaining=0.35)])
        seen: dict[str, object] = {}
        sleeps: list[float] = []

        def fake_fetch(key: str) -> tuple[int, object]:
            self.assertEqual(key, FAKE_KEY)
            return next(responses)

        def fake_spawn(argv: list[str], env: dict[str, str]) -> _FakeProcess:
            # Ledger must already contain the task before spawn is called.
            recorded = json.loads(self.ledger.read_text(encoding="utf8"))
            seen["recorded"] = recorded
            seen["argv"] = argv
            seen["env"] = env
            return _FakeProcess([7])

        code, out, err = _run_captured(
            ["run", "--task", "alpha-1", "--estimate", "0.10", "--cap", "0.20", "--", "echo", "hi"],
            environ=self.base_env,
            state=self.state,
            fetch=fake_fetch,
            spawn=fake_spawn,
            sleep=sleeps.append,
        )
        self.assertEqual(code, 7)
        self.assertEqual(sleeps, [5])
        self.assertEqual(seen["argv"], ["echo", "hi"])
        child_env = seen["env"]
        assert isinstance(child_env, dict)
        self.assertEqual(child_env["OPENROUTER_API_KEY"], FAKE_KEY)
        self.assertNotIn("EB_DEV_OPENROUTER_API_KEY", child_env)
        self.assertNotIn("OPENROUTER_API_KEY", self.base_env)
        self.assertEqual(
            seen["recorded"],
            {
                "last_usage": 0.1,
                "last_task": "alpha-1",
                "tasks": {"alpha-1": {"estimate": 0.1, "cap": 0.2, "spent": 0.0}},
            },
        )
        final = json.loads(self.ledger.read_text(encoding="utf8"))
        self.assertEqual(final["last_usage"], 0.15)
        self.assertEqual(final["tasks"]["alpha-1"]["spent"], 0.05)
        self.assertIn("0.05", out)
        self.assertIn("0.20", out)
        self.assertIn("0.10", out)
        self.assertIn("0.50", out)
        self.assertIn("0.35", out)
        self._assert_no_secret(out, err)

    def test_refused_keys_start_nothing(self) -> None:
        cases = [
            ("no-limit", _key_response(limit=None)),
            ("too-high-limit", _key_response(limit=0.51)),
            ("non-daily-reset", _key_response(limit_reset="weekly")),
            ("no-reset", _key_response(limit_reset=None)),
            ("management-key", _key_response(is_management_key=True)),
            ("byok-spend", _key_response(byok_usage=0.01)),
            ("byok-missing", (200, {"data": {"limit": 0.5, "limit_remaining": 0.5,
                                             "limit_reset": "daily", "usage": 0,
                                             "is_management_key": False}})),
        ]
        for label, resp in cases:
            with self.subTest(label=label):
                spawned = False

                def fake_spawn(argv: list[str], env: dict[str, str]) -> _FakeProcess:
                    nonlocal spawned
                    spawned = True
                    return _FakeProcess([0])

                code, out, err = _run_captured(
                    ["run", "--task", "check-key", "--estimate", "0.1", "--cap", "0.2", "--", "x"],
                    environ=self.base_env,
                    state=self.state / label,
                    fetch=lambda _key, r=resp: r,
                    spawn=fake_spawn,
                    sleep=lambda _s: None,
                )
                self.assertEqual(code, 1)
                self.assertFalse(spawned)
                self._assert_no_secret(out, err)

    def test_missing_key_and_invalid_task_id_refused(self) -> None:
        code, out, err = _run_captured(
            ["run", "--task", "task-1", "--estimate", "0.1", "--cap", "0.2", "--", "x"],
            environ={"PATH": "/bin"},
            state=self.state,
            fetch=lambda _key: self.fail("fetch should not be called"),
            spawn=lambda _a, _e: self.fail("spawn should not be called"),
            sleep=lambda _s: None,
        )
        self.assertEqual(code, 1)
        self._assert_no_secret(out, err)

        for bad_task in ("Upper", "under_score", "has space", ""):
            with self.subTest(task=bad_task):
                code, out, err = _run_captured(
                    ["run", "--task", bad_task, "--estimate", "0.1", "--cap", "0.2", "--", "x"],
                    environ=self.base_env,
                    state=self.state,
                    fetch=lambda _key: self.fail("fetch should not be called"),
                    spawn=lambda _a, _e: self.fail("spawn should not be called"),
                    sleep=lambda _s: None,
                )
                self.assertEqual(code, 1)
                self._assert_no_secret(out, err)

    def test_estimate_and_cap_cannot_be_changed_and_omitted_reuses_recorded(self) -> None:
        def fetch(_key: str) -> tuple[int, dict]:
            return _key_response(usage=0.0, limit=0.5, limit_remaining=0.5)

        code, _, _ = _run_captured(
            ["run", "--task", "job-1", "--estimate", "0.10", "--cap", "0.20", "--", "cmd"],
            environ=self.base_env,
            state=self.state,
            fetch=fetch,
            spawn=lambda _a, _e: _FakeProcess([0]),
            sleep=lambda _s: None,
        )
        self.assertEqual(code, 0)

        for extra in (
            ["--estimate", "0.15"],
            ["--cap", "0.25"],
            ["--estimate", "0.15", "--cap", "0.25"],
        ):
            with self.subTest(extra=extra):
                spawned = False

                def no_spawn(_a: list[str], _e: dict[str, str]) -> _FakeProcess:
                    nonlocal spawned
                    spawned = True
                    return _FakeProcess([0])

                code, out, err = _run_captured(
                    ["run", "--task", "job-1", *extra, "--", "cmd"],
                    environ=self.base_env,
                    state=self.state,
                    fetch=fetch,
                    spawn=no_spawn,
                    sleep=lambda _s: None,
                )
                self.assertEqual(code, 1)
                self.assertFalse(spawned)
                self._assert_no_secret(out, err)

        # Omitted and equal values are allowed.
        for extra in ([], ["--estimate", "0.1", "--cap", "0.20"]):
            with self.subTest(allowed=extra):
                code, _, _ = _run_captured(
                    ["run", "--task", "job-1", *extra, "--", "cmd"],
                    environ=self.base_env,
                    state=self.state,
                    fetch=fetch,
                    spawn=lambda _a, _e: _FakeProcess([0]),
                    sleep=lambda _s: None,
                )
                self.assertEqual(code, 0)

    def test_work_that_does_not_fit_starts_nothing_and_prints_amounts(self) -> None:
        spawned = False

        def fake_spawn(_a: list[str], _e: dict[str, str]) -> _FakeProcess:
            nonlocal spawned
            spawned = True
            return _FakeProcess([0])

        code, out, err = _run_captured(
            ["run", "--task", "big-job", "--estimate", "0.30", "--cap", "0.40", "--", "cmd"],
            environ=self.base_env,
            state=self.state,
            fetch=lambda _key: _key_response(usage=0.30, limit=0.50, limit_remaining=0.20),
            spawn=fake_spawn,
            sleep=lambda _s: None,
        )
        self.assertEqual(code, 1)
        self.assertFalse(spawned)
        self.assertIn("0.30", out)  # estimate
        self.assertIn("0.20", out)  # remainder
        self.assertIn("00:00 UTC", out)
        # Daily limit needed = limit (0.50) - remaining (0.20) + unspent estimate (0.30) = 0.60
        self.assertIn("0.60", out)
        ledger = json.loads(self.ledger.read_text(encoding="utf8"))
        self.assertNotIn("big-job", ledger["tasks"])
        self.assertIsNone(ledger["last_task"])
        self._assert_no_secret(out, err)

    def test_stop_at_cap_and_refuse_later_runs(self) -> None:
        responses = iter([
            _key_response(usage=0.0, limit=0.5, limit_remaining=0.5),
            _key_response(usage=0.05, limit=0.5, limit_remaining=0.45),
            _key_response(usage=0.15, limit=0.5, limit_remaining=0.35),
        ])
        proc = _FakeProcess([None, None, None])

        code, out, err = _run_captured(
            ["run", "--task", "capped-1", "--estimate", "0.10", "--cap", "0.15", "--", "cmd"],
            environ=self.base_env,
            state=self.state,
            fetch=lambda _key: next(responses),
            spawn=lambda _a, _e: proc,
            sleep=lambda _s: None,
        )
        self.assertEqual(code, 3)
        self.assertTrue(proc.stopped)
        self._assert_no_secret(out, err)

        spawned = False

        def no_spawn(_a: list[str], _e: dict[str, str]) -> _FakeProcess:
            nonlocal spawned
            spawned = True
            return _FakeProcess([0])

        code2, out2, err2 = _run_captured(
            ["run", "--task", "capped-1", "--", "cmd"],
            environ=self.base_env,
            state=self.state,
            fetch=lambda _key: _key_response(usage=0.15, limit=0.5, limit_remaining=0.35),
            spawn=no_spawn,
            sleep=lambda _s: None,
        )
        self.assertEqual(code2, 1)
        self.assertFalse(spawned)
        self._assert_no_secret(out2, err2)

    def test_interruption_and_resume_attributes_spend_across_tasks(self) -> None:
        # Run 1 starts task-a; during polling usage becomes unreadable after a paid call.
        proc = _FakeProcess([None, None])
        calls = iter([
            _key_response(usage=0.10, limit=0.50, limit_remaining=0.40),
            RuntimeError(f"boom containing {FAKE_KEY}"),
        ])

        def flaky_fetch(_key: str) -> tuple[int, dict]:
            item = next(calls)
            if isinstance(item, Exception):
                raise item
            return item

        code, out, err = _run_captured(
            ["run", "--task", "task-a", "--estimate", "0.10", "--cap", "0.15", "--", "cmd"],
            environ=self.base_env,
            state=self.state,
            fetch=flaky_fetch,
            spawn=lambda _a, _e: proc,
            sleep=lambda _s: None,
        )
        self.assertEqual(code, 2)
        self.assertTrue(proc.stopped)
        self.assertIn("RuntimeError", err)
        self._assert_no_secret(out, err)
        ledger = json.loads(self.ledger.read_text(encoding="utf8"))
        self.assertEqual(ledger["last_usage"], 0.1)
        self.assertEqual(ledger["last_task"], "task-a")
        self.assertEqual(ledger["tasks"]["task-a"]["spent"], 0.0)

        # While still unreadable, nothing starts and ledger stays unchanged.
        spawned = False

        def no_spawn(_a: list[str], _e: dict[str, str]) -> _FakeProcess:
            nonlocal spawned
            spawned = True
            return _FakeProcess([0])

        code2, out2, err2 = _run_captured(
            ["run", "--task", "task-b", "--estimate", "0.05", "--cap", "0.10", "--", "cmd"],
            environ=self.base_env,
            state=self.state,
            fetch=lambda _key: (503, {"error": FAKE_KEY}),
            spawn=no_spawn,
            sleep=lambda _s: None,
        )
        self.assertEqual(code2, 2)
        self.assertFalse(spawned)
        self._assert_no_secret(out2, err2)
        ledger2 = json.loads(self.ledger.read_text(encoding="utf8"))
        self.assertEqual(ledger2["last_usage"], 0.1)
        self.assertEqual(ledger2["last_task"], "task-a")

        # Once readable again, running task-b reconciles the 0.15 delta onto task-a first.
        b_responses = iter([
            _key_response(usage=0.25, limit=0.50, limit_remaining=0.25),
            _key_response(usage=0.27, limit=0.50, limit_remaining=0.23),
        ])
        code3, out3, err3 = _run_captured(
            ["run", "--task", "task-b", "--estimate", "0.05", "--cap", "0.10", "--", "cmd"],
            environ=self.base_env,
            state=self.state,
            fetch=lambda _key: next(b_responses),
            spawn=lambda _a, _e: _FakeProcess([0]),
            sleep=lambda _s: None,
        )
        self.assertEqual(code3, 0)
        self._assert_no_secret(out3, err3)
        ledger3 = json.loads(self.ledger.read_text(encoding="utf8"))
        self.assertEqual(ledger3["tasks"]["task-a"]["spent"], 0.15)
        self.assertEqual(ledger3["tasks"]["task-b"]["spent"], 0.02)
        self.assertEqual(ledger3["last_usage"], 0.27)
        self.assertEqual(ledger3["last_task"], "task-b")

        # task-a is now refused because reconciled spend reached its 0.15 cap.
        code4, out4, err4 = _run_captured(
            ["run", "--task", "task-a", "--", "cmd"],
            environ=self.base_env,
            state=self.state,
            fetch=lambda _key: _key_response(usage=0.27, limit=0.50, limit_remaining=0.23),
            spawn=no_spawn,
            sleep=lambda _s: None,
        )
        self.assertEqual(code4, 1)
        self.assertFalse(spawned)
        self._assert_no_secret(out4, err4)

    def test_lower_usage_resets_baseline_without_adding_spend(self) -> None:
        responses = iter([
            _key_response(usage=0.20, limit=0.50, limit_remaining=0.30),
            _key_response(usage=0.25, limit=0.50, limit_remaining=0.25),
            # Replaced key starts from 0.02 (< 0.25).
            _key_response(usage=0.02, limit=0.50, limit_remaining=0.48),
            _key_response(usage=0.04, limit=0.50, limit_remaining=0.46),
        ])
        code1, _, _ = _run_captured(
            ["run", "--task", "swap-1", "--estimate", "0.10", "--cap", "0.20", "--", "cmd"],
            environ=self.base_env,
            state=self.state,
            fetch=lambda _key: next(responses),
            spawn=lambda _a, _e: _FakeProcess([0]),
            sleep=lambda _s: None,
        )
        self.assertEqual(code1, 0)
        code2, _, _ = _run_captured(
            ["run", "--task", "swap-1", "--", "cmd"],
            environ=self.base_env,
            state=self.state,
            fetch=lambda _key: next(responses),
            spawn=lambda _a, _e: _FakeProcess([0]),
            sleep=lambda _s: None,
        )
        self.assertEqual(code2, 0)
        ledger = json.loads(self.ledger.read_text(encoding="utf8"))
        # 0.05 from first run + 0.00 on replacement + 0.02 from second run.
        self.assertEqual(ledger["tasks"]["swap-1"]["spent"], 0.07)
        self.assertEqual(ledger["last_usage"], 0.04)

    def test_damaged_ledger_exits_two_and_never_prints_key(self) -> None:
        bad_payloads = [
            "{not-json",
            "[]",
            json.dumps({"last_usage": -1, "last_task": None, "tasks": {}}),
            json.dumps({"last_usage": 0, "last_task": "ghost", "tasks": {}}),
            json.dumps(
                {
                    "last_usage": 0,
                    "last_task": None,
                    "tasks": {"t": {"estimate": 0.2, "cap": 0.1, "spent": 0}},
                }
            ),
        ]
        self.state.mkdir(parents=True, exist_ok=True)
        for index, payload in enumerate(bad_payloads):
            with self.subTest(index=index):
                self.ledger.write_text(payload, encoding="utf8")
                code, out, err = _run_captured(
                    ["run", "--task", "t", "--estimate", "0.1", "--cap", "0.2", "--", "cmd"],
                    environ=self.base_env,
                    state=self.state,
                    fetch=lambda _key: self.fail("fetch should not be called"),
                    spawn=lambda _a, _e: self.fail("spawn should not be called"),
                    sleep=lambda _s: None,
                )
                self.assertEqual(code, 2)
                self._assert_no_secret(out, err)

    def test_busy_lock_exits_one_without_starting(self) -> None:
        self.state.mkdir(parents=True, exist_ok=True)
        lock_path = self.state / paid_keys.LOCK_NAME
        with watchdog._exclusive(lock_path):
            times = iter([0.0, 31.0])
            with mock.patch.object(watchdog.time, "monotonic", side_effect=lambda: next(times)):
                with mock.patch.object(watchdog.time, "sleep"):
                    code, out, err = _run_captured(
                        ["run", "--task", "busy-1", "--estimate", "0.1", "--cap", "0.2", "--", "x"],
                        environ=self.base_env,
                        state=self.state,
                        fetch=lambda _key: self.fail("fetch should not be called"),
                        spawn=lambda _a, _e: self.fail("spawn should not be called"),
                        sleep=lambda _s: None,
                    )
        self.assertEqual(code, 1)
        self._assert_no_secret(out, err)

    def test_default_fetch_hides_http_error_body(self) -> None:
        error = urllib.error.HTTPError(
            paid_keys.KEY_ENDPOINT,
            401,
            f"Unauthorized {FAKE_KEY}",
            hdrs={},
            fp=io.BytesIO(FAKE_KEY.encode("utf8")),
        )
        with mock.patch.object(urllib.request, "urlopen", side_effect=error):
            status, data = paid_keys._default_fetch(FAKE_KEY)
        self.assertEqual(status, 401)
        self.assertIsNone(data)

    def test_main_routes_paid_keys_and_lazy_loads(self) -> None:
        check = subprocess.run(
            [
                sys.executable,
                "-B",
                "-c",
                "import sys; from orchestrator import __main__ as m; "
                "assert m.main(['roles']) == 0; "
                "assert 'orchestrator.paid_keys' not in sys.modules",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(check.returncode, 0, msg=check.stderr)
        with mock.patch.object(paid_keys, "run", return_value=0) as mocked:
            self.assertEqual(cli_main.main(["paid-keys", "run", "--help"]), 0)
        mocked.assert_called_once_with(["run", "--help"])


if __name__ == "__main__":
    unittest.main()
