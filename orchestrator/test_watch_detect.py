"""Unit tests for orchestrator.watch_detect with sanitized fixtures."""
from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
import unittest

from orchestrator.watch_detect import (
    Decision,
    Failure,
    classify,
    decide,
    quota_warning,
    usable_at,
)

UTC = timezone.utc
NOW = datetime(2026, 12, 22, 12, 0, 0, tzinfo=UTC)


def _ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


class QuotaWarningTests(unittest.TestCase):
    def test_warning_with_full_and_partial_durations(self):
        cases = (
            ("⚠ Individual quota reached. Resets in 85h43m31s.", timedelta(hours=85, minutes=43, seconds=31)),
            ("⚠ Usage limit reached. Resets in 43m31s", timedelta(minutes=43, seconds=31)),
            ("⚠ Quota reached. Resets in 2h 15m", timedelta(hours=2, minutes=15)),
            ("⚠ Usage limit reached. Resets in 25m", timedelta(minutes=25)),
            ("⚠ Quota reached. Resets in 2h", timedelta(hours=2)),
            ("⚠ Quota reached. Resets in 45s", timedelta(seconds=45)),
            ("⚠ Quota reached. Resets in 1h30s", timedelta(hours=1, seconds=30)),
        )
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(quota_warning(text), (True, expected))

    def test_warning_without_duration(self):
        self.assertEqual(quota_warning("⚠ Quota reached."), (True, None))
        self.assertEqual(quota_warning("⚠ Usage limit reached. Please try later."), (True, None))
        self.assertEqual(quota_warning("⚠ Quota reached. Resets in 5ms."), (True, None))
        self.assertEqual(quota_warning("⚠ Quota reached. Resets in "), (True, None))

    def test_multiline_warning_with_blank_lines(self):
        text = "\n⚠ Quota reached.\n\n⚠ Usage limit reached. Resets in 12m.\n"
        self.assertEqual(quota_warning(text), (True, timedelta(minutes=12)))

    def test_multiline_warning_picks_latest_duration(self):
        text = "⚠ Quota reached. Resets in 15m\n⚠ Usage limit reached. Resets in 4h"
        self.assertEqual(quota_warning(text), (True, timedelta(hours=4)))

    def test_non_warnings_and_quoted_warnings(self):
        cases = (
            "",
            "   \n\t\n",
            "The model said:\n⚠ Quota reached. Resets in 10m.",
            "⚠ Quota reached. Resets in 10m.\nThat looks like a provider error.",
            "> ⚠ Quota reached. Resets in 10m.",
            "⚠ Heads up: configuration is outdated.",
            "Quota reached. Resets in 10m.",
        )
        for text in cases:
            with self.subTest(text=text):
                self.assertEqual(quota_warning(text), (False, None))


