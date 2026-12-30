"""Helper pass tests and the shared helper-watch harness."""
from __future__ import annotations

import contextlib
from datetime import timedelta
import json
import os
from pathlib import Path
import unittest

from orchestrator import watch_helpers, watchdog
from orchestrator.test_watchdog import NOW, SECRETS, Base, FakeBB, account, ms

FIXTURES = Path(__file__).resolve().parents[1] / "docs/specs/features/issue-29/fixtures"
IDLE_ACTIVITY = {
    "activeBackgroundAgentCount": 0, "activeBackgroundCommandCount": 0,
    "activePlanModeCount": 0, "activeWorkflowCount": 0,
}


def fixture(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf8"))


def status(state: str, items: str = "none", owner: str = "none") -> str:
    return (
        f"STATUS sample issue=12 state={state}\nOwner: {owner}\nItems: {items}\n"
        f"Coordination: none\nNext: {SECRETS[2]}"
    )


class HelperBB(FakeBB):
    """FakeBB plus incremental logs, interactions and configurable `thread tell`."""

    def __init__(self):
        super().__init__()
        self.interactions: dict[str, list] = {}
        self.tell_mode = "sent"
        self.told: list[tuple[str, str]] = []

    def add(self, thread_id: str, **fields) -> dict:
        fields.setdefault("hasPendingInteraction", False)
        fields.setdefault("activity", dict(IDLE_ACTIVITY))
        return super().add(thread_id, **fields)

    def event(self, thread_id: str, kind: str, minutes: float = 0, **data) -> None:
        log = self.logs.setdefault(thread_id, [])
        log.append(
            {"seq": log[-1]["seq"] + 1 if log else 1, "type": kind,
             "createdAt": ms(NOW + timedelta(minutes=minutes)), "data": data}
        )

    def turn(self, thread_id: str, text: str, start: float = 0, end: float | None = None):
        self.event(thread_id, "turn/started", start)
        self.event(thread_id, "item/completed", start,
                   item={"type": "agentMessage", "text": text})
        self.event(thread_id, "turn/completed", start if end is None else end,
                   status="completed")

    def received(self, thread_id: str, text: str, minutes: float = 0, sender=None) -> None:
        self.event(thread_id, "client/turn/requested", minutes, senderThreadId=sender,
                   target={"kind": "new-turn"}, input=[{"type": "text", "text": text}])

    def queued(
        self, thread_id: str, text: str, state: str = "waiting", retry_of: str = "creq_1"
    ) -> None:
        rows = self.queue.setdefault(thread_id, [])
        row = dict(fixture("queue-list.json")[1])
        row.update(id=f"qmsg_{len(rows)}", state=state, waitingOn={"kind": "time"},
                   content=[{"type": "text", "text": text}],
                   payload={**row["payload"], "retryOfTurnRequestId": retry_of})
        rows.append(row)

    def __call__(self, *args: str, prompt: str | None = None, timeout: int = 30):
        if args[:2] == ("thread", "log"):
            events = super().__call__(*args, prompt=prompt, timeout=timeout)
            after = int(args[args.index("--after-seq") + 1]) if "--after-seq" in args else 0
            if not isinstance(events, list):
                return events
            return [e for e in events if e["seq"] > after]
        if args[:3] == ("thread", "interactions", "list"):
            self.calls.append(args)
            return self.interactions.get(args[3], [])
        if args[:2] != ("thread", "tell"):
            return super().__call__(*args, prompt=prompt, timeout=timeout)
        self.calls.append(args)
        target, mode = args[2], self.tell_mode
        if mode == "reject":
            raise RuntimeError("bb thread tell failed")
        self.told.append((target, prompt))
        if mode in ("sent", "raise-after-log"):
            self.received(target, prompt, 40)
        if mode in ("queued", "raise-after-queue"):
            self.queued(target, prompt)
        if mode == "sent-unlogged":
            mode = "sent"
        if mode.startswith("raise"):
            raise RuntimeError("bb thread tell failed")
        return {
            "sent": {"delivery": "sent", "messageSequence": 7},
            "queued": {"delivery": "queued", "queuedMessage": {"id": "qmsg_0"}},
            "null": {"delivery": "sent", "messageSequence": None},
            "weird": [],
        }[mode]


class HelperBase(Base):
    """A receiving chat `thr_main`; `orch` and `role` add helpers on demand."""

    def setUp(self):
        super().setUp()
        self.bb = HelperBB()
        self.work = ""
        self.errors: list[str] = []
        self.mark_main()

    def mark_main(self) -> None:
        self.bb.add("thr_main")
        record = watchdog._new_record(
            work="w-1", project="proj_1", thread="thr_main", issues=[29]
        )
        self.store.save_record(record)
        self.work = "w-1"

    def orch(self, thread_id: str = "thr_orch", **fields) -> str:
        fields = {"title": "#12 feature: sample", "parentThreadId": "thr_main", **fields}
        self.bb.add(thread_id, **fields)
        return thread_id

    def role(self, thread_id: str = "thr_role", parent: str = "thr_orch", **fields) -> str:
        fields = {"status": "active", "parentThreadId": parent, "title": "dev", **fields}
        self.bb.add(thread_id, **fields)
        return thread_id

    def busy(self, thread_id: str = "thr_role", minutes: float = 0) -> None:
        self.bb.event(thread_id, "turn/started", minutes)

    def fail_role(self, thread_id: str = "thr_role", minutes: float = 0) -> None:
        self.bb.threads[thread_id].update(
            status="error", failedTurn={"turnRequestId": "creq_1", "retryQueued": False}
        )
        self.bb.event(thread_id, "provider/error", minutes, errorInfo={"category": "other"})

    def add_wait(self, **wait) -> None:
        record = next(r for r in self.store.load_records() if r["work"] == self.work)
        record["waits"] = [*record.get("waits", []), wait]
        self.store.save_record(record)

    def provider_wait(self, wait_id="p1", thread="", key="card-a", providers=("codex",)):
        self.add_wait(id=wait_id, kind="providers", thread=thread, role="dev", key=key,
                      providers=list(providers), not_before=watchdog._iso(NOW))

    def helpers(self, minutes: float = 0, *, only=None, dry_run=False) -> list[str]:
        self.now = NOW + timedelta(minutes=minutes)
        # Like `tick`, a dry run takes no lock.
        with contextlib.nullcontext() if dry_run else self.store.lock(self.now):
            run = watchdog._Run(self.bb, self.store, self.now, dry_run)
            watch_helpers.run_helpers(run, self.store.load_records(), only=only)
        self.errors = run.errors
        return run.lines

    def message(self) -> str:
        return self.bb.told[-1][1]

    def assert_told(self, count: int, target: str | None = None, *parts: str) -> None:
        self.assertEqual(len(self.bb.told), count, self.bb.told)
        if target:
            self.assertEqual(self.bb.told[-1][0], target)
        for part in parts:
            self.assertIn(part, self.message())

    def verify(self, thread="thr_role", caller="thr_orch", minutes=31):
        return watch_helpers.verify_hung(
            self.bb, caller, "proj_1", thread, NOW + timedelta(minutes=minutes)
        )


class HungTests(HelperBase):
    def setUp(self):
        super().setUp()
        self.orch()
        self.role()
        self.busy()

    def test_wakes_parent_once_per_hang(self):
        self.assertEqual(self.helpers(29), [])
        self.assert_told(0)
        self.assertEqual(self.helpers(30), ["w-1: woke thr_orch (hung)"])
        self.assert_told(1, "thr_orch", "- hung: thr_role [wd-", "not a message from the owner")
        self.helpers(90)
        self.assert_told(1)
        self.bb.event("thr_role", "item/completed", 91, item={"type": "toolCall"})
        self.helpers(100)
        self.assert_told(1)
        self.helpers(121)
        self.assert_told(2, "thr_orch")

    def test_reads_only_what_is_new_and_stays_silent_when_healthy(self):
        self.assertEqual(self.helpers(1), [])
        self.helpers(2)
        self.assertIn("--after-seq", self.bb.did("thread", "log", "thr_role")[-1])
        self.assertEqual(self.bb.did("thread", "queue"), [])
        self.assertEqual(self.errors, [])

    def test_message_holds_no_log_or_title_text_and_state_neither(self):
        self.bb.event("thr_role", "item/completed", 0,
                      item={"type": "agentMessage", "text": SECRETS[2]})
        self.helpers(30)
        state = (self.root / "helpers.json").read_text(encoding="utf8")
        for secret in SECRETS:
            self.assertNotIn(secret, self.message() + state)

    def test_dry_run_writes_and_sends_nothing(self):
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        lines = self.helpers(30, dry_run=True)
        self.assertEqual(lines, ["w-1: would wake thr_orch (hung)"])
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*")
                                  if p.is_file()})
        self.assert_told(0)

    def test_excluded_threads(self):
        cases = [
            lambda: self.bb.threads["thr_role"].update(archivedAt=ms(NOW)),
            lambda: self.bb.threads["thr_role"].update(deletedAt=ms(NOW)),
            lambda: self.bb.threads["thr_role"].update(hasPendingInteraction=True),
            lambda: self.bb.event("thr_role", "system/thread/interrupted", 0,
                                  reason="manual-stop"),
            lambda: self.bb.threads["thr_role"].update(parentThreadId="thr_stranger"),
        ]
        for change in cases:
            self.setUp()
            change()
            self.helpers(60)
            self.assert_told(0)
        for field, value in (("closed", True), ("stopped", True),
                             ("pending", {"token": "x", "from": "thr_main"}),
                             ("superseded", [{"thread": "thr_role"}])):
            self.setUp()
            record = self.record()
            record[field] = value
            self.store.save_record(record)
            self.helpers(60)
            self.assert_told(0)

    def test_only_limits_the_work(self):
        self.helpers(60, only="w-other")
        self.assertEqual(self.bb.calls, [])

    def test_an_unreadable_helper_does_not_hide_the_others(self):
        self.role("thr_two")
        self.busy("thr_two")
        self.bb.logs["thr_role"] = None
        self.helpers(30)
        self.assert_told(1, "thr_orch", "thr_two")
        self.assertIn("thr_role", self.errors[0])

    def test_verify_hung(self):
        self.assertIsNone(self.verify())
        self.assertEqual(self.verify(minutes=29), "recent progress")
        self.assertEqual(self.verify(caller="thr_main"), "not yours")
        self.bb.interactions["thr_role"] = [{"status": "pending"}]
        self.assertEqual(self.verify(), "waiting for the owner")
        self.bb.interactions["thr_role"] = [{"status": "resolved"}]
        self.bb.event("thr_role", "system/thread/interrupted", 0, reason="manual-stop")
        self.assertEqual(self.verify(), "stopped")
        self.bb.threads["thr_role"]["status"] = "idle"
        self.assertEqual(self.verify(), "not in a turn")
        self.bb.threads["thr_role"]["archivedAt"] = ms(NOW)
        self.assertEqual(self.verify(), "archived")


