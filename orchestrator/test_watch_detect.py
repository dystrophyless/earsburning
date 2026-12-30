"""Unit tests for orchestrator.watch_detect with sanitized fixtures."""
from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import unittest

from orchestrator.watch_detect import (
    FAILED,
    HANG,
    STALL,
    UNHANDLED,
    Decision,
    Failure,
    Report,
    classify,
    decide,
    failed_episode_key,
    failed_key,
    feature_slug,
    hung_key,
    log_digest,
    manually_stopped,
    parse_status,
    queue_state,
    quota_warning,
    report_at,
    stall_key,
    tell_outcome,
    token,
    unhandled_items,
    usable_at,
)

UTC = timezone.utc
NOW = datetime(2026, 12, 22, 12, 0, 0, tzinfo=UTC)
FIXTURES = Path(__file__).resolve().parents[1] / "docs/specs/features/issue-29/fixtures"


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


def _fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _event(seq, kind, at=None, **data):
    return {"seq": seq, "type": kind, "createdAt": seq * 1000 if at is None else at, "data": data}


def _reply(seq, text, at=None):
    return _event(seq, "item/completed", at, item={"type": "agentMessage", "text": text})


def _status(state="needs-owner", owner="1. question", items="1"):
    lines = [f"STATUS sample issue=12 state={state}", f"Owner: {owner}"]
    if items is not None:
        lines.append(f"Items: {items}")
    return "\n".join([*lines, "Coordination: none", "Next: step"])


def _turn(seq, text, status="completed"):
    return [
        _event(seq, "turn/started"),
        _reply(seq + 1, text),
        _event(seq + 2, "turn/completed", status=status),
    ]


def _tell(seq, text, at, sender="thr_orch"):
    return _event(
        seq, "client/turn/requested", at, senderThreadId=sender,
        target={"kind": "new-turn"},
        input=[{"type": "text", "text": f"[bb message from thread:{sender}]\n\n{text}"}],
    )


def _stop(seq):
    return _event(seq, "system/thread/interrupted", reason="manual-stop")


class StatusTests(unittest.TestCase):
    def test_feature_slug(self):
        self.assertEqual(feature_slug("feature: a-b2"), "a-b2")
        self.assertEqual(feature_slug("#29 feature: watch"), "watch")
        for title in (None, "feature: A", "feature: a-", "x feature: a", "feature: a ", "role: dev"):
            with self.subTest(title=title):
                self.assertIsNone(feature_slug(title))

    def test_parse_status_table(self):
        cases = (
            (_status(), Report("needs", False, ("1",))),
            (_status("working", "none", "none"), Report("working", True, ())),
            (_status("working", "", None), Report("working", True, ())),
            (_status("working", "show the picture", "2, 3"), Report("needs", True, ("2", "3"))),
            (_status("working", "\n1. on the next line", "1"), Report("needs", True, ("1",))),
            (_status("waiting:order", "none", "4"), Report("needs", False, ("4",))),
            (_status("waiting:#7", "none", "none"), Report("other", False, ())),
            (_status("waiting:other-slug", "none", "none"), Report("other", False, ())),
            (_status("done", "none", None), Report("needs", False, ())),
            (_status("cancelled", "none", None), Report("needs", False, ())),
            (_status("cannot-continue", "none", None), Report("needs", False, ())),
            ("STATUS s issue=none state=working   ", Report("working", True, ())),
            (_status("paused"), None),
            ("no status here", None),
            (None, None),
        )
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(parse_status(text), expected)


class DeliveryShapeTests(unittest.TestCase):
    def test_queue_state_table(self):
        for row in _fixture("queue-list.json"):
            self.assertEqual(queue_state(row), "live")
            self.assertEqual(queue_state({**row, "state": "failed_exhausted"}), "terminal")
            self.assertEqual(queue_state({**row, "waitingOn": {"kind": "superseded"}}), "terminal")
        for row in (
            {}, {"state": "queued"}, {"state": "failed_retrying"}, {"state": "claimed"},
            {"state": "new-state"}, {"waitingOn": None}, {"waitingOn": "superseded"}, None, "row",
        ):
            with self.subTest(row=row):
                self.assertEqual(queue_state(row), "live")

    def test_tell_outcome_table(self):
        cases = (
            ({"delivery": "sent", "messageSequence": 3}, "dispatched"),
            ({"delivery": "queued", "queuedMessage": {}}, "pending"),
            ({"delivery": "sent", "messageSequence": None}, "uncertain"),
            ({"delivery": "sent", "messageSequence": True}, "uncertain"),
            ({"delivery": "sent", "messageSequence": "3"}, "uncertain"),
            ({"delivery": "other"}, "uncertain"),
            ({}, "uncertain"),
            (None, "uncertain"),
        )
        for reply, expected in cases:
            with self.subTest(reply=reply):
                self.assertEqual(tell_outcome(reply), expected)


