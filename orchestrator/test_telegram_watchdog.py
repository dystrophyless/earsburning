"""Tests for auto-only receiving/feature chats, exit 6, and outage wait flags."""
from __future__ import annotations

from datetime import timedelta
import json
import unittest

from orchestrator import watchdog
from orchestrator.test_watchdog import NOW, Base, account, ms

UNSAFE_CASES = (
    ("full", {"providerId": "codex", "mode": "full"}, "auto"),
    ("accept-edits", {"providerId": "codex", "mode": "accept-edits"}, "auto"),
    ("null-mode", {"providerId": "codex", "mode": None}, "auto"),
    ("antigravity-full", {"providerId": "acp-antigravity", "mode": "full"}, "model"),
    ("antigravity-auto", {"providerId": "acp-antigravity", "mode": "auto"}, "model"),
    ("antigravity-accept", {"providerId": "acp-antigravity", "mode": "accept-edits"}, "model"),
    ("antigravity-null", {"providerId": "acp-antigravity", "mode": None}, "model"),
)


class UnsafeChatTests(Base):
    def test_safe_providers_in_auto_pass(self):
        for provider in ("codex", "claude-code"):
            with self.subTest(provider=provider):
                tid = f"thr_{provider}"
                self.bb.add(tid, providerId=provider, mode="auto")
                self.assertIsNone(watchdog.unsafe_chat(self.bb, tid))

    def test_unsafe_cases_return_actionable_text(self):
        for name, fields, keyword in UNSAFE_CASES:
            with self.subTest(name=name):
                tid = f"thr_{name}"
                self.bb.add(tid, **fields)
                reason = watchdog.unsafe_chat(self.bb, tid)
                self.assertIsInstance(reason, str)
                self.assertIn(keyword, reason.lower())

    def test_provider_list_failure_raises_instead_of_safe(self):
        self.bb.add("thr_main", providerId="codex", mode="auto")
        self.bb.fail = {("provider", "list")}
        with self.assertRaises(RuntimeError):
            watchdog.unsafe_chat(self.bb, "thr_main")
        self.assertEqual(self.run_cli("mark"), 1)
        self.assertEqual(self.run_cli("check"), 1)

    def test_empty_provider_list_raises_instead_of_safe(self):
        self.bb.add("thr_main", providerId="codex", mode="auto")
        real = self.bb.__call__

        def empty(*args, **kwargs):
            return [] if args[:2] == ("provider", "list") else real(*args, **kwargs)

        with self.assertRaises(RuntimeError):
            watchdog.unsafe_chat(empty, "thr_main")

    def test_missing_permission_modes_field_is_unsafe(self):
        self.bb.add("thr_main", providerId="mystery", mode="auto")
        reason = watchdog.unsafe_chat(self.bb, "thr_main")
        self.assertIsInstance(reason, str)
        self.assertIn("model", reason.lower())

    def test_mark_refuses_every_unsafe_case_with_exit_6(self):
        for name, fields, keyword in UNSAFE_CASES:
            with self.subTest(name=name):
                tid = f"thr_{name}"
                self.bb.add(tid, **fields)
                self.assertEqual(self.run_cli("mark", "--issue", "385", thread=tid), 6)
                self.assertIn(keyword, self.output.lower())
        self.assertEqual(self.store.load_records(), [])

    def test_check_refuses_unsafe_when_it_would_return_4_or_0(self):
        # No records yet -> would return 4
        for name, fields, keyword in UNSAFE_CASES:
            with self.subTest(path="no-records", name=name):
                tid = f"thr_n_{name}"
                self.bb.add(tid, **fields)
                self.assertEqual(self.run_cli("check", thread=tid), 6)
                self.assertIn(keyword, self.output.lower())

        # Marked chat -> would return 0
        self.mark("thr_marked", issue=385)
        for name, fields, keyword in UNSAFE_CASES:
            with self.subTest(path="marked", name=name):
                self.bb.threads["thr_marked"].update(fields)
                self.assertEqual(self.run_cli("check", thread="thr_marked"), 6)
                self.assertIn(keyword, self.output.lower())
        self.bb.threads["thr_marked"].update(providerId="codex", mode="auto")

        # Unmarked chat with existing record -> would return 4
        for name, fields, keyword in UNSAFE_CASES:
            with self.subTest(path="unmarked", name=name):
                tid = f"thr_u_{name}"
                self.bb.add(tid, **fields)
                self.assertEqual(self.run_cli("check", thread=tid), 6)
                self.assertIn(keyword, self.output.lower())

        # Feature orchestrator (has parent) -> would return 4 when safe, 6 when unsafe
        self.bb.add("thr_feat", parentThreadId="thr_marked", providerId="acp-antigravity",
                    mode="full")
        self.assertEqual(self.run_cli("check", thread="thr_feat"), 6)
        self.bb.threads["thr_feat"].update(providerId="codex", mode="auto")
        self.assertEqual(self.run_cli("check", thread="thr_feat"), 4)

    def test_check_refuses_unsafe_pending_token_match_with_exit_6(self):
        work = self.mark("thr_old", issue=385)
        record = self.record()
        token = f"eb-{work}-deadbeef"
        record["pending"] = {
            "token": token, "from": "thr_old", "at": watchdog._iso(NOW),
            "reason": "error", "provider": "codex", "tried": ["codex"],
        }
        self.store.save_record(record)
        self.bb.add("thr_new", title=f"#385 orchestrator [{token}]", providerId="codex",
                    mode="full")
        self.assertEqual(self.run_cli("check", thread="thr_new"), 6)
        self.bb.threads["thr_new"].update(mode="auto")
        self.assertEqual(self.run_cli("check", thread="thr_new"), 0)

    def test_check_keeps_exit_3_even_for_unsafe_chats(self):
        work = self.mark("thr_old", issue=385)
        record = self.record()
        token = f"eb-{work}-cafebabe"
        # Old chat with pending replacement -> exit 3
        record["pending"] = {
            "token": token, "from": "thr_old", "at": watchdog._iso(NOW),
            "reason": "error", "provider": "codex", "tried": ["codex"],
        }
        self.store.save_record(record)
        self.bb.threads["thr_old"].update(providerId="acp-antigravity", mode="full")
        self.assertEqual(self.run_cli("check", thread="thr_old"), 3)

        # Superseded chat -> exit 3
        record["superseded"] = [{"thread": "thr_old", "at": watchdog._iso(NOW)}]
        record["thread"] = "thr_cur"
        record["pending"] = None
        self.store.save_record(record)
        self.bb.add("thr_cur", providerId="claude-code", mode="auto")
        self.assertEqual(self.run_cli("check", thread="thr_old"), 3)

        # Late duplicate start -> exit 3
        self.bb.add("thr_dup", title=f"#385 orchestrator [eb-{work}-11112222]",
                    providerId="acp-antigravity", mode="full")
        self.assertEqual(self.run_cli("check", thread="thr_dup"), 3)