class FailedTests(HelperBase):
    def setUp(self):
        super().setUp()
        self.orch(status="active")
        self.busy("thr_orch", 1000)
        self.role()
        self.busy()
        self.fail_role()
        self.bb.threads["thr_orch"]["status"] = "idle"
        self.bb.logs["thr_orch"] = []

    def test_after_fifteen_minutes_with_a_usable_provider(self):
        self.helpers(14)
        self.assert_told(0)
        self.bb.pool = {"accounts": [account("codex", spent=True)]}
        self.helpers(15)
        self.assert_told(1, "thr_orch", "- failed: thr_role")  # Gemini is usable

    def test_failed_orchestrator_needs_a_provider_with_automatic_review(self):
        self.bb.threads["thr_role"]["archivedAt"] = ms(NOW)
        self.fail_role("thr_orch")
        self.bb.pool = {"accounts": []}  # only Gemini, which cannot run an orchestrator
        self.helpers(20)
        self.assert_told(0)
        self.bb.pool = {"accounts": [account("codex")]}
        self.helpers(21)
        self.assert_told(1, "thr_main", "- failed: thr_orch")

    def test_no_usable_provider_waits(self):
        providers = self.store.load_providers()
        providers.update(gemini_until=watchdog._iso(NOW + timedelta(hours=2)))
        self.store.save_providers(providers)
        self.bb.pool = {"accounts": []}
        self.helpers(20)
        self.assert_told(0)
        self.bb.pool = {"accounts": [account("codex")]}
        self.helpers(21)
        self.assert_told(1)

    def test_manual_stop_before_and_after_an_error(self):
        self.bb.event("thr_role", "system/thread/interrupted", 1, reason="manual-stop")
        self.helpers(30)
        self.assert_told(0)
        self.bb.event("thr_role", "provider/error", 2, errorInfo={})
        self.helpers(30)
        self.assert_told(1, "thr_orch", "- failed: thr_role")

    def test_retry_that_fails_again_is_a_new_episode(self):
        self.helpers(15)
        self.helpers(16)
        self.assert_told(1)
        self.busy("thr_role", 0)
        self.bb.event("thr_role", "provider/error", 0, errorInfo={})  # same timestamps
        self.helpers(17)
        self.assert_told(2)

    def test_exhausted_retry_with_an_unchanged_log_wakes_again_once(self):
        self.bb.queued("thr_role", "Please continue.", "scheduled")
        self.helpers(15)
        self.assert_told(1)
        log = list(self.bb.logs["thr_role"])
        self.bb.queue["thr_role"][0]["state"] = "failed_exhausted"
        self.helpers(20)
        self.helpers(25)
        self.assert_told(2, "thr_orch", "- failed: thr_role")
        self.assertEqual(self.bb.logs["thr_role"], log)
        self.bb.queue["thr_role"] = []
        self.helpers(30)
        self.assert_told(2)

    def test_each_exhausted_retry_of_one_failure_wakes_once(self):
        self.bb.queued("thr_role", "old", "failed_exhausted", retry_of="creq_old")
        self.helpers(15)
        self.helpers(16)
        self.assert_told(1)
        for told, minutes in ((2, 20), (3, 25)):
            self.bb.queued("thr_role", "Please continue.", "failed_exhausted")
            self.helpers(minutes)
            self.helpers(minutes + 1)
            self.assert_told(told, "thr_orch", "- failed: thr_role")
            self.assertEqual(self.message().count("[wd-"), 1)
        self.assertEqual(len(self.bb.queue["thr_role"]), 3)

    def test_idle_gemini_quota_warning(self):
        self.bb.threads["thr_role"].update(
            status="idle", providerId="acp-antigravity", failedTurn=None
        )
        self.bb.logs["thr_role"] = []
        self.bb.turn("thr_role", "⚠ Quota reached. Resets in 1m.")
        self.helpers(16)
        self.assert_told(1, "thr_orch", "- failed: thr_role")
        self.assertIsNotNone(self.store.load_providers()["gemini_until"])

    def test_each_terminal_gemini_tell_wakes_once_without_log_progress(self):
        self.bb.threads["thr_role"].update(
            status="idle", providerId="acp-antigravity", failedTurn=None
        )
        self.bb.logs["thr_role"] = []
        self.bb.turn("thr_role", "⚠ Quota reached. Resets in 1m.")
        log = list(self.bb.logs["thr_role"])
        self.helpers(16)
        self.assert_told(1, "thr_orch", "- failed: thr_role")

        for count, minutes in ((2, 20), (3, 25)):
            self.bb.queued("thr_role", "Please continue.", "scheduled")
            row = self.bb.queue["thr_role"][-1]
            row.pop("payload")
            row["sendAt"] = ms(NOW + timedelta(minutes=minutes + 1))
            self.helpers(minutes)
            self.assert_told(count - 1)
            if count == 2:
                row["state"] = "failed_exhausted"
            else:
                row["waitingOn"] = {"kind": "superseded"}
            self.helpers(minutes + 1)
            self.helpers(minutes + 2)
            self.assert_told(count, "thr_orch", "- failed: thr_role")
            self.assertEqual(self.message().count("[wd-"), 1)
        self.assertEqual(self.bb.logs["thr_role"], log)
        self.assertEqual(len(self.bb.queue["thr_role"]), 2)
        self.assertEqual(self.bb.did("thread", "queue", "delete"), [])

    def test_terminal_rows_older_than_the_failure_do_not_wake_again(self):
        self.helpers(15)
        self.assert_told(1, "thr_orch", "- failed: thr_role")
        earlier = ms(NOW - timedelta(minutes=1))
        for times in ({"sendAt": earlier}, {"sendAt": None, "createdAt": earlier}):
            self.bb.queued("thr_role", "Earlier message", "failed_exhausted")
            row = self.bb.queue["thr_role"][-1]
            row.pop("payload")
            row.update(times)
        self.bb.queued("thr_role", "Earlier native retry", "failed_exhausted")
        self.bb.queue["thr_role"][-1]["sendAt"] = earlier
        self.bb.queued("thr_role", "[watchdog] Existing notice", "failed_exhausted")
        self.bb.queue["thr_role"][-1].pop("payload")
        self.helpers(20)
        self.assert_told(1)

        # Even when neither queue timestamp is readable, a terminal tell is eligible.
        self.bb.queued("thr_role", "Please continue.", "failed_exhausted")
        self.bb.queue["thr_role"][-1].pop("payload")
        self.helpers(25)
        self.helpers(30)
        self.assert_told(2, "thr_orch", "- failed: thr_role")
        self.assertEqual(self.message().count("[wd-"), 1)


