"""Command entry points. Live actions require explicit selection and positive limits."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import time
import uuid

from . import phone
from .backend import ClaudeCli
from .checks import verify
from .delivery import Delivery
from .graph import ACTIVE, Budget, Journal, run
from .proof import proof

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / ".runs"


def report(state):
    return {key: state[key] for key in (
        "stage", "issue", "tokens", "cost_usd", "retries", "pr_url", "dev_url", "summary"
    ) if key in state}


def live(issue, budget=None, *, preview_only=False):
    delivery = Delivery(ROOT, issue)
    file = RUNS / f"issue-{issue}.sqlite3"
    if budget is None and not file.exists():
        raise ValueError("No checkpoint")
    with closing(Journal(file)) as journal:
        if budget is not None:
            journal.start(delivery.read_issue(), budget, "live")
        state = journal.load()
        if not state or state["mode"] != "live" or state["issue"] != issue or state["pending"]:
            raise RuntimeError("Missing, mismatched or interrupted run")
        if preview_only and state["stage"] not in ("await_dev", "await_human"):
            raise RuntimeError("No preview to verify")
        if state["stage"] == "await_dev" or preview_only:
            started = time.time()
            url = delivery.recheck(state["pr_url"], state["sha"])
            if not url:
                return {"stage": "await_dev"}
            if state["stage"] == "await_dev":
                state.update(stage="await_human", dev_url=url)
                journal.save(state, dict(id=uuid.uuid4().hex, started=started, ended=time.time(),
                                         stage="await_dev", target="await_human",
                                         reason="DEV deployment confirmed", tokens=0, cost_usd=0))
        if state["stage"] not in ACTIVE:
            return report(state)
        image = os.environ["EB_CHECK_IMAGE"]
        if not all(shutil.which(tool) for tool in ("claude", "gitleaks", "docker")):
            raise RuntimeError("Missing prerequisites")
        # Fail before agent spend if the pinned environment cannot run the baseline.
        tree = delivery.prepare()
        seconds = state["limits"]["seconds"]
        def checks():
            return verify(tree, image, seconds)

        if state["stage"] == "intake" and any(c["exit_code"] for c in checks()):
            raise RuntimeError("Baseline verification failed")
        result = run(journal, delivery, ClaudeCli(tree, model="claude-opus-5-5"), checks, "live")
        return report(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("proof", help="Offline exercise with scripted roles and real assertions")
    for name in ("start", "resume", "trace", "retire", "phone", "alert"):
        cmd = commands.add_parser(name)
        if name in ("start", "resume", "trace", "retire"):
            cmd.add_argument("issue", type=int)
        if name == "retire":
            cmd.add_argument("node_id")
        if name == "alert":
            cmd.add_argument("export", type=Path)
        if name in ("start", "phone", "alert"):
            cmd.add_argument("--tokens", required=True, type=int)
            cmd.add_argument("--usd", required=True, type=float)
            cmd.add_argument("--seconds", type=int, default=300)
            cmd.add_argument("--retries", type=int, default=2)
    args = parser.parse_args()
    if args.command == "proof":
        return proof()
    if args.command in ("trace", "retire"):
        path = RUNS / f"issue-{args.issue}.sqlite3"
        if not path.exists():
            raise ValueError("Missing run")
        with closing(Journal(path)) as journal:
            if args.command == "retire":
                journal.retire(args.node_id)
            return {"state": report(journal.load()), "events": journal.history(),
                    "pending": journal.load()["pending"]}
    if args.command == "resume":
        return live(args.issue)
    budget = Budget(args.tokens, args.usd, args.retries, args.seconds)
    if args.command == "phone":
        return phone.poll(lambda n: live(n, budget), RUNS, recheck=lambda n: live(n, preview_only=True))
    if args.command == "alert":
        def diagnose(event):
            result = ClaudeCli(ROOT, model="claude-opus-5-5")(
                "incident", {"issue": event}, budget.usd, budget.tokens, min(budget.seconds, 30))
            if (result["verdict"] == "pass" and result["cost_usd"] <= budget.usd
                    and result["tokens"] <= budget.tokens):
                return result["summary"]
            return "unknown"
        return phone.alert(args.export, diagnose)
    return live(args.issue, budget)


if __name__ == "__main__":
    try:
        output = main()
    except sqlite3.IntegrityError:
        raise SystemExit("Run already exists. Inspect with trace before using resume.")
    except (ValueError, KeyError, OSError, RuntimeError, subprocess.SubprocessError) as error:
        raise SystemExit(f"Stopped ({type(error).__name__}). Check prerequisites and private trace.")
    print(json.dumps(output, indent=2))
