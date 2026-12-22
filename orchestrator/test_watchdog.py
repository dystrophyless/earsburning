"""Watchdog command and tick tests with a fake bb and a temporary state folder."""
from __future__ import annotations

import contextlib
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from orchestrator import policy, watchdog

NOW = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)
SECRETS = ("planted.person@example.com", "Planted Account", "planted log text")


def ms(at: datetime) -> int:
    return int(at.timestamp() * 1000)


def account(provider: str, reset: datetime | None = None, spent: bool = False) -> dict:
    return {
        "provider": provider,
        "enabled": True,
        "error": None,
        "heldUntil": None,
        "email": SECRETS[0],
        "label": SECRETS[1],
        "limitWindows": [
            {
                "utilization": 1.0 if spent or reset else 0.1,
                "status": "allowed",
                "resetAt": ms(reset) if reset else None,
            }
        ],
    }


class FakeBB:
    def __init__(self):
        self.threads: dict[str, dict] = {}
        self.logs: dict[str, list] = {}
        self.queue: dict[str, list] = {}
        self.pool = {"accounts": [account("codex"), account("claude")]}
        self.calls: list[tuple] = []
        self.notifications: list[tuple] = []
        self.prompts: list[str] = []
        self.fail: set[tuple] = set()
        self.spawned = 0
        self.mode = "full"

    def add(self, thread_id: str, **fields) -> dict:
        thread = {
            "id": thread_id, "status": "idle", "providerId": "codex", "title": SECRETS[2],
            "projectId": "proj_1", "environmentId": "env_1", "parentThreadId": None,
            "archivedAt": None, "deletedAt": None, "updatedAt": ms(NOW), "failedTurn": None,
            **fields,
        }
        self.threads[thread_id] = thread
        return thread

    def error(self, thread_id: str, *, limit: bool = False, age: int = 20, key: str = "req1"):
        self.threads[thread_id].update(
            status="error", failedTurn={"turnRequestId": key, "retryQueued": False}
        )
        data = {"errorInfo": {"category": "rate-limit" if limit else "other"}, "message": SECRETS[2]}
        self.logs[thread_id] = [
            {"seq": 1, "type": "provider/error", "data": data,
             "createdAt": ms(NOW - timedelta(minutes=age))}
        ]

    def did(self, *prefix: str) -> list[tuple]:
        return [call for call in self.calls if call[: len(prefix)] == prefix]

    def __call__(self, *args: str, prompt: str | None = None, timeout: int = 30):
        self.calls.append(args)
        if args[:2] in self.fail:
            raise RuntimeError(f"bb {' '.join(args[:2])} failed")

        def option(name: str) -> str | None:
            return args[args.index(name) + 1] if name in args else None

        if args[:2] == ("thread", "show"):
            if args[2] not in self.threads:
                raise RuntimeError("bb thread show failed")
            return {
                "thread": dict(self.threads[args[2]]),
                "executionOptions": {
                    "permissionMode": self.threads[args[2]].get("mode", self.mode)
                },
            }
        if args[:2] == ("thread", "log"):
            return self.logs.get(args[2], [])
        if args[:2] == ("thread", "list"):
            rows = list(self.threads.values())
            if option("--thread"):
                rows = [r for r in rows if r["id"] == option("--thread")]
            if option("--parent-thread"):
                rows = [r for r in rows if r["parentThreadId"] == option("--parent-thread")]
            return [dict(r) for r in rows[int(option("--offset") or 0) :]]
        if args[:2] == ("thread", "spawn"):
            self.spawned += 1
            new_id = f"thr_new{self.spawned}"
            self.add(new_id, status="starting", title=option("--title"),
                     providerId=option("--provider"), mode=option("--permission-mode"))
            self.prompts.append(prompt)
            return {"id": new_id}
        if args[:2] == ("thread", "update"):
            thread = self.threads[args[2]]
            if option("--parent-thread"):
                thread["parentThreadId"] = option("--parent-thread")
            if option("--title"):
                thread["title"] = option("--title")
            return {}
        if args[:3] == ("thread", "queue", "list"):
            return self.queue.get(args[3], [])
        if args[:2] == ("provider", "list"):
            full = ["accept-edits", "auto", "full"]
            return [
                {"id": name, "capabilities": {"permissionModes": modes}}
                for name, modes in (
                    ("acp-antigravity", ["accept-edits", "full"]),
                    ("codex", full),
                    ("claude-code", full),
                )
            ]
        if args[:2] == ("pool", "status"):
            return self.pool
        if args[:2] == ("push-notifications", "send"):
            self.notifications.append(args)
        return {}


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.store = watchdog.Store(self.root)
        self.bb = FakeBB()
        self.now = NOW
        self.output = ""
        for patcher in (
            mock.patch.object(watchdog, "_default_bb", self.bb),
            mock.patch.object(watchdog, "_utc_now", lambda: self.now),
            mock.patch.object(watchdog, "LOCK_WAIT_SECONDS", 0),
            mock.patch.dict(os.environ, {"EB_WATCHDOG_STATE": folder.name}),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_cli(self, *argv: str, thread: str = "thr_main") -> int:
        env = {"BB_THREAD_ID": thread, "BB_PROJECT_ID": "proj_1"}
        out = io.StringIO()
        with mock.patch.dict(os.environ, env):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = watchdog.main(list(argv))
        self.output = out.getvalue()
        return code

    def mark(self, thread: str = "thr_main", issue: int = 344, **fields) -> str:
        self.bb.add(thread, **fields)
        self.assertEqual(self.run_cli("mark", "--issue", str(issue), thread=thread), 0)
        return self.output.strip()

    def record(self) -> dict:
        (record,) = self.store.load_records()
        return record

    def tick(self, minutes: float = 0, **options) -> list[str]:
        self.now = NOW + timedelta(minutes=minutes)
        return watchdog.tick(self.bb, self.store, self.now, **options)


class MarkAndCheckTests(Base):
    def test_mark_check_done(self):
        self.mark()
        self.assertEqual(self.run_cli("check"), 0)
        self.bb.add("thr_other")
        self.assertEqual(self.run_cli("check", thread="thr_other"), 4)
        self.assertEqual(self.run_cli("done", "--issue", "344"), 0)
        self.assertEqual(self.record()["issues"], [])
        self.assertEqual(self.run_cli("done"), 0)
        self.assertTrue(self.record()["closed"])
        self.assertEqual(self.run_cli("check"), 4)

    def test_mark_refusals(self):
        self.mark()
        self.bb.add("thr_child", parentThreadId="thr_main")
        self.assertEqual(self.run_cli("mark", thread="thr_child"), 5)
        self.bb.add("thr_other")
        self.assertEqual(self.run_cli("mark", "--issue", "344", thread="thr_other"), 5)
        self.assertEqual(len(self.store.load_records()), 1)

    def test_replaced_chat_is_pointed_to_the_new_one_even_after_done(self):
        self.mark()
        self.bb.error("thr_main")
        self.tick()
        self.assertEqual(self.run_cli("check"), 3)
        self.assertIn("thr_new1 @thread:thr_new1", self.output)
        self.assertEqual(self.run_cli("mark"), 5)
        self.assertEqual(self.run_cli("done", thread="thr_new1"), 0)
        self.assertEqual(self.run_cli("check"), 3)


class LeftAloneTests(Base):
    def assert_untouched(self):
        for action in ("spawn", "stop", "retry", "tell"):
            self.assertEqual(self.bb.did("thread", action), [])
        self.assertEqual(self.bb.did("provider-retry"), [])
        self.assertEqual(self.bb.notifications, [])

    def test_unmarked_failure(self):
        self.bb.add("thr_loose")
        self.bb.error("thr_loose")
        self.assertEqual(self.tick(), [])
        self.assertEqual(self.bb.calls, [])

    def test_idle_and_manually_stopped_chats(self):
        self.mark()
        self.assertEqual(self.tick(), [])
        self.bb.error("thr_main")
        self.bb.logs["thr_main"].append(
            {"seq": 2, "type": "system/thread/interrupted", "createdAt": ms(NOW),
             "data": {"reason": "manual-stop"}}
        )
        self.assertEqual(self.tick(60), [])
        self.assert_untouched()

    def test_recovery_before_due(self):
        self.mark()
        self.bb.error("thr_main", age=1)
        self.assertEqual(self.tick(), [])
        self.bb.threads["thr_main"].update(status="idle", failedTurn=None)
        self.assertEqual(self.tick(60), [])
        self.assertIsNone(self.record()["episode"]["key"])
        self.assert_untouched()

    def test_archived_and_deleted_chats_close_the_record(self):
        self.mark()
        self.bb.threads["thr_main"]["archivedAt"] = ms(NOW)
        self.tick()
        self.assertTrue(self.record()["closed"])
        self.mark("thr_two", issue=2)
        del self.bb.threads["thr_two"]
        self.tick()
        self.assertTrue(all(r["closed"] for r in self.store.load_records()))

    def test_unreachable_bb_keeps_the_record_and_reports(self):
        self.mark()
        self.bb.fail = {("thread", "show"), ("thread", "list")}
        self.assertEqual(self.run_cli("tick"), 1)
        self.assertFalse(self.record()["closed"])

    def test_one_broken_record_does_not_hide_the_others(self):
        self.mark("thr_a", issue=1)
        self.mark("thr_b", issue=2)
        for thread in ("thr_a", "thr_b"):
            self.bb.error(thread)
        real = self.bb.__call__

        def flaky(*args, **kwargs):
            if args[:3] == ("thread", "log", "thr_a"):
                raise RuntimeError("bb thread log failed")
            return real(*args, **kwargs)

        with self.assertRaises(watchdog.TickError):
            watchdog.tick(flaky, self.store, NOW)
        self.assertEqual(self.bb.spawned, 1)

    def test_dry_run_changes_nothing(self):
        work = self.mark()
        self.bb.error("thr_main")
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        lines = self.tick(only=work, dry_run=True)
        self.assertIn("would switch", lines[0])
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})
        self.assert_untouched()

    def test_overlapping_check_is_silent(self):
        self.mark()
        self.bb.error("thr_main")
        with self.store.lock(NOW):
            self.assertEqual(self.run_cli("tick"), 0)
        self.assertEqual(self.output, "")
        self.assertEqual(self.bb.spawned, 0)

    def test_stale_lock_is_taken_over(self):
        with self.store.lock(NOW - timedelta(minutes=16)):
            with self.store.lock(NOW):
                pass


