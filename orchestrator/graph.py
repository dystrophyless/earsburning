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

from . import bb, evidence, feedback, sdd, tasks
from .delivery import Delivery, ci_outcome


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
                 retries=0, outputs={}, revision=0, pending=None, summary="Ready",
                 run_id=uuid.uuid4().hex, qa_round=0)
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
        criteria = original_criteria(issue)
        if criteria:
            state["original_criteria"] = criteria
        if intake is not None:
            state["intake_passed"] = True
            if criteria:
                evidence.record_intake(state)
        with self.db:
            self.db.execute("INSERT INTO run VALUES(1,?)", (json.dumps(state),))
            self.db.executemany("INSERT INTO trace VALUES(?)", [(json.dumps(e),) for e in events])

    def retire(self, node_id):
        """Record an interrupted operation as uncertain. Never repeat its side effects."""
        state = self.load()
        event = state.get("pending")
        if not event or event["id"] != node_id:
            raise ValueError("Pending node mismatch")
        stage = state["stage"]
        reason = "Interrupted. Reconcile usage and external effects manually."
        event.update(target="escalate", ended=time.time(), reason=reason,
                     tokens=None, cost_usd=None, usage_unknown=True)
        state.update(stage="escalate", summary=reason, pending=None)
        if stage == "qa":
            round_number = event.get("qa_round", state.get("qa_round", 0) + 1)
            state["qa_round"] = round_number
            feedback.prepare(state, category="invocation", next_action="escalate",
                             checks=event.get("checks", ()), digest=event.get("digest"))
            event["target"] = "feedback"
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


def execution_session(state, result, execution, suffix):
    if state["mode"] == "bb":
        return (execution or {}).get("thread")
    if state["mode"] in evidence.OFFLINE:
        return f"offline:{state['pending']['id']}:{suffix}"
    return result.get("session_id")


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


def pm_turns(state, agent, context, issue, budget):
    """Write the specification, plan and task cards in three separate turns.

    Each turn receives only the accepted output of the earlier turns and is validated before
    the next one starts. A task repair keeps the accepted specification and plan.
    Returns (stop, result, accepted): a graph decision, or the result for the common PM handling.
    """
    accepted = dict(state.pop("pm_accepted", None) or {})
    records = state["pending"].setdefault("pm_steps", [])
    total = dict(tokens=0, cost_usd=0)
    for name in PM_STEPS:
        if name in accepted:
            continue
        tokens, usd = budget.tokens - state["tokens"], budget.usd - state["cost_usd"]
        if tokens <= 0 or usd < 0.0001:
            return ("budget_exhausted", "No remaining allowance"), None, None
        record = dict(step=name, started=time.time())
        records.append(record)
        result = agent("pm", dict(context, pm_step=name, accepted=dict(accepted)), usd, tokens, budget.seconds)
        charge(state, "pm", result, record)
        record.update(ended=time.time(), verdict=result["verdict"], tokens=result["tokens"],
                      cost_usd=result["cost_usd"])
        total["tokens"] += result["tokens"]
        total["cost_usd"] = round(total["cost_usd"] + result["cost_usd"], 10)
        if state["mode"] == "bb":
            state["pending"].update(estimated=True, rate=state["rate"],
                                    execution=[r["execution"] for r in records if "execution" in r])
        if (result["verdict"] != "pass" or result.get("fatal") or state["tokens"] > budget.tokens
                or state["cost_usd"] > budget.usd):
            return None, result, None
        text = result["summary"]
        if SECRET.sub("[redacted]", text) != text:
            return ("escalate", "Sensitive planner output"), None, None
        try:
            accepted[name] = (accept_spec(text, issue) if name == "specification" else
                              accept_plan(text) if name == "plan" else accept_tasks(text))
        except LookupError:
            return ("clarify", "PM omitted an original criterion"), None, None
        except ValueError:
            return ("escalate", f"Malformed PM {name}"), None, None
        record["accepted"] = True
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
    share_tokens, share_usd = tokens // len(batch), usd / len(batch)
    if share_tokens <= 0 or share_usd < 0.0001:
        return "budget_exhausted", "No remaining allowance for the next wave"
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
    outcomes, errors, executions, classes, sessions = [], [], [], [], []
    # Charge and verify every task before deciding, so no spend or evidence is lost.
    for task, future in zip(batch, futures):
        try:
            result, changes = future.result()
            validate(result)
            state["tokens"] += result["tokens"]
            state["cost_usd"] = round(state["cost_usd"] + result["cost_usd"], 10)
            execution = None
            if state["mode"] == "bb":
                execution = verify_bb(state, "dev", result)
                executions.append(execution)
                classes.append(result.get("token_classes"))
            sessions.append(execution_session(state, result, execution, task["id"]))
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
    if any(session is None for session in sessions):
        return "escalate", "Missing verified Dev session"
    evidence.record_dev(state, sessions)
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


