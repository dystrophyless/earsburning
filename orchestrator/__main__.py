"""Command entry points. Live actions require explicit selection and positive limits."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import time
import uuid

from . import bb, diagnostics, phone, preflight
from .backend import ClaudeCli
from .checks import verify
from .delivery import Delivery, ci_outcome
from .graph import ACTIVE, Budget, Journal, run
from .proof import proof
from .recovery import recover_overflow

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / ".runs"


def report(state):
    return {key: state[key] for key in (
        "stage", "issue", "tokens", "cost_usd", "retries", "pr_url", "dev_url", "ci", "summary", "estimated",
        "qa_status", "dev_superseded",
    ) if key in state}


def agent_for(tree):
    return bb.BbAgent(tree) if bb.mode() == "bb" else ClaudeCli(tree, roles=bb.live_routes())


def live(issue, budget=None, *, preview_only=False, intake=None, progress=None):
    mode = bb.mode()
    delivery = Delivery(ROOT, issue)
    file = RUNS / f"issue-{issue}.sqlite3"
    if budget is None and not file.exists():
        raise ValueError("No checkpoint")
    with closing(Journal(file)) as journal:
        if budget is not None:
            journal.start(delivery.read_issue(), budget, mode, intake=intake)
        state = journal.load()
        if not state or state["mode"] != mode or state["issue"] != issue or state["pending"]:
            raise RuntimeError("Missing, mismatched or interrupted run")
        if preview_only and state["stage"] not in ("await_dev", "await_human"):
            raise RuntimeError("No preview to verify")
        if state["stage"] == "await_dev" or preview_only:
            started = time.time()
            if state["stage"] == "await_dev":
                # Read-only: the checks of the exact published SHA, re-read on every resume.
                # One read per resume or phone recheck; the bounded wait happens only at publish.
                previous = state.get("ci")
                state["ci"] = delivery.ci(state["sha"], seconds=0)
                outcome, failed = ci_outcome(state["ci"])
                event = dict(id=uuid.uuid4().hex, started=started, stage="await_dev", ci=state["ci"],
                             tokens=0, cost_usd=0)
                if failed:
                    state.update(stage="escalate", summary="CI failed: " + ", ".join(failed))
                    journal.save(state, dict(event, ended=time.time(), target="escalate",
                                             reason=state["summary"]))
                    return report(state)
            url = delivery.recheck(state["pr_url"], state["sha"])
            if url == "" and callable(preview_for := getattr(delivery, "preview_for", None)):
                preview_url = preview_for(state["sha"])
                if isinstance(preview_url, str):
                    url = preview_url
            if url and callable(superseded := getattr(delivery, "superseded", None)):
                dev_superseded = superseded(state["sha"])
                if isinstance(dev_superseded, bool):
                    state["dev_superseded"] = dev_superseded
            if state["stage"] == "await_dev":
                if url and outcome == "pass":
                    state.update(stage="await_human", dev_url=url)
                elif state["ci"] == previous:
                    return report(state)  # nothing changed; keep the trace free of repeated polls
                journal.save(state, dict(event, ended=time.time(), target=state["stage"],
                                         reason="DEV deployment confirmed" if state["stage"] == "await_human"
                                         else "CI and DEV still pending"))
        if state["stage"] not in ACTIVE:
            return report(state)
        image = os.environ["EB_CHECK_IMAGE"]
        if mode == "bb":
            bb.check_catalog(bb.routes())
        elif bb.live_routes() and not shutil.which("claude"):
            raise RuntimeError("Missing Claude CLI")
        if not all(shutil.which(tool) for tool in ("gitleaks", "docker")):
            raise RuntimeError("Missing prerequisites")
        # Fail before agent spend if the pinned environment cannot run the baseline.
        tree = delivery.prepare()
        seconds = state["limits"]["seconds"]
        def checks():
            return verify(tree, image, seconds)

        first_review = state["stage"] == "intake" or (state["stage"] == "pm" and state["revision"] == 0)
        if first_review and any(c["exit_code"] for c in checks()):
            raise RuntimeError("Baseline verification failed")
        result = run(journal, delivery, agent_for(tree), checks, mode, progress=progress)
        return report(result)


def main():
    diagnostics.configure(RUNS)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("roles", help="Validate and list the repository role policy offline")
    commands.add_parser("bb-check", help="Verify the role catalog in this bb environment")
    commands.add_parser("proof", help="Offline exercise with scripted roles and real assertions")
    recover = commands.add_parser("recover", help="Reopen a legacy PM overflow checkpoint for resume")
    recover.add_argument("issue", type=int)
    for name in ("start", "resume", "trace", "retire", "phone", "alert"):
        cmd = commands.add_parser(name)
        is_phone = name == "phone"
        if name in ("start", "resume", "trace", "retire"):
            cmd.add_argument("issue", type=int)
        if name == "retire":
            cmd.add_argument("node_id")
        if name == "alert":
            cmd.add_argument("export", type=Path)
        if name in ("start", "phone", "alert"):
            cmd.add_argument("--tokens", required=not is_phone, type=int, default=1_000_000 if is_phone else None)
            cmd.add_argument("--usd", required=not is_phone, type=float, default=5.0 if is_phone else None)
            cmd.add_argument("--seconds", type=int, default=300)
            cmd.add_argument("--retries", type=int, default=2)
        if name in ("start", "phone"):
            cmd.add_argument("--turn-tokens", type=int, default=25_000 if is_phone else 0)
            cmd.add_argument("--turn-usd", type=float, default=0.25 if is_phone else 0.0)
            cmd.add_argument("--turn-max-tokens", type=int, default=250_000 if is_phone else 0)
            cmd.add_argument("--turn-max-usd", type=float, default=1.0 if is_phone else 0.0)
    args = parser.parse_args()
    if args.command == "roles":
        bb.routes()
        return bb.policy()
    if args.command == "bb-check":
        bb.routes()
        return bb.check_catalog(bb.policy())
    if args.command == "proof":
        return proof()
    if args.command in ("trace", "retire", "recover"):
        path = RUNS / f"issue-{args.issue}.sqlite3"
        if not path.exists():
            raise ValueError("Missing run")
        with closing(Journal(path)) as journal:
            if args.command == "retire":
                journal.retire(args.node_id)
            elif args.command == "recover":
                recover_overflow(journal)
            return {"state": report(journal.load()), "events": journal.history(),
                    "pending": journal.load()["pending"]}
    if args.command == "resume":
        return live(args.issue)
    budget = Budget(
        args.tokens, args.usd, args.retries, args.seconds,
        getattr(args, "turn_tokens", 0), getattr(args, "turn_usd", 0.0),
        getattr(args, "turn_max_tokens", 0), getattr(args, "turn_max_usd", 0.0),
    )
    if args.command == "phone":
        if min(budget.turn_tokens, budget.turn_usd, budget.turn_max_tokens, budget.turn_max_usd) == 0:
            raise ValueError("Invalid run limits")
        mode = bb.mode()
        if mode == "bb":
            bb.planning_rate()
            bb.excluded_providers()
        gated = mode in ("live", "bb")  # bb.mode() only returns these; other values are offline stubs
        try:
            if gated:
                preflight.run(ROOT, mode, baseline=True, seconds=budget.seconds)
        except preflight.PreflightError as error:
            raise SystemExit(f"Preflight failed: {error.check}. Private diagnostic in .runs/diagnostics.log.") from None
        return phone.poll(lambda n, intake, progress: live(n, budget, intake=intake, progress=progress), RUNS,
                          agent=agent_for(ROOT), budget=budget, mode=mode,
                          recheck=lambda n: live(n, preview_only=True),
                          preflight=lambda: preflight.run(ROOT, bb.mode(), baseline=False, seconds=budget.seconds))
    if args.command == "alert":
        def diagnose(event):
            result = agent_for(ROOT)(
                "incident", {"issue": event}, budget.usd, budget.tokens, min(budget.seconds, 30))
            if (result["verdict"] == "pass" and result["cost_usd"] <= budget.usd
                    and result["tokens"] <= budget.tokens):
                return result["summary"]
            return "unknown"
        return phone.alert(args.export, diagnose)
    return live(args.issue, budget)


if __name__ == "__main__":
    try:
        print(json.dumps(main(), indent=2))
    except Exception as error:
        name = sys.argv[1] if len(sys.argv) > 1 else ""
        if name not in ("phone", "start", "resume", "trace", "retire", "recover", "alert", "proof", "roles", "bb-check"):
            name = "other"
        diagnostics.record_once(error, "cli:" + name, "exception")
        where = " Private diagnostic in .runs/diagnostics.log."
        if isinstance(error, sqlite3.IntegrityError):
            raise SystemExit("Run already exists. Inspect with trace before using resume." + where) from None
        if isinstance(error, RuntimeError):
            for message in (
                "Incomplete bb context", "Run in a bb project thread", "Set a positive bb planning rate",
                *(f"Unavailable model or reasoning for {role}" for role in bb.ROLE_PROMPTS),
            ):
                if error.args == (message,):
                    raise SystemExit(message + where) from None
        error_type = type(error).__name__
        if error_type not in diagnostics.ERROR_TYPES:
            error_type = "other"
        raise SystemExit(f"Stopped ({error_type}). Check prerequisites and private trace. "
                         "Private diagnostic in .runs/diagnostics.log.") from None
