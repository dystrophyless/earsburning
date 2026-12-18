"""Durable Issue feedback for a failed QA round."""

import json
import re
import uuid

from . import tasks


CATEGORIES = {
    "check": "An independent check failed. Fix the failing check and verify the candidate again.",
    "verdict": "QA did not approve the candidate. Resolve the failed criteria and verify them again.",
    "invocation": "QA did not complete. Inspect the QA execution and restore verification.",
    "provider": "The QA provider could not complete the review. Inspect provider availability and usage.",
    "budget": "QA exhausted the run allowance. Inspect usage before authorizing another round.",
    "evidence": "QA evidence was incomplete or invalid. Verify every criterion with independent checks.",
    "changed": "The candidate changed during QA. Review a stable candidate before publication.",
}
CHECK_NAMES = {"ruff": "Ruff", "python": "Python", "node": "Node", "pytest": "pytest", "npm": "npm"}
COMMENT_LIMIT = 4000
RUN_ID = re.compile(r"[a-f0-9]{32}|[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
UNSAFE_TEXT = re.compile(r"(?i)(?:https?://|file:|[a-z]:[\\/]|\\|(?<!\w)/|\.\./|[<>@\x00-\x1f\x7f])")


class DefiniteRejection(RuntimeError):
    """The trusted transport confirmed that GitHub rejected the write."""


class LocalTransport:
    """Report rounds in offline fixtures without a GitHub connection."""

    def __init__(self):
        self.comments = []

    def issue_comments(self):
        return self.comments.copy()

    def post_issue_comment(self, body):
        receipt = dict(id=len(self.comments) + 1, body=body)
        self.comments.append(receipt)
        return receipt


def prepare(state, *, category, criteria=(), checks=(), next_action, digest=None, round_number=None,
            fix_fits=True):
    """Build the record to checkpoint atomically with QA completion."""
    run_id = state.get("run_id") or uuid.uuid4().hex
    round_number = round_number if round_number is not None else state.get("qa_round", state["retries"] + 1)
    if (not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id)
            or type(round_number) is not int or round_number < 1
            or category not in CATEGORIES or next_action not in {"retry", "escalate"}):
        raise ValueError("Invalid QA feedback identity or transition")
    prior = state.get("feedback")
    if prior and (prior["run_id"] != run_id or prior["status"] != "sent" or prior["round"] >= round_number):
        raise ValueError("Unresolved or repeated QA feedback")
    intake = state.get("evidence", {}).get("intake", {})
    originals = intake.get("criteria", state.get("original_criteria", ()))
    planned = state.get("plan", {}).get("criteria", [])
    numbers = sorted({number for number in criteria if type(number) is int and 1 <= number <= len(originals)})
    failed_texts = {originals[number - 1] for number in numbers}
    failed_tasks = [index for index, text in enumerate(planned, 1) if text in failed_texts]
    check_rows = []
    for index, check in enumerate(checks, 1):
        command = check.get("command", "")
        tool = re.match(r"[A-Za-z]+(?=\s|$)", command) if isinstance(command, str) else None
        name = CHECK_NAMES.get(tool[0].lower(), f"Check {index}") if tool else f"Check {index}"
        passed = type(check.get("exit_code")) is int and check["exit_code"] == 0
        check_rows.append(dict(index=index, name=name, passed=passed))
    state.update(run_id=run_id, stage="feedback")
    state["feedback"] = dict(run_id=run_id, round=round_number, issue=state["issue"],
                             digest=digest if digest is not None else state.get("digest"), category=category,
                             criteria=numbers, checks=check_rows, next=next_action, status="ready", attempts=0,
                             retry=dict(base=state["retries"], failed=failed_tasks, fix_fits=bool(fix_fits)))
    return state["feedback"]


def marker(record):
    return f"<!-- earsburning-qa:{record['run_id']}:{record['round']} -->"


def _public_text(value):
    from .graph import SECRET

    if SECRET.search(value) or UNSAFE_TEXT.search(value):
        return "Criterion text omitted. See the Issue acceptance criteria."
    return re.sub(r"[^\w .,;:!?()/-]", " ", value).strip()[:220]


