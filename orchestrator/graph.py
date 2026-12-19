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
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path

from . import bb, sdd, tasks
from .backend import MALFORMED
from .delivery import Delivery, ci_outcome


@dataclass(frozen=True)
class Budget:
    tokens: int
    usd: float
    retries: int = 2
    seconds: int = 300
    turn_tokens: int = 0
    turn_usd: float = 0.0
    turn_max_tokens: int = 0
    turn_max_usd: float = 0.0

    def __post_init__(self):
        if (type(self.tokens) is not int or self.tokens < 1
                or type(self.usd) not in (int, float) or not math.isfinite(self.usd)
                or self.usd <= 0 or type(self.retries) is not int
                or not 0 <= self.retries <= 10 or type(self.seconds) is not int
                or not 1 <= self.seconds <= 3600):
            raise ValueError("Invalid run limits")
        whole = (self.turn_tokens, self.turn_max_tokens)
        money = (self.turn_usd, self.turn_max_usd)
        if (any(type(v) is not int or v < 0 for v in whole)
                or any(type(v) not in (int, float) or not math.isfinite(v) or v < 0 for v in money)
                or any(v > self.tokens for v in whole) or any(v > self.usd for v in money)):
            raise ValueError("Invalid run limits")


def turn_refused(budget, agent, tokens, usd):
    """Why the next agent turn must not start, or None. Never calls the agent."""
    if tokens < max(1, budget.turn_tokens) or usd < max(0.0001, budget.turn_usd):
        return "Below the per-turn minimum"
    if (not getattr(agent, "caps_spend", True)
            and (tokens < budget.turn_max_tokens or usd < budget.turn_max_usd)):
        return "Below one uncapped turn"
    return None


# Fixed shape errors of bb replies. Anything else keeps propagating.
BB_MALFORMED = ("Invalid role verdict", "Invalid summary", "Missing bb verdict")


NEXT = {"intake": "pm", "pm": "consistency_review",
        "consistency_review": "dev",
        "dev": "qa", "qa": "deploy_dev"}
ACTIVE = set(NEXT) | {"deploy_dev"}
SECRET = re.compile(
    r"(?i)(?:\b(?:gh[pousr]_|github_pat_|sk-|AKIA)[a-z0-9_-]{8,}"
    r"|\d{6,}:[\w-]{20,}|[\"']?(?:token|key|password|secret|authorization)[\"']?\s*[:=]\s*(?:(?:bearer|basic)\s+)?(?:\"(?:\\[\s\S]|[^\"\\])*\"?|'(?:\\[\s\S]|[^'\\])*'?|\S+)"
    r"|bearer\s+\S+|-----BEGIN [^-]*PRIVATE KEY-----[\s\S]*)"
)


def helper(name, func):
    # Load the reviewed implementation from the runner, never the agent worktree.
    skills = Path(__file__).resolve().parents[1] / ".agents" / "skills"
    return runpy.run_path(str(skills / name / "scripts" / "check.py"))[func]


def initial_state(budget, mode):
    state = dict(stage="intake", mode=mode, limits=asdict(budget), tokens=0, cost_usd=0,
                 retries=0, outputs={}, revision=0, pending=None, summary="Ready")
    if mode == "bb":
        state.update(estimated=True, roles=bb.routes(), threads=[], rate=bb.planning_rate(),
                     excluded=bb.excluded_providers())
    return state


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

    def start(self, issue, budget, mode, *, intake=None):
        if (type(issue.get("number")) is not int or issue["number"] < 1
                or not issue.get("labels") or not issue.get("body")
                or not issue.get("title")):
            raise ValueError("Expected a labeled Issue")
        state = initial_state(budget, mode)
        events = []
        if intake is not None:
            prior, events = intake
            if (prior["stage"] != "pm" or prior["pending"] or not events
                    or events[-1]["target"] != "pm" or prior["issue_hash"] != fingerprint(issue)
                    or any(prior.get(k) != state.get(k) for k in ("mode", "limits", "roles", "rate", "excluded"))
                    or prior["tokens"] >= budget.tokens or budget.usd - prior["cost_usd"] < 0.0001):
                raise ValueError("Invalid phone Intake handoff")
            state = prior.copy()
        state.update(issue=issue["number"], issue_hash=fingerprint(issue))
        with self.db:
            self.db.execute("INSERT INTO run VALUES(1,?)", (json.dumps(state),))
            self.db.executemany("INSERT INTO trace VALUES(?)", [(json.dumps(e),) for e in events])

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


