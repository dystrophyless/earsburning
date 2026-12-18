"""Run the labeled Discover fit cases offline with recorded model responses."""

import json
from pathlib import Path

from . import fit
from .fit_contract import FitCheckError, validate_response


FIXTURE = Path(__file__).resolve().parent / "fixtures" / "fit_eval.json"


def load():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


class Recorded:
    """A fake client that verifies the expected fact snapshot for each response."""

    def __init__(self, data):
        self.answers = {
            (case["title"], case["excerpt"], fit.confirmed_facts(data["profiles"][case["profile"]])): case["model"]
            for case in data["cases"]
        }
        self.calls = 0

    def __call__(self, title, excerpt, facts):
        self.calls += 1
        response = self.answers.get((title, excerpt, facts))
        if response is None:
            raise FitCheckError("missing_recorded_response")
        return validate_response(response)


def run(check, data):
    for case in data["cases"]:
        facts = fit.confirmed_facts(data["profiles"][case["profile"]])
        yield case, fit.evaluate(case, facts, check)


def mismatches(case, result):
    return [f"{key}: expected {expected!r}, got {result[key]!r}"
            for key, expected in case["expect"].items() if result[key] != expected]


def main():
    data = load()
    failed = False
    for case, result in run(Recorded(data), data):
        problems = mismatches(case, result)
        failed |= bool(problems)
        shown = result["state"]
        if shown == "checked":
            shown = f"{result['percentage']}% {result['band']} ({result['confirmed']} of {result['total']})"
        print(f"{'FAIL' if problems else 'ok'} {case['id']}: {shown}")
        for problem in problems:
            print(f"  {problem}")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