class ReportTests(HelperBase):
    def report(self, text: str, start: float = 0, end: float | None = None) -> None:
        self.bb.turn("thr_orch", text, start, end)

    def setUp(self):
        super().setUp()
        self.orch()

    def test_unhandled_after_ten_minutes_and_once_per_item(self):
        self.report(status("needs-owner", "1", "1. question"))
        self.helpers(9)
        self.assert_told(0)
        self.helpers(10)
        self.assert_told(1, "thr_main", "- unhandled-report: thr_orch (feature sample) [wd-")
        self.helpers(25)
        self.report(status("needs-owner", "1", "1. reworded"), 26)
        self.helpers(40)
        self.assert_told(1)
        self.report(status("needs-owner", "1, 2", "question"), 41)
        self.helpers(51)
        self.assert_told(2, "thr_main")
        self.assertEqual(self.message().count("[wd-"), 1)

    def test_taken_in_including_a_message_sent_mid_turn(self):
        self.report(status("needs-owner", "1"), 0, 8)
        self.bb.received("thr_main", status("needs-owner", "1"), 1, sender="thr_orch")
        self.bb.turn("thr_main", "noted", 2, 3)
        self.helpers(30, only=self.work)
        self.assertNotIn("unhandled-report", "".join(text for _, text in self.bb.told))

    def test_stall_and_its_holds(self):
        self.report(status("working"))
        self.helpers(29)
        self.assert_told(0)
        self.role(status="idle")
        holds = [
            lambda: self.bb.threads["thr_role"].update(status="starting"),
            lambda: self.bb.threads["thr_role"].update(hasPendingInteraction=True),
            lambda: self.bb.queued("thr_role", "retry", "failed_retrying"),
            lambda: self.bb.queued("thr_orch", "hello", "something-new"),
            lambda: self.bb.threads["thr_orch"].update(hasPendingInteraction=True),
            lambda: self.bb.threads["thr_orch"]["activity"].update(activeWorkflowCount=1),
            lambda: self.provider_wait(thread="thr_orch", providers=()),
        ]
        for hold in holds:
            hold()
            self.helpers(30)
            self.assert_told(0)
            self.bb.threads["thr_role"].update(status="idle", hasPendingInteraction=False)
            self.bb.threads["thr_orch"].update(
                hasPendingInteraction=False, activity=dict(IDLE_ACTIVITY)
            )
            self.bb.queue = {}
            record = self.record()
            record["waits"] = []
            self.store.save_record(record)
        # Its own provider is spent, no wait is recorded, and an exhausted row is no hold.
        self.bb.pool = {"accounts": [account("codex", spent=True), account("claude")]}
        self.bb.queued("thr_role", "retry", "failed_exhausted")
        self.helpers(30)
        self.assert_told(1, "thr_main", "- stalled: thr_orch (feature sample) [wd-")
        self.helpers(60)
        self.assert_told(1)

    def test_unreadable_status_stalls_and_waiting_does_not(self):
        self.report(status("waiting:#5"))
        self.helpers(60)
        self.assert_told(0)
        self.report("no status here", 61)
        self.helpers(91)
        self.assert_told(1, "thr_main", "- stalled: thr_orch")

    def test_manually_stopped_orchestrator_is_left_alone(self):
        self.report(status("needs-owner", "1"))
        self.bb.event("thr_orch", "system/thread/interrupted", 1, reason="manual-stop")
        self.provider_wait(thread="thr_orch")
        self.helpers(60)
        self.assert_told(0)