def review_result(verdict, summary):
    """Only concrete blocking categories can request another planning pass."""
    if verdict == "pass" and summary == "OK":
        return "pass", []
    findings = json.loads(summary)
    if not isinstance(findings, list) or not 1 <= len(findings) <= 5:
        raise ValueError("Expected one to five findings")
    kinds = {"note", "missing_requirement", "incompatible_contract", "security",
             "data_loss", "unverifiable_core"}
    for row in findings:
        if (not isinstance(row, dict) or set(row) != {"kind", "ref", "impact", "fix"}
                or not all(isinstance(v, str) and v.strip() for v in row.values())
                or row["kind"] not in kinds):
            raise ValueError("Invalid consistency finding")
    blockers = [r for r in findings if r["kind"] != "note"]
    return ("blocked" if blockers else "pass_with_notes"), blockers


def verify_bb(state, stage, result):
    """The dispatcher may use only the pinned primary or the pinned fallback, once per thread."""
    actual = result.get("execution", {})
    thread = actual.get("thread", "")
    chosen = actual.get("route")
    expected = (dict(bb.candidates(state["roles"][stage])[("primary", "fallback").index(chosen)],
                     thread=thread, route=chosen) if chosen in ("primary", "fallback") else None)
    if (not re.fullmatch(r"thr_[a-zA-Z0-9_-]+", thread)
            or thread in state["threads"] or actual != expected
            or actual.get("provider") in state.get("excluded", ())
            or not result.get("estimated")):
        raise RuntimeError("Unverified bb role")
    state["threads"].append(thread)
    return actual


PM_STEPS = ("specification", "plan", "tasks")
PM_PLAN = "\n## Implementation plan\n"
PM_LIMIT = 12000


def pm_overflow(state, budget, n):
    if n <= PM_LIMIT:
        return None
    reason = f"PM output too long: {n} > {PM_LIMIT} characters"
    if state["retries"] >= budget.retries:
        return "escalate", reason + "; retry limit reached"
    if state["tokens"] >= budget.tokens or budget.usd - state["cost_usd"] < 0.0001:
        return "budget_exhausted", reason + "; no remaining allowance"
    state["retries"] += 1
    state["outputs"]["implementation_plan"] = (
        f"{reason}. Keep acceptance criteria verbatim. Shorten the goal, plan and task goals. "
        "Never truncate."
    )
    return "pm", reason


def charge(state, stage, result, record):
    """Count one agent turn against the run budget and bind its verified bb route."""
    validate(result)
    state["tokens"] += result["tokens"]
    state["cost_usd"] = round(state["cost_usd"] + result["cost_usd"], 10)
    if state["mode"] == "bb":
        record["execution"] = verify_bb(state, stage, result)
        record["estimated"] = True
        record["rate"] = state["rate"]
        record["token_classes"] = result.get("token_classes")
        record["provider_model"] = result.get("provider_model")


def original_criteria(issue):
    return [c.strip() for c in re.findall(r"(?m)^[ \t]*[-*] \[[ xX]\][ \t]+(.+)$", issue["body"])]


def groom(issue, spec):
    return helper("eb-groom-issue", "groom")({
        "number": issue["number"], "state": "OPEN",
        "labels": [{"name": label} for label in issue["labels"]],
        "body": "## Description\n" + issue["title"] + "\n" + spec,
    })


def accept_spec(text, issue):
    """The specification turn: four ordered sections and every original criterion verbatim."""
    spec = text.replace("\r\n", "\n").split(PM_PLAN)[0].strip()
    tasks.shared_sections(spec)
    criteria = groom(issue, spec)["criteria"]
    if any(c not in criteria for c in original_criteria(issue)):
        raise LookupError("PM omitted an original criterion")
    return spec


