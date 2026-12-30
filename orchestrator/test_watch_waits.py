"""`watch wait`, `watch verify` and the helper pass inside `tick`."""
from __future__ import annotations

from datetime import timedelta
import json
import unittest
from unittest import mock

from orchestrator import watchdog
from orchestrator.test_watch_helpers import HelperBase, status
from orchestrator.test_watchdog import NOW, SECRETS, account


class CliBase(HelperBase):
    def setUp(self):
        super().setUp()
        # `Base` patched the CLI with its plain fake; commands must use this one.
        patcher = mock.patch.object(watchdog, "_default_bb", self.bb)
        patcher.start()
        self.addCleanup(patcher.stop)

    def held(self, work: str = "w-2", issue: int = 5) -> dict:
        record = watchdog._new_record(
            work=work, project="proj_1", thread="thr_other", issues=[issue]
        )
        self.store.save_record(record)
        self.bb.add("thr_other")
        return record

    def main_record(self) -> dict:
        return next(r for r in self.store.load_records() if r["work"] == "w-1")

    def cli(self, *argv: str, thread: str = "thr_main", minutes: float = 0) -> int:
        self.now = NOW + timedelta(minutes=minutes)
        return self.run_cli(*argv, thread=thread)

    def providers_wait(self, key: str, thread: str = "thr_main", providers="codex") -> int:
        return self.cli("wait", "--providers", providers, "--role", "dev", "--for", key,
                        thread=thread)

    def clear(self, key: str, thread: str = "thr_main") -> int:
        return self.cli("wait", "--clear", "--role", "dev", "--for", key, thread=thread)


class IssueWaitTests(CliBase):
    def test_held_then_released_after_a_handover(self):
        other = self.held()
        self.assertEqual(self.cli("wait", "--issue", "5"), 0)
        self.assertEqual(self.output.strip(), "waiting for #5")
        self.cli("wait", "--issue", "5")
        self.assertEqual(len(self.main_record()["waits"]), 1)
        self.assertEqual(self.tick(1), [])
        self.assert_told(0)

        self.bb.error("thr_main")
        self.tick(2)
        new = self.main_record()["thread"]
        self.assertNotEqual(new, "thr_main")
        self.assertEqual(len(self.main_record()["waits"]), 1)

        other["closed"] = True
        self.store.save_record(other)
        self.bb.threads[new]["status"] = "idle"
        self.tick(3)
        self.assert_told(1, new, "- wait-finished: #5 [wd-")
        self.assertEqual(self.main_record()["waits"], [])

    def test_handover_deleting_a_queued_wake_up_delivers_it_to_the_replacement(self):
        other = self.held()
        self.cli("wait", "--issue", "5")
        other["closed"] = True
        self.store.save_record(other)
        self.bb.tell_mode = "queued"
        self.tick(1)
        self.assert_told(1, "thr_main")

        self.bb.tell_mode = "sent"
        self.bb.error("thr_main")
        self.tick(2)
        new = self.main_record()["thread"]
        self.assertEqual(len(self.bb.did("thread", "queue", "delete", "thr_main")), 1)
        self.bb.threads[new]["status"] = "idle"
        self.tick(3)
        self.assert_told(2, new, "- wait-finished: #5")
        self.assertEqual(self.main_record()["waits"], [])

    def test_not_held_and_refusals(self):
        self.assertEqual(self.cli("wait", "--issue", "5"), 0)
        self.assertEqual(self.output.strip(), "#5 is not held; check it now")
        self.assertEqual(self.main_record()["waits"], [])
        self.held()
        self.bb.add("thr_loose")
        self.assertEqual(self.cli("wait", "--issue", "5", thread="thr_loose"), 5)
        self.assertEqual(self.cli("wait", "--issue", "29"), 5)
        record = self.main_record()
        record["pending"] = {"token": "eb-w-1-x", "from": "thr_main"}
        self.store.save_record(record)
        self.assertEqual(self.cli("wait", "--issue", "5"), 5)
        self.assertEqual(self.main_record()["waits"], [])


