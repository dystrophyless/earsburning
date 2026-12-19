"""Private Telegram transport for AI workflow tasks and read-only alerts."""

import base64
from contextlib import closing
import http.client
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import time
import uuid


from . import diagnostics, graph, project_map, reasons
from .delivery import CI_FAILED, CI_NAME, CI_OK, CI_STATUSES, REPO, check_origin, ci_outcome, command, repository, verify_product
from .preflight import PreflightError

ROOT = Path(__file__).resolve().parents[1]
WEB = f"https://github.com/{REPO}"
STAGES = {"await_human", "await_dev", "escalate", "clarify", "rejected", "budget_exhausted"}
PRIVATE = re.compile(
    r"(?i)password|passwd|bearer|secret|private key|api[ _-]?key|token|"
    r"gh[pousr]_|github_pat_|sk-[a-z0-9]{8}|AKIA|[a-z0-9_-]{28,}|@|://|"
    r"\d{6,}|(?:\d{1,3}\.){3}\d{1,3}"
)
PUBLIC_BLOCK = re.compile(
    r"gh[pousr]_|github_pat_|sk-[A-Za-z0-9_-]{8,}|AKIA[0-9A-Z]{16}|"
    r"\d{6,}:[\w-]{20,}|bearer\s+\S+|-----BEGIN|\b(?:api[ _-]?key|secret)\b|"
    r"""(?:[\w.!#$%&'*+/=?^\x60{|}~-]+|"[^"\r\n]+")@[\w-]+(?:\.[\w-]+)+|"""
    r"(?:\d{1,3}\.){3}\d{1,3}|"
    r"(?-i:(?<![\w-])(?=[A-Za-z0-9]*\d)(?=[A-Za-z0-9]*[A-Za-z])[A-Za-z0-9]{32,}(?![\w-]))",
    re.IGNORECASE,
)
USERINFO = re.compile(r"(?i)(?:\b[a-z][a-z0-9+.\-]*:)?//[^/\s?#]*@")
RECEIPT_CODES = (
    "invalid_update", "unsafe_text", "voice_failed", "intake_conflict", "intake_failed",
    "preflight_failed", "github_failed", "issue_unverified", "dispatch_halted",
)
_FAILURE_CODES = {
    "voice_failed", "intake_failed", "github_failed", "issue_unverified",
    "preflight_failed", "dispatch_halted",
}
_TELEGRAM_FAILURE = "Telegram operation failed. Inspect bot connectivity privately."


class PhoneError(RuntimeError):
    """Errors must exclude tokens, prompts and vendor responses."""

    def __init__(self, message, code=None):
        super().__init__(message)
        self.code = code


def _credentials():
    token = os.environ.get("EB_TELEGRAM_TOKEN", "")
    owner = os.environ.get("EB_TELEGRAM_OWNER_ID", "")
    chat = os.environ.get("EB_TELEGRAM_CHAT_ID", "")
    if not (re.fullmatch(r"\d+:[\w-]{20,}", token, re.ASCII)
            and re.fullmatch(r"[1-9][0-9]{0,18}", owner) and chat == owner):
        raise PhoneError("Configure the bot and one matching private owner and chat.")
    return token, int(owner)


def _telegram(token, method, *, wait=40, **payload):
    # Direct TLS. Do not follow redirects carrying bot credentials.
    status = None
    err = source = PhoneError(_TELEGRAM_FAILURE)
    try:
        with closing(http.client.HTTPSConnection("api.telegram.org", timeout=wait)) as conn:
            conn.request("POST", f"/bot{token}/{method}", json.dumps(payload),
                         {"Content-Type": "application/json"})
            response = conn.getresponse()
            status = response.status
            if status == 200:
                data = json.loads(response.read(2**20))
                if isinstance(data, dict) and data.get("ok") is True and "result" in data:
                    return data["result"]
    except (OSError, http.client.HTTPException, ValueError, RecursionError) as exc:
        source = exc
    operation = method if method in ("getUpdates", "sendMessage", "getFile") else "other"
    diagnostics.record_once(source, "telegram:" + operation, "failed", status=status)
    raise diagnostics.carry(source, err) from None


