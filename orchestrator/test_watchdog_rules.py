"""Checks for watchdog documentation rules and model order consistency."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

PROCESS_MD = ROOT / "docs" / "agents" / "PROCESS.md"
PARALLEL_MD = ROOT / "docs" / "agents" / "PARALLEL.md"
BB_MD = ROOT / "docs" / "agents" / "BB.md"
SKILL_MD = ROOT / ".bb" / "skills" / "eb-workflow" / "SKILL.md"
AGENTS_MD = ROOT / "AGENTS.md"
WATCHDOG_MD = ROOT / "docs" / "agents" / "WATCHDOG.md"

MODEL_ORDER = (
    "`codex/gpt-6.2-sol` (low)",
    "`claude-code/claude-sonnet-5-6` (medium)",
)


class WatchdogRulesDocsTests(unittest.TestCase):
    def test_model_order_in_process_bb_and_skill(self):
        for path in (PROCESS_MD, BB_MD, SKILL_MD):
            text = path.read_text(encoding="utf8")
            positions = []
            for entry in MODEL_ORDER:
                pos = text.find(entry)
                self.assertNotEqual(pos, -1, f"{path.relative_to(ROOT)} missing {entry}")
                positions.append(pos)
            self.assertEqual(
                positions,
                sorted(positions),
                f"{path.relative_to(ROOT)} lists models out of order",
            )

    def test_switch_archives_old_thread_before_starting_fallback(self):
        text = PROCESS_MD.read_text(encoding="utf8")
        switch = text[text.index("- **switch**") : text.index("- **All providers unavailable:**")]
        order = [switch.index(step) for step in (
            "bb provider-retry cancel", "bb thread stop", "bb thread queue delete",
            "partial Dev or Designer edits", "to the chat doing the recovery",
            "Archive the old thread", "Start the next usable fallback",
            "children from step 5",
        )]
        self.assertEqual(order, sorted(order))

    def test_watch_commands_in_process_skill_and_agents(self):
        for path in (PROCESS_MD, SKILL_MD, AGENTS_MD):
            text = path.read_text(encoding="utf8")
            for cmd in ("watch mark", "watch check", "watch done", "watch diagnose", "watch outage"):
                self.assertIn(cmd, text, f"{path.relative_to(ROOT)} missing '{cmd}'")

    def test_watchdog_guide_covers_operations(self):
        text = WATCHDOG_MD.read_text(encoding="utf8")
        for needle in (
            "bb automation create",
            "watch status",
            "bb automation list",
            "bb automation show",
            "bb automation runs",
            "bb automation pause",
            "bb automation resume",
            "bb automation delete",
            "bb automation update",
        ):
            self.assertIn(needle, text, f"WATCHDOG.md missing '{needle}'")

    def test_no_self_messages_in_rules_and_guide(self):
        banned = (
            'tell "$BB_THREAD_ID" --send-at',
            "#### Check message",
            "[self check]",
            "schedule a self-message",
            "self-message 15 minutes",
            "keep one check message queued",
            "Queues its own check message",
            "10 minutes after a start",
            "30 minutes apart",
        )
        for path in (PROCESS_MD, PARALLEL_MD, BB_MD, SKILL_MD, WATCHDOG_MD):
            text = path.read_text(encoding="utf8")
            for phrase in banned:
                self.assertNotIn(
                    phrase,
                    text,
                    f"{path.relative_to(ROOT)} still contains {phrase!r}",
                )

        process = PROCESS_MD.read_text(encoding="utf8")
        self.assertIn("No chat schedules a message to itself while waiting.", process)
        self.assertIn("Scheduled retries of a helper remain allowed.", process)
        self.assertIn("bb thread retry --send-at <until>", process)
        self.assertIn("bb thread tell --send-at <until>", process)

    def test_wakeup_rules_status_items_and_wait_commands(self):
        process = PROCESS_MD.read_text(encoding="utf8")
        wakeups = process[
            process.index("#### Watchdog wake-ups") : process.index("## Lifecycle")
        ]
        for needle in (
            "never an owner answer or approval",
            "read the latest status (`bb thread output`) of each idle feature orchestrator",
            "confirm with `bb thread show`",
            "`hung`",
            "watch verify <thread>",
            "`failed`",
            "watch diagnose",
            "`unhandled-report`",
            "handle every item",
            "`stalled`",
            "continue or report",
            "`wait-finished`",
            "Check the earlier Issue and pull request",
            "`providers-back`",
            "Reconcile every listed `(role, for <key>)` launch",
            "watch wait --clear --role <role> --for <key>",
        ):
            self.assertIn(needle, wakeups, f"PROCESS.md Watchdog wake-ups missing {needle!r}")

        parallel = PARALLEL_MD.read_text(encoding="utf8")
        status_block = parallel[
            parallel.index("#### Status block") : parallel.index("#### Messages from the receiving chat")
        ]
        self.assertIn("Items: <numbers separated by commas, or none>", status_block)
        self.assertIn("Numbers are never reused in a feature", status_block)

        for path in (PROCESS_MD, SKILL_MD):
            text = path.read_text(encoding="utf8")
            for cmd in (
                "watch wait --issue N",
                "watch wait --providers",
                "watch wait --clear",
                "--for <key>",
                "watch verify <thread>",
            ):
                self.assertIn(cmd, text, f"{path.relative_to(ROOT)} missing {cmd!r}")

        bb_text = BB_MD.read_text(encoding="utf8")
        for needle in ("watch wait --providers", "watch wait --clear", "--for <key>"):
            self.assertIn(needle, bb_text, f"BB.md missing {needle!r}")

        for path in (PROCESS_MD, BB_MD, WATCHDOG_MD):
            text = path.read_text(encoding="utf8")
            self.assertIn("dispatch name", text, f"{path.relative_to(ROOT)} missing dispatch name note")
            self.assertIn("dev-critical", text, f"{path.relative_to(ROOT)} missing dev-critical example")
            self.assertIn("plan-review-complex", text, f"{path.relative_to(ROOT)} missing plan-review-complex example")

    def test_watchdog_guide_covers_helpers_times_limits_and_commands(self):
        text = WATCHDOG_MD.read_text(encoding="utf8")
        for needle in (
            "`hung`",
            "`stalled`",
            "`unhandled-report`",
            "`failed`",
            "`wait-finished`",
            "`providers-back`",
            "30 minutes",
            "10 minutes",
            "15 minutes",
            "wait --issue N",
            "wait --providers <ids> --role <role> --for <key>",
            "wait --clear --role <role> --for <key>",
            "verify <thread>",
            "helpers.json",
            "A receiving chat that is in a turn and hung.",
            "without getting closer to its goal",
            "Checking GitHub or pull request state.",
            "Reminders queued before this change.",
            "Recovery while bb or the laptop is off",
            "longer than 30 minutes is reported as `hung`",
        ):
            self.assertIn(needle, text, f"WATCHDOG.md missing {needle!r}")

        self.assertNotIn("The watchdog does not watch feature orchestrators", text)
        self.assertNotIn("role threads and feature orchestrators", text)
        self.assertNotIn("A thread that still reports working while making no progress.", text)
        self.assertNotIn("queue delete", text)
        self.assertIn("deletes no queue rows", text)
        self.assertIn("stay in the queue and the wake-up is sent", text)
        self.assertIn("helper retry that ends\nterminally with no new log event wakes the parent once more.", text)
        self.assertIn("retry cleanup did not finish; `tick` finishes the cleanup", text)


if __name__ == "__main__":
    unittest.main()