def accept_plan(text):
    """The plan turn: a UI declaration and a technical plan. Task cards come next."""
    text = tasks.BLOCK.sub("", text.replace("\r\n", "\n")).strip()
    sections = re.split(r"(?m)^## Implementation plan[ \t]*$", text)
    if len(sections) > 2:
        raise ValueError("Repeated implementation plan heading")
    if len(sections) == 2:
        prefix, body = (part.strip() for part in sections)
        if prefix.startswith("## Goal\n"):
            tasks.shared_sections(prefix)  # legacy combined specification and plan
            prefix = ""
        if prefix and prefix not in ("UI: none", "UI: required"):
            raise ValueError("Unexpected text before implementation plan")
        text = (prefix + "\n" + body).strip()
    ui, _, body = text.partition("\n")
    if (ui.strip() not in ("UI: required", "UI: none") or not body.strip()
            or re.search(r"(?m)^[ \t]*UI:[ \t]*(?:none|required)[ \t]*$", body)):
        raise ValueError("Missing UI declaration or plan")
    return ui.strip() + "\n" + body.strip()


def accept_tasks(text):
    """The task turn: only the task blocks. Card rules are checked by tasks.parse."""
    return "\n".join("```json tasks\n" + found + "\n```" for found in tasks.BLOCK.findall(text))


def complete_card(card):
    """True when every required task field is present with real content. Limits are checked later."""
    def words(value):
        return isinstance(value, str) and bool(value.strip())

    def listed(value, item):
        return isinstance(value, list) and bool(value) and all(map(item, value))

    return (isinstance(card, dict) and set(card) == tasks.KEYS and words(card["id"])
            and words(card["goal"]) and listed(card["files"], words) and listed(card["tests"], words)
            and listed(card["criteria"], lambda c: type(c) is int)
            and isinstance(card["depends"], list) and all(words(d) for d in card["depends"]))


def malformed_error(exc):
    return isinstance(exc, json.JSONDecodeError) or (
        type(exc) is RuntimeError and str(exc) in BB_MALFORMED)


def charge_failed(state, record, exc):
    """Charge the usage a malformed reply carried. Its exact total may still be unknown."""
    record["usage_unknown"] = True
    state["pending"]["usage_unknown"] = True
    usage = bb.failed_usage(exc)
    tokens = cost = 0
    if state["mode"] == "bb" and usage:
        tokens = sum(turn["tokens"] for turn in usage)
        cost = round(sum(bb.price(t["tokens"], t["token_classes"], state["rate"]) for t in usage), 10)
        record.update(failed_usage=usage, estimated=True, rate=state["rate"])
        state["pending"].update(estimated=True, rate=state["rate"])
        state["tokens"] += tokens
        state["cost_usd"] = round(state["cost_usd"] + cost, 10)
    record.update(ended=time.time(), verdict="fail", tokens=tokens, cost_usd=cost)
    return tokens, cost


