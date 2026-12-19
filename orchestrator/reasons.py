"""Map graph stop reasons to the fixed reason codes shown to the owner (#286)."""

CODES = (
    "budget_exhausted",
    "retry_limit",
    "malformed_reply",
    "output_overflow",
    "review_blocked",
    "qa_failed",
    "deploy_pending",
    "request_too_large",
    "needs_clarification",
    "declined",
    "interrupted",
)


def reason_code(stage: str | None, target: str, reason: str | None) -> str:
    text = reason or ""
    if target == "budget_exhausted":
        return "budget_exhausted"
    if target == "rejected":
        return "declined"
    if target == "clarify":
        return "request_too_large" if reason == "Request too large" else "needs_clarification"
    if target == "await_dev":
        return "deploy_pending"
    if target == "escalate":
        if text == "Independent QA status refused":
            return "deploy_pending"
        if text.startswith("PM output too long"):
            return "output_overflow"
        if (
            "Malformed" in text
            or text == "Invalid consistency review"
            or text.endswith("stopped: JSONDecodeError")
        ):
            return "malformed_reply"
        if text == "Consistency blockers need human review":
            return "review_blocked"
        if stage == "qa" or text.startswith("CI failed"):
            return "qa_failed"
        if "retry limit" in text.lower() or text == "Invalid task plan":
            return "retry_limit"
    return "interrupted"
