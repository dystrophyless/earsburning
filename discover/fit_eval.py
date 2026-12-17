"""Run the labeled fit check cases offline, or once against the live model.

    python -m discover.fit_eval            # recorded extractions, no network
    python -m discover.fit_eval --live     # real model; needs ANTHROPIC_API_KEY and anthropic

The live run sends only the synthetic case posts and prints tokens per post.
"""
import argparse
import json
import sys
import tempfile
from pathlib import Path

from . import fit
from .facts import FactStore

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "fit_eval.json"


def load():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


class Recorded:
    """Deterministic model: returns the recorded extraction for each case post."""

    def __init__(self, cases):
        self.answers = {fit.post_text(c): c["model"] for c in cases}
        self.calls = 0

    def __call__(self, text):
        self.calls += 1
        if text not in self.answers:
            raise fit.Fatal("no recorded answer")
        return self.answers[text], dict(input_tokens=0, output_tokens=0)


def run(model, data=None, path=None):
    """Score every case; return [(case, fit object, usage row)]."""
    data = data or load()
    with tempfile.TemporaryDirectory() as tmp:
        db = path or str(Path(tmp) / "eval.sqlite3")
        store = FactStore(db)
        for name, facts in data["facts"].items():
            store.save(name, facts)
        check = fit.FitCheck(db, fit.Extractor(db, model, attempts=1, max_calls=len(data["cases"])))
        results = []
        for case in data["cases"]:
            item = dict(id="eval:" + case["id"], intent="request", title=case["title"], excerpt=case["excerpt"])
            check.extractor.run([item])
            result = check.annotate({"items": [item]}, case["facts"])
            results.append((case, result["items"][0]["fit"], _usage(db, item)))
        return results


def _usage(db, item):
    import sqlite3
    from contextlib import closing
    with closing(sqlite3.connect(db)) as conn:
        row = conn.execute("SELECT input_tokens, output_tokens FROM fit_extractions WHERE item=?",
                           (item["id"],)).fetchone()
    return row or (None, None)


def mismatches(case, result):
    """Differences between the label and the result; empty when the case passes."""
    expect, problems = case["expect"], []
    if "status" in expect and result["status"] != expect["status"]:
        problems.append(f"status {result['status']} != {expect['status']}")
    for key in ("percent", "band", "overall", "reason"):
        if key in expect and result[key] != expect[key]:
            problems.append(f"{key} {result[key]!r} != {expect[key]!r}")
    if "verdicts" in expect:
        got = {r["name"]: r["verdict"] for r in result["requirements"]}
        if got != expect["verdicts"]:
            problems.append(f"verdicts {got} != {expect['verdicts']}")
    return problems


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="call the real model once per case")
    parser.add_argument("--model", default=fit.DEFAULT_MODEL)
    args = parser.parse_args()
    data = load()
    model = fit.AnthropicModel(args.model) if args.live else Recorded(data["cases"])
    failed = 0
    for case, result, (tokens_in, tokens_out) in run(model, data):
        problems = mismatches(case, result) if not args.live else []
        failed += bool(problems)
        shown = f"{result['percent']}% {result['band']}" if result["percent"] is not None else result["status"]
        tokens = f" tokens in={tokens_in} out={tokens_out}" if args.live else ""
        print(f"{'FAIL' if problems else 'ok  '} {case['id']}: {shown} - {result['reason']}{tokens}")
        if args.live:
            print("     " + json.dumps({r["name"]: r["verdict"] for r in result["requirements"]}))
        for problem in problems:
            print("     " + problem)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