class LimitTests(Base):
    def test_short_reset_waits_resumes_once_then_switches(self):
        self.mark()
        self.bb.pool = {"accounts": [account("codex", NOW + timedelta(minutes=10)),
                                     account("claude")]}
        self.bb.error("thr_main", limit=True, age=0)
        self.assertEqual(self.tick(), [])
        self.tick(11)
        self.assertEqual(len(self.bb.did("thread", "retry")), 1)
        self.assertEqual(self.tick(16), [])
        # The retried turn failed again under another key.
        self.bb.error("thr_main", limit=True, age=0, key="req2")
        self.assertEqual(self.tick(20), [])
        self.tick(27)
        self.assertEqual(len(self.bb.did("thread", "retry")), 1)
        self.assertEqual(self.bb.spawned, 1)
        spawn = self.bb.did("thread", "spawn")[0]
        self.assertIn("acp-antigravity", spawn)

    def test_successful_turn_after_resume_starts_a_new_episode(self):
        self.mark()
        self.bb.error("thr_main", limit=True, age=0)
        self.tick()
        self.bb.error("thr_main", limit=True, age=-10, key="req2")
        self.bb.logs["thr_main"][0:0] = [
            {"seq": -1, "type": "turn/started", "createdAt": ms(NOW), "data": {}},
            {"seq": 0, "type": "turn/completed", "createdAt": ms(NOW + timedelta(minutes=5)),
             "data": {"status": "completed"}},
        ]
        self.tick(30)
        self.assertEqual(len(self.bb.did("thread", "retry")), 2)
        self.assertEqual(self.bb.spawned, 0)

    def test_queued_retry_is_sent_now(self):
        self.mark()
        self.bb.error("thr_main", limit=True)
        self.bb.threads["thr_main"]["failedTurn"]["retryQueued"] = True
        self.tick()
        self.assertEqual(self.bb.did("provider-retry"), [("provider-retry", "retry", "thr_main")])

    def test_long_reset_takes_first_usable_in_order(self):
        self.mark()
        self.bb.pool = {"accounts": [account("codex", NOW + timedelta(hours=5)),
                                     account("claude")]}
        self.bb.error("thr_main", limit=True)
        self.tick()
        self.assertIn("gemini-helium", self.bb.did("thread", "spawn")[0])

    def test_gemini_warning_without_time_switches_to_codex(self):
        self.mark(providerId="acp-antigravity")
        self.bb.logs["thr_main"] = [
            {"seq": 1, "type": "turn/started", "createdAt": ms(NOW), "data": {}},
            {"seq": 2, "type": "item/completed", "createdAt": ms(NOW),
             "data": {"item": {"type": "agentMessage", "text": "⚠ Quota reached."}}},
            {"seq": 3, "type": "turn/completed", "createdAt": ms(NOW),
             "data": {"status": "completed"}},
        ]
        # Every provider is down first: the idle chat must still be read later.
        self.bb.pool = {"accounts": [account("codex", spent=True), account("claude", spent=True)]}
        self.tick()
        self.assertEqual(self.bb.spawned, 0)
        self.bb.pool = {"accounts": [account("codex"), account("claude")]}
        self.tick(5)
        self.assertIn("gpt-6.2-sol", self.bb.did("thread", "spawn")[0])


