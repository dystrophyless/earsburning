"""Private Telegram transport for AI workflow tasks and read-only alerts."""

from contextlib import closing
import http.client
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import subprocess


from .delivery import REPO, check_origin, repository

ROOT = Path(__file__).resolve().parents[1]
WEB = f"https://github.com/{REPO}"
STAGES = {"await_human", "await_dev", "escalate", "clarify", "rejected", "budget_exhausted"}
PRIVATE = re.compile(
    r"(?i)password|passwd|bearer|secret|private key|api[ _-]?key|token|"
    r"gh[pousr]_|github_pat_|sk-[a-z0-9]{8}|AKIA|[a-z0-9_-]{28,}|@|://|"
    r"\d{6,}|(?:\d{1,3}\.){3}\d{1,3}"
)


class PhoneError(RuntimeError):
    """Errors must exclude tokens, prompts and vendor responses."""


def _credentials():
    token = os.environ.get("EB_TELEGRAM_TOKEN", "")
    owner = os.environ.get("EB_TELEGRAM_OWNER_ID", "")
    chat = os.environ.get("EB_TELEGRAM_CHAT_ID", "")
    if not (re.fullmatch(r"\d+:[\w-]{20,}", token, re.ASCII)
            and re.fullmatch(r"[1-9][0-9]{0,18}", owner) and chat == owner):
        raise PhoneError("Configure the bot and one matching private owner and chat.")
    return token, int(owner)


def _telegram(token, method, **payload):
    # Direct TLS. Do not follow redirects carrying bot credentials.
    try:
        with closing(http.client.HTTPSConnection("api.telegram.org", timeout=40)) as conn:
            conn.request("POST", f"/bot{token}/{method}", json.dumps(payload),
                         {"Content-Type": "application/json"})
            response = conn.getresponse()
            if response.status == 200:
                data = json.loads(response.read(2**20))
                if isinstance(data, dict) and data.get("ok") is True and "result" in data:
                    return data["result"]
    except (OSError, http.client.HTTPException, ValueError):
        pass
    raise PhoneError("Telegram operation failed. Inspect bot connectivity privately.")


def _send(token, owner, message):
    _telegram(token, "sendMessage", chat_id=owner, text=message, disable_web_page_preview=True)


def _gh(*args, data=None):
    blocked = ("EB_TELEGRAM_", "BB_", "CLAUDE_", "ANTHROPIC_", "OPENAI_", "GIT_")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(blocked)}
    env.update(GH_HOST="github.com", GH_PROMPT_DISABLED="1")
    try:
        result = subprocess.run(
            ["gh", "api", "--hostname", "github.com", *args],
            input=data, text=True, encoding="utf-8", capture_output=True, env=env,
            timeout=30, check=True,
        )
        return result.stdout.strip()
    except (OSError, subprocess.SubprocessError, UnicodeError):
        pass
    raise PhoneError("GitHub command failed. Verify the Issue ledger before retrying.")


def _agent_login():
    login = os.environ.get("EB_AGENT_LOGIN", "")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}", login):
        raise PhoneError("Set EB_AGENT_LOGIN to the authorized AI workflow account.")
    return login


def _create_issue(goal, criterion, update_id):
    login = _agent_login()
    repo = repository()
    check_origin(ROOT, repo)
    if _gh("user", "--jq", ".login") != login:
        raise PhoneError("Expected the AI workflow owner for this repository.")
    body = (
        f"## Description\n\n{goal}\n\n## Acceptance criteria\n\n- [ ] {criterion}\n\n"
        f"<!-- phone-update-{update_id} -->"
    )
    payload = dict(title=goal[:100], body=body, labels=["ai-agent", "phone-triggered"])
    raw = _gh(f"repos/{repo}/issues", "--method", "POST", "--input", "-",
              data=json.dumps(payload))
    try:
        issue = json.loads(raw)
        number = issue["number"]
        if (type(number) is int and number > 0 and issue["state"] == "open"
                and issue["html_url"] == f"https://github.com/{repo}/issues/{number}"
                and issue["user"]["login"] == login
                and set(payload["labels"]) <= {label["name"] for label in issue["labels"]}):
            return number
    except (ValueError, KeyError, TypeError):
        pass
    raise PhoneError("Could not verify the created Issue and labels.")


def _request(message, owner):
    sender, chat = message.get("from", {}), message.get("chat", {})
    if not (chat.get("type") == "private" and chat.get("id") == owner
            and sender.get("id") == owner and sender.get("is_bot") is False
            and "forward_origin" not in message and "via_bot" not in message):
        return None
    text = message.get("text", "")
    if not isinstance(text, str) or not text.startswith("/task "):
        return None
    parts = [part.strip() for part in text[6:].split("|")]
    if (len(parts) != 2 or PRIVATE.search(text)
            or not all(re.fullmatch(r"[\w ,.!?()'’+-]{4,240}", part) for part in parts)):
        raise PhoneError("Use /task public goal | observable acceptance check. Plain text only.")
    return parts