def failed_qa(state, delivery, issue, budget, category, *, rows=(), can_retry=False):
    event = state["pending"]
    round_number = event.get("qa_round")
    if round_number is None:
        round_number = state.get("qa_round", 0) + 1
        state["qa_round"] = event["qa_round"] = round_number
    intake = state.get("evidence", {}).get("intake", {})
    originals = intake.get("criteria", state.get("original_criteria", ()))
    failed = {row["criterion"] for row in rows if row["verdict"] == "FAIL"}
    numbers = [index for index, text in enumerate(originals, 1) if text in failed]
    retry = (can_retry and state["retries"] < budget.retries
             and state["tokens"] < budget.tokens and budget.usd - state["cost_usd"] >= 0.0001)
    criteria = state.get("plan", {}).get("criteria", ())
    selected = [index for index, text in enumerate(criteria, 1) if text in failed] if category == "verdict" else []
    clean_rows = [dict(criterion=row["criterion"], verdict=row["verdict"],
                       evidence=SECRET.sub("[redacted]", row["evidence"])[:2000]) for row in rows]
    state["qa_report"] = [row for row in clean_rows if row["verdict"] == "FAIL"] or None
    if clean_rows:
        state["outputs"]["qa"] = tasks.fit(clean_rows, 12000, criteria)
    fix_fits = True
    if retry and not selected:
        planned = [task for task in state["tasks"] if not task["id"].startswith("fix-")]
        fix = dict(id=f"fix-{state['retries'] + 1}", goal="Fix the QA findings and failed checks.",
                   files=sorted({name for task in planned for name in task["files"]}), depends=[],
                   criteria=list(range(1, len(criteria) + 1)), tests=[])
        fix_fits = tasks.size(fix, delivery.tree_path(), spec_chars(state, issue)) <= tasks.CONTEXT_TOKENS
    state.get("evidence", {}).pop("qa", None)
    record = feedback.prepare(state, category=category, criteria=numbers, checks=event.get("checks", ()),
                              next_action="retry" if retry else "escalate", digest=event.get("digest"),
                              fix_fits=fix_fits)
    if retry and category == "verdict":
        record["retry"]["failed"] = selected
    return "feedback", f"QA round {round_number} failed. Issue feedback pending."