def _send(token, owner, message, wait=40):
    _telegram(token, "sendMessage", wait=wait, chat_id=owner, text=message, disable_web_page_preview=True)


# Progress messages use only these fixed strings, never agent output or logs.
LABELS = {"intake": "Intake", "pm": "planning", "consistency_review": "plan review",
          "dev": "development", "qa": "QA", "deploy_dev": "DEV deployment"}
STARTED = {"pm": "Planning started.", "dev": "Development started.", "qa": "QA started."}
# A slow Telegram call may delay a progress message, never hold the run for long.
PROGRESS_WAIT = 10
STOPPED = {"escalate": "needs human review", "clarify": "needs clarification",
           "rejected": "request declined", "budget_exhausted": "budget exhausted"}


def _stop_lines(stage, target, code):
    label = f"Stopped at {LABELS[stage]}" if stage in LABELS else "Stopped"
    return [f"{label}: {STOPPED[target]}.", f"Reason: {code}"]


class _Progress:
    """Best-effort, at-most-once owner notifications for one phone update."""

    def __init__(self, db, token, owner, uid, issue=None, state_dir=None):
        self.db, self.token, self.owner, self.uid = db, token, owner, uid
        self.issue, self.state_dir = issue, state_dir
        self.stage = None
        self.stopped = None

    def send(self, key, text):
        try:
            with self.db:
                claim = self.db.execute("INSERT OR IGNORE INTO progress VALUES (?, ?)", (self.uid, key))
            if claim.rowcount:
                _send(self.token, self.owner, text, PROGRESS_WAIT)
        except Exception:
            pass  # A failed notification never stops or repeats the run.

    def __call__(self, event):
        stage, target = event.get("stage"), event.get("target")
        if self.issue is not None and self.state_dir is not None and target in STOPPED:
            self.stopped = (stage, target, reasons.reason_code(stage, target, event.get("reason")))
            return
        if stage not in LABELS:
            return
        key = f"{stage}:{event.get('attempt')}"
        if target is None:
            self.stage = stage
            if stage in STARTED:
                self.send(key, STARTED[stage])
        elif target in STOPPED:
            self.send(key + ":stopped", f"Stopped at {LABELS[stage]}: {STOPPED[target]}.")

    def interrupted(self):
        where = f" during {LABELS[self.stage]}" if self.stage in LABELS else ""
        text = f"Task interrupted{where}. Check the private receipt ledger before retrying."
        if self.issue is None:
            return text
        return "\n".join([text, "Reason: interrupted", _issue_url(self.issue),
                          *_budget_lines(self.state_dir, self.issue)])


VOICE_LIMIT = 5 * 1024 * 1024
MODELS = ("fish-audio/transcribe-2-pro:free", "openai/whisper-large-v3-turbo")


def _check_size(item):
    size = item.get("file_size")
    if size is not None and (type(size) is not int or not 0 < size <= VOICE_LIMIT):
        raise PhoneError("Send a nonempty voice message up to 5 MiB.", "voice_failed")


def _download(token, voice):
    if not isinstance(voice, dict) or not isinstance(voice.get("file_id"), str):
        raise PhoneError("Invalid Telegram voice message. Send a text /task.", "voice_failed")
    _check_size(voice)
    try:
        info = _telegram(token, "getFile", file_id=voice["file_id"])
    except PhoneError as exc:
        raise diagnostics.carry(exc, PhoneError(_TELEGRAM_FAILURE, "voice_failed")) from None
    path = info.get("file_path") if isinstance(info, dict) else None
    if not isinstance(path, str) or not re.fullmatch(r"(?:[\w-]+/)*[\w-]+\.[\w-]+", path, re.ASCII):
        raise PhoneError("Invalid Telegram voice file. Send a text /task.", "voice_failed")
    _check_size(info)
    status = None
    err = source = PhoneError("Telegram voice download failed. Send a text /task.", "voice_failed")
    try:
        with closing(http.client.HTTPSConnection("api.telegram.org", timeout=30)) as conn:
            conn.request("GET", f"/file/bot{token}/{path}")
            response = conn.getresponse()
            status = response.status
            if status == 200:
                audio = response.read(VOICE_LIMIT + 1)
                _check_size({"file_size": len(audio)})
                return audio
    except (OSError, http.client.HTTPException, ValueError, PhoneError) as exc:
        source = exc
        if isinstance(exc, PhoneError):
            err = exc
    diagnostics.record_once(source, "telegram:download", "failed", status=status)
    raise diagnostics.carry(source, err) from None