def _report(number, result):
    web = f"https://github.com/{repository()}"
    lines = [f"{web}/issues/{number}"]
    stage = result.get("stage")
    if isinstance(stage, str) and stage in STAGES:
        lines.append(stage)
    if stage == "clarify":
        lines.append("What behavior should change and how should QA verify it? "
                     "Clarify on this Issue and ask the operator to review. "
                     "Another /task creates a new Issue.")
    if stage == "rejected":
        lines.append("Request declined. Review scope on this Issue before proceeding. "
                     "Only use /task for a separate change. It creates a new Issue.")
    pr = result.get("pr_url")
    if isinstance(pr, str) and re.fullmatch(re.escape(web) + r"/pull/[1-9]\d*", pr):
        lines.append(pr)
    dev = os.environ.get("EB_DEV_URL", "")
    if re.fullmatch(r"https://[a-zA-Z0-9.-]+/?", dev) and result.get("dev_url") == dev:
        lines.append(dev)
    tokens, cost = result.get("tokens"), result.get("cost_usd")
    if type(tokens) is int and tokens >= 0:
        lines.append(f"Tokens: {tokens}")
    if type(cost) in (int, float) and math.isfinite(cost) and cost >= 0:
        label = "Budget estimate" if result.get("estimated") else "Cost"
        lines.append(f"{label}: $" + format(cost, ".6f"))
    # Never forward free-form findings. Only permit fixed status strings or counts.
    summary = result.get("summary")
    if isinstance(summary, str) and re.fullmatch(
            r"(?i)(qa[ :]+)?(pass|fail|\d+ passed, \d+ failed)", summary):
        lines.append(summary)
    return "\n".join(lines)


def _handle(db, token, owner, update, run_issue):
    uid = update["update_id"]
    if type(uid) is not int or uid < 0:
        raise PhoneError("Invalid update ID.")
    # Commit before any external side effect. Reconcile uncertain writes manually.
    with db:
        claim = db.execute("INSERT OR IGNORE INTO receipts VALUES (?, NULL, 'received')", (uid,))
    if not claim.rowcount:
        return
    try:
        request = _request(update.get("message", {}), owner)
    except PhoneError as exc:
        _send(token, owner, str(exc))
        return
    if request is None:
        return
    with db:
        db.execute("UPDATE receipts SET status='creating' WHERE id=?", (uid,))
    try:
        number = _create_issue(*request, uid)
        with db:
            db.execute("UPDATE receipts SET issue=?, status='running' WHERE id=?", (number, uid))
        result = run_issue(number)
        report = _report(number, result)
    except Exception:
        _send(token, owner, "Task interrupted. Check the private receipt ledger before retrying.")
        raise PhoneError("Phone dispatch halted for reconciliation.") from None
    with db:
        db.execute("UPDATE receipts SET status='report_pending' WHERE id=?", (uid,))
    _send(token, owner, report)
    status = "await_dev" if result.get("stage") == "await_dev" else "reported"
    with db:
        db.execute("UPDATE receipts SET status=? WHERE id=?", (status, uid))


def _previews(db, token, owner, recheck):
    rows = db.execute("SELECT id,issue FROM receipts WHERE status='await_dev' ORDER BY id").fetchall()
    for uid, number in rows:
        result = recheck(number)
        if result.get("stage") != "await_human" or not result.get("dev_url"):
            continue
        with db:
            claim = db.execute("UPDATE receipts SET status='report_pending' "
                               "WHERE id=? AND status='await_dev'", (uid,))
        if claim.rowcount:
            _send(token, owner, _report(number, result))
            with db:
                db.execute("UPDATE receipts SET status='reported' WHERE id=?", (uid,))


def poll(run_issue, state_dir: Path, *, recheck=None):
    """Long-poll a dedicated bot. run_issue(number) returns a report dict."""
    _agent_login()
    token, owner = _credentials()
    check_origin(ROOT, repository())
    state_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    with closing(sqlite3.connect(state_dir / "phone.sqlite3")) as db:
        db.execute("CREATE TABLE IF NOT EXISTS receipts (id INTEGER PRIMARY KEY, issue INTEGER, status TEXT)")
        offset = 0
        while True:
            if recheck and os.environ.get("EB_DEV_URL"):
                _previews(db, token, owner, recheck)
            updates = _telegram(token, "getUpdates", allowed_updates=["message"],
                                timeout=25, limit=10, offset=offset)
            if not isinstance(updates, list):
                raise PhoneError("Invalid Telegram batch.")
            for update in updates:
                _handle(db, token, owner, update, run_issue)
                offset = update["update_id"] + 1


_CAUSES = {
    "deploy": "Deployment regression possible. Compare revisions and assess rollback.",
    "db": "Database saturation possible. Inspect the connection pool and slow queries.",
    "upstream": "Dependency failure possible. Inspect dependency traces and fallback health.",
    "unknown": "Cause unknown. Correlate the trace and deploy timeline before intervening.",
}


def packet(export: Path, diagnose=None):
    """Read a trusted SLO export. A classifier may select a known hypothesis."""
    with export.open("rb") as stream:
        event = json.loads(stream.read(65536))
    rules = {
        "slo": r"down|5xx|p95",
        "route": r"/[a-z0-9_{}/-]{0,80}",
        "trace": r"[a-f0-9]{32}",
        "before": r"[a-f0-9]{7,40}",
        "after": r"[a-f0-9]{7,40}",
        "component": r"api|frontend|worker|db|ingress|infra",
        "signal": r"deploy|db|upstream|unknown",
    }
    if not isinstance(event, dict) or not all(
            isinstance(event.get(key), str) and re.fullmatch(pattern, event[key])
            for key, pattern in rules.items()):
        raise PhoneError("Invalid SLO evidence.")
    if PRIVATE.search(event["route"]):
        raise PhoneError("Provide a route template without identifiers.")
    safe = {key: event[key] for key in rules}
    cause = safe["signal"]
    if diagnose:
        try:
            cause = diagnose(safe.copy())
        except Exception:
            cause = "unknown"
    if not isinstance(cause, str) or cause not in _CAUSES:
        cause = "unknown"
    return (f"PROD {safe['slo']} on {safe['route']}\nTrace {safe['trace']}\n"
            f"Recent change ({safe['component']}): https://github.com/{repository()}/compare/{safe['before']}...{safe['after']}\n"
            f"{_CAUSES[cause]}")


def alert(export: Path, diagnose=None):
    token, owner = _credentials()
    _send(token, owner, packet(export, diagnose))
