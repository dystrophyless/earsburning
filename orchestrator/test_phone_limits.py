"""Offline CLI checks for run and per-turn limits."""
from contextlib import redirect_stderr
import io
import re
import shlex
import unittest
from unittest.mock import patch

from . import __main__ as cli
from .graph import Budget


class PhoneLimitsTests(unittest.TestCase):
    def setUp(self):
        self.poll = self.enterContext(patch.object(cli.phone, "poll"))
        self.enterContext(patch.object(cli.bb, "mode", return_value="claude"))
        self.enterContext(patch.object(cli, "agent_for"))

    def invoke(self, *args):
        with patch("sys.argv", ["orchestrator", *args]):
            return cli.main()

    def test_phone_defaults(self):
        self.invoke("phone")
        self.poll.assert_called_once()
        self.assertEqual(self.poll.call_args.kwargs["budget"], Budget(
            1_000_000, 5.0, turn_tokens=25_000, turn_usd=0.25, turn_max_tokens=250_000, turn_max_usd=1.0,
        ))

    def test_phone_run_limits_override_independently(self):
        for option, value, tokens, usd in (
            ("--tokens", "500000", 500_000, 5.0),
            ("--usd", "2.5", 1_000_000, 2.5),
        ):
            with self.subTest(option=option):
                self.invoke("phone", option, value)
                self.assertEqual(self.poll.call_args.kwargs["budget"], Budget(
                    tokens, usd, turn_tokens=25_000, turn_usd=0.25, turn_max_tokens=250_000, turn_max_usd=1.0,
                ))

    def test_phone_accepts_lower_run_limits_when_turn_limits_fit(self):
        self.invoke("phone", "--tokens", "200000", "--usd", "0.5", "--turn-tokens", "10000",
                    "--turn-usd", "0.1", "--turn-max-tokens", "200000", "--turn-max-usd", "0.5")
        self.assertEqual(self.poll.call_args.kwargs["budget"], Budget(
            200_000, 0.5, turn_tokens=10_000, turn_usd=0.1, turn_max_tokens=200_000, turn_max_usd=0.5,
        ))

    def test_phone_rejects_invalid_budgets_before_polling(self):
        for option, value in (
            ("--tokens", "0"), ("--tokens", "-1"), ("--tokens", "200000"),
            ("--usd", "0"), ("--usd", "-1"), ("--usd", "nan"), ("--usd", "inf"), ("--usd", "0.5"),
            ("--turn-tokens", "0"), ("--turn-tokens", "-1"), ("--turn-tokens", "1000001"),
            ("--turn-usd", "0"), ("--turn-usd", "nan"), ("--turn-usd", "5.01"),
            ("--turn-max-tokens", "0"), ("--turn-max-tokens", "1000001"),
            ("--turn-max-usd", "0"), ("--turn-max-usd", "inf"), ("--turn-max-usd", "5.01"),
        ):
            with self.subTest(option=option, value=value):
                with self.assertRaisesRegex(ValueError, "^Invalid run limits$"):
                    self.invoke("phone", option, value)
                self.poll.assert_not_called()

    def test_phone_rejects_non_numeric_limits_before_polling(self):
        for option in ("--tokens", "--usd", "--turn-tokens", "--turn-usd", "--turn-max-tokens", "--turn-max-usd"):
            with self.subTest(option=option), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    self.invoke("phone", option, "invalid")
                self.assertEqual(error.exception.code, 2)
                self.poll.assert_not_called()

    def test_start_turn_limits_are_opt_in(self):
        with patch.object(cli, "live") as live:
            self.invoke("start", "286", "--tokens", "1000", "--usd", "0.5")
            live.assert_called_once_with(286, Budget(1000, 0.5))
            live.reset_mock()
            self.invoke("start", "286", "--tokens", "1000", "--usd", "0.5", "--turn-tokens", "100",
                        "--turn-usd", "0.1", "--turn-max-tokens", "500", "--turn-max-usd", "0.3")
            live.assert_called_once_with(286, Budget(
                1000, 0.5, turn_tokens=100, turn_usd=0.1, turn_max_tokens=500, turn_max_usd=0.3,
            ))

    def test_alert_builds_budget_without_turn_options(self):
        with patch.object(cli.phone, "alert") as alert, patch.object(cli, "Budget", wraps=Budget) as build_budget:
            self.invoke("alert", "incident.json", "--tokens", "1000", "--usd", "0.5")
            build_budget.assert_called_once_with(1000, 0.5, 2, 300, 0, 0.0, 0, 0.0)
            alert.assert_called_once()

    def test_phone_guide_command_and_defaults_match(self):
        guide = (cli.ROOT / "docs/agents/PHONE.md").read_text(encoding="utf-8")
        quick_start = guide.split("## Quick start\n", 1)[1].split("\n## ", 1)[0]
        command = next(line for line in quick_start.splitlines() if line.startswith("python -m orchestrator "))
        args = shlex.split(command)[3:]
        self.assertEqual(args, ["phone"])
        self.invoke(*args)
        budget = self.poll.call_args.kwargs["budget"]

        limits = guide.split("## Phone run limits\n", 1)[1].split("\n## ", 1)[0]
        documented = dict(re.findall(r"^\| [^|]+ \| `--([\w-]+)` \| ([\d,.$]+) \|$", limits, re.MULTILINE))
        self.assertEqual(set(documented), {"tokens", "usd", "turn-tokens", "turn-usd", "turn-max-tokens", "turn-max-usd"})
        for option, default in documented.items():
            with self.subTest(option=option):
                value = getattr(budget, option.replace("-", "_"))
                self.assertEqual(type(value)(default.lstrip("$").replace(",", "")), value)