def _voice_task(token, voice):
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not key or not key.isascii() or not key.isprintable():
        raise PhoneError("Voice transcription is not configured. Send a text /task.", "voice_failed")
    audio = {"data": base64.b64encode(_download(token, voice)).decode("ascii"), "format": "ogg"}
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {key}"}
    rejected = False
    for model in MODELS:
        body = json.dumps({"model": model, "input_audio": audio})
        for attempt in range(2):
            if attempt:
                time.sleep(1)
            status = source = None
            try:
                with closing(http.client.HTTPSConnection("openrouter.ai", timeout=30)) as conn:
                    conn.request("POST", "/api/v1/audio/transcriptions", body, headers)
                    response = conn.getresponse()
                    status = response.status
                    if status in (408, 429) or status >= 500:
                        continue
                    raw = response.read(65537)
                    if status == 200 and len(raw) <= 65536:
                        result = json.loads(raw)
                        text = result.get("text") if isinstance(result, dict) else None
                        if isinstance(text, str):
                            text = re.sub(r"<\|speaker:\d+\|>", " ", text)
                            text = " ".join(text.split())
                            if text:
                                return text
                    if status == 415 or (status in (400, 422) and b"ogg" in raw.lower()):
                        rejected = True
                    break
            except (OSError, http.client.HTTPException) as exc:
                source = exc
                continue
            except (ValueError, RecursionError) as exc:
                source = exc
                break
    err = PhoneError(
        "A transcription model rejected Telegram OGG/Opus. Send a text /task." if rejected
        else "Voice transcription failed. Send a text /task.", "voice_failed",
    )
    source = source if source is not None else err
    diagnostics.record_once(source, "openrouter:transcribe", "voice_failed", status=status)
    raise diagnostics.carry(source, err) from None


def _gh(*args, data=None):
    blocked = ("EB_TELEGRAM_", "BB_", "CLAUDE_", "ANTHROPIC_", "OPENAI_", "OPENROUTER_", "GIT_")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(blocked)}
    env.update(GH_HOST="github.com", GH_PROMPT_DISABLED="1")
    try:
        result = subprocess.run(
            ["gh", "api", "--hostname", "github.com", *args],
            input=data, text=True, encoding="utf-8", capture_output=True, env=env,
            timeout=30, check=True,
        )
        return result.stdout.strip()
    except (OSError, subprocess.SubprocessError, UnicodeError) as exc:
        stderr = (getattr(exc, "stderr", None) or "").splitlines()
        status, detail = diagnostics.github_detail(stderr[0] if stderr else "")
        diagnostics.record_once(exc, diagnostics.operation(("gh", "api", *args)), "failed",
                                status=status, detail=detail)
        err = PhoneError("GitHub command failed. Verify the Issue ledger before retrying.", "github_failed")
        raise diagnostics.carry(exc, err) from None


def _agent_login():
    login = os.environ.get("EB_AGENT_LOGIN", "")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}", login):
        raise PhoneError("Set EB_AGENT_LOGIN to the authorized AI workflow account.")
    return login


def _create_issue(goal, summary, update_id):
    try:
        login = _agent_login()
        repo = repository()
        check_origin(ROOT, repo)
        verify_product(ROOT)
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
        err = PhoneError("Could not verify the workflow account and repository.", "issue_unverified")
        raise diagnostics.carry(exc, err) from None
    if _gh("user", "--jq", ".login") != login:
        raise PhoneError("Expected the AI workflow owner for this repository.", "issue_unverified")
    body = (
        f"## Description\n\n{goal}\n\n## Intake\n\n{summary}\n\n"
        "## Acceptance criteria\n\nPM defines the testable criteria in the specification.\n\n"
        f"<!-- phone-update-{update_id} -->"
    )
    payload = dict(title=goal.splitlines()[0][:100].strip(), body=body, labels=["ai-agent", "phone-triggered"])
    raw = _gh(f"repos/{repo}/issues", "--method", "POST", "--input", "-",
              data=json.dumps(payload))
    try:
        issue = json.loads(raw)
        number = issue["number"]
        if (type(number) is int and number > 0 and issue["state"] == "open"
                and issue["html_url"] == f"https://github.com/{repo}/issues/{number}"
                and issue["user"]["login"] == login
                and set(payload["labels"]) <= {label["name"] for label in issue["labels"]}):
            return number, graph.fingerprint(dict(number=number, **payload))
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        err = PhoneError("Could not verify the created Issue and labels.", "issue_unverified")
        raise diagnostics.carry(exc, err) from None
    raise PhoneError("Could not verify the created Issue and labels.", "issue_unverified")