class HandoverTests(Base):
    def test_call_order_children_notification_and_message(self):
        self.mark()
        self.bb.add("thr_child", parentThreadId="thr_main")
        self.bb.add("thr_archived", parentThreadId="thr_main", archivedAt=1)
        self.bb.queue["thr_main"] = [{"id": "q1"}]
        self.bb.error("thr_main")
        self.tick()

        names = [" ".join(c[: 3 if c[1] == "queue" else 2]) for c in self.bb.calls]
        order = [names.index(n) for n in (
            "provider-retry cancel", "thread stop", "thread queue delete", "thread spawn",
            "thread update", "push-notifications send",
        )]
        self.assertEqual(order, sorted(order))
        spawn = self.bb.did("thread", "spawn")[0]
        self.assertIn("gemini-helium", spawn)  # codex failed; Gemini is first in ORDER
        self.assertNotIn("--parent-thread", spawn)
        self.assertIn("env_1", spawn)
        self.assertIn("full", spawn)
        self.assertEqual(self.bb.threads["thr_child"]["parentThreadId"], "thr_new1")
        self.assertEqual(self.bb.threads["thr_archived"]["parentThreadId"], "thr_main")
        self.assertTrue(self.bb.threads["thr_main"]["title"].startswith("[replaced] "))
        self.assertEqual(self.bb.did("thread", "archive"), [])
        self.assertEqual(len(self.bb.notifications), 1)
        self.assertIn("thr_new1", self.bb.notifications[0])
        message = self.bb.prompts[0]
        for part in ("thr_main", "#344", "watch check", "bb thread log", "children",
                     "GitHub", "approvals", "next unfinished step"):
            self.assertIn(part, message)

    def test_non_limit_waits_fifteen_minutes_and_avoids_failed_provider(self):
        self.mark(providerId="acp-antigravity")
        self.bb.error("thr_main", age=0)
        self.assertEqual(self.tick(14), [])
        self.tick(15)
        self.assertIn("codex", self.bb.did("thread", "spawn")[0])

    def test_second_check_does_not_replace_again(self):
        self.mark()
        self.bb.error("thr_main")
        self.tick()
        self.assertEqual(self.tick(5), [])
        self.assertEqual(self.bb.spawned, 1)
        self.assertEqual(len(self.bb.notifications), 1)

    def test_treat_as_failed_twice_replaces_once(self):
        work = self.mark()
        self.tick(only=work, treat_as_failed=True)
        self.tick(only=work, treat_as_failed=True)
        self.assertEqual(self.bb.spawned, 1)

    def interrupt(self):
        self.mark()
        self.bb.error("thr_main")
        self.bb.fail = {("thread", "spawn")}
        with self.assertRaises(watchdog.TickError):
            self.tick()
        self.bb.fail = set()
        # What the watchdog's own stop leaves behind.
        self.bb.threads["thr_main"].update(status="idle", failedTurn=None)
        return self.record()["pending"]["token"]

    def test_interrupted_start_is_retried_with_the_same_token(self):
        token = self.interrupt()
        self.assertEqual(self.run_cli("check"), 3)
        self.assertEqual(self.run_cli("mark"), 5)
        self.assertEqual(self.tick(9), [])
        self.assertEqual(self.bb.spawned, 0)
        self.tick(10)
        self.assertEqual(self.bb.spawned, 1)
        self.assertIn(token, self.bb.threads["thr_new1"]["title"])
        self.assertEqual(len(self.record()["handovers"]), 1)

    def test_uncertain_start_is_adopted_and_extras_are_superseded(self):
        token = self.interrupt()
        for thread in ("thr_late", "thr_extra"):
            self.bb.add(thread, title=f"#344 orchestrator [{token}]")
        self.assertEqual(self.run_cli("check", thread="thr_late"), 0)
        self.tick(1)
        self.assertEqual(self.bb.spawned, 0)
        self.assertEqual(self.record()["thread"], "thr_late")
        self.assertEqual(self.run_cli("check", thread="thr_extra"), 3)
        self.assertEqual(len(self.bb.notifications), 1)

    def test_failed_child_move_is_swept_later_with_one_notification(self):
        self.mark()
        self.bb.add("thr_child", parentThreadId="thr_main")
        self.bb.error("thr_main")
        self.bb.fail = {("thread", "update")}
        with self.assertRaises(watchdog.TickError):
            self.tick()
        self.bb.fail = set()
        self.tick(5)
        self.assertEqual(self.bb.threads["thr_child"]["parentThreadId"], "thr_new1")
        self.assertEqual(len(self.bb.notifications), 1)

    def test_fourth_handover_stops_and_notifies_once(self):
        self.mark()
        for number in range(3):
            self.bb.error(self.record()["thread"], key=f"req{number}")
            self.tick(number)
        self.bb.error("thr_new3")
        self.tick(5)
        self.assertEqual(self.tick(10), [])
        self.assertEqual(self.bb.spawned, 3)
        self.assertTrue(self.record()["stopped"])
        self.assertEqual(len(self.bb.notifications), 4)
        self.assertEqual(self.run_cli("mark", thread="thr_new3"), 0)
        self.tick(15)
        self.assertEqual(len(self.bb.notifications), 4)


