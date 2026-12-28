"""Fixed texts the Telegram bridge sends to the owner."""

from __future__ import annotations

_TEXTS = {
    # General and intake
    "help": "Send a text, voice note or photo to start or reply to a request. "
            "Use /list to see open work.",
    "too_long": "The message is too long. Send one of at most 1500 characters.",
    "unsafe": "The message looks like it holds private data or a secret, so it was not used. "
              "Rephrase it without those.",
    "unsupported_type": "Only text, voice notes and photos or image files are supported. "
                        "This one was not forwarded.",
    "file_too_large": "That image is larger than 20 MB and was not sent.",
    "no_provider": "No suitable model provider with the automatic check is available. "
                   "Nothing was started.",
    "start_unconfirmed": "The chat start could not be confirmed. Check the computer before "
                         "sending the request again.",
    "chat_started": "Started chat: {label}",
    "choose_target": "Which work is this for?",
    "new_request_button": "New request",
    "try_again_button": "Try again",
    "work_list_failed_hold": "Could not check open work. Nothing was started. "
                             "Tap Try again after it recovers, or New request to start a new chat.",
    # Voice
    "voice_confirm": "I heard:\n{text}",
    "voice_use_button": "Use",
    "voice_discard_button": "Discard",
    "voice_dropped": "The voice message was discarded.",
    "voice_failed": "The voice message could not be transcribed. Nothing was sent.",
    "voice_too_long": "Voice messages must be at most 120 seconds. Nothing was sent.",
    # Questions and permissions
    "question_header": "{work}\n{prompt}",
    "question_closed": "That question is already closed; nothing was sent",
    "question_closed_edit": "{text}\n\n(Closed.)",
    "question_unreadable": "Could not check whether that question is still open; "
                           "nothing was sent.",
    "question_uncertain": "The answer may not have been delivered. It will not be resent. "
                          "Check the computer.",
    "question_done_button": "Done",
    "question_answered": "Answer sent to {work}.",
    "computer_only": "{work}: this question can be answered or approved only on the computer.",
    "approve_on_computer": "{work}: an action is waiting for permission. "
                           "Approve this on the computer.",
    "full_access": "{work}: this chat is not using the automatic safety check. "
                   "Answer on the computer; nothing was sent from Telegram.",
    # Delivery and state
    "queued": "Sent to {work}. The chat will read it after its open question.",
    "queued_replaced": "{work} was replaced before your queued message may have been read. "
                       "It may not have arrived; check the computer.",
    "delivery_failed": "Could not deliver the message to {work}. It will not be resent.",
    "chat_unreadable": "Could not check {work}; nothing was sent. Try again.",
    "uncertain": "A message may not have been delivered. It will not be resent. "
                 "Check the computer.",
    "interrupted": "The bridge was interrupted. Some messages may be lost and will not be "
                   "replayed.",
    "work_stopped": "{work}: Work stopped; recovery gave up.",
    "work_list_header": "Open work:",
    "no_open_work": "No open work.",
    "work_list_failed": "Could not load open work. Try again later.",
    "read_on_computer": "{work}: a message could not be sent here. Read it on the computer.",
    # Reports and design
    "design_caption": "Design {index}/{total}: {name}",
    "summary_header": "{work}\n{text}",
    "result_finished": "{work}: finished.",
    "result_stopped": "{work}: stopped.",
    "result_not_live": "{work}: merged, but failed to reach the live site.",
    "message_header": "{work}\n{text}",
}


def text(key: str, **fields) -> str:
    """Render the fixed text for a key."""
    return _TEXTS[key].format(**fields)