class ClassifyTests(unittest.TestCase):
    def test_codex_and_claude_rate_limit_events(self):
        err_time = NOW - timedelta(minutes=5)
        upd_time = NOW - timedelta(minutes=2)
        for provider in ("codex", "claude-code"):
            with self.subTest(provider=provider):
                thread = {
                    "status": "error",
                    "providerId": provider,
                    "updatedAt": _ms(upd_time),
                    "failedTurn": {"turnRequestId": "req-1", "retryQueued": False},
                }
                events = [
                    {
                        "seq": 7,
                        "type": "provider/error",
                        "createdAt": _ms(err_time),
                        "data": {"errorInfo": {"category": "rate-limit"}},
                    }
                ]
                result = classify(thread, events)
                self.assertEqual(
                    result,
                    Failure("limit", provider, "req-1", err_time, None),
                )

    def test_error_key_falls_back_to_seq_when_no_failed_turn(self):
        err_time = NOW - timedelta(minutes=3)
        thread = {
            "status": "error",
            "providerId": "codex",
            "updatedAt": _ms(NOW),
            "failedTurn": None,
        }
        events = [
            {
                "seq": 12,
                "type": "provider/error",
                "createdAt": _ms(err_time),
                "data": {"errorInfo": {"category": "network"}},
            }
        ]
        self.assertEqual(
            classify(thread, events),
            Failure("error", "codex", "seq:12", err_time, None),
        )

    def test_system_error_is_not_limit_even_with_rate_limit_category(self):
        err_time = NOW - timedelta(minutes=4)
        thread = {
            "status": "error",
            "providerId": "claude-code",
            "updatedAt": _ms(NOW),
            "failedTurn": None,
        }
        events = [
            {
                "seq": 5,
                "type": "system/error",
                "createdAt": _ms(err_time),
                "data": {"errorInfo": {"category": "rate-limit"}},
            }
        ]
        self.assertEqual(
            classify(thread, events),
            Failure("error", "claude-code", "seq:5", err_time, None),
        )

    def test_failure_before_turn_started_uses_updated_at(self):
        upd_time = NOW - timedelta(minutes=16)
        thread = {
            "status": "error",
            "providerId": "codex",
            "updatedAt": _ms(upd_time),
            "failedTurn": None,
        }
        self.assertEqual(
            classify(thread, []),
            Failure("error", "codex", "seq:0", upd_time, None),
        )

    def test_latest_error_event_wins_even_when_unsorted(self):
        t1 = NOW - timedelta(minutes=10)
        t2 = NOW - timedelta(minutes=2)
        thread = {
            "status": "error",
            "providerId": "codex",
            "updatedAt": _ms(NOW),
            "failedTurn": None,
        }
        events = [
            {
                "seq": 9,
                "type": "system/error",
                "createdAt": _ms(t2),
                "data": {},
            },
            {
                "seq": 4,
                "type": "provider/error",
                "createdAt": _ms(t1),
                "data": {"errorInfo": {"category": "rate-limit"}},
            },
        ]
        self.assertEqual(
            classify(thread, events),
            Failure("error", "codex", "seq:9", t2, None),
        )

    def test_manual_stop_after_error_returns_none(self):
        thread = {
            "status": "error",
            "providerId": "codex",
            "updatedAt": _ms(NOW),
            "failedTurn": {"turnRequestId": "req-stop", "retryQueued": False},
        }
        events = [
            {
                "seq": 4,
                "type": "provider/error",
                "createdAt": _ms(NOW - timedelta(minutes=3)),
                "data": {"errorInfo": {"category": "rate-limit"}},
            },
            {
                "seq": 5,
                "type": "system/thread/interrupted",
                "createdAt": _ms(NOW - timedelta(minutes=2)),
                "data": {"reason": "manual-stop"},
            },
        ]
        self.assertIsNone(classify(thread, events))

    def test_manual_stop_before_new_error_or_turn_start_still_fails(self):
        err_time = NOW - timedelta(minutes=1)
        thread = {
            "status": "error",
            "providerId": "codex",
            "updatedAt": _ms(NOW),
            "failedTurn": None,
        }
        events = [
            {
                "seq": 2,
                "type": "system/thread/interrupted",
                "createdAt": _ms(NOW - timedelta(minutes=5)),
                "data": {"reason": "manual-stop"},
            },
            {
                "seq": 3,
                "type": "provider/error",
                "createdAt": _ms(err_time),
                "data": {"errorInfo": {"category": "rate-limit"}},
            },
        ]
        self.assertEqual(
            classify(thread, events),
            Failure("limit", "codex", "seq:3", err_time, None),
        )

        # Manual stop from earlier turn followed by turn/started with no error event.
        events_no_err = [
            {
                "seq": 2,
                "type": "system/thread/interrupted",
                "createdAt": _ms(NOW - timedelta(minutes=5)),
                "data": {"reason": "manual-stop"},
            },
            {
                "seq": 3,
                "type": "turn/started",
                "createdAt": _ms(err_time),
                "data": {},
            },
        ]
        self.assertEqual(
            classify(thread, events_no_err),
            Failure("error", "codex", "seq:0", NOW, None),
        )

    def test_non_manual_interruption_still_fails(self):
        err_time = NOW - timedelta(minutes=2)
        thread = {"status": "error", "providerId": "codex", "updatedAt": _ms(NOW), "failedTurn": None}
        events = [
            {"seq": 1, "type": "provider/error", "createdAt": _ms(err_time), "data": {}},
            {"seq": 2, "type": "system/thread/interrupted", "createdAt": _ms(NOW), "data": {"reason": "crash"}},
        ]
        self.assertEqual(classify(thread, events), Failure("error", "codex", "seq:1", err_time, None))

    def test_gemini_idle_warning_with_and_without_reset_time(self):
        done_time = NOW - timedelta(minutes=1)
        thread = {"status": "idle", "providerId": "acp-antigravity", "updatedAt": _ms(NOW)}

        events_with_time = [
            {"seq": 10, "type": "turn/started", "createdAt": _ms(NOW - timedelta(minutes=2)), "data": {}},
            {
                "seq": 11,
                "type": "item/completed",
                "createdAt": _ms(NOW - timedelta(seconds=70)),
                "data": {"item": {"type": "agentMessage", "text": "⚠ Quota reached. Resets in 20m."}},
            },
            {"seq": 12, "type": "item/completed", "createdAt": _ms(done_time), "data": {"item": {"type": "reasoning", "text": "ok"}}},
            {"seq": 13, "type": "turn/completed", "createdAt": _ms(done_time), "data": {"status": "completed"}},
        ]
        self.assertEqual(
            classify(thread, events_with_time),
            Failure(
                "limit",
                "acp-antigravity",
                "seq:13",
                done_time,
                done_time + timedelta(minutes=20),
            ),
        )

        events_no_time = [
            {"seq": 20, "type": "turn/started", "createdAt": _ms(NOW - timedelta(minutes=2)), "data": {}},
            {
                "seq": 21,
                "type": "item/completed",
                "createdAt": _ms(done_time),
                "data": {"item": {"type": "agentMessage", "text": "⚠ Usage limit reached."}},
            },
            {"seq": 22, "type": "turn/completed", "createdAt": _ms(done_time), "data": {"status": "completed"}},
        ]
        self.assertEqual(
            classify(thread, events_no_time),
            Failure("limit", "acp-antigravity", "seq:22", done_time, None),
        )

    def test_gemini_idle_quoted_warning_and_later_normal_turn(self):
        thread = {"status": "idle", "providerId": "acp-antigravity", "updatedAt": _ms(NOW)}

        quoted_events = [
            {"seq": 1, "type": "turn/started", "createdAt": _ms(NOW), "data": {}},
            {
                "seq": 2,
                "type": "item/completed",
                "createdAt": _ms(NOW),
                "data": {
                    "item": {
                        "type": "agentMessage",
                        "text": "The child printed:\n⚠ Quota reached. Resets in 20m.\nMoving on.",
                    }
                },
            },
            {"seq": 3, "type": "turn/completed", "createdAt": _ms(NOW), "data": {"status": "completed"}},
        ]
        self.assertIsNone(classify(thread, quoted_events))

        # Earlier turn had a warning; latest turn completed without an agent message.
        previous_turn_warning = [
            {"seq": 1, "type": "item/completed", "createdAt": _ms(NOW), "data": {"item": {"type": "agentMessage", "text": "⚠ Quota reached."}}},
            {"seq": 2, "type": "turn/completed", "createdAt": _ms(NOW), "data": {"status": "completed"}},
            {"seq": 3, "type": "turn/started", "createdAt": _ms(NOW), "data": {}},
            {"seq": 4, "type": "turn/completed", "createdAt": _ms(NOW), "data": {"status": "completed"}},
        ]
        self.assertIsNone(classify(thread, previous_turn_warning))

        # Warning followed by normal agentMessage in same turn.
        later_normal = [
            {"seq": 1, "type": "turn/started", "createdAt": _ms(NOW), "data": {}},
            {"seq": 2, "type": "item/completed", "createdAt": _ms(NOW), "data": {"item": {"type": "agentMessage", "text": "⚠ Quota reached."}}},
            {"seq": 3, "type": "item/completed", "createdAt": _ms(NOW), "data": {"item": {"type": "agentMessage", "text": "All done."}}},
            {"seq": 4, "type": "turn/completed", "createdAt": _ms(NOW), "data": {"status": "completed"}},
        ]
        self.assertIsNone(classify(thread, later_normal))

    def test_gemini_manual_stop_after_warning_is_left_alone(self):
        thread = {"status": "idle", "providerId": "acp-antigravity"}
        events = [
            {"seq": 1, "type": "item/completed", "createdAt": _ms(NOW),
             "data": {"item": {"type": "agentMessage", "text": "⚠ Quota reached."}}},
            {"seq": 2, "type": "turn/completed", "createdAt": _ms(NOW),
             "data": {"status": "completed"}},
        ]
        self.assertIsNotNone(classify(thread, events))
        stop = {"seq": 3, "type": "system/thread/interrupted", "createdAt": _ms(NOW),
                "data": {"reason": "manual-stop"}}
        self.assertIsNone(classify(thread, [*events, stop]))

    def test_gemini_idle_interrupted_turn_or_mismatched_turn_id(self):
        thread = {"status": "idle", "providerId": "acp-antigravity", "updatedAt": _ms(NOW)}
        interrupted = [
            {"seq": 1, "type": "item/completed", "createdAt": _ms(NOW), "data": {"item": {"type": "agentMessage", "text": "⚠ Quota reached."}}},
            {"seq": 2, "type": "turn/completed", "createdAt": _ms(NOW), "data": {"status": "interrupted"}},
        ]
        self.assertIsNone(classify(thread, interrupted))

        mismatched = [
            {"seq": 1, "type": "turn/started", "createdAt": _ms(NOW), "data": {}},
            {"seq": 2, "type": "item/completed", "createdAt": _ms(NOW), "data": {"turnId": "t-1", "item": {"type": "agentMessage", "text": "⚠ Quota reached."}}},
            {"seq": 3, "type": "turn/completed", "createdAt": _ms(NOW), "data": {"turnId": "t-2", "status": "completed"}},
        ]
        self.assertIsNone(classify(thread, mismatched))

    def test_ordinary_idle_active_and_starting_threads(self):
        warning_events = [
            {"seq": 1, "type": "item/completed", "createdAt": _ms(NOW), "data": {"item": {"type": "agentMessage", "text": "⚠ Quota reached. Resets in 10m"}}},
            {"seq": 2, "type": "turn/completed", "createdAt": _ms(NOW), "data": {"status": "completed"}},
        ]
        for status, provider in (
            ("idle", "codex"),
            ("idle", "claude-code"),
            ("active", "acp-antigravity"),
            ("active", "codex"),
            ("starting", "claude-code"),
        ):
            with self.subTest(status=status, provider=provider):
                thread = {"status": status, "providerId": provider, "updatedAt": _ms(NOW)}
                self.assertIsNone(classify(thread, warning_events))