def pm_turns(state, agent, context, issue, budget):
    """Write the specification, plan and task cards in three separate turns.

    Each turn receives only the accepted output of the earlier turns and is validated before
    the next one starts. A task repair keeps the accepted specification and plan.
    Returns (stop, result, accepted): a graph decision, or the result for the common PM handling.
    """
    compact = state.get("compact") is True
    accepted = dict(state.pop("pm_accepted", None) or {})
    if compact:
        context = dict(context, compact=True)
        if not accepted:
            if state.get("pm_passes", 0) >= 2:
                return ("escalate", "PM retry limit reached"), None, None
            state["pm_passes"] = state.get("pm_passes", 0) + 1
    records = state["pending"].setdefault("pm_steps", [])
    total = dict(tokens=0, cost_usd=0)
    for name in PM_STEPS:
        if name in accepted:
            continue
        repaired = False
        while True:
            tokens, usd = budget.tokens - state["tokens"], budget.usd - state["cost_usd"]
            why = turn_refused(budget, agent, tokens, usd)
            if why:
                return ("budget_exhausted", why), None, None
            record = dict(step=name, started=time.time())
            records.append(record)
            ask = dict(context, pm_step=name, accepted=dict(accepted))
            if repaired:
                ask["repair"] = True
            bad = None
            try:
                result = agent("pm", ask, usd, tokens, budget.seconds)
            except Exception as exc:
                if not (compact and malformed_error(exc)):
                    raise
                bad = exc
                spent = charge_failed(state, record, exc)
                if state["tokens"] > budget.tokens or state["cost_usd"] > budget.usd:
                    return ("budget_exhausted", "Provider exceeded allowance, output discarded"), None, None
            if bad is None:
                charge(state, "pm", result, record)
                spent = (result["tokens"], result["cost_usd"])
                record.update(ended=time.time(), verdict=result["verdict"], tokens=result["tokens"],
                              cost_usd=result["cost_usd"])
            total["tokens"] += spent[0]
            total["cost_usd"] = round(total["cost_usd"] + spent[1], 10)
            if state["mode"] == "bb":
                state["pending"].update(estimated=True, rate=state["rate"],
                                        execution=[r["execution"] for r in records if "execution" in r])
            if bad is None:
                if (result["verdict"] != "pass" or result.get("fatal") or state["tokens"] > budget.tokens
                        or state["cost_usd"] > budget.usd):
                    if not (compact and result["verdict"] != "pass" and not result.get("fatal")
                            and result["summary"] in MALFORMED
                            and state["tokens"] <= budget.tokens and state["cost_usd"] <= budget.usd):
                        return None, result, None
                    bad = True
                else:
                    text = result["summary"]
                    if SECRET.sub("[redacted]", text) != text:
                        return ("escalate", "Sensitive planner output"), None, None
                    try:
                        accepted[name] = (accept_spec(text, issue) if name == "specification" else
                                          accept_plan(text) if name == "plan" else accept_tasks(text))
                        if compact and name == "tasks":
                            # A missing or unparseable task block is a malformed reply, not a task rule error.
                            found = tasks.BLOCK.findall(text)
                            if len(found) != 1:
                                raise ValueError("Expected exactly one task block")
                            cards = json.loads(found[0])
                            if not isinstance(cards, list) or not all(map(complete_card, cards)) or not cards:
                                raise ValueError("Task cards lack the required fields")
                    except LookupError:
                        return ("clarify", "PM omitted an original criterion"), None, None
                    except ValueError:
                        if not compact:
                            return ("escalate", f"Malformed PM {name}"), None, None
                        bad = True
            if bad is None:
                record["accepted"] = True
                break
            if repaired:
                return ("escalate", "Malformed PM reply"), None, None
            record["repair"] = True
            repaired = True
    summary = accepted["specification"] + PM_PLAN + accepted["plan"] + "\n" + accepted["tasks"]
    return None, dict(total, verdict="pass", summary=summary), accepted


def spec_chars(state, issue):
    return len(state["outputs"].get("pm", "")) + len(json.dumps(issue, ensure_ascii=False))


