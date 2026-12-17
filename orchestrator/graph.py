"""A transactional, bounded graph. Operators inspect interrupted work before retrying."""
from __future__ import annotations

import hashlib
import json
import math
import re
import runpy
import sqlite3
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path

from . import bb


@dataclass(frozen=True)
class Budget:
    tokens: int
    usd: float
    retries: int = 2
    seconds: int = 300

    def __post_init__(self):
        if (type(self.tokens) is not int or self.tokens < 1
                or type(self.usd) not in (int, float) or not math.isfinite(self.usd)
                or self.usd <= 0 or type(self.retries) is not int
                or not 0 <= self.retries <= 10 or type(self.seconds) is not int
                or not 1 <= self.seconds <= 3600):
            raise ValueError("Invalid run limits")


NEXT = {"intake": "pm", "pm": "eng_review", "eng_review": "dev",
        "dev": "qa", "qa": "deploy_dev"}
ACTIVE = set(NEXT) | {"deploy_dev"}
SECRET = re.compile(
    r"(?i)(?:\b(?:gh[pousr]_|github_pat_|sk-|AKIA)[a-z0-9_-]{8,}"
    r"|\d{6,}:[\w-]{20,}|(?:token|key|password|secret|authorization)\s*[:=]\s*(?:(?:bearer|basic)\s+)?\S+"
    r"|bearer\s+\S+|-----BEGIN [^-]*PRIVATE KEY-----[\s\S]*)"
)


def helper(name, func):
    # Load the reviewed implementation from the runner, never the agent worktree.
    skills = Path(__file__).resolve().parents[1] / ".agents" / "skills"
    return runpy.run_path(str(skills / name / "scripts" / "check.py"))[func]


class Journal:
    """One durable checkpoint and one trace event per finished node, atomically."""

    def __init__(self, file: Path):
        file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.db = sqlite3.connect(file)
        with self.db:
            self.db.execute("CREATE TABLE IF NOT EXISTS run (id INTEGER PRIMARY KEY, data TEXT)")
            self.db.execute("CREATE TABLE IF NOT EXISTS trace (data TEXT)")

    def close(self):
        self.db.close()

    def load(self):
        row = self.db.execute("SELECT data FROM run WHERE id=1").fetchone()
        return json.loads(row[0]) if row else None

    def history(self):
        return [json.loads(r[0]) for r in self.db.execute("SELECT data FROM trace ORDER BY rowid")]

    def start(self, issue, budget, mode):
        if (type(issue.get("number")) is not int or issue["number"] < 1
                or not issue.get("labels") or not issue.get("body")
                or not issue.get("title")):
            raise ValueError("Expected a labeled Issue")
        state = dict(issue=issue["number"], stage="intake", mode=mode,
                     limits=asdict(budget), tokens=0, cost_usd=0, retries=0,
                     outputs={}, revision=0, pending=None, summary="Ready",
                     issue_hash=fingerprint(issue))
        if mode == "bb":
            state.update(estimated=True, roles=bb.routes(), threads=[],
                         rate=bb.planning_rate())
        with self.db:
            self.db.execute("INSERT INTO run VALUES(1,?)", (json.dumps(state),))

    def retire(self, node_id):
        """Record an interrupted operation as uncertain. Never repeat its side effects."""
        state = self.load()
        event = state.get("pending")
        if not event or event["id"] != node_id:
            raise ValueError("Pending node mismatch")
        reason = "Interrupted. Reconcile usage and external effects manually."
        event.update(target="escalate", ended=time.time(), reason=reason,
                     tokens=None, cost_usd=None, usage_unknown=True)
        state.update(stage="escalate", summary=reason, pending=None)
        self.save(state, event)

    def save(self, state, event=None):
        previous = state["revision"]
        state["revision"] += 1
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if self.load()["revision"] != previous:
                raise RuntimeError("Another runner advanced this Issue")
            self.db.execute("UPDATE run SET data=? WHERE id=1", (json.dumps(state),))
            if event:
                self.db.execute("INSERT INTO trace VALUES(?)", (json.dumps(event),))


def fingerprint(issue):
    data = {k: issue[k] for k in ("number", "title", "body", "labels")}
    data["labels"] = sorted(data["labels"])
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def validate(result):
    if (result["verdict"] not in ("pass", "fail", "clarify", "reject")
            or not isinstance(result["summary"], str) or not result["summary"].strip()
            or type(result["tokens"]) is not int or result["tokens"] < 0
            or type(result["cost_usd"]) not in (float, int)
            or not math.isfinite(result["cost_usd"]) or result["cost_usd"] < 0):
        raise ValueError("Malformed response")


