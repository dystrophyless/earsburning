"""Structured operator log entries. CloudWatch metric filters match on ``eb_event``.

Never pass credentials, authorization headers or token values as fields.
"""
from datetime import datetime, timezone
import json
import sys

# Every event that has a CloudWatch alarm in infra/standing/main.tf.
ALARMED = (
    "threads_token_renewal_failed",
    "threads_credential_rejected",
    "x_credential_rejected",
    "x_daily_cap_reached",
    "source_secret_missing",
)


def emit(event, stream=None, **fields):
    entry = {"eb_event": event, "at": datetime.now(timezone.utc).isoformat(), **fields}
    print(json.dumps(entry, sort_keys=True), file=stream or sys.stderr, flush=True)
    return entry
