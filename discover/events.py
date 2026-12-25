"""Structured operator log entries. CloudWatch metric filters match on ``eb_event``.

Never pass credentials, authorization headers or token values as fields.
"""
from datetime import datetime, timezone
import json
import sys

# Operator alert events (formerly matched by CloudWatch alarms in the retired AWS setup).
ALARMED = (
    "monid_key_rejected",
    "monid_daily_budget_reached",
    "source_secret_missing",
)


def emit(event, stream=None, **fields):
    entry = {"eb_event": event, "at": datetime.now(timezone.utc).isoformat(), **fields}
    print(json.dumps(entry, sort_keys=True), file=stream or sys.stderr, flush=True)
    return entry