class ReusedChatTests(HelperBase):
    """The receiving chat ran an earlier work with the same slug and item number."""

    def closed_work(self, closed_minutes: float) -> None:
        old = watchdog._new_record(
            work="w-0", project="proj_1", thread="thr_main", closed=True
        )
        self.store.save_record(old)
        at = (NOW + timedelta(minutes=closed_minutes)).timestamp()
        os.utime(self.store.records_dir / "w-0.json", (at, at))

    def test_earlier_work_supplies_no_helpers_and_no_item_times(self):
        self.closed_work(-60)
        self.orch("thr_old", createdAt=ms(NOW - timedelta(minutes=200)))
        self.bb.turn("thr_old", status("needs-owner", "1"), -100)
        self.bb.turn("thr_main", "handled", -90)
        self.orch(createdAt=ms(NOW))
        self.bb.turn("thr_orch", status("needs-owner", "1"), 0)
        self.helpers(40)
        self.assert_told(1, "thr_main", "- unhandled-report: thr_orch")
        self.assertNotIn("thr_old", self.message())
        self.assertEqual(self.bb.did("thread", "log", "thr_old"), [])

    def test_children_adopted_across_a_handover_stay_watched(self):
        self.closed_work(-60)
        record = next(r for r in self.store.load_records() if r["work"] == "w-1")
        record.update(thread="thr_next", superseded=[{"thread": "thr_main"}])
        self.store.save_record(record)
        self.bb.add("thr_next")
        self.orch(parentThreadId="thr_next", createdAt=ms(NOW - timedelta(minutes=30)))
        self.bb.turn("thr_orch", status("needs-owner", "1"), 0)
        self.helpers(10)
        self.assert_told(1, "thr_next", "- unhandled-report: thr_orch")