def step(state, delivery, agent, checks, issue, budget):
    stage = state["stage"]
    if state["mode"] == "bb":
        if state["roles"] != bb.routes() or state["rate"] != bb.planning_rate():
            return "escalate", "Routing or metering changed"
    if fingerprint(issue) != state["issue_hash"]:
        return "clarify", "Issue changed during review"
    if stage == "deploy_dev":
        proof = [f"QA PASS. {len(state['plan']['criteria'])} criteria verified.",
                 f"Reviewed changes SHA-256: {state['digest']}"]
        proof.extend(f"- {c['command']} (exit {c['exit_code']})" for c in state["checks"])
        result = delivery.publish("\n".join(proof), state["digest"])
        state.update(pr_url=result["pr_url"], dev_url=result["dev_url"], sha=result["sha"])
        return ("await_human" if result["dev_url"] else "await_dev"), "QA PASS"

    tokens = budget.tokens - state["tokens"]
    usd = budget.usd - state["cost_usd"]
    if tokens <= 0 or usd < 0.0001:
        return "budget_exhausted", "No remaining allowance"

    context = dict(issue=issue, outputs=state["outputs"].copy(),
                   attempt=state["retries"] + 1, checks=[])
    if stage == "qa":
        state["digest"] = delivery.snapshot()
        context["checks"] = checks()
        if not context["checks"]:
            raise ValueError("No independent checks")
        state["checks"] = [{"command": c["command"], "exit_code": c["exit_code"]}
                           for c in context["checks"]]

    readonly = state["mode"] == "bb" and stage not in ("dev", "qa")
    before = delivery.snapshot() if readonly else None
    result = agent(stage, context, usd, tokens, budget.seconds)
    validate(result)
    state["tokens"] += result["tokens"]
    state["cost_usd"] = round(state["cost_usd"] + result["cost_usd"], 10)
    if state["mode"] == "bb":
        actual = result.get("execution", {})
        thread = actual.get("thread", "")
        chosen = actual.get("route")
        # The dispatcher may use only the pinned primary or the pinned fallback.
        expected = (dict(bb.candidates(state["roles"][stage])[("primary", "fallback").index(chosen)],
                         thread=thread, route=chosen) if chosen in ("primary", "fallback") else None)
        if (not re.fullmatch(r"thr_[a-zA-Z0-9_-]+", thread)
                or thread in state["threads"] or actual != expected
                or not result.get("estimated")):
            raise RuntimeError("Unverified bb role")
        state["pending"]["execution"] = actual
        state["pending"]["estimated"] = True
        state["pending"]["provider_model"] = result.get("provider_model")
        state["threads"].append(thread)
        if readonly and before != delivery.snapshot():
            return "escalate", "Read-only role changed the workspace"
    if state["tokens"] > budget.tokens or state["cost_usd"] > budget.usd:
        return "budget_exhausted", "Provider exceeded allowance, output discarded"

    if result.get("fatal"):
        raise RuntimeError("Agent invocation failed")
    verdict = result["verdict"]
    summary = SECRET.sub("[redacted]", result["summary"])[:12000]
    if stage == "qa":
        if delivery.snapshot() != state["digest"]:
            return "escalate", "Workspace changed during QA"
        failed = [c for c in context["checks"] if c["exit_code"] != 0]
        if failed:
            verdict = "fail"
            summary = "Failed automated checks: " + SECRET.sub("[redacted]", str(failed))[:4000]
    if verdict == "pass" and stage == "pm":
        plan = helper("eb-groom-issue", "groom")({
            "number": issue["number"], "state": "OPEN",
            "labels": [{"name": label} for label in issue["labels"]],
            "body": "## Description\n" + issue["title"] + "\n" + summary,
        })
        original = re.findall(r"(?m)^[ \t]*[-*] \[[ xX]\][ \t]+(.+)$", issue["body"])
        if any(c.strip() not in plan["criteria"] for c in original):
            return "clarify", "PM omitted an original criterion"
        state["plan"] = plan
    if verdict == "pass" and stage == "qa":
        report = {"issue": issue["number"], "sha": state["digest"],
                  "checks": json.loads(result["summary"]), "tests": state["checks"]}
        helper("eb-qa-evidence", "review")(state["plan"], report, state["digest"])
        # Validate structure first. Redact values individually to preserve JSON syntax.
        summary = json.dumps([{
            "criterion": row["criterion"], "verdict": "PASS",
            "evidence": SECRET.sub("[redacted]", row["evidence"])[:2000]
        } for row in report["checks"]])
    state["outputs"][stage] = summary
    if verdict == "pass":
        return NEXT[stage], f"{stage} passed"
    if verdict == "clarify":
        return "clarify", "Needs clarification"
    if stage == "intake" and verdict == "reject":
        return "rejected", "Request declined"
    if verdict == "fail" and stage in ("qa", "eng_review"):
        if state["retries"] >= budget.retries:
            return "escalate", "Retry limit reached"
        state["retries"] += 1
        return ("dev" if stage == "qa" else "pm"), f"{stage} failed"
    return "escalate", f"{stage} did not pass"


def run(journal, delivery, agent, checks, mode, *, max_steps=None):
    """Resume only committed boundaries. An uncertain external effect needs inspection."""
    state = journal.load()
    if state["mode"] != mode:
        raise ValueError("Cannot mix local proofs with live runs")
    budget = Budget(**state["limits"])
    steps = 0
    while state["stage"] in ACTIVE and (max_steps is None or steps < max_steps):
        if state["pending"]:
            raise RuntimeError("In-flight or interrupted node. Inspect before recovery.")
        stage = state["stage"]
        event = dict(id=uuid.uuid4().hex, stage=stage, started=time.time(),
                     attempt=state["retries"] + 1)
        state["pending"] = event
        journal.save(state)
        tokens, cost = state["tokens"], state["cost_usd"]
        try:
            target, summary = step(state, delivery, agent, checks, delivery.read_issue(), budget)
        except Exception as exc:
            # Never persist subprocess output, raw API errors or credentials.
            target, summary = "escalate", f"{stage} stopped: {type(exc).__name__}"
            event["usage_unknown"] = True
            known = getattr(exc, "known_tokens", 0)
            if state["mode"] == "bb" and type(known) is int and known > 0:
                state["tokens"] += known
                state["cost_usd"] = round(state["cost_usd"] + known * state["rate"] / 1_000_000, 10)
        event.update(target=target, ended=time.time(), reason=summary,
                     tokens=state["tokens"] - tokens, cost_usd=round(state["cost_usd"] - cost, 10))
        if stage == "qa":
            event["checks"] = state.get("checks", [])
        state.update(stage=target, summary=summary, pending=None)
        journal.save(state, event)
        steps += 1
    return state
