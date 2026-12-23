"""Every fixed reply the bridge sends to the owner."""

from __future__ import annotations

STOP_REASONS = {
    "needs_computer": "the next step must be done on the computer",
    "review_blocked": "review could not pass",
    "qa_failed": "QA could not pass",
    "design_blocked": "the design could not be completed",
    "limit_reached": "a limit was reached",
    "no_provider": "no suitable model provider is available",
    "owner_declined": "you declined to continue",
    "session_stopped": "the session was stopped or archived",
    "recovery_stopped": "session recovery gave up",
    "other": "the work cannot continue",
}

_AGAIN = "Your message was not delivered. You can send it again."

_TEXTS = {
    # Intake
    "accepted": "Request accepted: {day} #{number}\n{preview}",
    "waited": "This message waited while the bridge was off.",
    "in_progress": "A request is already in progress. This message was not treated as an answer. "
                   "Send it again later.",
    "not_ready": "Not ready yet. " + _AGAIN,
    "request_ended": "That request has ended. " + _AGAIN,
    "too_long": "The message is too long. Send one of at most 1500 characters.",
    "unsafe": "The message looks like it holds private data or a secret, so it was not used. "
              "Rephrase it without those.",
    "forbidden_action": "Merging, release, force push and check bypass must be done on the computer.",
    "unsupported_type": "Only text and voice messages are supported. This one was not forwarded.",
    "help": "Send a short text or voice message to start a request. /cancel ends the current one.",
    # Voice
    "voice_confirm": "I heard:\n{text}\n\nReply \"yes\" or \"да\" to use it.",
    "voice_dropped": "The unconfirmed voice message was dropped.",
    "voice_expired": "The voice confirmation expired. " + _AGAIN,
    "voice_failed": "The voice message could not be transcribed. Nothing was started.",
    # Limits and start
    "daily_limit": "The daily request limit is reached. Nothing was started.",
    "thread_limit": "The role thread limit for this request is reached. Work is stopping.",
    "no_provider": "No suitable model provider is available. Nothing was started.",
    "guard_down": "The bridge guard plugin is not running. Check the computer.",
    "start_unconfirmed": "The session start could not be confirmed. Check the computer before "
                         "sending the request again.",
    # Progress
    "issue_created": "Issue created: {url}",
    "pr_opened": "PR opened: {url}",
    "checks_passed": "Checks passed: {url}",
    "checks_failed": "Checks failed: {url}",
    "stopped": "Work stopped: {reason}.",
    "merged": "PR merged: {url}\nYou can send a new request.",
    "closed": "PR closed without merging: {url}\nYou can send a new request.",
    "stalled": "No progress for a while. Check the computer.",
    # Control
    "cancelled": "Request cancelled. The Issue, branch and PR are unchanged.",
    "cancel_pending": "Stopping is not yet confirmed.",
    "cancel_stuck": "Stopping could not be confirmed. Check the computer and send /cancel again.",
    "nothing_to_cancel": "There is no active request to cancel.",
    "approve_on_computer": "An action is waiting for permission. Approve this on the computer.",
    "answer_on_computer": "A question is waiting. Answer it on the computer.",
    "read_on_computer": "A message could not be sent here. Read it on the computer.",
    "unrelated": "That looks like new work. Send it after this request ends or after /cancel.",
    # Delivery and approval
    "uncertain": "A message may not have been delivered. It will not be resent. "
                 "Check the computer.",
    "interrupted": "The bridge was interrupted. Some messages may be lost and will not be replayed.",
    "approval_hint": "To approve, reply \"approve\" or \"одобряю\". Anything else is not an approval.",
    "stale_reply": "This reply came before the latest version was ready. " + _AGAIN,
    "design_caption": "Design {index}/{total}: {name}",
}


def text(key: str, **fields) -> str:
    """Render the fixed reply for a key."""
    if key == "stopped":
        fields["reason"] = STOP_REASONS.get(fields["reason"], STOP_REASONS["other"])
    return _TEXTS[key].format(**fields)