def _request(message, owner, token):
    sender, chat = message.get("from", {}), message.get("chat", {})
    if not (chat.get("type") == "private" and chat.get("id") == owner
            and sender.get("id") == owner and sender.get("is_bot") is False
            and "forward_origin" not in message and "via_bot" not in message):
        return None
    text = _voice_task(token, message["voice"]) if "voice" in message else message.get("text")
    if not isinstance(text, str):
        return None
    text = " ".join(text.split())
    if not _public(text):
        raise PhoneError("Send a short public request in plain text without private details.", "unsafe_text")
    return text


def _public(text):
    return (bool(re.fullmatch(r"""[\w ,.!?()'"«»’+:;—–/|%#\x60\[\]@=&*-]{1,1500}""", text))
            and not PUBLIC_BLOCK.search(text) and not USERINFO.search(text) and not graph.SECRET.search(text)
            and bool(re.search(r"\w", text)))


class _Draft:
    """Read-only graph input before there is a GitHub number."""

    def __init__(self, messages):
        self.data = dict(number=None, labels=[], title="Phone request before Issue creation",
                         body=messages.copy())

    def read_issue(self):
        return self.data

    def snapshot(self):
        err = PhoneError("Intake requires a clean checkout.", "intake_failed")
        try:
            if not command(ROOT, "git", "status", "--porcelain"):
                return command(ROOT, "git", "rev-parse", "HEAD")
        except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
            diagnostics.record_once(exc, "dispatch", err.code)
            raise diagnostics.carry(exc, err) from None
        diagnostics.record_once(err, "dispatch", err.code)
        raise err


def _project():
    try:
        return project_map.collect(ROOT, repository(), _gh, _public)
    except (RuntimeError, OSError, ValueError, KeyError, IndexError, TypeError, subprocess.SubprocessError) as exc:
        err = PhoneError("Project lookup unavailable. No Issue created. Please try again later.", "intake_failed")
        raise diagnostics.carry(exc, err) from None


def _reference(item):
    route = "pull" if item["kind"] == "PR" else "issues"
    return f"{item['kind']} ({item['state']}) https://github.com/{repository()}/{route}/{item['number']}"