class DigestTests(unittest.TestCase):
    def test_recorded_log(self):
        events = _fixture("thread-log.json")
        digest = log_digest({}, events)
        self.assertEqual(
            (digest["cursor"], digest["turn_seq"], digest["turn_start_seq"], digest["stop_seq"]),
            (6, 4, 2, 6),
        )
        self.assertEqual(digest["done_at"], events[3]["createdAt"])
        self.assertEqual((digest["active_seq"], digest["error_seq"]), (6, -1))
        self.assertEqual(digest["report"], {"kind": "needs", "working": False, "items": ["1"]})
        self.assertEqual(
            digest["spans"], {"1": [events[1]["createdAt"], events[3]["createdAt"], "1"]}
        )
        self.assertEqual(
            digest["heard"], {"thr_receiving1": [[events[0]["createdAt"], [], False]]}
        )
        self.assertEqual(digest["tokens"], ["wd-0123456789ab"])
        self.assertTrue(manually_stopped(digest))
        stored = json.dumps(digest)
        self.assertNotIn("sample question", stored)
        self.assertNotIn("sample step", stored)

    def test_split_reads_match_one_read(self):
        events = _fixture("thread-log.json")
        whole = log_digest({}, events)
        for cut in range(len(events) + 1):
            with self.subTest(cut=cut):
                first = log_digest({}, events[:cut])
                saved = json.loads(json.dumps(first))
                self.assertEqual(log_digest(saved, events), whole)
                self.assertEqual(saved, first)

    def test_spans_keep_the_first_turn_across_rewording_and_reordering(self):
        events = [
            *_turn(1, _status(owner="1. first", items="1")),
            *_turn(4, _status(owner="2. new; 1. reworded", items="2, 1")),
        ]
        digest = log_digest({}, events)
        self.assertEqual(digest["spans"], {"1": [1000, 3000, "1"], "2": [4000, 6000, "2"]})
        self.assertNotEqual(token("w", "s", "unhandled-report", "1"),
                            token("w", "s", "unhandled-report", "2"))
        self.assertRegex(token("w", "s", "hung", "seq:1"), r"^wd-[0-9a-f]{12}$")

    def test_needs_report_without_items_and_turns_without_a_reply_or_status(self):
        digest = log_digest({}, _turn(1, _status("done", "none", None), status="failed"))
        self.assertEqual(digest["report"]["items"], ["t3"])
        self.assertEqual(digest["spans"], {"t3": [1000, 3000, "t3"]})
        self.assertIsNone(digest["done_at"])

        silent = log_digest(digest, [_event(4, "turn/started"),
                                     _event(5, "turn/completed", status="completed")])
        self.assertEqual((silent["report"], silent["turn_seq"]), (digest["report"], 5))
        self.assertIsNone(log_digest(silent, _turn(6, "plain reply"))["report"])

    def test_a_message_into_a_silent_turn_is_not_progress(self):
        digest = log_digest({}, [_event(1, "turn/started")])
        for seq, kind in ((2, "auto"), (3, "steer")):
            digest = log_digest(digest, [_event(seq, "client/turn/requested", target={"kind": kind})])
        self.assertEqual((digest["cursor"], digest["active_seq"], digest["active_at"]), (3, 1, 1000))
        digest = log_digest(digest, [_event(4, "client/turn/requested", target={"kind": "new-turn"})])
        self.assertEqual(digest["active_seq"], 4)

    def test_heard_keeps_the_last_twenty_per_sender(self):
        events = [_event(n, "client/turn/requested", senderThreadId="thr_a") for n in range(1, 26)]
        self.assertEqual(
            log_digest({}, events)["heard"]["thr_a"],
            [[n * 1000, [], False] for n in range(6, 26)],
        )

    def test_manual_stop_and_provider_error_orders(self):
        def error(seq):
            return _event(seq, "provider/error")

        self.assertFalse(manually_stopped(log_digest({}, [_stop(1), error(2)])))
        self.assertTrue(manually_stopped(log_digest({}, [error(1), _stop(2)])))
        self.assertFalse(manually_stopped(log_digest({}, [_stop(1), _event(2, "turn/started")])))


