"""Publication evidence captured at trusted runner boundaries."""

import re


OFFLINE = {"fixture", "offline", "proof"}
SESSION = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}")
DIGEST = re.compile(r"[a-f0-9]{64}")


def _criteria(values):
    return (isinstance(values, (list, tuple)) and bool(values)
            and all(isinstance(value, str) and value.strip() for value in values)
            and len(set(values)) == len(values))


def record_intake(state, criteria=None):
    """Bind the successful Intake to the original Issue and its criteria."""
    if criteria is None:
        criteria = state.get("original_criteria")
    if not _criteria(criteria) or not state.get("issue_hash"):
        raise ValueError("Missing original Issue criteria")
    evidence = state.setdefault("evidence", {})
    intake = dict(issue=state["issue_hash"], criteria=list(criteria))
    if evidence.get("intake", intake) != intake:
        raise ValueError("Intake evidence changed")
    evidence["intake"] = intake


def _approved_plan(state):
    criteria = state.get("plan", {}).get("criteria")
    originals = state.get("evidence", {}).get("intake", {}).get("criteria")
    if (not _criteria(criteria) or not _criteria(originals)
            or not set(originals).issubset(criteria)
            or not state.get("outputs", {}).get("pm")
            or not state["outputs"].get("implementation_plan")
            or not state["outputs"].get("consistency_review")
            or state.get("consistency_passed") is not True):
        return None
    return dict(criteria=list(criteria), spec=state["outputs"]["pm"],
                implementation=state["outputs"].get("implementation_plan"),
                review=state["outputs"].get("consistency_review"))


def _session(state, session):
    mode = state.get("mode")
    if not isinstance(session, str) or not SESSION.fullmatch(session):
        return False
    if mode not in OFFLINE and session == (state.get("pending") or {}).get("id"):
        return False
    if mode == "bb":
        return bool(re.fullmatch(r"thr_[A-Za-z0-9_-]+", session)) and session in state.get("threads", ())
    if mode == "live":
        # The runner supplies the ID from the verified provider envelope.
        return not session.startswith(("offline:", "fixture:", "proof:"))
    return mode in OFFLINE


def _sessions(evidence):
    return [session for wave in evidence.get("dev", ()) for session in wave["sessions"]] + list(
        evidence.get("qa_sessions", ()))


def record_dev(state, sessions):
    """Capture one completed Dev wave and invalidate any earlier QA approval."""
    evidence = state.setdefault("evidence", {})
    plan = _approved_plan(state)
    if plan is None or evidence.get("approval", plan) != plan:
        raise ValueError("Missing or changed plan approval")
    if (not isinstance(sessions, (list, tuple)) or not sessions
            or not all(_session(state, session) for session in sessions)
            or len(set(sessions)) != len(sessions)
            or set(sessions).intersection(_sessions(evidence))):
        raise ValueError("Missing, unverified or reused Dev sessions")
    waves = evidence.setdefault("dev", [])
    evidence["approval"] = plan
    waves.append(dict(sequence=len(waves) + 1, sessions=list(sessions)))
    evidence.pop("qa", None)


def _round(state):
    return state.get("qa_round", state.get("retries", 0) + 1)


def _passed(rows, criteria):
    return (isinstance(rows, list) and len(rows) == len(criteria)
            and all(isinstance(row, dict) and isinstance(row.get("criterion"), str)
                    and row.get("verdict") == "PASS" and isinstance(row.get("evidence"), str)
                    and row["evidence"].strip() for row in rows)
            and {row["criterion"] for row in rows} == set(criteria))


def _checks(checks):
    return (isinstance(checks, list) and bool(checks)
            and all(isinstance(row, dict) and isinstance(row.get("command"), str)
                    and row["command"].strip() and type(row.get("exit_code")) is int
                    and row["exit_code"] == 0 for row in checks))


def record_qa(state, session, rows):
    """Capture the independent verdict and checks for the current reviewed candidate."""
    evidence = state.setdefault("evidence", {})
    if not _session(state, session) or session in _sessions(evidence):
        raise ValueError("Missing, unverified or reused QA session")
    evidence.setdefault("qa_sessions", []).append(session)
    evidence.pop("qa", None)
    plan = _approved_plan(state)
    waves = evidence.get("dev")
    digest = state.get("digest")
    checks = state.get("checks")
    round_number = _round(state)
    if (not plan or plan != evidence.get("approval") or not waves
            or type(round_number) is not int or round_number < 1
            or not isinstance(digest, str) or not DIGEST.fullmatch(digest)
            or not _passed(rows, plan["criteria"]) or not _checks(checks)):
        raise ValueError("Incomplete QA evidence")
    evidence["qa"] = dict(session=session, sequence=waves[-1]["sequence"], round=round_number,
                          digest=digest, rows=[{key: row[key] for key in ("criterion", "verdict", "evidence")}
                                               for row in rows],
                          checks=[dict(row) for row in checks])


def gate(state, digest):
    """Return the publication blocker, or None for the freshly reviewed candidate."""
    evidence = state.get("evidence", {})
    intake = evidence.get("intake", {})
    plan = _approved_plan(state)
    if (not state.get("issue_hash") or intake.get("issue") != state["issue_hash"]
            or intake.get("criteria") != state.get("original_criteria", intake.get("criteria"))
            or not plan or plan != evidence.get("approval")):
        return "Missing or changed Intake, plan or consistency review evidence"
    tasks = state.get("task_status", {})
    if (not tasks or set(tasks) != {task["id"] for task in state.get("tasks", ())}
            or any(status != "done" for status in tasks.values())):
        return "Incomplete Dev tasks"
    feedback = state.get("feedback")
    if feedback and (feedback.get("status") != "sent" or feedback.get("digest") == digest):
        return "Unresolved QA failure"
    waves = evidence.get("dev", ())
    if (not waves or any(wave.get("sequence") != index or not wave.get("sessions")
                         for index, wave in enumerate(waves, 1))):
        return "Missing Dev evidence"
    sessions = _sessions(evidence)
    if not all(_session(state, session) for session in sessions) or len(sessions) != len(set(sessions)):
        return "Unverified or reused execution sessions"
    qa = evidence.get("qa", {})
    qa_sessions = evidence.get("qa_sessions", ())
    if (not qa_sessions or qa.get("session") != qa_sessions[-1]
            or qa.get("sequence") != waves[-1]["sequence"] or qa.get("round") != _round(state)
            or not isinstance(digest, str) or not DIGEST.fullmatch(digest)
            or qa.get("digest") != digest or state.get("digest") != digest
            or not _passed(qa.get("rows"), plan["criteria"])
            or not _checks(qa.get("checks")) or qa["checks"] != state.get("checks")):
        return "Missing, stale or incomplete independent QA evidence"
    return None