class OutageTests(Base):
    def all_down(self, reset: datetime | None, gemini: timedelta = timedelta(hours=3)):
        self.bb.pool = {"accounts": [account("codex", reset, spent=True),
                                     account("claude", reset, spent=True)]}
        self.store.save_providers(
            {"gemini_until": watchdog._iso(NOW + gemini), "outage_notified": False}
        )

    def test_known_and_unknown_reset(self):
        half_hour = timedelta(minutes=30)  # a Gemini warning without a time
        for reset, gemini, expected in (
            (NOW + timedelta(hours=2), timedelta(hours=3), NOW + timedelta(hours=2)),
            (None, half_hour, NOW + half_hour),
        ):
            with self.subTest(reset=reset):
                self.bb.notifications.clear()
                self.all_down(reset, gemini)
                for _ in range(2):
                    self.assertEqual(self.run_cli("outage"), 0)
                    self.assertEqual(self.output.strip(), watchdog._iso(expected))
                self.assertEqual(len(self.bb.notifications), 1)

    def test_tick_notifies_once_then_recovers(self):
        self.mark()
        self.all_down(None)
        self.bb.error("thr_main", limit=True)
        self.assertEqual(len(self.tick()), 1)
        self.assertEqual(self.tick(5), [])
        self.assertEqual(self.bb.did("thread", "stop"), [])
        self.assertEqual(len(self.bb.notifications), 1)
        self.bb.pool = {"accounts": [account("codex"), account("claude")]}
        self.tick(10)
        # Usable pool data alone does not end the outage; a successful turn does.
        self.assertTrue(self.store.load_providers()["outage_notified"])
        self.bb.threads["thr_main"].update(status="idle", failedTurn=None)
        self.bb.logs["thr_main"] += [
            {"seq": 2, "type": "turn/started", "createdAt": ms(self.now), "data": {}},
            {"seq": 3, "type": "turn/completed", "createdAt": ms(self.now),
             "data": {"status": "completed"}},
        ]
        self.tick(15)
        self.assertFalse(self.store.load_providers()["outage_notified"])