class HelperRuleTests(unittest.TestCase):
    def test_failure_attempts_sharing_a_request_get_distinct_keys(self):
        failure = Failure("error", "codex", "req-1", NOW - FAILED, None)
        for with_start in (True, False):
            with self.subTest(with_start=with_start):
                first = log_digest({}, [_event(1, "turn/started", 5), _event(2, "provider/error", 5)])
                key = failed_episode_key(failure, first)
                unrelated = log_digest(first, [_reply(3, "text", 5),
                                               _event(4, "client/turn/requested", 5)])
                self.assertEqual(failed_episode_key(failure, unrelated), key)
                retry = [_event(5, "turn/started", 5)] if with_start else []
                again = log_digest(unrelated, [*retry, _event(6, "provider/error", 5)])
                self.assertNotEqual(failed_episode_key(failure, again), key)

    def test_failed_key_limit_and_usability(self):
        digest = log_digest({}, [_event(1, "provider/error")])
        failure = Failure("error", "codex", "req-1", NOW - FAILED, None)
        key = failed_episode_key(failure, digest)
        self.assertEqual(failed_key(failure, digest, True, NOW), key)
        self.assertIsNone(failed_key(failure, digest, True, NOW - timedelta(seconds=1)))
        self.assertIsNone(failed_key(failure, digest, False, NOW))
        self.assertIsNone(failed_key(None, digest, True, NOW))

    def test_hung_key_limit_and_holds(self):
        digest = log_digest({}, [_event(7, "turn/started", _ms(NOW - HANG))])
        row = {"status": "active", "hasPendingInteraction": False}
        self.assertEqual(hung_key(row, digest, NOW), "seq:7")
        self.assertEqual(hung_key({**row, "status": "starting"}, digest, NOW), "seq:7")
        self.assertIsNone(hung_key(row, digest, NOW - timedelta(seconds=1)))
        self.assertIsNone(hung_key({**row, "status": "idle"}, digest, NOW))
        self.assertIsNone(hung_key({**row, "hasPendingInteraction": True}, digest, NOW))
        self.assertIsNone(hung_key(row, log_digest(digest, [_stop(8)]), NOW))
        self.assertIsNone(hung_key(row, log_digest({}, []), NOW))

    def test_unhandled_items_limit_and_taken_in(self):
        at = _ms(NOW - UNHANDLED)
        report = {"kind": "needs", "working": False, "items": ["1", "2"]}
        times = {"1": at, "2": at + 1}
        self.assertEqual(unhandled_items(report, times, None, NOW), ["1"])
        self.assertEqual(unhandled_items(report, times, at, NOW), ["1"])
        self.assertEqual(unhandled_items(report, times, at + 1, NOW), [])
        self.assertEqual(unhandled_items(report, times, None, NOW - timedelta(seconds=1)), [])
        self.assertEqual(unhandled_items(Report("working", True, ("1",)), times, None, NOW), [])
        self.assertEqual(unhandled_items(None, times, None, NOW), [])

    def test_report_time_of_a_message_sent_mid_turn(self):
        text = _status("needs-owner", "1. question", "1")
        receiving = log_digest({}, [
            _tell(1, text, 5), _tell(2, text, 18), _tell(3, text, 12), _tell(4, text, 25),
        ])
        heard = receiving["heard"]["thr_orch"]
        self.assertEqual(report_at([10, 20, "1"], heard), 12)
        self.assertEqual(report_at([30, 40, "1"], heard), 40)
        self.assertNotIn("question", json.dumps(receiving))

    def test_only_a_status_block_listing_the_item_dates_it(self):
        heard = log_digest({}, [
            _tell(1, "Issue number 29", 11),
            _tell(2, _status("working", "none", "none"), 12),
            _tell(3, _status("working", "none", "2"), 13),
            _tell(4, _status("done", "none", "none"), 14),
            _tell(5, _status("needs-owner", "1. q", "1"), 15),
        ])["heard"]["thr_orch"]
        self.assertEqual(report_at([10, 20, "1"], heard), 15)
        self.assertEqual(report_at([10, 20, "2"], heard), 13)
        self.assertEqual(report_at([10, 20, "3"], heard), 20)
        self.assertEqual(report_at([10, 20, "t9"], heard), 14)

    def test_an_earlier_message_without_the_item_does_not_take_it_in(self):
        def at(minute):
            return _ms(NOW + timedelta(minutes=minute))

        receiving = log_digest({}, [
            _tell(1, _status("working", "none", "none"), at(1)),
            _event(2, "turn/completed", at(3), status="completed"),
        ])
        orchestrator = log_digest({}, [
            _event(1, "turn/started", at(0)),
            _reply(2, _status("needs-owner", "1. question", "1"), at(20)),
            _event(3, "turn/completed", at(20), status="completed"),
        ])
        times = {"1": report_at(orchestrator["spans"]["1"], receiving["heard"]["thr_orch"])}
        self.assertEqual(times, {"1": at(20)})
        self.assertEqual(
            unhandled_items(
                orchestrator["report"], times, receiving["done_at"],
                NOW + timedelta(minutes=120),
            ),
            ["1"],
        )

    def test_stall_key_limit_holds_and_fallback(self):
        since = _ms(NOW - STALL)
        digest = log_digest({}, [_event(3, "turn/completed", since, status="completed")])
        working = Report("working", True, ())
        for report in (None, working, {"kind": "needs", "working": True, "items": ["1"]}):
            self.assertEqual(stall_key(report, digest, False, NOW), "turn:3")
        self.assertIsNone(stall_key(working, digest, False, NOW - timedelta(seconds=1)))
        self.assertIsNone(stall_key(working, digest, True, NOW))
        self.assertIsNone(stall_key(Report("other", False, ()), digest, False, NOW))
        self.assertIsNone(stall_key(working, log_digest(digest, [_stop(4)]), False, NOW))
        unfinished = log_digest({}, [_event(2, "turn/started", since)])
        self.assertEqual(stall_key(None, unfinished, False, NOW), "seq:2")
        self.assertIsNone(stall_key(None, log_digest({}, []), False, NOW))


if __name__ == "__main__":
    unittest.main()
