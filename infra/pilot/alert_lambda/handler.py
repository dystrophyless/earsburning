"""SNS -> Telegram relay for earsburning production CloudWatch alarms (#195).

The bot token and chat id come from the Secrets Manager secret named in
ALERT_SECRET_ARN as JSON {"bot_token": "...", "chat_id": "..."}. When
ONCALL_FUNCTION names a Lambda, it is invoked directly (preferred); else when
ONCALL_HOOK_URL is set, the alarm JSON is POSTed there first and the returned
"summary" (read-only on-call analysis) is appended to the message. The hook is
best effort: a failure never blocks the alert.
"""
import json
import os
import urllib.request

LIMIT = 3800  # Telegram allows 4096 characters per message.
ICONS = {"ALARM": "ALARM", "OK": "OK", "INSUFFICIENT_DATA": "NO DATA"}


def format_alarm(alarm, summary=None):
    """Plain-text Telegram message for one CloudWatch alarm notification."""
    if not isinstance(alarm, dict) or "AlarmName" not in alarm:
        text = "earsburning alert\n" + str(alarm)
    else:
        state = alarm.get("NewStateValue", "?")
        lines = [f"[{ICONS.get(state, state)}] {alarm['AlarmName']}"]
        if alarm.get("AlarmDescription"):
            lines.append(str(alarm["AlarmDescription"]))
        if alarm.get("NewStateReason"):
            lines.append("Reason: " + str(alarm["NewStateReason"]))
        if alarm.get("StateChangeTime"):
            lines.append("Time (UTC): " + str(alarm["StateChangeTime"]))
        region = alarm.get("Region", "")
        lines.append("Runbook: docs/infra/RUNBOOKS.md#production-slos-and-alerts")
        if region:
            lines.append(f"Region: {region}")
        text = "\n".join(lines)
    if summary:
        text += "\n\nOn-call summary:\n" + str(summary)
    return text[:LIMIT]


def parse(record):
    message = record.get("Sns", {}).get("Message", "")
    try:
        return json.loads(message)
    except ValueError:
        return message


def post_json(url, payload, timeout):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return json.loads(res.read() or b"{}")


def ask_oncall(url, alarm, post=post_json):
    """Return the hook's summary, or None when unset or failing."""
    if not url:
        return None
    try:
        reply = post(url, {"alarm": alarm}, 20)
    except Exception:  # noqa: BLE001 - the alert must still go out
        return None
    summary = reply.get("summary") if isinstance(reply, dict) else None
    return str(summary)[:2000] if summary else None


def invoke_function(name, alarm, timeout=20):
    import boto3  # Provided by the Lambda runtime; imported lazily for tests.
    from botocore.config import Config
    client = boto3.client("lambda", config=Config(read_timeout=timeout, connect_timeout=3,
                                                  retries={"max_attempts": 1}))
    res = client.invoke(FunctionName=name, InvocationType="RequestResponse",
                        Payload=json.dumps({"alarm": alarm}).encode())
    return json.loads(res["Payload"].read() or b"{}")


def ask_function(name, alarm, invoke=invoke_function):
    """Return the responder Lambda's summary, or None when unset or failing."""
    if not name:
        return None
    try:
        reply = invoke(name, alarm)
    except Exception:  # noqa: BLE001 - the alert must still go out
        return None
    summary = reply.get("summary") if isinstance(reply, dict) else None
    return str(summary)[:2000] if summary else None


def read_secret(arn):
    import boto3  # Provided by the Lambda runtime; imported lazily for tests.
    value = boto3.client("secretsmanager").get_secret_value(SecretId=arn)["SecretString"]
    data = json.loads(value)
    return data["bot_token"], str(data["chat_id"])


def handler(event, context, secret=read_secret, post=post_json, environ=os.environ, invoke=invoke_function):
    token, chat = secret(environ["ALERT_SECRET_ARN"])
    hook = environ.get("ONCALL_HOOK_URL", "")
    sent = 0
    for record in event.get("Records", []):
        alarm = parse(record)
        summary = ask_function(environ.get("ONCALL_FUNCTION", ""), alarm, invoke) or ask_oncall(hook, alarm, post)
        text = format_alarm(alarm, summary)
        post(f"https://api.telegram.org/bot{token}/sendMessage",
             {"chat_id": chat, "text": text, "disable_web_page_preview": True}, 10)
        sent += 1
    return {"sent": sent}
