"""Recover the legacy PM overflow from a committed journal checkpoint."""

import time
import uuid

LEGACY_OVERFLOW = "PM specification exceeds the storage limit"


def recover_overflow(journal):
    """Return an eligible run to PM without changing its recorded usage."""
    state = journal.load()
    if state is None:
        raise ValueError("Missing run")
    if state["pending"] is not None:
        raise ValueError("Cannot recover with a pending node")

    history = journal.history()
    last = history[-1] if history else {}
    if state["stage"] == "pm" and last.get("stage") == "recover":
        return
    if (state["stage"] != "escalate" or state["summary"] != LEGACY_OVERFLOW
            or last.get("stage") != "pm" or last.get("target") != "escalate"
            or last.get("reason") != LEGACY_OVERFLOW):
        raise ValueError("No legacy PM overflow to recover")

    limits = state["limits"]
    if (state["retries"] >= limits["retries"] or state["tokens"] >= limits["tokens"]
            or limits["usd"] - state["cost_usd"] < 0.0001):
        raise ValueError("No remaining retry or budget allowance")

    started = time.time()
    reason = "Recovered PM overflow"
    state.update(stage="pm", summary=reason)
    state["outputs"]["implementation_plan"] = (
        "Keep the combined specification, implementation plan, and task cards within 12000 characters. "
        "Preserve all acceptance criteria and required task fields. Shorten repeated explanations."
    )
    journal.save(state, dict(id=uuid.uuid4().hex, stage="recover", target="pm", started=started,
                             ended=time.time(), reason=reason, tokens=0, cost_usd=0))