class PermissionAndStartTests(Base):
    def modes(self) -> list[tuple[str, str]]:
        return [
            (c[c.index("--provider") + 1], c[c.index("--permission-mode") + 1])
            for c in self.bb.did("thread", "spawn")
        ]

    def test_mode_is_never_widened(self):
        for old, supported, expected in (
            ("auto", ["accept-edits", "full"], "accept-edits"),
            ("auto", ["accept-edits", "auto", "full"], "auto"),
            ("full", ["accept-edits", "full"], "full"),
            (None, ["accept-edits", "full"], "accept-edits"),
            ("accept-edits", ["full"], None),
        ):
            self.assertEqual(watchdog._permission(old, supported), expected)
        self.mark()
        self.bb.mode = "auto"
        self.bb.error("thr_main")
        self.tick()
        self.assertEqual(self.modes(), [("acp-antigravity", "accept-edits")])

    def replace_current(self, minute: int):
        self.bb.error(self.record()["thread"], key=f"req{minute}")
        self.tick(minute)

    def test_ceiling_returns_after_a_gemini_narrowing(self):
        self.mark()
        self.bb.mode = "auto"
        self.replace_current(0)
        self.replace_current(1)
        self.assertEqual(
            self.modes(), [("acp-antigravity", "accept-edits"), ("codex", "auto")]
        )

    def test_auto_to_gemini_to_claude(self):
        self.mark()
        self.bb.mode = "auto"
        self.replace_current(0)
        self.bb.pool = {"accounts": [account("claude")]}
        self.replace_current(1)
        self.assertEqual(self.modes()[1], ("claude-code", "auto"))

    def test_manual_narrowing_is_kept(self):
        self.mark()
        self.bb.mode = "full"
        self.replace_current(0)
        self.replace_current(1)
        self.bb.threads[self.record()["thread"]]["mode"] = "accept-edits"
        self.replace_current(2)
        self.assertEqual([mode for _, mode in self.modes()], ["full", "full", "accept-edits"])
        self.assertEqual(self.record()["permission"]["ceiling"], "accept-edits")

    def test_late_first_start_is_not_taken_for_a_manual_narrowing(self):
        self.mark()
        self.bb.mode = "auto"
        self.bb.error("thr_main")
        self.bb.fail = {("thread", "spawn")}
        for minute in (0, 10):
            with self.assertRaises(watchdog.TickError):
                self.tick(minute)
        self.bb.fail = set()
        token = self.record()["pending"]["token"]
        self.bb.add("thr_late", providerId="acp-antigravity", mode="accept-edits",
                    title=f"#344 orchestrator [{token}]")
        self.tick(11)
        self.assertEqual(self.record()["permission"],
                         {"ceiling": "auto", "assigned": "accept-edits"})

    def test_rejected_start_moves_to_next_provider_and_notifies_once(self):
        self.mark()
        self.bb.error("thr_main")
        self.bb.fail = {("thread", "spawn")}
        providers = []
        for minute in range(0, 70, 10):
            with self.assertRaisesRegex(watchdog.TickError, "spawn failed for ") as caught:
                self.tick(minute)
            providers.append(str(caught.exception).rsplit(" ", 1)[1])
        self.assertEqual(
            providers[:4], ["acp-antigravity", "claude-code", "codex", "acp-antigravity"]
        )
        self.assertEqual(len(self.bb.notifications), 1)

    def test_pending_record_without_tried_providers_loads(self):
        work = self.mark()
        record = self.record()
        record["pending"] = {
            "token": f"eb-{work}-31e5db14", "from": "thr_main", "at": watchdog._iso(NOW),
            "reason": "error", "provider": "claude-code",
        }
        del record["episode"]["retry_at"], record["permission"]
        self.store.save_record(record)
        self.bb.mode = "auto"
        self.tick(10)
        self.assertEqual(self.modes(), [("acp-antigravity", "accept-edits")])
        self.assertIn("31e5db14", self.bb.threads["thr_new1"]["title"])

    def test_late_duplicate_cannot_mark_itself(self):
        work = self.mark()
        self.bb.add("thr_dup", title=f"#344 orchestrator [eb-{work}-aaaa]")
        self.assertEqual(self.run_cli("mark", thread="thr_dup"), 5)
        self.assertEqual(len(self.store.load_records()), 1)