def _intake(db, uid, scope, text, agent, budget, mode):
    row = db.execute("SELECT data FROM conversation WHERE id=1").fetchone()
    if row:
        saved = json.loads(row[0])
        state, events, messages = saved["state"], saved["events"], saved["messages"]
        if (saved["scope"] != scope or state["mode"] != mode or state["pending"]
                or graph.Budget(**state["limits"]) != budget):
            raise PhoneError("Inspect the pending private Intake before continuing.", "intake_conflict")
    else:
        state, events, messages = graph.initial_state(budget, mode), [], []
    messages.append({"owner": text})
    project = _project()
    draft = _Draft(messages)
    draft.data["project"] = project
    event = dict(id=uuid.uuid4().hex, stage="intake", started=time.time(), attempt=len(events)+1)
    state.update(stage="intake", pending=event, issue_hash=graph.fingerprint(draft.data), outputs={})
    with db:
        db.execute("UPDATE receipts SET status='intake' WHERE id=?", (uid,))
        db.execute("INSERT OR REPLACE INTO conversation VALUES(1,?)",
                   (json.dumps(dict(scope=scope, state=state, events=events, messages=messages)),))
    graph.finish_node(state, draft, agent, None, budget)
    events.append(event)
    summary = state["outputs"].get("intake", "")
    stage = state["stage"]
    split = summary.startswith("SPLIT ") and stage != "budget_exhausted"
    summary = " ".join(summary.split())
    catalog = project["catalog"]
    match = re.fullmatch(r"WORK (\d+)[.:]? (.+)", summary)
    reference = None
    if split:
        stage = state["stage"] = event["target"] = "clarify"
        event["reason"] = "Request too large"
    elif match and match[1] in catalog:
        reference = dict(catalog[match[1]], number=int(match[1]))
        summary = match[2]
    elif re.match(r"WORK\b", summary):
        summary = ""
    elif len(events) == 1:
        reference = next((dict(item, number=int(n)) for n, item in catalog.items()
                          if item["state"] in ("open", "merged")
                          and item["title"].casefold() == text[:100].strip().casefold()), None)
        if reference:
            summary = ("Что нужно изменить относительно этой задачи?" if re.search("[А-Яа-я]", text)
                       else "What should change relative to this work?")
    if reference and stage in ("pm", "rejected", "clarify"):
        stage = state["stage"] = event["target"] = "clarify"
        event["reason"] = "Possible duplicate"
        event["reference"] = reference
    reply = "Intake stopped. Inspect the private ledger before retrying."
    if stage == "budget_exhausted" or (stage in ("pm", "clarify") and (
            state["tokens"] >= budget.tokens or budget.usd - state["cost_usd"] < 0.0001)):
        stage = "budget_exhausted"
        reply = "\n".join([
            *_stop_lines("intake", stage, reasons.reason_code("intake", stage, None)),
            *_intake_usage_lines(state, events),
        ])
    elif split:
        lines = _stop_lines("intake", stage, reasons.reason_code("intake", stage, event["reason"]))
        if len(events) >= 3:
            stage = "limit"
            lines.append("Intake stopped after three rounds. Send a new request with more detail.")
        else:
            lines.append("Split this request into smaller changes or move it to the operator workflow.")
        lines.extend(_intake_usage_lines(state, events))
        reply = "\n".join(lines)
        if stage == "clarify":
            messages.append({"intake": reply})
    elif "[redacted]" in summary or not _public(summary):
        stage = "escalate"
    elif stage == "clarify":
        if len(events) >= 3:
            stage, reply = "limit", "Intake stopped after three rounds. Send a new request with more detail."
        else:
            reply = summary + ("\n" + _reference(reference) if reference else "")
            messages.append({"intake": reply})
    elif stage == "rejected":
        reply = summary
    elif stage == "pm":
        state["compact"] = True
        state["outputs"]["intake"] = summary
        state["project_evidence"] = project
        state["project_evidence"]["prior_matches"] = [e["reference"] for e in events if "reference" in e]
        event["summary"] = summary
    with db:
        db.execute("INSERT INTO intake_spend VALUES(?,?,?)", (uid, stage, json.dumps(event)))
        db.execute("UPDATE receipts SET status=? WHERE id=?", (stage, uid))
        if stage == "clarify":
            db.execute("UPDATE conversation SET data=? WHERE id=1",
                       (json.dumps(dict(scope=scope, state=state, events=events, messages=messages)),))
        else:
            db.execute("DELETE FROM conversation")
    if stage != "pm":
        return reply
    request = "\n\n".join(m["owner"] for m in messages if "owner" in m)
    return request, state, events


def _ci_lines(checks):
    """Fixed-format CI lines from validated names and enumerated states, never logs."""
    if not isinstance(checks, list):
        return []
    rows = [c for c in checks if isinstance(c, dict) and isinstance(c.get("name"), str)
            and CI_NAME.fullmatch(c["name"]) and c.get("status") in CI_STATUSES
            and c.get("conclusion") in CI_OK | CI_FAILED | {"pending", "unknown"}]
    lines = [f"CI {ci_outcome(rows)[0]}"] if rows else ["CI pending"]
    return lines + [f"CI {c['name']}: {c['status']}/{c['conclusion']}" for c in rows[:10]]


def _token_count(tokens):
    return f"{tokens:,}".replace(",", " ")


def _intake_usage_lines(state, events):
    incomplete = " (incomplete)" if any(event.get("usage_unknown") for event in events) else ""
    cost_label = "Budget estimate" if state.get("estimated") else "Cost"
    return [f"Total: {_token_count(state['tokens'])} tokens{incomplete}",
            f"{cost_label}: ${state['cost_usd']:.2f}"]