class UsableAtTests(unittest.TestCase):
    def test_provider_mapping_disabled_account_and_weekly_window(self):
        weekly_reset = NOW + timedelta(days=3)
        short_reset = NOW + timedelta(hours=2)
        pool = {
            "accounts": [
                {
                    "provider": "claude",
                    "enabled": False,
                    "error": None,
                    "heldUntil": None,
                    "limitWindows": [{"utilization": 0.1, "status": "allowed", "resetAt": _ms(short_reset)}],
                },
                {
                    "provider": "claude",
                    "enabled": True,
                    "error": None,
                    "heldUntil": None,
                    "limitWindows": [
                        {"utilization": 0.2, "status": "allowed", "resetAt": _ms(short_reset)},
                        {"utilization": 1.0, "status": "allowed", "resetAt": _ms(weekly_reset)},
                    ],
                },
            ]
        }
        self.assertEqual(usable_at(pool, "claude-code", NOW), weekly_reset)

    def test_hold_and_past_reset_and_rejected_status(self):
        hold = NOW + timedelta(minutes=25)
        past_reset = NOW - timedelta(minutes=5)
        future_reset = NOW + timedelta(minutes=40)
        pool = {
            "accounts": [
                {
                    "provider": "codex",
                    "enabled": True,
                    "error": None,
                    "heldUntil": hold.isoformat().replace("+00:00", "Z"),
                    "limitWindows": [
                        {"utilization": 1.0, "status": "rejected", "resetAt": _ms(past_reset)},
                    ],
                },
                {
                    "provider": "codex",
                    "enabled": True,
                    "error": None,
                    "heldUntil": None,
                    "limitWindows": [
                        {"utilization": 0.4, "status": "rejected", "resetAt": _ms(future_reset)},
                    ],
                },
            ]
        }
        self.assertEqual(usable_at(pool, "codex", NOW), hold)

    def test_hold_as_ms_and_usable_now(self):
        pool = {
            "accounts": [
                {
                    "provider": "codex",
                    "enabled": True,
                    "error": None,
                    "heldUntil": _ms(NOW - timedelta(minutes=1)),
                    "limitWindows": [{"utilization": 0.3, "status": "allowed", "resetAt": None}],
                }
            ]
        }
        self.assertEqual(usable_at(pool, "codex", NOW), NOW)

    def test_unknown_accounts_and_no_enabled_account(self):
        known_reset = NOW + timedelta(minutes=18)
        pool = {
            "accounts": [
                # Error account -> unknown.
                {
                    "provider": "codex",
                    "enabled": True,
                    "error": "auth failed",
                    "heldUntil": None,
                    "limitWindows": [],
                },
                # Exhausted window without reset -> unknown.
                {
                    "provider": "claude",
                    "enabled": True,
                    "error": None,
                    "heldUntil": None,
                    "limitWindows": [{"utilization": 1.0, "status": "rejected", "resetAt": None}],
                },
                # Unreadable utilization -> unknown.
                {
                    "provider": "codex",
                    "enabled": True,
                    "error": None,
                    "heldUntil": None,
                    "limitWindows": [{"utilization": "bad", "status": "allowed", "resetAt": _ms(known_reset)}],
                },
            ]
        }
        self.assertIsNone(usable_at(pool, "codex", NOW))
        self.assertIsNone(usable_at(pool, "claude-code", NOW))
        self.assertIsNone(usable_at({"accounts": []}, "codex", NOW))

        # Adding one known enabled account yields that account's time.
        pool["accounts"].append(
            {
                "provider": "codex",
                "enabled": True,
                "error": None,
                "heldUntil": None,
                "limitWindows": [{"utilization": 1.0, "status": "allowed", "resetAt": _ms(known_reset)}],
            }
        )
        self.assertEqual(usable_at(pool, "codex", NOW), known_reset)


