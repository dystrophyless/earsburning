"""Watchdog support for phone records, with a fake bb and a temporary state folder."""
from __future__ import annotations

from datetime import timedelta
import unittest

from orchestrator import watchdog
from orchestrator.test_watchdog import NOW, Base, account

PHONE_SECTION = '"Phone requests" section of `docs/agents/PROCESS.md`'


class PhoneBase(Base):
    def phone(self, thread: str = "thr_main", **fields) -> str:
        self.bb.add(thread, mode="auto", **fields)
        return watchdog.mark_phone(self.store, "proj_1", thread)

    def limit_codex(self, *, claude_reset=None) -> None:
        self.bb.pool = {"accounts": [
            account("codex", reset=NOW + timedelta(days=2)),
            account("claude", reset=claude_reset),
        ]}
        self.bb.error("thr_main", limit=True)

    def spawns(self) -> list[tuple]:
        return self.bb.did("thread", "spawn")


class RecordTests(PhoneBase):
    def test_mark_is_idempotent(self):
        work = self.phone()
        self.assertEqual(watchdog.mark_phone(self.store, "proj_1", "thr_main"), work)
        self.assertTrue(self.record()["phone"])
        self.assertEqual(watchdog.phone_record(self.store, work)["thread"], "thr_main")
        self.assertEqual(watchdog.phone_owner(self.store, "thr_main"), work)
        self.assertIsNone(watchdog.phone_owner(self.store, "thr_other"))

    def test_mark_reuses_the_record_of_the_chat(self):
        work = self.mark()
        self.assertIsNone(watchdog.phone_record(self.store, work))
        self.assertIsNone(watchdog.phone_owner(self.store, "thr_main"))
        self.assertEqual(watchdog.mark_phone(self.store, "proj_1", "thr_main"), work)
        self.assertEqual(self.record()["issues"], [344])
        self.assertEqual(self.run_cli("mark"), 0)
        self.assertTrue(self.record()["phone"])

    def test_pending_replacement_has_no_owner(self):
        self.phone()
        record = self.record()
        record["pending"] = {"token": "eb-x", "from": "thr_main"}
        self.store.save_record(record)
        self.assertIsNone(watchdog.phone_owner(self.store, "thr_main"))

    def test_done_keeps_a_phone_record(self):
        work = self.phone()
        self.assertEqual(self.run_cli("mark", "--issue", "317"), 0)
        self.assertEqual(self.run_cli("done", "--issue", "317"), 0)
        self.assertEqual(self.record()["issues"], [])
        self.assertEqual(self.run_cli("done"), 0)
        self.assertIn("the bridge closes it", self.output)
        self.assertFalse(self.record()["closed"])
        self.assertEqual(watchdog.phone_owner(self.store, "thr_main"), work)

    def test_closed_record_is_not_restarted(self):
        work = self.phone()
        watchdog.close_phone(self.store, work)
        watchdog.close_phone(self.store, work)
        watchdog.close_phone(self.store, "w-missing")
        self.assertIsNone(watchdog.phone_owner(self.store, "thr_main"))
        self.assertTrue(watchdog.phone_record(self.store, work)["closed"])
        self.limit_codex()
        self.bb.calls.clear()
        self.assertEqual(self.tick(60), [])
        self.assertEqual(self.bb.calls, [])


class HandoverTests(PhoneBase):
    def test_skips_antigravity_and_spawns_in_auto(self):
        work = self.phone()
        self.limit_codex()
        self.tick()
        (call,) = self.spawns()
        self.assertEqual(call[call.index("--provider") + 1], "claude-code")
        self.assertEqual(call[call.index("--permission-mode") + 1], "auto")
        self.assertIn(PHONE_SECTION, self.bb.prompts[0])
        self.assertEqual(watchdog.phone_owner(self.store, "thr_new1"), work)
        self.assertEqual(self.record()["permission"], {"ceiling": "auto", "assigned": "auto"})

    def test_waits_without_a_usable_auto_provider(self):
        self.phone()
        self.limit_codex(claude_reset=NOW + timedelta(days=1))
        self.tick()
        self.tick(1)
        self.assertEqual(self.spawns(), [])
        self.assertEqual(self.bb.did("thread", "stop"), [])
        self.assertEqual(len(self.bb.notifications), 1)
        # Antigravity still works for other records, so this is no global outage.
        self.assertFalse(self.store.load_providers()["outage_notified"])
        self.bb.pool = {"accounts": [account("codex"), account("claude")]}
        self.tick(60 * 25)
        self.assertEqual(len(self.spawns()) + len(self.bb.did("thread", "retry")), 1)

    def test_failed_provider_list_changes_nothing(self):
        self.phone()
        self.limit_codex()
        self.bb.fail = {("provider", "list")}
        with self.assertRaises(watchdog.TickError):
            self.tick()
        self.assertEqual(self.spawns(), [])
        self.assertIsNone(self.record()["pending"])

    def test_other_records_get_no_phone_instruction(self):
        self.mark()
        self.limit_codex()
        self.tick()
        self.assertNotIn(PHONE_SECTION, self.bb.prompts[0])


if __name__ == "__main__":
    unittest.main()