def _report(number, result):
    web = f"https://github.com/{repository()}"
    lines = [f"{web}/issues/{number}"]
    stage = result.get("stage")
    if isinstance(stage, str) and stage in STAGES:
        lines.append(stage)
    if stage in ("clarify", "rejected"):
        lines.append("Review this Issue with the operator. A new message starts a separate request.")
    pr = result.get("pr_url")
    if isinstance(pr, str) and re.fullmatch(re.escape(web) + r"/pull/[1-9]\d*", pr):
        lines.append(pr)
    dev = os.environ.get("EB_DEV_URL", "")
    if re.fullmatch(r"https://[a-zA-Z0-9.-]+/?", dev) and result.get("dev_url") == dev:
        lines.append(dev)
        if result.get("dev_superseded") is True:
            lines.append("DEV may now serve a newer revision.")
    lines.extend(_ci_lines(result.get("ci")))
    tokens, cost = result.get("tokens"), result.get("cost_usd")
    if type(tokens) is int and tokens >= 0:
        lines.append(f"Tokens: {_token_count(tokens)}")
    if type(cost) in (int, float) and math.isfinite(cost) and cost >= 0:
        label = "Budget estimate" if result.get("estimated") else "Cost"
        lines.append(f"{label}: ${cost:.2f}")
    # Never forward free-form findings. Only permit fixed status strings or counts.
    summary = result.get("summary")
    if isinstance(summary, str) and re.fullmatch(
            r"(?i)(qa[ :]+)?(pass|fail|\d+ passed, \d+ failed)", summary):
        lines.append(summary)
    return "\n".join(lines)


_BUDGET_STAGES = (("intake", "Intake"), ("pm", "PM"), ("consistency_review", "Review"),
                  ("dev", "Dev"), ("qa", "QA"), ("deploy_dev", "Deploy"))
_BUDGET_UNAVAILABLE = "Budget data unavailable."


def _known(tokens, cost):
    return (type(tokens) is int and tokens >= 0
            and type(cost) in (int, float) and math.isfinite(cost) and cost >= 0)


def _issue_url(number):
    return f"https://github.com/{repository()}/issues/{number}"


def _journal_uri(state_dir: Path | None, number: int) -> str:
    if state_dir is None or type(number) is not int or number < 1:
        raise ValueError("Invalid journal reference")
    file = Path(state_dir) / f"issue-{number}.sqlite3"
    return f"{file.resolve().as_uri()}?mode=ro"


def _budget_lines(state_dir: Path | None, number: int) -> list[str]:
    unavailable = [_BUDGET_UNAVAILABLE]
    try:
        with closing(sqlite3.connect(_journal_uri(state_dir, number), uri=True)) as journal:
            run = journal.execute("SELECT data FROM run WHERE id=1").fetchone()
            rows = journal.execute("SELECT data FROM trace ORDER BY rowid").fetchall()
        state = json.loads(run[0])
        total, spent, estimated = state["tokens"], state["cost_usd"], state.get("estimated") is True
        if not _known(total, spent):
            return unavailable
        sums = {}
        for (data,) in rows:
            event = json.loads(data)
            stage = event.get("stage")
            if stage not in dict(_BUDGET_STAGES):
                continue
            tokens, cost = event.get("tokens"), event.get("cost_usd")
            entry = sums.setdefault(stage, [0, 0.0, False])
            if _known(tokens, cost) and event.get("usage_unknown") is not True:
                entry[0] += tokens
                entry[1] += cost
            else:
                entry[2] = True
                if _known(tokens, cost):
                    entry[0] += tokens
                    entry[1] += cost
    except (sqlite3.Error, ValueError, KeyError, TypeError, OSError, AttributeError, IndexError):
        return unavailable
    lines = []
    for stage, label in _BUDGET_STAGES:
        if stage in sums:
            tokens, cost, partial = sums[stage]
            suffix = ", usage partly unknown" if partial else ""
            lines.append(f"{label}: {_token_count(tokens)} tokens, ${cost:.2f}{suffix}")
    incomplete = any(entry[2] for entry in sums.values())
    lines.append(f"Total: {_token_count(total)} tokens" + (" (incomplete)" if incomplete else ""))
    lines.append(f"{'Budget estimate' if estimated else 'Cost'}: ${spent:.2f}")
    return lines


