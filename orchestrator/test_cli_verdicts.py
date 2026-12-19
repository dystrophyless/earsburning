"""Malformed Claude CLI verdicts enter the compact PM repair path (#286)."""

import json
import subprocess

from .backend import ClaudeCli
from .reasons import reason_code
from .test_pm_compact import Base
from .test_pm_steps import Scripted


INVALID_PAYLOADS = (
    ("missing", {}),
    ("null", {"verdict": None}),
    ("long", {"verdict": "x" * 200}),
    ("list", {"verdict": ["pass"]}),
    ("dict", {"verdict": {"pass": True}}),
    ("number", {"verdict": 123}),
    ("unknown", {"verdict": "unknown"}),
)


def parse_pm(payload, remaining_tokens=1000):
    data = dict(subtype="success", is_error=False, usage=dict(input_tokens=9, output_tokens=3),
                total_cost_usd=0.04, structured_output=payload)
    process = subprocess.CompletedProcess(["claude"], 0, stdout=json.dumps(data))
    return ClaudeCli._parse("pm", process, remaining_tokens)


class ParsedPm(Scripted):
    def __init__(self, directory, faults):
        super().__init__(directory)
        self.faults = iter(faults)
        self.repairs = []

    def __call__(self, stage, context, remaining_usd, remaining_tokens, timeout):
        reply = super().__call__(stage, context, remaining_usd, remaining_tokens, timeout)
        if stage != "pm":
            return reply
        self.repairs.append(context.get("repair", False))
        payload = dict(verdict=reply["verdict"], summary=reply["summary"])
        if context["pm_step"] == "specification":
            fields = next(self.faults, None)
            if fields is not None:
                payload = dict(summary=reply["summary"], **fields)
        return parse_pm(payload, remaining_tokens)


class CliVerdictTests(Base):
    def test_invalid_verdict_has_a_fixed_result_and_preserves_usage(self):
        for label, fields in INVALID_PAYLOADS:
            with self.subTest(verdict=label):
                self.assertEqual(parse_pm(dict(summary="Output from Claude", **fields)), {
                    "verdict": "fail",
                    "summary": "Agent returned an invalid verdict.",
                    "tokens": 12,
                    "cost_usd": 0.04,
                    "fatal": False,
                })

    def test_compact_pm_repairs_each_invalid_verdict_and_continues(self):
        for label, fields in INVALID_PAYLOADS:
            with self.subTest(verdict=label):
                agent = ParsedPm(self.dir, [fields])
                journal, state = self.go(agent, max_steps=2)
                self.assertEqual(state["stage"], "consistency_review")
                self.assertEqual(self.steps(agent), ["specification", "specification", "plan", "tasks"])
                self.assertEqual(agent.repairs, [False, True, False, False])
                pm, = [event for event in journal.history() if event["stage"] == "pm"]
                self.assertEqual((pm["tokens"], pm["cost_usd"]), (48, 0.16))

    def test_second_invalid_verdict_stops_without_another_pm_pass(self):
        agent = ParsedPm(self.dir, [{}, {"verdict": ["pass"]}])
        journal, state = self.go(agent)
        pm, = [event for event in journal.history() if event["stage"] == "pm"]
        self.assertEqual((state["stage"], state["summary"]), ("escalate", "Malformed PM reply"))
        self.assertEqual(reason_code(pm["stage"], pm["target"], pm["reason"]), "malformed_reply")
        self.assertEqual(self.steps(agent), ["specification", "specification"])
        self.assertEqual(agent.repairs, [False, True])
        self.assertEqual((pm["tokens"], pm["cost_usd"]), (24, 0.08))