def qa_step(state, delivery, agent, checks, issue, budget, context, checkpoint):
    event = state["pending"]
    state["checks"] = []
    prior = state.get("feedback")
    if prior and (prior["status"] != "sent" or delivery.snapshot() == prior["digest"]):
        return "escalate", "QA retry requires a changed candidate and confirmed Issue feedback"
    sdd.materialize(delivery.tree_path(), state)
    if state["mode"] in ("live", "bb") and isinstance(delivery, Delivery):
        delivery.verify_artifacts(sdd.artifacts(state))
    digest = delivery.snapshot()
    if prior and digest == prior["digest"]:
        return "escalate", "QA retry requires a changed candidate and confirmed Issue feedback"
    state["digest"] = event["digest"] = digest
    state["qa_round"] = event["qa_round"] = state.get("qa_round", 0) + 1
    if checkpoint:
        checkpoint(state)
    tokens = budget.tokens - state["tokens"]
    usd = budget.usd - state["cost_usd"]
    if tokens <= 0 or usd < 0.0001:
        return failed_qa(state, delivery, issue, budget, "budget")
    context["checks"] = checks()
    if not context["checks"]:
        return failed_qa(state, delivery, issue, budget, "evidence", can_retry=True)
    state["checks"] = event["checks"] = [
        {"command": check["command"], "exit_code": check["exit_code"]} for check in context["checks"]
    ]
    if checkpoint:
        checkpoint(state)
    if state["mode"] == "bb" and isinstance(delivery, Delivery):
        context["review_sources"] = {name: SECRET.sub("[redacted]", text)
                                     for name, text in delivery.review_sources(state["tasks"]).items()}
    result = agent("qa", context, usd, tokens, budget.seconds)
    charge(state, "qa", result, event)
    session = execution_session(state, result, event.get("execution"), "qa")
    verdict = result["verdict"]
    category = None
    if result.get("fatal"):
        category = "provider"
    elif state["tokens"] > budget.tokens or state["cost_usd"] > budget.usd:
        category = "budget"
    elif delivery.snapshot() != digest:
        category = "changed"
    elif any(check["exit_code"] != 0 for check in state["checks"]):
        category = "check"
    elif verdict != "pass":
        category = "verdict"
    if category:
        # The evidence recorder retains verified session IDs even when approval is incomplete.
        try:
            evidence.record_qa(state, session, [])
        except ValueError:
            pass
        rows = tasks.rows(result["summary"], state["plan"]["criteria"]) if verdict != "pass" else None
        return failed_qa(state, delivery, issue, budget, category, rows=rows or (),
                         can_retry=category in {"check", "verdict"})
    try:
        report = {"issue": issue["number"], "sha": digest, "checks": json.loads(result["summary"]),
                  "tests": state["checks"]}
        helper("eb-qa-evidence", "review")(state["plan"], report, digest)
        rows = [dict(criterion=row["criterion"], verdict="PASS",
                     evidence=SECRET.sub("[redacted]", row["evidence"])[:2000])
                for row in report["checks"]]
    except (ValueError, TypeError, KeyError):
        rows = []
    try:
        evidence.record_qa(state, session, rows)
    except ValueError:
        return failed_qa(state, delivery, issue, budget, "evidence", can_retry=True)
    state["outputs"]["qa"] = tasks.fit(rows, 12000, state["plan"]["criteria"])
    return NEXT["qa"], "qa passed"


def step(state, delivery, agent, checks, issue, budget, checkpoint=None):
    stage = state["stage"]
    if state["mode"] == "bb":
        if (state["roles"] != bb.routes() or state["rate"] != bb.planning_rate()
                or state.get("excluded") != bb.excluded_providers()):
            return "escalate", "Routing or metering changed"
    if fingerprint(issue) != state["issue_hash"]:
        return "clarify", "Issue changed during review"
    if stage == "deploy_dev":
        if (reason := evidence.gate(state, delivery.snapshot())):
            return "escalate", reason
        proof = [f"QA PASS. {len(state['plan']['criteria'])} criteria verified.",
                 f"Reviewed changes SHA-256: {state['digest']}"]
        proof.extend(f"- {c['command']} (exit {c['exit_code']})" for c in state["checks"])
        result = delivery.publish("\n".join(proof), state["digest"])
        state.update(pr_url=result["pr_url"], dev_url=result["dev_url"], sha=result["sha"],
                     ci=result.get("ci", []))
        state["pending"]["ci"] = state["ci"]
        failed = ci_outcome(state["ci"])[1]
        if failed:
            return "escalate", "CI failed: " + ", ".join(failed)
        pending = "ci" in result and ci_outcome(state["ci"])[0] == "pending"
        return ("await_human" if result["dev_url"] and not pending else "await_dev"), "QA PASS"

    if stage == "qa":
        context = dict(issue=issue, outputs=state["outputs"].copy(), attempt=stage_attempt(state), checks=[])
        return qa_step(state, delivery, agent, checks, issue, budget, context, checkpoint)

    tokens = budget.tokens - state["tokens"]
    usd = budget.usd - state["cost_usd"]
    if tokens <= 0 or usd < 0.0001:
        return "budget_exhausted", "No remaining allowance"

    if stage == "dev":
        if not state.get("consistency_passed"):
            return "escalate", "Missing consistency review"
        return wave(state, delivery, agent, issue, budget, tokens, usd)
    context = dict(issue=issue, outputs=state["outputs"].copy(),
                   attempt=stage_attempt(state), checks=[])
    if stage == "pm" and state.get("project_evidence"):
        context["project_evidence"] = state["project_evidence"]
    if state["mode"] == "bb" and stage == "consistency_review" and isinstance(delivery, Delivery):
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
            state["tasks"] = tasks.parse(implementation, state["plan"]["criteria"], delivery.tree_path(),
                                         spec_chars(state, issue))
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
            if state.get("intake_passed") and not state.get("original_criteria"):
                # Phone-created Issues can delegate criteria to the accepted specification.
                evidence.record_intake(state, state["plan"]["criteria"])
            state.pop("review_blockers", None)
            return NEXT[stage], decision
        if not budget.retries or state.get("review_blockers"):
            return "escalate", "Consistency blockers need human review"
        state["review_blockers"] = json.dumps(blockers, ensure_ascii=False)
        return "pm", "Plan needs correction"
    state["outputs"][stage] = summary
    if verdict == "pass":
        if stage == "intake" and issue["number"] is not None:
            state["intake_passed"] = True
            if state.get("original_criteria"):
                evidence.record_intake(state)
        return NEXT[stage], f"{stage} passed"
    if verdict == "clarify":
        return "clarify", "Needs clarification"
    if stage == "intake" and verdict == "reject":
        return "rejected", "Request declined"
    if verdict == "fail" and stage == "pm":
        if state["retries"] >= budget.retries:
            return "escalate", "Retry limit reached"
        state["retries"] += 1
        return "pm", f"{stage} failed"
    return "escalate", f"{stage} did not pass"


