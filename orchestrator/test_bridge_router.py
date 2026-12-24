from datetime import date
from pathlib import Path
import tempfile
import time
import unittest

from orchestrator import watchdog
from orchestrator.bridge import lifecycle, messages, router
from orchestrator.bridge.adapters import Bb, Gh
from orchestrator.bridge.store import Store
from orchestrator.test_bridge_adapters import FakeBb, pr_row

OWNER = 1
SPEC = "Please add a dark mode"


class Threads(FakeBb):
    """Like bb, keeps spawned sessions and fails for unknown threads."""

    spawn_lost = False
    transcript = "add a dark mode"

    def __call__(self, *args, **options):
        try:
            return super().__call__(*args, **options)
        except KeyError:
            raise RuntimeError("not found") from None

    def _thread_spawn(self, *args):
        name = f"chat{len(self.of('spawn'))}"
        self.add(name, title=args[args.index("--title") + 1], queued=[])
        if self.spawn_lost:
            raise RuntimeError("lost")
        return {"id": name}

    def _voice_transcribe(self, *args):
        return {"text": self.transcript}

    def of(self, verb):
        return [args for args in self.calls if args[:2] == ("thread", verb)]


class FakeTg:
    def download(self, file_id, dest, max_bytes):
        Path(dest).write_bytes(b"ogg")


class RouterTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.fake = Threads()
        self.rows: list[dict] = []
        self.ctx = lifecycle.Context(
            lifecycle.Config("token", OWNER, 2, 25, self.root, self.root, "p"),
            Store(self.root / "bridge.db"),
            Bb(self.fake),
            Gh(self.gh),
            FakeTg(),
            watchdog.Store(self.root / "watch"),
        )
        self.addCleanup(self.ctx.store.close)
        self.next_id = 0
        self.sent: list[str] = []

    def gh(self, *args):
        return self.rows if args[1] == "list" else {"headRefOid": "abc"}

    def message(self, text=None, *, sent_at=None, **extra):
        self.next_id += 10
        message = {
            "message_id": self.next_id,
            "date": int(time.time()) if sent_at is None else sent_at,
            "from": {"id": OWNER},
            "chat": {"id": OWNER, "type": "private"},
            **extra,
        }
        if text is not None:
            message["text"] = text
        return {"update_id": self.next_id, "message": message}

    def send(self, text=None, **extra):
        return router.handle(self.ctx, self.message(text, **extra), started_at=0)

    def voice(self):
        return self.send(voice={"file_id": "f", "duration": 3})

    def deliver(self):
        """Send the outbox; each sent message gets the next message id."""
        texts = []
        while (item := self.ctx.store.next_outbound()) is not None:
            self.next_id += 1
            self.ctx.store.mark_sent(item.id, self.next_id)
            texts.append(item.text)
        self.sent += texts
        return texts

    def request(self):
        return self.ctx.store.active_request()

    def told(self):
        return self.fake.prompts[len(self.fake.of("spawn")):]

    def open(self):
        self.assertEqual(self.send(SPEC), "accepted")
        self.fake.threads["chat1"]["status"] = "idle"
        self.deliver()
        return self.request()

    def await_artifact(self, kind="spec", group="report-1"):
        request = self.request()
        request.awaiting, request.artifact = kind, group
        self.ctx.store.save_request(request)
        self.ctx.store.queue("the text", group=group)

    def open_pr(self, state="OPEN", **values):
        record = watchdog.phone_record(self.ctx.watch, self.request().work)
        record["issues"] = [7]
        self.ctx.watch.save_record(record)
        self.rows[:] = [pr_row(4, "issue-7/x", state, **values)]

    def test_only_the_owners_private_messages_count(self):
        for extra in (
            {"from": {"id": 2}},
            {"chat": {"id": -5, "type": "group"}},
            {"from": {"id": OWNER, "is_bot": True}},
            {"via_bot": {"id": 3}},
            {"forward_origin": {}},
        ):
            with self.subTest(extra):
                self.assertEqual(self.send(SPEC, **extra), "ignored")
        self.assertEqual(router.handle(self.ctx, {"update_id": 1}, started_at=0), "ignored")
        self.assertEqual((self.fake.calls, self.deliver()), ([], []))

    def test_one_spawn_and_an_accepted_reply(self):
        self.assertEqual(self.send(SPEC), "accepted")
        (spawn,) = self.fake.of("spawn")
        self.assertIn("auto", spawn)
        self.assertIn('"Phone requests" section of docs/agents/PROCESS.md', self.fake.prompts[0])
        self.assertIn(f"<<<\n{SPEC}\n>>>", self.fake.prompts[0])
        request = self.request()
        self.assertEqual((request.status, request.thread), ("active", "chat1"))
        self.assertEqual(
            self.deliver(),
            [messages.text("accepted", day=date.today().isoformat(), number=1, preview=SPEC)],
        )
        self.assertEqual([m for m, _ in self.fake.guard_calls], ["begin", "bind"])
        self.assertEqual(self.fake.guard_calls[0][1]["project"], "p")

    def test_busy_and_daily_limit(self):
        self.open()
        self.assertEqual(self.send("another thing"), "in_progress")
        self.assertEqual(self.told(), [])
        for _ in range(2):
            self.send("/cancel")
            last = self.send(SPEC)
        self.assertEqual(last, "daily_limit")
        self.assertEqual(len(self.fake.of("spawn")), 2)

    def test_start_needs_plugin_and_provider(self):
        self.fake.accounts = []
        self.assertEqual(self.send(SPEC), "no_provider")
        self.fake.fail = {"plugin list"}
        self.assertEqual(self.send(SPEC), "not_ready")
        self.assertIsNone(self.request())

    def test_unclear_spawn_is_adopted_by_title_or_fails(self):
        self.fake.spawn_lost = True
        self.assertEqual(self.send(SPEC), "accepted")
        self.send("/cancel")
        self.deliver()
        self.fake.fail = {"thread spawn"}
        self.assertEqual(self.send(SPEC), "start_failed")
        self.assertEqual(self.deliver(), [messages.text("start_unconfirmed")])
        self.assertIsNone(self.request())

    def test_recover_start_adopts_or_fails_without_spawning(self):
        day = date.today().isoformat()
        self.ctx.store.create_request("t1", day)
        self.fake.add("found", title="phone request [eb-bridge-t1]", queued=[])
        self.assertEqual(router.recover_start(self.ctx), "accepted")
        self.assertEqual(self.request().thread, "found")
        self.assertEqual(router.recover_start(self.ctx), "none")
        self.ctx.store.end_request(self.request().id, "cancelled")
        self.ctx.store.create_request("t2", day)
        self.assertEqual(router.recover_start(self.ctx), "start_failed")
        self.assertIsNone(self.request())
        self.assertEqual(self.fake.of("spawn"), [])

    def test_queued_message_after_a_merge(self):
        self.open()
        self.open_pr("MERGED", mergedAt="2000-01-01T00:00:00Z")
        self.assertEqual(self.send("make it blue", sent_at=100), "request_ended")
        self.assertIsNone(self.request())
        self.assertEqual(len(self.fake.of("spawn")), 1)
        self.assertEqual(self.told(), [])

    def test_waited_and_queued_message_goes_only_to_the_replacement(self):
        self.open()
        self.await_artifact("questions")
        self.deliver()
        record = watchdog.phone_record(self.ctx.watch, self.request().work)
        record["thread"] = "replacement"
        self.ctx.watch.save_record(record)
        self.fake.add("replacement", status="idle", queued=[])
        update = self.message("blue")
        self.assertEqual(
            router.handle(self.ctx, update, started_at=time.time() + 60), "forwarded"
        )
        self.assertEqual(self.deliver(), [messages.text("waited")])
        self.assertEqual([c[2] for c in self.fake.of("tell")], ["replacement"])

    def test_approval_flag_and_stale_reply(self):
        self.open()
        self.await_artifact()
        self.assertEqual(self.send("approve"), "stale_reply")  # not yet delivered
        early = self.message("approve")
        self.deliver()
        self.assertEqual(router.handle(self.ctx, early, started_at=0), "stale_reply")
        self.assertEqual(self.send("approve"), "forwarded")
        self.assertIn("answers: spec  approval: yes", self.told()[-1])
        self.assertEqual(self.request().awaiting, "none")
        self.await_artifact("design", "report-2")
        self.deliver()
        self.assertEqual(self.send("approve, but make it blue"), "forwarded")
        self.assertIn("answers: design  approval: no", self.told()[-1])

    def test_a_waiting_report_makes_the_reply_stale(self):
        self.open()
        self.await_artifact()
        self.deliver()
        watchdog._write_json(self.root / "reports" / "9-ab.json", {"id": "9-ab"})
        self.assertEqual(self.send("approve"), "stale_reply")

    def test_remark_needs_an_open_pr_and_an_idle_tree(self):
        self.open()
        self.open_pr()
        self.fake.add("role", parentThreadId="chat1", queued=[])
        self.assertEqual(self.send("make it blue"), "in_progress")
        self.fake.threads["role"]["status"] = "idle"
        self.assertEqual(self.send("make it blue"), "forwarded")
        self.assertIn("answers: remark  approval: no", self.told()[-1])

    def test_failed_tell_is_uncertain(self):
        self.open()
        self.await_artifact()
        self.deliver()
        self.fake.fail = {"thread tell"}
        self.assertEqual(self.send("approve"), "uncertain")
        self.assertEqual(self.request().awaiting, "spec")

    def test_yes_before_the_prompt_releases_nothing(self):
        self.assertEqual(self.voice(), "voice_confirm")
        early = self.message("yes")
        self.assertEqual(router.handle(self.ctx, early, started_at=0), "stale_reply")
        self.deliver()
        self.assertEqual(router.handle(self.ctx, early, started_at=0), "stale_reply")
        self.assertEqual(self.fake.of("spawn"), [])
        self.assertEqual(self.send("да"), "accepted")
        self.assertIn("add a dark mode", self.fake.prompts[0])

    def test_confirmation_expires_with_the_request_or_artifact(self):
        self.voice()
        self.send("/cancel")  # drops the pending voice
        self.deliver()
        self.assertEqual(self.send("yes"), "help")
        self.open()
        self.await_artifact()
        self.deliver()
        self.fake.transcript = "approve"
        self.assertEqual(self.voice(), "voice_confirm")
        self.deliver()
        self.await_artifact("spec", "report-2")
        self.deliver()
        self.assertEqual(self.send("yes"), "voice_expired")
        self.assertEqual(self.told(), [])
        self.assertEqual(self.voice(), "voice_confirm")
        self.deliver()
        self.assertEqual(self.send("yes"), "forwarded")
        self.assertIn("approval: yes", self.told()[-1])

    def test_voice_reject_and_failure(self):
        self.voice()
        self.assertEqual(self.send("no, something else"), "accepted")
        self.assertIn(messages.text("voice_dropped"), self.deliver())
        self.assertNotIn("add a dark mode", self.fake.prompts[0])
        self.send("/cancel")
        self.fake.transcript = "  "
        self.assertEqual(self.voice(), "voice_failed")
        self.fake.fail = {"voice transcribe"}
        self.assertEqual(self.voice(), "voice_failed")
        self.assertIsNone(self.ctx.store.get_voice())

    def test_voice_while_working_is_not_transcribed(self):
        self.open()
        self.assertEqual(self.voice(), "in_progress")
        self.assertEqual([c for c in self.fake.calls if c[0] == "voice"], [])

    def test_unsupported_and_rejected_text_is_never_stored(self):
        secret = "password=hunter2-zebra"
        self.assertEqual(self.send(photo=[{}]), "unsupported_type")
        self.assertEqual(self.send(secret), "unsafe")
        self.assertEqual(self.send("x" * 1501), "too_long")
        self.assertEqual(self.send("merge it"), "forbidden_action")
        self.fake.transcript = secret
        self.assertEqual(self.voice(), "unsafe")
        self.assertNotIn(secret, "".join(self.deliver()))
        self.assertIsNone(self.request())
        for path in self.root.rglob("*"):
            if path.is_file() and path.suffix != ".guard":
                self.assertNotIn(b"hunter2", path.read_bytes(), path.name)

    def test_cancel(self):
        self.assertEqual(self.send("/cancel"), "nothing_to_cancel")
        self.assertEqual(self.send("/start"), "help")
        self.open()
        self.deliver()
        self.fake.fail = {"guard release"}
        self.assertEqual(self.send("/cancel"), "cancel_pending")
        self.assertEqual(self.send("/cancel"), "cancel_pending")
        self.assertEqual(self.send("hello"), "cancel_pending")
        self.fake.fail = set()
        self.deliver()
        self.assertEqual(self.send("/cancel"), "cancelled")
        self.assertEqual(self.deliver(), [messages.text("cancelled")])
        self.assertIsNone(self.request())

    def test_archived_session_with_an_open_pr_replies_stopped(self):
        self.open()
        self.open_pr()
        self.fake.threads["chat1"]["archivedAt"] = 1
        self.assertEqual(self.send("make it blue"), "stopped")
        self.assertEqual(self.told(), [])


if __name__ == "__main__":
    unittest.main()