def budget_report(db, state_dir):
    """Read-only per-stage usage of the latest phone-created Issue. Fixed text only."""
    row = db.execute("SELECT issue FROM receipts WHERE issue IS NOT NULL ORDER BY id DESC LIMIT 1").fetchone()
    if row is None or state_dir is None:
        return "No task budget recorded yet."
    number = row[0]
    lines = _budget_lines(state_dir, number)
    if lines == [_BUDGET_UNAVAILABLE]:
        return _BUDGET_UNAVAILABLE
    return "\n".join([_issue_url(number), *lines])


def _last_event(state_dir: Path | None, number: int) -> dict | None:
    try:
        with closing(sqlite3.connect(_journal_uri(state_dir, number), uri=True)) as journal:
            row = journal.execute("SELECT data FROM trace ORDER BY rowid DESC LIMIT 1").fetchone()
        if row is None:
            return None
        event = json.loads(row[0])
        if isinstance(event, dict):
            fields = {key: event.get(key) for key in ("stage", "target", "reason")}
            if all(value is None or isinstance(value, str) for value in fields.values()):
                return fields
    except (sqlite3.Error, ValueError, TypeError, OSError, RuntimeError):
        pass
    return None


def _final(number: int, result: dict, progress: _Progress | None, state_dir: Path | None) -> str:
    target = result.get("stage")
    if isinstance(target, str) and target in STOPPED:
        if progress is not None and progress.stopped is not None:
            stage, target, code = progress.stopped
        else:
            event = _last_event(state_dir, number) or {}
            stage = event.get("stage")
            code = reasons.reason_code(stage, target, event.get("reason"))
        lines = [*_stop_lines(stage, target, code), _issue_url(number)]
    elif target == "await_dev":
        lines = [_report(number, result | {"dev_url": ""}),
                 "DEV deployment pending. Operator checklist step 7 in docs/agents/PHONE.md."]
    else:
        lines = [_report(number, result)]
    return "\n".join([*lines, *_budget_lines(state_dir, number)])


def _fail(db, uid, code):
    with db:
        db.execute("INSERT OR REPLACE INTO receipt_reasons VALUES (?, ?)", (uid, code))
        db.execute("UPDATE receipts SET status='error' WHERE id=? AND status='received'", (uid,))


def _record_failure(db, uid, exc):
    code = exc.code if exc.code in RECEIPT_CODES else "dispatch_halted"
    _fail(db, uid, code)
    diagnostics.record_once(exc, "dispatch", exc.code if exc.code in _FAILURE_CODES else "exception")