def render(state):
    """Render only original public criteria and runner-controlled fields."""
    from .graph import SECRET

    record = state["feedback"]
    intake = state.get("evidence", {}).get("intake", {})
    public_criteria = state.get("original_criteria", ())
    intake_criteria = intake.get("criteria", public_criteria)
    numbers = ", ".join(str(number) for number in record["criteria"]) or "no individual verdict confirmed"
    header = f"QA round {record['round']} failed.\n\n{CATEGORIES[record['category']]}"
    criteria = f"\n\nFailed criteria: {numbers}."
    criteria_lines = [
        f"- {number}. {_public_text(public_criteria[number - 1])}"
        for number in record["criteria"]
        if 1 <= number <= min(len(public_criteria), len(intake_criteria))
        and public_criteria[number - 1] == intake_criteria[number - 1]
    ]
    check_lines = [f"- {check['index']}. {check['name']} {'PASS' if check['passed'] else 'FAIL'}"
                   for check in record["checks"]]
    following = ("Return to Dev and run fresh QA." if record["next"] == "retry"
                 else "Stop the run for human review.")
    footer = f"\n\nNext action: {following}\n\n{marker(record)}"
    if len(header + criteria + footer) > COMMENT_LIMIT:
        criteria = f"\n\nFailed criteria: {len(record['criteria'])} (see the Issue acceptance criteria)."
    body = header + criteria
    for label, lines in (("Criterion details", criteria_lines), ("Independent checks", check_lines)):
        if lines:
            section = f"\n\n{label}\n"
            for line in lines:
                if len(body) + len(section) + len(line) + len(footer) + 24 > COMMENT_LIMIT:
                    section += "- Additional rows omitted.\n"
                    break
                section += line + "\n"
            if len(body + section + footer) <= COMMENT_LIMIT:
                body += section.rstrip()
    return SECRET.sub("[redacted]", body + footer)


def _receipt(row):
    return (isinstance(row, dict) and type(row.get("id")) is int and row["id"] > 0
            and isinstance(row.get("body"), str))


def _finish(journal, state, receipt):
    record = state["feedback"]
    if state["retries"] != record["retry"]["base"]:
        raise RuntimeError("QA retry state changed before confirmation")
    if record["next"] == "retry":
        inputs = record["retry"]
        criteria = state["plan"]["criteria"]
        failed = set(inputs["failed"]) if record["category"] == "verdict" else set()
        details = {row["criterion"]: row["evidence"] for row in state.get("qa_report") or ()}
        selection = [dict(criterion=text, verdict="FAIL" if index in failed else "PASS",
                          evidence=details.get(text, CATEGORIES[record["category"]]))
                     for index, text in enumerate(criteria, 1)]
        summary = json.dumps(selection) if failed else None
        attempt = state["retries"] + 1
        again = tasks.reopen(state["tasks"], state["task_status"], criteria, summary, attempt,
                             lambda task: inputs["fix_fits"])
        findings = [row for row in selection if row["verdict"] == "FAIL"]
        state.update(retries=attempt, stage="dev", qa_report=findings or None,
                     summary="QA failed: " + ", ".join(again))
        state["outputs"]["qa"] = json.dumps(findings) if findings else CATEGORIES[record["category"]]
    else:
        state.update(stage="escalate", summary="QA failure reported on the Issue")
    record.update(status="sent", comment_id=receipt["id"])
    journal.save(state)
    return state


def _block(journal, state):
    if state["feedback"]["status"] != "blocked":
        state["feedback"]["status"] = "blocked"
        state.update(stage="blocked", summary="QA comment outcome requires reconciliation")
        journal.save(state)
    return state


def deliver(journal, state, transport):
    """Reconcile a persisted round and perform at most one POST in this call."""
    record = state["feedback"]
    if record["status"] == "sent":
        return state
    if record["issue"] != state["issue"] or getattr(transport, "issue", record["issue"]) != record["issue"]:
        raise RuntimeError("QA feedback Issue mismatch")
    offline = state.get("mode") in {"fixture", "offline", "proof"}
    if offline and not isinstance(transport, LocalTransport):
        transport = LocalTransport()
    identity = marker(record)
    try:
        comments = transport.issue_comments()
        if not isinstance(comments, list) or not all(_receipt(row) for row in comments):
            raise ValueError("Invalid Issue comments")
        matches = [row for row in comments if identity in row["body"].splitlines()]
    except Exception:
        if record["status"] in {"sending", "blocked"}:
            return _block(journal, state)
        reason = "QA feedback paused because Issue comments could not be verified"
        if state.get("summary") != reason:
            state["summary"] = reason
            journal.save(state)
        return state
    if len(matches) == 1:
        return _finish(journal, state, matches[0])
    allowed = {"ready": 0, "rejected": 1}
    if matches or record["status"] not in allowed or record["attempts"] != allowed[record["status"]]:
        return _block(journal, state)
    body = render(state)
    record.update(status="sending", attempts=record["attempts"] + 1)
    journal.save(state)
    try:
        receipt = transport.post_issue_comment(body)
    except DefiniteRejection:
        if record["attempts"] == 1:
            record["status"] = "rejected"
            journal.save(state)
            return state
        return _block(journal, state)
    except Exception:
        return _block(journal, state)
    if not _receipt(receipt) or receipt["body"] != body:
        return _block(journal, state)
    return _finish(journal, state, receipt)