class RecordedShapeTests(HelperBase):
    def test_recorded_thread_list_and_show(self):
        record = self.record()
        record.update(project="proj_sample", thread="thr_receiving1")
        self.store.save_record(record)
        self.bb.add("thr_receiving1", projectId="proj_sample")
        for row in fixture("thread-list.json"):
            self.bb.threads[row["id"]] = row
        shown = fixture("thread-show.json")["thread"]
        self.bb.threads["thr_role00001"].update(
            status=shown["status"], failedTurn=shown["failedTurn"]
        )
        self.bb.event("thr_role00001", "provider/error", 0, errorInfo={})
        self.helpers(15)
        self.assert_told(1, "thr_feature001", "- failed: thr_role00001")
        self.assertEqual(self.errors, [])


class WaitTests(HelperBase):
    def test_issue_wait_fires_once_when_released(self):
        other = watchdog._new_record(
            work="w-2", project="proj_1", thread="thr_other", issues=[5]
        )
        self.store.save_record(other)
        self.add_wait(id="i1", kind="issue", issue=5)
        self.helpers(1, only="w-1")
        self.assert_told(0)
        other["closed"] = True
        self.store.save_record(other)
        self.helpers(2, only="w-1")
        self.assert_told(1, "thr_main", "- wait-finished: #5 [wd-")
        self.assertEqual(self.store.load_records()[0]["waits"], [])
        self.helpers(3, only="w-1")
        self.assert_told(1)

    def test_provider_waits(self):
        self.orch()
        self.bb.turn("thr_orch", status("waiting:provider"))
        self.provider_wait("p1", "thr_orch", "card-a")
        self.provider_wait("p2", "thr_orch", "card-b")
        self.provider_wait("p3", "thr_gone", "card-c")
        self.bb.pool = {"accounts": []}
        self.helpers(1)
        self.assert_told(0)
        self.assertEqual([w["id"] for w in self.record()["waits"]], ["p1", "p2"])
        self.bb.pool = {"accounts": [account("codex")]}
        self.helpers(2)
        self.assert_told(1, "thr_orch", "- providers-back: thr_orch (role dev, for card-a)",
                         "(role dev, for card-b)")
        self.assertEqual(self.record()["waits"], [])

    def test_wait_is_removed_only_when_archival_or_deletion_is_confirmed(self):
        self.orch()
        self.bb.turn("thr_orch", status("waiting:provider"))
        self.provider_wait(thread="thr_orch")
        row = self.bb.threads["thr_orch"]
        row["status"] = None  # the listing skips the row
        self.helpers(1)
        self.assertEqual(len(self.record()["waits"]), 1)
        row.update(status="idle", archivedAt=ms(NOW))
        self.helpers(2)
        self.assertEqual(self.record()["waits"], [])
        self.provider_wait("p2", thread="thr_deleted")
        self.helpers(3)
        self.assertEqual(self.record()["waits"], [])
        self.assert_told(0)

    def test_guessed_gemini_reset_does_not_count(self):
        providers = self.store.load_providers()
        providers["gemini_guess"] = True
        self.store.save_providers(providers)
        self.provider_wait(providers=("acp-antigravity",))
        self.helpers(1)
        self.assert_told(0)