def _handle(db, token, owner, update, run_issue, agent, budget, mode, *, state_dir=None, preflight=None):
    uid = update.get("update_id") if isinstance(update, dict) else None
    if type(uid) is not int or not 0 <= uid < 2**63:
        err = PhoneError("Invalid update ID.", "invalid_update")
        if type(uid) is int and -2**63 <= uid < 0:
            _fail(db, uid, err.code)
        diagnostics.record_once(err, "dispatch", "exception")
        raise err
    # Commit before any external side effect. Reconcile uncertain writes manually.
    with db:
        claim = db.execute("INSERT OR IGNORE INTO receipts VALUES (?, NULL, 'received')", (uid,))
    if not claim.rowcount:
        return
    progress = _Progress(db, token, owner, uid)
    try:
        text = _request(update.get("message", {}), owner, token)
        if text is None:
            with db:
                db.execute("UPDATE receipts SET status='ignored' WHERE id=?", (uid,))
            return
        if text == "/budget" and "voice" not in update["message"]:
            reply = budget_report(db, state_dir)
            with db:
                db.execute("UPDATE receipts SET status='budget' WHERE id=?", (uid,))
            _send(token, owner, reply)
            return
        progress.send("accepted", "Request accepted.")
        scope = [owner, token.split(":")[0], repository()]
        request = _intake(db, uid, scope, text, agent, budget, mode)
    except PhoneError as exc:
        _record_failure(db, uid, exc)
        _send(token, owner, str(exc))
        return
    if isinstance(request, str):
        status, = db.execute("SELECT status FROM receipts WHERE id=?", (uid,)).fetchone()
        if status in ("escalate", "limit", "budget_exhausted"):
            _fail(db, uid, "intake_failed")
        _send(token, owner, request)
        return
    goal, state, events = request
    if preflight is not None:
        try:
            preflight()
        except PreflightError as exc:
            err = diagnostics.carry(exc, PhoneError(
                f"Preflight failed: {exc.check}. No Issue was created. Fix the runner and send the request again.",
                "preflight_failed",
            ))
            _record_failure(db, uid, err)
            _send(token, owner, str(err))
            return
    try:
        with db:
            db.execute("UPDATE receipts SET status='creating' WHERE id=?", (uid,))
        number, state["issue_hash"] = _create_issue(goal, state["outputs"]["intake"], uid)
        progress.issue, progress.state_dir = number, state_dir
        with db:
            db.execute("UPDATE receipts SET issue=?, status='running' WHERE id=?", (number, uid))
        progress.send("intake", f"Intake passed. https://github.com/{repository()}/issues/{number}")
        result = run_issue(number, (state, events), progress)
        report = _final(number, result, progress, state_dir)
    except Exception as exc:
        if isinstance(exc, PhoneError):
            _record_failure(db, uid, exc)
        else:
            _fail(db, uid, "dispatch_halted")
            diagnostics.record_once(exc, "dispatch", "exception")
        code = exc.code if isinstance(exc, PhoneError) else None
        err = PhoneError("Phone dispatch halted for reconciliation.", code or "dispatch_halted")
        _send(token, owner, progress.interrupted())
        raise diagnostics.carry(exc, err) from None
    with db:
        db.execute("UPDATE receipts SET status='report_pending' WHERE id=?", (uid,))
    _send(token, owner, report)
    status = "await_dev" if result.get("stage") == "await_dev" else "reported"
    with db:
        db.execute("UPDATE receipts SET status=? WHERE id=?", (status, uid))


def _previews(db, token, owner, recheck, state_dir=None):
    rows = db.execute("SELECT id,issue FROM receipts WHERE status='await_dev' ORDER BY id").fetchall()
    for uid, number in rows:
        result = recheck(number)
        if result.get("stage") != "await_human" or not result.get("dev_url"):
            continue
        with db:
            claim = db.execute("UPDATE receipts SET status='report_pending' "
                               "WHERE id=? AND status='await_dev'", (uid,))
        if claim.rowcount:
            _send(token, owner, _final(number, result, None, state_dir))
            with db:
                db.execute("UPDATE receipts SET status='reported' WHERE id=?", (uid,))


def poll(run_issue, state_dir: Path, *, agent, budget, mode, recheck=None, preflight=None):
    """Long-poll a dedicated bot. run_issue(number, intake, progress) returns a report dict."""
    diagnostics.configure(state_dir)
    _agent_login()
    token, owner = _credentials()
    check_origin(ROOT, repository())
    verify_product(ROOT)
    state_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    with closing(sqlite3.connect(state_dir / "phone.sqlite3")) as db:
        db.execute("PRAGMA secure_delete=ON")
        db.execute("CREATE TABLE IF NOT EXISTS receipts (id INTEGER PRIMARY KEY, issue INTEGER, status TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS receipt_reasons (id INTEGER PRIMARY KEY, code TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS conversation (id INTEGER PRIMARY KEY, data TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS intake_spend (id INTEGER PRIMARY KEY, status TEXT, event TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS progress (id INTEGER, key TEXT, PRIMARY KEY (id, key))")
        offset = 0
        while True:
            if recheck and os.environ.get("EB_DEV_URL"):
                _previews(db, token, owner, recheck, state_dir)
            updates = _telegram(token, "getUpdates", allowed_updates=["message"],
                                timeout=25, limit=10, offset=offset)
            if not isinstance(updates, list):
                raise PhoneError("Invalid Telegram batch.")
            for update in updates:
                _handle(db, token, owner, update, run_issue, agent, budget, mode,
                        state_dir=state_dir, preflight=preflight)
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