class AutoReplacementAndOutageTests(Base):
    def spawns(self) -> list[tuple]:
        return self.bb.did("thread", "spawn")

    def test_replacements_always_use_auto_provider_and_auto_mode(self):
        self.mark("thr_main", issue=385, providerId="codex", mode="auto")
        self.bb.error("thr_main", key="req1")
        self.tick(0)
        self.bb.error("thr_new1", key="req2")
        self.tick(1)
        modes = [
            (c[c.index("--provider") + 1], c[c.index("--permission-mode") + 1])
            for c in self.spawns()
        ]
        self.assertEqual(modes, [("claude-code", "auto"), ("codex", "auto")])
        for prompt in self.bb.prompts:
            self.assertNotIn("phone request", prompt.lower())

    def test_waits_without_flapping_outage_when_only_gemini_is_usable(self):
        self.mark("thr_main", issue=385, providerId="codex", mode="auto")
        self.bb.pool = {"accounts": [
            account("codex", reset=NOW + timedelta(days=2)),
            account("claude", reset=NOW + timedelta(days=1)),
        ]}
        self.bb.error("thr_main", limit=True)
        first = self.tick(0)
        second = self.tick(1)
        self.assertEqual(len(first), 1)
        self.assertEqual(second, [])
        self.assertEqual(self.spawns(), [])
        self.assertEqual(self.bb.did("thread", "stop"), [])
        self.assertFalse(self.store.load_providers()["outage_notified"])
        # Running `watch outage` must keep it False too (no flapping).
        self.assertEqual(self.run_cli("outage"), 0)
        self.assertIn("acp-antigravity", self.output)
        self.assertFalse(self.store.load_providers()["outage_notified"])

    def test_pool_failure_does_not_spawn_gemini(self):
        self.mark("thr_main", issue=385, providerId="codex", mode="auto")
        self.bb.error("thr_main")
        self.bb.fail = {("pool", "status")}
        with self.assertRaises(watchdog.TickError):
            self.tick()
        self.assertEqual(self.spawns(), [])
        self.assertFalse(self.store.load_providers()["outage_notified"])

    def test_failed_provider_list_during_handover_changes_nothing(self):
        self.mark("thr_main", issue=385, providerId="codex", mode="auto")
        self.bb.error("thr_main")
        self.bb.fail = {("provider", "list")}
        with self.assertRaises(watchdog.TickError):
            self.tick()
        self.assertEqual(self.spawns(), [])
        self.assertIsNone(self.record()["pending"])

    def test_outage_is_flagged_when_all_three_providers_are_unavailable(self):
        self.mark("thr_main", issue=385, providerId="codex", mode="auto")
        self.bb.pool = {"accounts": [
            account("codex", reset=NOW + timedelta(days=2)),
            account("claude", reset=NOW + timedelta(days=1)),
        ]}
        self.store.save_providers({
            **self.store.load_providers(),
            "gemini_until": watchdog._iso(NOW + timedelta(hours=3)),
        })
        self.bb.error("thr_main", limit=True)
        self.assertEqual(len(self.tick(0)), 1)
        self.assertTrue(self.store.load_providers()["outage_notified"])

    def test_old_phone_and_permission_fields_are_ignored_and_done_closes(self):
        work = self.mark("thr_main", issue=385)
        record = self.record()
        record["phone"] = True
        record["permission"] = {"ceiling": "full", "assigned": "full"}
        self.store.save_record(record)
        self.assertEqual(self.run_cli("done"), 0)
        self.assertTrue(self.record()["closed"])
        self.assertEqual(self.record()["work"], work)

    def test_removed_phone_and_permission_helpers_are_absent(self):
        for name in (
            "mark_phone", "phone_record", "phone_owner", "close_phone",
            "_permission", "_wanted_mode", "PERMISSION_MODES",
        ):
            self.assertFalse(hasattr(watchdog, name), f"watchdog.{name} should be removed")

    def test_gemini_role_limit_detection_still_works(self):
        self.bb.add("thr_role", parentThreadId="thr_main", providerId="acp-antigravity")
        self.bb.logs["thr_role"] = [
            {"seq": 1, "type": "item/completed", "createdAt": ms(NOW),
             "data": {"item": {"type": "agentMessage", "text": "⚠ Quota reached."}}},
            {"seq": 2, "type": "turn/completed", "createdAt": ms(NOW),
             "data": {"status": "completed"}},
        ]
        self.assertEqual(self.run_cli("diagnose", "thr_role"), 0)
        data = json.loads(self.output)
        expected = watchdog._iso(NOW + timedelta(minutes=30))
        self.assertEqual(data["providers"]["acp-antigravity"], expected)
        self.assertEqual(self.store.load_providers()["gemini_until"], expected)


if __name__ == "__main__":
    unittest.main()