class LongOutageTests(Base):
    def warn(self, at: datetime):
        log = self.bb.logs.setdefault("thr_main", [])
        seq = len(log)
        log += [
            {"seq": seq, "type": "turn/started", "createdAt": ms(at), "data": {}},
            {"seq": seq + 1, "type": "item/completed", "createdAt": ms(at),
             "data": {"item": {"type": "agentMessage", "text": "⚠ Quota reached."}}},
            {"seq": seq + 2, "type": "turn/completed", "createdAt": ms(at),
             "data": {"status": "completed"}},
        ]
        self.bb.threads["thr_main"]["updatedAt"] = ms(at)

    def test_gemini_chat_is_retried_without_handovers(self):
        self.mark(providerId="acp-antigravity")
        self.bb.pool = {"accounts": [
            account("codex", NOW + timedelta(hours=8)),
            account("claude", NOW + timedelta(hours=8)),
        ]}
        self.warn(NOW)
        told = 0
        for minute in range(0, 181, 5):
            self.tick(minute)
            if len(self.bb.did("thread", "tell")) > told:
                told += 1
                self.warn(self.now)
        self.assertEqual(self.bb.spawned, 0)
        self.assertEqual(told, 6)
        self.assertEqual(len(self.bb.notifications), 1)
        self.assertTrue(self.store.load_providers()["outage_notified"])
        # A turn that succeeds ends the outage.
        self.bb.logs["thr_main"] += [
            {"seq": 900, "type": "turn/started", "createdAt": ms(self.now), "data": {}},
            {"seq": 901, "type": "turn/completed", "createdAt": ms(self.now),
             "data": {"status": "completed"}},
        ]
        self.bb.threads["thr_main"]["updatedAt"] = ms(self.now)
        self.tick(185)
        self.assertFalse(self.store.load_providers()["outage_notified"])

    def test_limit_with_unknown_reset_is_retried(self):
        for provider in ("codex", "claude-code"):
            with self.subTest(provider=provider):
                self.bb = FakeBB()
                self.store = watchdog.Store(self.root / provider)
                self.bb.add("thr_main", providerId=provider)
                self.store.save_record(watchdog._new_record(
                    work="w-1", project="proj_1", thread="thr_main"
                ))
                self.store.save_providers({
                    **self.store.load_providers(),
                    "gemini_until": watchdog._iso(NOW + timedelta(hours=8)),
                })
                self.bb.pool = {"accounts": []}
                self.bb.error("thr_main", limit=True, age=0)
                for minute in range(0, 61, 5):
                    self.tick(minute)
                self.assertEqual(len(self.bb.did("thread", "retry")), 2)
                self.assertEqual(self.bb.spawned, 0)
                self.assertEqual(len(self.bb.notifications), 1)
                self.assertEqual(self.record()["handovers"], [])