def wave(state, delivery, agent, issue, budget, tokens, usd):
    """Run the next independent tasks in parallel, each in its own worktree copy.

    Only a task's own changes reach the candidate, so tasks cannot overwrite each other.
    """
    batch = tasks.ready(state["tasks"], state["task_status"])
    if not batch:
        return "escalate", "No runnable task"
    fixed = spec_chars(state, issue)
    if any(tasks.size(task, delivery.tree_path(), fixed) > tasks.CONTEXT_TOKENS for task in batch):
        return "escalate", "A task outgrew one context window"
    if not getattr(agent, "caps_spend", True):
        # No per-call cap: run only as many tasks as the allowance covers at one full turn each.
        fits = len(batch)
        if budget.turn_max_tokens:
            fits = min(fits, tokens // budget.turn_max_tokens)
        if budget.turn_max_usd:
            fits = min(fits, int(usd // budget.turn_max_usd))
        if fits < 1:
            return "budget_exhausted", "Below one uncapped turn"
        batch = batch[:fits]
    share_tokens, share_usd = tokens // len(batch), usd / len(batch)
    if turn_refused(budget, object(), share_tokens, share_usd):
        return "budget_exhausted", "Below the per-turn minimum"
    pm = state["outputs"]["pm"]
    shared = tasks.shared_sections(pm)
    criteria = state["plan"]["criteria"]
    reference = {key: issue[key] for key in ("number", "title")}

    def inputs(task):
        """Use original criterion numbers across task cards, PM text and QA findings."""
        assigned = "\n".join(f"{n}. {criteria[n - 1]}" for n in task["criteria"])
        spec = {"pm": pm if task["id"].startswith("fix-") else
                f"{shared}\n## Assigned acceptance criteria\n{assigned}"}
        report = state.get("qa_report")
        if report and not task["id"].startswith("fix-"):
            spec["qa"] = tasks.findings(report, state["plan"]["criteria"], task)
        elif "qa" in state["outputs"]:
            spec["qa"] = state["outputs"]["qa"][:tasks.QA_CHARS]
        return spec

    def one(task):
        context = dict(issue=reference, outputs=inputs(task), task=task, attempt=state["retries"] + 1, checks=[])
        with delivery.isolate() as copy:
            before = delivery.changes(copy)
            if state["mode"] == "bb" and isinstance(delivery, Delivery):
                sources = tasks.dev_sources(copy, task["files"], before)
                context["dev_sources"] = {name: SECRET.sub("[redacted]", text)
                                          for name, text in sources.items()}
            result = agent.at(copy)("dev", context, share_usd, share_tokens, budget.seconds)
            try:
                return result, tasks.delta(before, delivery.changes(copy), lambda n: delivery.read(copy, n))
            except Exception as exc:  # keep the result so its usage and evidence are recorded
                return result, exc

    with ThreadPoolExecutor(max_workers=len(batch)) as pool:
        futures = [pool.submit(one, task) for task in batch]
    state["pending"]["tasks"] = [task["id"] for task in batch]
    outcomes, errors, executions, classes = [], [], [], []
    # Charge and verify every task before deciding, so no spend or evidence is lost.
    for task, future in zip(batch, futures):
        try:
            result, changes = future.result()
            validate(result)
            state["tokens"] += result["tokens"]
            state["cost_usd"] = round(state["cost_usd"] + result["cost_usd"], 10)
            if state["mode"] == "bb":
                executions.append(verify_bb(state, "dev", result))
                classes.append(result.get("token_classes"))
            if isinstance(changes, Exception):
                raise changes
            outcomes.append((task, result, changes))
        except Exception as exc:
            errors.append(exc)
    if state["mode"] == "bb":
        state["pending"].update(execution=executions, estimated=True, rate=state["rate"],
                                token_classes=classes)
    if errors:
        error = errors[0]
        bb.combine_failures(error, errors)
        raise error
    if state["tokens"] > budget.tokens or state["cost_usd"] > budget.usd:
        return "budget_exhausted", "Provider exceeded allowance, output discarded"
    if any(result.get("fatal") for _, result, _ in outcomes):
        raise RuntimeError("Agent invocation failed")
    for task, result, changes in outcomes:
        if tasks.outside(task, changes):
            return "escalate", f"Task {task['id']} changed files it does not own"
        if result["verdict"] != "pass":
            return "escalate", f"Task {task['id']} did not pass"
    notes = state["outputs"].get("dev", "")
    for task, result, changes in outcomes:
        delivery.apply(changes)
        state["task_status"][task["id"]] = "done"
        notes += f"\n### {task['id']}\n" + SECRET.sub("[redacted]", result["summary"])[:4000]
    state["outputs"]["dev"] = notes[-12000:]
    if any(value == "pending" for value in state["task_status"].values()):
        return "dev", f"Wave {', '.join(t['id'] for t in batch)} done"
    return "qa", "All tasks done"


def stage_attempt(state):
    correction = int(bool(state.get("review_blockers")))
    if state["stage"] == "consistency_review":
        return 1 + correction
    return 1 + state["retries"] + (correction if state["stage"] == "pm" else 0)


def step(state, delivery, agent, checks, issue, budget):
    stage = state["stage"]
    if state["mode"] == "bb":
        if (state["roles"] != bb.routes() or state["rate"] != bb.planning_rate()
                or state.get("excluded") != bb.excluded_providers()):
            return "escalate", "Routing or metering changed"
    if fingerprint(issue) != state["issue_hash"]:
        return "clarify", "Issue changed during review"
    if stage == "deploy_dev":
        proof = [f"QA PASS. {len(state['plan']['criteria'])} criteria verified.",
                 f"Reviewed changes SHA-256: {state['digest']}"]
        proof.extend(f"- {c['command']} (exit {c['exit_code']})" for c in state["checks"])
        result = delivery.publish("\n".join(proof), state["digest"])
        pr_url, sha = result.get("pr_url", ""), result.get("sha", "")
        state.update(pr_url=pr_url, dev_url=result.get("dev_url", ""), sha=sha, ci=result.get("ci", []))
        state["pending"]["ci"] = state["ci"]
        status = "skipped"
        if state.get("compact") and callable(getattr(delivery, "attest", None)) and pr_url and sha:
            status = delivery.attest(pr_url, sha)
        state["qa_status"] = state["pending"]["qa_status"] = status
        if status == "refused":
            return "escalate", "Independent QA status refused"
        if status == "failed":
            state["dev_url"] = ""
            return "await_dev", "Independent QA status not posted"
        if (not state["dev_url"] and status in ("posted", "exists")
                and callable(getattr(delivery, "preview_for", None))):
            state["dev_url"] = delivery.preview_for(sha)
        if state["dev_url"] and callable(getattr(delivery, "superseded", None)):
            state["dev_superseded"] = bool(delivery.superseded(sha))
        failed = ci_outcome(state["ci"])[1]
        if failed:
            return "escalate", "CI failed: " + ", ".join(failed)
        pending = "ci" in result and ci_outcome(state["ci"])[0] == "pending"
        return ("await_human" if state["dev_url"] and not pending else "await_dev"), "QA PASS"

    tokens = budget.tokens - state["tokens"]
    usd = budget.usd - state["cost_usd"]
    if why := turn_refused(budget, agent, tokens, usd):
        return "budget_exhausted", why

    if stage == "dev":
        if not state.get("consistency_passed"):
            return "escalate", "Missing consistency review"
        return wave(state, delivery, agent, issue, budget, tokens, usd)
    context = dict(issue=issue, outputs=state["outputs"].copy(),
                   attempt=stage_attempt(state), checks=[])
    if stage == "pm" and state.get("project_evidence"):
        context["project_evidence"] = state["project_evidence"]
    if stage == "qa":
        sdd.materialize(delivery.tree_path(), state)
        if state["mode"] in ("live", "bb") and isinstance(delivery, Delivery):
            delivery.verify_artifacts(sdd.artifacts(state))
        state["digest"] = delivery.snapshot()
        context["checks"] = checks()
        if not context["checks"]:
            raise ValueError("No independent checks")
        state["checks"] = [{"command": c["command"], "exit_code": c["exit_code"]}
                           for c in context["checks"]]

    if state["mode"] == "bb" and stage in ("consistency_review", "qa") and isinstance(delivery, Delivery):
        context["review_sources"] = {name: SECRET.sub("[redacted]", text)
                                     for name, text in delivery.review_sources(state["tasks"]).items()}
    if stage in ("consistency_review", "pm") and state.get("review_blockers"):
        context["outputs"]["consistency_review"] = state["review_blockers"]
    readonly = stage in ("pm", "consistency_review") or (state["mode"] == "bb" and stage not in ("dev", "qa"))
    before = delivery.snapshot() if readonly else None
    if stage == "pm":
        stop, result, accepted = pm_turns(state, agent, context, issue, budget)
        if stop:
            return stop
    else:
        result = agent(stage, context, usd, tokens, budget.seconds)
        charge(state, stage, result, state["pending"])
    if readonly and before != delivery.snapshot():
        return "escalate", "Read-only role changed the workspace"
    if state["tokens"] > budget.tokens or state["cost_usd"] > budget.usd:
        return "budget_exhausted", "Provider exceeded allowance, output discarded"

    if result.get("fatal"):
        raise RuntimeError("Agent invocation failed")
    verdict = result["verdict"]
    if stage == "pm" and verdict == "pass":
        overflow = pm_overflow(state, budget, len(result["summary"]))
        if overflow:
            return overflow
    summary = SECRET.sub("[redacted]", result["summary"])[:12000]
    if stage == "qa":
        if delivery.snapshot() != state["digest"]:
            return "escalate", "Workspace changed during QA"
        failed = [c for c in context["checks"] if c["exit_code"] != 0]
        if failed:
            verdict = "fail"
            summary = "Failed automated checks: " + SECRET.sub("[redacted]", str(failed))[:4000]
        elif verdict != "pass":
            report = tasks.rows(result["summary"], state["plan"]["criteria"])
            if report:
                # Keep only the fields the QA contract defines, redacted and within the size cap.
                summary = tasks.fit([dict(criterion=r["criterion"], verdict=r["verdict"],
                                          evidence=SECRET.sub("[redacted]", r["evidence"])) for r in report], 12000,
                                    state["plan"]["criteria"])
    if verdict == "pass" and stage == "pm":
        try:
            if summary != result["summary"]:
                return "escalate", "Sensitive planner output"
            summary, ui, implementation = sdd.split(summary)
        except ValueError:
            return "escalate", "Malformed PM specification"
        plan = groom(issue, summary)
        if any(c not in plan["criteria"] for c in original_criteria(issue)):
            return "clarify", "PM omitted an original criterion"
        state["plan"] = plan
        state["outputs"]["pm"] = summary
        state["consistency_passed"] = False
        try:
            cards = tasks.parse(implementation, state["plan"]["criteria"], delivery.tree_path(),
                                spec_chars(state, issue))
            if state.get("compact") is True and (
                    len(cards) > 3 or any(len(card["goal"]) > 1000 for card in cards)):
                raise ValueError("Compact plans allow three task cards with goals under 1000 characters")
            state["tasks"] = cards
        except ValueError as exc:
            # The first rejection is a format repair that keeps the PM retry budget.
            if state.get("plan_repaired"):
                if state["retries"] >= budget.retries:
                    return "escalate", "Invalid task plan"
                state["retries"] += 1
            state["plan_repaired"] = True
            # Only the task turn is repeated. The accepted specification and plan stay fixed.
            state["pm_accepted"] = {k: accepted[k] for k in ("specification", "plan")}
            rejected = tasks.BLOCK.findall(implementation)
            state["outputs"]["implementation_plan"] = "\n".join([
                "Your task plan was rejected: " + str(exc)[:500],
                "Fix only this error and any other rule violations in the task block. Keep the spec, "
                "the technical plan and the other tasks unchanged. Do not re-explore the codebase.",
                *(["Rejected task block:", "```json tasks", rejected[0], "```"] if len(rejected) == 1 else []),
            ])
            return "pm", "Invalid task plan"
        if not sdd.design_ready(delivery.tree_path(), issue, ui, state["tasks"]):
            return "clarify", "UI needs an approved design and UI: required"
        state["ui"] = ui
        state["technical_plan"] = tasks.BLOCK.sub("", implementation).strip()
        state["outputs"]["implementation_plan"] = ui + "\n" + implementation
        state["task_status"] = {task["id"]: "pending" for task in state["tasks"]}
        state["outputs"].pop("dev", None)
    if verdict == "pass" and stage == "qa":
        report = {"issue": issue["number"], "sha": state["digest"],
                  "checks": json.loads(result["summary"]), "tests": state["checks"]}
        helper("eb-qa-evidence", "review")(state["plan"], report, state["digest"])
        # Validate structure first. Redact values individually to preserve JSON syntax.
        summary = tasks.fit([{
            "criterion": row["criterion"], "verdict": "PASS",
            "evidence": SECRET.sub("[redacted]", row["evidence"])[:2000]
        } for row in report["checks"]], 12000, state["plan"]["criteria"])
    if stage == "consistency_review":
        if len(result["summary"]) > 12000 or verdict not in ("pass", "fail"):
            return "escalate", "Invalid consistency review"
        try:
            decision, blockers = review_result(verdict, summary.strip())
        except ValueError:
            return "escalate", "Invalid consistency review"
        state["pending"]["review"] = decision
        state["outputs"][stage] = summary
        state["consistency_passed"] = not blockers
        if not blockers:
            state.pop("review_blockers", None)
            return NEXT[stage], decision
        if not budget.retries or state.get("review_blockers"):
            return "escalate", "Consistency blockers need human review"
        state["review_blockers"] = json.dumps(blockers, ensure_ascii=False)
        return "pm", "Plan needs correction"
    state["outputs"][stage] = summary
    if verdict == "pass":
        return NEXT[stage], f"{stage} passed"
    if verdict == "clarify":
        return "clarify", "Needs clarification"
    if stage == "intake" and verdict == "reject":
        return "rejected", "Request declined"
    if verdict == "fail" and stage in ("qa", "pm"):
        if state["retries"] >= budget.retries:
            return "escalate", "Retry limit reached"
        state["retries"] += 1
        if stage == "qa":
            tree, fixed = delivery.tree_path(), spec_chars(state, issue)
            report = None if failed else tasks.rows(result["summary"], state["plan"]["criteria"])
            # Keep only the checked fields, redacted, and only when the report drives selective retries.
            usable = report and any(r["verdict"] == "FAIL" for r in report)
            state["qa_report"] = [dict(criterion=r["criterion"], verdict=r["verdict"],
                                       evidence=SECRET.sub("[redacted]", r["evidence"])[:4000])
                                  for r in report] if usable else None
            # A failed command cannot be traced to one criterion, so it gets the fix-task path.
            again = tasks.reopen(state["tasks"], state["task_status"], state["plan"]["criteria"],
                                 None if failed else result["summary"], state["retries"],
                                 lambda task: tasks.size(task, tree, fixed) <= tasks.CONTEXT_TOKENS)
            return "dev", "QA failed: " + ", ".join(again)
        return "pm", f"{stage} failed"
    return "escalate", f"{stage} did not pass"


def finish_node(state, delivery, agent, checks, budget):
    """Account for one claimed node, including known spend on exceptions."""
    event = state["pending"]
    stage = state["stage"]
    tokens, cost = state["tokens"], state["cost_usd"]
    try:
        target, summary = step(state, delivery, agent, checks, delivery.read_issue(), budget)
    except Exception as exc:
        # Never persist subprocess output, raw API errors or credentials.
        target, summary = "escalate", f"{stage} stopped: {type(exc).__name__}"
        event["usage_unknown"] = True
        if state["mode"] == "bb" and (usage := bb.failed_usage(exc)):
            event.update(failed_usage=usage, estimated=True, rate=state["rate"])
            state["tokens"] += sum(turn["tokens"] for turn in usage)
            charge = sum(bb.price(turn["tokens"], turn["token_classes"], state["rate"]) for turn in usage)
            state["cost_usd"] = round(state["cost_usd"] + charge, 10)
    event.update(target=target, ended=time.time(), reason=summary,
                 tokens=state["tokens"] - tokens, cost_usd=round(state["cost_usd"] - cost, 10))
    if stage == "qa":
        event["checks"] = state.get("checks", [])
    state.update(stage=target, summary=summary, pending=None)


def _progress(progress, event):
    # Notifications are advisory. A failing callback never changes the run.
    if progress:
        try:
            progress(dict(event))
        except Exception:
            pass


def run(journal, delivery, agent, checks, mode, *, max_steps=None, progress=None):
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
                     attempt=stage_attempt(state))
        state["pending"] = event
        journal.save(state)
        _progress(progress, event)
        finish_node(state, delivery, agent, checks, budget)
        journal.save(state, event)
        _progress(progress, event)
        steps += 1
    return state