class DeliveryTests(HelperBase):
    def setUp(self):
        super().setUp()
        self.add_wait(id="i1", kind="issue", issue=5)

    def assert_kept(self):
        self.assertEqual(len(self.record()["waits"]), 1)

    def assert_delivered(self):
        self.assertEqual(self.record()["waits"], [])
        told = len(self.bb.told)
        self.helpers(90)
        self.assertEqual(len(self.bb.told), told)

    def test_busy_or_asking_target_gets_it_later(self):
        for change in (
            lambda: self.bb.threads["thr_main"].update(status="active"),
            lambda: self.bb.threads["thr_main"].update(hasPendingInteraction=True),
            lambda: self.bb.interactions.update(thr_main=[{"status": "resolving"}]),
        ):
            change()
            self.helpers(1)
            self.assert_told(0)
            self.bb.threads["thr_main"].update(status="idle", hasPendingInteraction=False)
            self.bb.interactions = {}
        self.helpers(2)
        self.assert_told(1)
        self.assert_delivered()

    def test_queued_stays_pending_until_it_arrives(self):
        self.bb.tell_mode = "queued"
        self.assertEqual(self.helpers(1), ["w-1: queued thr_main (wait-finished)"])
        self.helpers(2)
        self.assert_told(1)
        self.assert_kept()
        text = self.bb.queue.pop("thr_main")[0]["content"][0]["text"]
        self.bb.received("thr_main", text, 3)
        self.helpers(4)
        self.assert_told(1)
        self.assert_delivered()

    def test_terminal_rows_are_resent_and_never_deleted(self):
        self.bb.tell_mode = "queued"
        self.helpers(1)
        self.bb.queue["thr_main"][0]["state"] = "failed_exhausted"
        self.helpers(2)
        self.assert_told(2)
        self.bb.queue["thr_main"][1]["waitingOn"] = {"kind": "superseded"}
        self.bb.tell_mode = "sent"
        self.helpers(3)
        self.assert_told(3)
        self.assertEqual(self.bb.did("thread", "queue", "delete"), [])
        self.assert_delivered()

    def test_uncertain_replies_are_settled_from_the_log(self):
        for mode in ("null", "weird"):
            self.bb.tell_mode = mode
            self.helpers(1)
            self.assert_kept()
            self.assertEqual(len(self.errors), 1)
        self.assert_told(2)  # nothing arrived, so it was sent again
        self.bb.tell_mode = "raise-after-log"
        self.helpers(2)
        self.assert_kept()
        self.helpers(3)
        self.assert_told(3)
        self.assert_delivered()

    def test_accepted_into_the_queue_then_raising_is_not_repeated(self):
        self.bb.tell_mode = "raise-after-queue"
        self.helpers(1)
        self.helpers(2)
        self.assert_told(1)
        self.assert_kept()

    def test_a_confirmed_send_is_not_repeated_without_a_log_entry(self):
        self.bb.tell_mode = "sent-unlogged"
        (wait,) = self.record()["waits"]
        self.helpers(1)
        self.add_wait(**wait)  # as if the wait removal was lost
        self.helpers(2)
        self.assert_told(1)
        self.assertEqual(self.record()["waits"], [])

    def test_rejected_or_unreadable_is_tried_again(self):
        self.bb.tell_mode = "reject"
        self.helpers(1)
        self.assert_kept()
        self.bb.tell_mode = "sent"
        for broken in (("thread", "queue"), ("thread", "log"), ("thread", "interactions")):
            self.bb.fail = {broken}
            if broken == ("thread", "interactions"):
                self.bb.interactions = {"thr_main": {}}
            self.helpers(2)
            self.assert_told(0)
            self.assert_kept()
        self.bb.fail, self.bb.interactions = set(), {}
        self.bb.queue = {"thr_main": ["junk"]}
        self.helpers(3)
        self.assert_told(0)
        self.bb.queue = {}
        self.helpers(4)
        self.assert_told(1)
        self.assert_delivered()

    def test_crash_between_send_and_writes_and_lost_state(self):
        real = watch_helpers._write_json

        def crash(path, data):
            if data["sent"]:
                raise KeyboardInterrupt
            real(path, data)

        watch_helpers._write_json = crash
        self.addCleanup(setattr, watch_helpers, "_write_json", real)
        with self.assertRaises(KeyboardInterrupt):
            self.helpers(1)
        watch_helpers._write_json = real
        self.assert_kept()
        (self.root / "helpers.json").unlink()
        self.helpers(20)
        self.assert_told(1)
        self.assert_delivered()


if __name__ == "__main__":
    unittest.main()