class ProviderWaitTests(CliBase):
    def setUp(self):
        super().setUp()
        self.orch()
        self.bb.turn("thr_orch", status("waiting:provider"))

    def test_two_cards_stay_distinct_and_a_cleared_one_is_silent(self):
        self.bb.pool = {"accounts": []}
        self.assertEqual(self.providers_wait("card-a", "thr_orch"), 0)
        self.assertEqual(
            self.output.strip(), "waiting for providers: codex (role dev, for card-a)"
        )
        self.providers_wait("card-b", "thr_orch")
        self.providers_wait("card-b", "thr_orch")
        waits = self.main_record()["waits"]
        self.assertEqual([(w["thread"], w["key"]) for w in waits],
                         [("thr_orch", "card-a"), ("thr_orch", "card-b")])
        self.assertEqual(len({w["id"] for w in waits}), 2)

        self.assertEqual(self.clear("card-a", "thr_orch"), 0)
        self.assertEqual(self.output.strip(), "cleared wait for dev (card-a)")
        self.clear("card-a", "thr_orch")
        self.assertEqual(self.output.strip(), "no matching wait")
        self.bb.pool = {"accounts": [account("codex")]}
        self.tick(1)
        self.assert_told(1, "thr_orch", "(role dev, for card-b)")
        self.assertNotIn("card-a", self.message())

    def test_both_cards_get_their_own_token(self):
        self.bb.pool = {"accounts": []}
        self.providers_wait("card-a", "thr_orch")
        self.providers_wait("card-b", "thr_orch")
        self.bb.pool = {"accounts": [account("codex")]}
        self.tick(1)
        tokens = {line.split()[-1] for line in self.message().splitlines()
                  if "providers-back" in line}
        self.assertEqual(len(tokens), 2)

    def test_a_provider_that_looks_usable_is_not_reported_for_thirty_minutes(self):
        self.providers_wait("card-a")
        self.assertEqual(self.main_record()["waits"][0]["thread"], "")
        self.tick(29)
        self.assert_told(0)
        self.tick(30)
        self.assert_told(1, "thr_main", "- providers-back: thr_main (role dev, for card-a)")

    def test_callers_and_arguments_are_checked(self):
        self.bb.add("thr_plain", parentThreadId="thr_main", title="dev")
        self.bb.add("thr_loose", title="feature: sample")
        for thread in ("thr_plain", "thr_loose"):
            self.assertEqual(self.providers_wait("card-a", thread), 5)
            self.assertEqual(self.clear("card-a", thread), 5)
        for argv in (
            ("--issue", "5", "--clear"),
            ("--providers", "codex", "--role", "dev"),
            ("--providers", "codex", "--clear", "--role", "dev", "--for", "a"),
            ("--providers", "nobody", "--role", "dev", "--for", "a"),
            ("--providers", "codex", "--role", "Dev", "--for", "a"),
            ("--providers", "codex", "--role", "dev", "--for", "two words"),
            ("--providers", "codex", "--role", "dev", "--for", "a" * 65),
            ("--clear", "--role", "dev", "--for", SECRETS[0]),
            ("--role", "dev", "--for", "a"),
            (),
        ):
            self.assertEqual(self.cli("wait", *argv), 1, argv)
        self.assertEqual(self.main_record()["waits"], [])


class TickAndVerifyTests(CliBase):
    def test_healthy_tick_over_a_full_page_says_nothing(self):
        for number in range(watchdog.PAGE_SIZE - len(self.bb.threads)):
            self.bb.add(f"thr_x{number}")
        self.assertEqual(len(self.bb.threads), 200)
        self.assertEqual(self.tick(), [])
        self.assert_told(0)
        offsets = [c[c.index("--offset") + 1] for c in self.bb.did("thread", "list")]
        self.assertEqual(offsets, ["0", "200"])

    def test_treat_as_failed_skips_the_pass_and_its_failure_is_reported(self):
        self.tick(only="w-1", treat_as_failed=True)
        self.assertEqual(self.bb.did("thread", "list", "--project"), [])
        self.bb.fail = {("thread", "list")}
        with self.assertRaises(watchdog.TickError) as caught:
            self.tick(1)
        self.assertIn("proj_1", str(caught.exception))

    def test_verify_before_and_after_progress_writes_nothing(self):
        self.orch()
        self.role()
        self.busy()
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.assertEqual(self.cli("verify", "thr_role", thread="thr_orch", minutes=31), 0)
        self.assertEqual(self.output.strip(), "hung thr_role")
        self.bb.event("thr_role", "item/completed", 32, item={"type": "toolCall"})
        self.assertEqual(self.cli("verify", "thr_role", thread="thr_orch", minutes=33), 5)
        self.assertEqual(self.output.strip(), "not hung: recent progress")
        self.assertEqual(self.cli("verify", "thr_role", minutes=90), 5)
        self.assertEqual(self.output.strip(), "not hung: not yours")
        self.assertEqual(
            before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        )

    def test_planted_secrets_reach_no_message_output_or_state(self):
        self.orch()
        self.role()
        self.busy()
        self.bb.event("thr_role", "item/completed", 0,
                      item={"type": "agentMessage", "text": SECRETS[2]})
        lines = self.tick(30)
        self.cli("verify", "thr_role", thread="thr_orch", minutes=31)
        state = "".join(
            json.dumps(json.loads(p.read_text(encoding="utf8")))
            for p in self.root.rglob("*.json")
        )
        everything = "\n".join([*lines, self.output, self.message(), state])
        for secret in SECRETS:
            self.assertNotIn(secret, everything)


if __name__ == "__main__":
    unittest.main()
