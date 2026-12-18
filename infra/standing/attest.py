"""Emit an owner attestation after the managed journal reaches await_dev."""
import argparse
import json
from pathlib import Path
import sqlite3
from .deploy import REPO, QA, api, run


def attest(number):
    path = Path(".runs") / f"issue-{number}.sqlite3"
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    state = json.loads(db.execute("select data from run where id=1").fetchone()[0])
    db.close()
    sha = state["sha"]
    pr = state["pr_url"].split("/")[-1]
    row = api("pulls/" + pr)
    checks = state["checks"]
    verdicts = json.loads(state["outputs"]["qa"])
    if not (run("gh", "api", "user", "--jq", ".login") == "dystrophyless"
            and state["mode"] == "bb" and state["stage"] == "await_dev" and state["issue"] == number
            and state["consistency_passed"] and state["summary"] == "QA PASS"
            and checks and all(c["exit_code"] == 0 for c in checks)
            and [r["criterion"] for r in verdicts] == state["plan"]["criteria"]
            and all(r["verdict"] == "PASS" for r in verdicts)
            and row["head"]["repo"]["full_name"] == REPO and row["head"]["sha"] == sha
            and row["head"]["ref"] == f"issue-{number}/agent-delivery"
            and row["state"] == "open" and row["base"]["ref"] == "main"):
        raise ValueError("Review evidence is missing or stale")
    api("statuses/" + sha, state="success", context=QA, description="Independent managed review passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("issue", type=int)
    attest(parser.parse_args().issue)