class DecideTests(unittest.TestCase):
    def test_decide_table(self):
        limit_codex = Failure("limit", "codex", "k1", NOW - timedelta(minutes=5), None)
        limit_gemini_unknown = Failure("limit", "acp-antigravity", "k2", NOW - timedelta(minutes=5), None)
        limit_gemini_known = Failure(
            "limit", "acp-antigravity", "k3", NOW - timedelta(minutes=5), NOW + timedelta(minutes=10)
        )
        err_recent = Failure("error", "codex", "k4", NOW - timedelta(minutes=14), None)
        err_exact = Failure("error", "codex", "k5", NOW - timedelta(minutes=15), None)
        err_old = Failure("error", "codex", "k6", NOW - timedelta(minutes=20), None)

        cases = (
            ("29m wait", limit_codex, {"codex": NOW + timedelta(minutes=29)}, None,
             Decision("wait", NOW + timedelta(minutes=29))),
            ("30m switch", limit_codex, {"codex": NOW + timedelta(minutes=30)}, None,
             Decision("switch", None)),
            ("45m switch", limit_codex, {"codex": NOW + timedelta(minutes=45)}, None,
             Decision("switch", None)),
            ("unknown switch", limit_codex, {"codex": None}, None,
             Decision("switch", None)),
            ("missing provider switch", limit_codex, {}, None,
             Decision("switch", None)),
            ("usable now resume", limit_codex, {"codex": NOW}, None,
             Decision("resume", None)),
            ("usable past resume", limit_codex, {"codex": NOW - timedelta(seconds=5)}, None,
             Decision("resume", None)),
            ("gemini unknown overrides available", limit_gemini_unknown,
             {"acp-antigravity": NOW + timedelta(minutes=5)}, None,
             Decision("switch", None)),
            ("gemini known wait", limit_gemini_known,
             {"acp-antigravity": NOW + timedelta(minutes=10)}, None,
             Decision("wait", NOW + timedelta(minutes=10))),
            ("after resume 14m wait", limit_codex, {"codex": NOW}, NOW - timedelta(minutes=14),
             Decision("wait", NOW + timedelta(minutes=1))),
            ("after resume 15m switch", limit_codex, {"codex": NOW}, NOW - timedelta(minutes=15),
             Decision("switch", None)),
            ("error 14m wait", err_recent, {"codex": NOW}, None,
             Decision("wait", NOW + timedelta(minutes=1))),
            ("error 15m switch", err_exact, {"codex": NOW}, None,
             Decision("switch", None)),
            ("error 20m switch", err_old, {"codex": NOW}, None,
             Decision("switch", None)),
        )
        for name, failure, available, resumed_at, expected in cases:
            with self.subTest(name=name):
                self.assertEqual(decide(failure, available, resumed_at, NOW), expected)

    def test_dataclasses_are_frozen(self):
        failure = Failure("error", "codex", "k", NOW, None)
        decision = Decision("wait", NOW)
        with self.assertRaises(FrozenInstanceError):
            failure.kind = "limit"  # type: ignore[misc]
        with self.assertRaises(FrozenInstanceError):
            decision.action = "switch"  # type: ignore[misc]


if __name__ == "__main__":
    unittest.main()