class PoolFailureTests(Base):
    def test_gemini_is_still_used_when_the_pool_cannot_be_read(self):
        self.mark()
        self.bb.error("thr_main")
        self.bb.fail = {("pool", "status")}
        with self.assertRaises(watchdog.TickError):
            self.tick()
        self.assertIn("gemini-helium", self.bb.did("thread", "spawn")[0])
        self.assertEqual(self.run_cli("diagnose", "thr_main"), 0)
        self.assertEqual(json.loads(self.output)["providers"]["codex"], "unknown")


class LockFileTests(Base):
    def test_release_retries_a_held_file(self):
        real = Path.unlink
        failures = [PermissionError(), PermissionError()]

        def held(path, *args, **kwargs):
            if path.name == "watchdog.lock" and failures:
                raise failures.pop()
            return real(path, *args, **kwargs)

        with mock.patch.object(Path, "unlink", held):
            with self.store.lock(NOW):
                pass
        self.assertFalse(self.store.lock_path.exists())

    def test_lock_retaken_after_a_release_is_not_deleted(self):
        real = watchdog.Store._lock_is_stale
        other = json.dumps({"at": watchdog._iso(NOW), "owner": "other"})

        def released_then_retaken(store, now):
            verdict = real(store, now)  # judged while the lock is missing
            store.lock_path.write_text(other, encoding="utf8")
            return verdict

        with mock.patch.object(watchdog.Store, "_lock_is_stale", released_then_retaken):
            with self.assertRaises(watchdog.LockBusyError):
                with self.store.lock(NOW):
                    pass
        self.assertEqual(self.store.lock_path.read_text(encoding="utf8"), other)

    def test_holder_does_not_release_a_lock_taken_over(self):
        stale = self.store.lock(NOW - timedelta(hours=1))
        stale.__enter__()
        with self.store.lock(NOW):
            stale.__exit__(None, None, None)
            self.assertTrue(self.store.lock_path.exists())
        self.assertFalse(self.store.lock_path.exists())