def finish_node(state, delivery, agent, checks, budget, checkpoint=None):
    """Account for one claimed node, including known spend on exceptions."""
    event = state["pending"]
    stage = state["stage"]
    tokens, cost = state["tokens"], state["cost_usd"]
    try:
        issue = delivery.read_issue()
        target, summary = step(state, delivery, agent, checks, issue, budget, checkpoint)
    except Exception as exc:
        # Never persist subprocess output, raw API errors or credentials.
        target, summary = "escalate", f"{stage} stopped: {type(exc).__name__}"
        event["usage_unknown"] = True
        if state["mode"] == "bb" and (usage := bb.failed_usage(exc)):
            event.update(failed_usage=usage, estimated=True, rate=state["rate"])
            state["tokens"] += sum(turn["tokens"] for turn in usage)
            charge = sum(bb.price(turn["tokens"], turn["token_classes"], state["rate"]) for turn in usage)
            state["cost_usd"] = round(state["cost_usd"] + charge, 10)
        if stage == "qa":
            category = "provider" if event.get("failed_usage") else "invocation"
            target, summary = failed_qa(state, delivery, None, budget, category)
    event.update(target=target, ended=time.time(), reason=summary,
                 tokens=state["tokens"] - tokens, cost_usd=round(state["cost_usd"] - cost, 10))
    if stage == "qa":
        event.setdefault("checks", [])
    if target == "feedback" and state["mode"] in evidence.OFFLINE:
        event["target"] = "dev" if state["feedback"]["next"] == "retry" else "escalate"
    state.update(stage=target, summary=summary, pending=None)


def _progress(progress, event):
    # Notifications are advisory. A failing callback never changes the run.
    if progress:
        try:
            progress(dict(event))
        except Exception:
            pass


def reconcile_feedback(journal, state, delivery):
    record = state.get("feedback")
    if record and record["status"] != "sent":
        transport = feedback.LocalTransport() if state["mode"] in evidence.OFFLINE else delivery
        return feedback.deliver(journal, state, transport)
    return state


def run(journal, delivery, agent, checks, mode, *, max_steps=None, progress=None):
    """Resume only committed boundaries. An uncertain external effect needs inspection."""
    state = journal.load()
    if state["mode"] != mode:
        raise ValueError("Cannot mix local proofs with live runs")
    state = reconcile_feedback(journal, state, delivery)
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
        finish_node(state, delivery, agent, checks, budget, journal.save)
        journal.save(state, event)
        state = reconcile_feedback(journal, state, delivery)
        _progress(progress, dict(event, target=state["stage"]))
        steps += 1
    return state