class DiagnoseTests(Base):
    def diagnose(self, *extra: str) -> dict:
        self.assertEqual(self.run_cli("diagnose", "thr_c", *extra), 0)
        return json.loads(self.output)

    def test_states_and_actions(self):
        self.bb.add("thr_c", parentThreadId="thr_main")
        self.assertEqual(self.diagnose()["state"], "ok")
        self.bb.logs["thr_c"] = [
            {"seq": 1, "type": "turn/started", "createdAt": 1, "data": {}},
            {"seq": 2, "type": "system/thread/interrupted", "createdAt": 2,
             "data": {"reason": "manual-stop"}},
        ]
        self.assertEqual(self.diagnose()["state"], "stopped")
        self.bb.error("thr_c", age=1)
        self.assertEqual(self.diagnose()["action"], "wait")
        self.bb.error("thr_c")
        result = self.diagnose()
        self.assertEqual((result["state"], result["action"]), ("failed", "switch"))
        self.assertEqual(result["providers"]["codex"], "usable")
        self.bb.pool = {"accounts": []}
        self.assertEqual(self.diagnose()["providers"]["codex"], "unknown")

    def test_gemini_warning_is_recorded(self):
        self.bb.add("thr_c", providerId="acp-antigravity")
        self.bb.logs["thr_c"] = [
            {"seq": 1, "type": "item/completed", "createdAt": ms(NOW),
             "data": {"item": {"type": "agentMessage", "text": "⚠ Quota reached."}}},
            {"seq": 2, "type": "turn/completed", "createdAt": ms(NOW),
             "data": {"status": "completed"}},
        ]
        result = self.diagnose()
        until = watchdog._iso(NOW + timedelta(minutes=30))
        self.assertEqual(result["providers"]["acp-antigravity"], until)
        self.assertEqual(self.store.load_providers()["gemini_until"], until)


class PrivacyTests(Base):
    def test_planted_private_text_never_leaves(self):
        self.mark()
        self.bb.add("thr_child", parentThreadId="thr_main")
        self.bb.error("thr_main")
        seen = ["\n".join(self.tick())]
        for argv in (("status",), ("diagnose", "thr_main"), ("outage",), ("check",)):
            self.run_cli(*argv)
            seen.append(self.output)
        seen += [p.read_text(encoding="utf8") for p in self.root.rglob("*.json")]
        seen += [" ".join(n) for n in self.bb.notifications] + self.bb.prompts
        for secret in SECRETS:
            self.assertNotIn(secret, "\n".join(seen))


class CommandExeTests(unittest.TestCase):
    def test_explicit_executable_is_used(self):
        with tempfile.TemporaryDirectory() as folder:
            entry = Path(folder) / "bb"
            entry.write_text("", encoding="utf8")
            done = mock.Mock(returncode=0, stdout="{}")
            with mock.patch.object(policy.subprocess, "run", return_value=done) as run:
                policy.command("thread", "show", "thr_1", exe=str(entry))
            self.assertIn(str(entry), run.call_args.args[0])

    def test_windows_npm_layout_runs_the_sibling_script(self):
        with tempfile.TemporaryDirectory() as folder:
            entry = Path(folder) / "bb"
            entry.write_text("", encoding="utf8")
            for exe in (entry, entry.with_suffix(".cmd")):
                self.assertEqual(policy._bb_prefix(str(exe), True), (["node", str(entry)], {}))

    def test_windows_generated_wrapper_runs_its_javascript_entry(self):
        with tempfile.TemporaryDirectory() as folder:
            node, script, wrapper = (Path(folder) / n for n in ("node.exe", "bb.js", "bb.cmd"))
            node.write_text("", encoding="utf8")
            script.write_text("", encoding="utf8")
            wrapper.write_text(
                "@echo off\r\n"
                'if not defined BB_DATA_DIR set "BB_DATA_DIR=data"\r\n'
                f'if not exist "{node}" goto moved\r\n'
                f'"{node}" "{script}" %*\r\n',
                encoding="utf8",
                newline="",
            )
            self.assertEqual(
                policy._bb_prefix(str(wrapper), True),
                ([str(node), str(script)], {"BB_DATA_DIR": "data"}),
            )
            script.unlink()
            with self.assertRaisesRegex(RuntimeError, "Missing bb entry point"):
                policy._bb_prefix(str(wrapper), True)


if __name__ == "__main__":
    unittest.main()
