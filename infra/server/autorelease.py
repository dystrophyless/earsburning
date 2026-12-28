"""Automatic release timer tick for the single production server."""

from __future__ import annotations

from collections.abc import Callable
import dataclasses
from datetime import timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any
import urllib.request

import backup
import common
import release

LIVE_REPO_DIR = Path("/opt/earsburning")
STATE_FILENAME = "autorelease.json"
PUBLIC_DIRNAME = "public"
STATUS_FILENAME = "release.json"
RESEND_URL = "https://api.resend.com/emails"
USER_AGENT = "earsburning-release"
WAIT_FAST_ATTEMPTS = 6
WAIT_BACKOFF_TICKS = 12
FETCH_WAIT_KEY = "__fetch__"
RECOVER_INTERRUPTED = "interrupted"
RECOVER_BROKEN = "broken"
SERVER_PREFIX = "infra/server/"
EXCLUDED_SERVER_PREFIX = "infra/server/aws/"


def _default_state() -> dict[str, Any]:
    return {
        "handled": None,
        "handled_state": None,
        "handled_reason": None,
        "recover": None,
        "target": None,
        "state": None,
        "reason": None,
        "wait_target": None,
        "wait_attempts": 0,
        "wait_ticks": 0,
        "wait_alerted": False,
        "in_flight": None,
        "pending_alerts": [],
    }


def _clean_alert_queue(raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    cleaned: list[dict[str, str]] = []
    for item in raw:
        if (
            isinstance(item, dict)
            and isinstance(item.get("subject"), str)
            and isinstance(item.get("text"), str)
        ):
            cleaned.append({"subject": item["subject"], "text": item["text"]})
    return cleaned


def _load_state(settings: common.Settings) -> dict[str, Any]:
    path = settings.state_dir / STATE_FILENAME
    state = _default_state()
    if not path.is_file():
        return state
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return state
    if isinstance(loaded, dict):
        state.update(loaded)
    pending_alerts = _clean_alert_queue(state.get("pending_alerts"))
    legacy = state.pop("pending_alert", None)
    if (
        isinstance(legacy, dict)
        and isinstance(legacy.get("subject"), str)
        and isinstance(legacy.get("text"), str)
    ):
        pending_alerts.append({"subject": legacy["subject"], "text": legacy["text"]})
    state["pending_alerts"] = pending_alerts
    return state


def _atomic_write_json(path: Path, data: dict[str, Any], mode: int, prefix: str) -> None:
    fd, tmp_name = tempfile.mkstemp(prefix=prefix, suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(data, fh, indent=2, sort_keys=True)
            fh.write("\n")
        os.chmod(tmp_name, mode)
        os.replace(tmp_name, path)
    except Exception:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def _save_state(settings: common.Settings, state: dict[str, Any]) -> None:
    settings.state_dir.mkdir(parents=True, exist_ok=True)
    _atomic_write_json(
        settings.state_dir / STATE_FILENAME,
        state,
        0o600,
        ".autorelease.",
    )


def _write_status(
    settings: common.Settings,
    live: str | None,
    target: str,
    status_state: str,
    reason: str,
) -> None:
    public_dir = settings.state_dir / PUBLIC_DIRNAME
    # bootstrap.sh creates this directory and owns its permissions. Creating it
    # here under the unit's UMask=0077 would hide the file from the proxy.
    if not public_dir.is_dir():
        print(
            "autorelease: status directory is missing, release.json not written; "
            "run bootstrap.sh",
            file=sys.stderr,
        )
        return
    at = backup.utc_now().astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload = {
        "live": live,
        "target": target,
        "state": status_state,
        "reason": reason,
        "at": at,
    }
    _atomic_write_json(
        public_dir / STATUS_FILENAME,
        payload,
        0o644,
        ".release-status.",
    )


def _save_and_publish(
    settings: common.Settings,
    state: dict[str, Any],
    target: str,
    reported_state: str,
    reason: str,
) -> None:
    if state.get("recover") == RECOVER_BROKEN:
        effective_state = "broken"
        effective_reason = (
            reason
            if reported_state == "broken"
            else (state.get("handled_reason") or "site needs attention")
        )
    else:
        effective_state = reported_state
        effective_reason = reason
    state["target"] = target
    state["state"] = effective_state
    state["reason"] = effective_reason
    _save_state(settings, state)
    live = common.current_release(settings)
    _write_status(settings, live, target, effective_state, effective_reason)


def send_alert(settings: common.Settings, subject: str, text: str) -> bool:
    """Post an alert email via Resend without raising or leaking secrets."""
    try:
        app_env_path = settings.config_dir / "app.env"
        server_env_path = settings.config_dir / "server.env"
        if not app_env_path.is_file() or not server_env_path.is_file():
            return False
        app_env = common.read_env(app_env_path)
        server_env = common.read_env(server_env_path)
        api_key = app_env.get("RESEND_API_KEY", "").strip()
        mail_from = app_env.get("EB_MAIL_FROM", "").strip()
        mail_to = server_env.get("EB_ACME_EMAIL", "").strip()
        if not api_key or not mail_from or not mail_to:
            return False

        body = json.dumps(
            {
                "from": mail_from,
                "to": [mail_to],
                "subject": subject,
                "text": text,
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            RESEND_URL,
            data=body,
            method="POST",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "User-Agent": USER_AGENT,
            },
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            response.read()
            return 200 <= response.status < 300
    except Exception:
        return False


def _try_send_alert(
    settings: common.Settings,
    notify: Callable[[common.Settings, str, str], bool],
    subject: str,
    text: str,
) -> bool:
    try:
        return bool(notify(settings, subject, text))
    except Exception:
        return False


def _send_or_queue_alert(
    state: dict[str, Any],
    settings: common.Settings,
    notify: Callable[[common.Settings, str, str], bool],
    subject: str,
    text: str,
) -> None:
    pending = _clean_alert_queue(state.get("pending_alerts"))
    if _try_send_alert(settings, notify, subject, text):
        state["pending_alerts"] = pending
        return
    pending.append({"subject": subject, "text": text})
    state["pending_alerts"] = pending


def _retry_pending_alerts(
    state: dict[str, Any],
    settings: common.Settings,
    notify: Callable[[common.Settings, str, str], bool],
) -> None:
    pending = _clean_alert_queue(state.get("pending_alerts"))
    if not pending:
        state["pending_alerts"] = []
        return
    remaining: list[dict[str, str]] = []
    for alert in pending:
        if not _try_send_alert(settings, notify, alert["subject"], alert["text"]):
            remaining.append(alert)
    state["pending_alerts"] = remaining


def _clear_wait(state: dict[str, Any]) -> None:
    state["wait_target"] = None
    state["wait_attempts"] = 0
    state["wait_ticks"] = 0
    state["wait_alerted"] = False


def _should_skip_wait(state: dict[str, Any], wait_key: str) -> bool:
    if state.get("wait_target") != wait_key:
        return False
    attempts = int(state.get("wait_attempts", 0))
    if attempts < WAIT_FAST_ATTEMPTS:
        return False
    return int(state.get("wait_ticks", 0)) + 1 < WAIT_BACKOFF_TICKS


def _record_wait(
    state: dict[str, Any],
    settings: common.Settings,
    notify: Callable[[common.Settings, str, str], bool],
    wait_key: str,
) -> None:
    if state.get("wait_target") != wait_key:
        state["wait_target"] = wait_key
        state["wait_attempts"] = 0
        state["wait_ticks"] = 0
        state["wait_alerted"] = False

    attempts = int(state.get("wait_attempts", 0)) + 1
    state["wait_attempts"] = attempts
    state["wait_ticks"] = 0

    if attempts >= WAIT_FAST_ATTEMPTS and not state.get("wait_alerted"):
        state["wait_alerted"] = True
        if wait_key == FETCH_WAIT_KEY:
            text = (
                "Could not fetch new releases after 6 attempts. "
                "The releaser will retry hourly."
            )
        else:
            text = (
                f"Release of {wait_key[:12]} is still waiting after 6 attempts. "
                "The releaser will retry hourly."
            )
        if state.get("recover") == RECOVER_BROKEN:
            text += " The site still needs attention."
        _send_or_queue_alert(
            state,
            settings,
            notify,
            "earsburning release waiting",
            text,
        )


def _normalize_path(raw: str) -> str:
    path = raw.replace("\\", "/")
    while path.startswith("./"):
        path = path[2:]
    return path


def _needs_prepare(raw_path: str) -> bool:
    path = _normalize_path(raw_path)
    if path == "infra/server/bootstrap.sh":
        return True
    if path.startswith(SERVER_PREFIX) and not path.startswith(EXCLUDED_SERVER_PREFIX):
        return path.endswith(".service") or path.endswith(".timer")
    return False


def _git(repo_dir: Path, run: Callable[..., Any], *args: str) -> Any:
    return run(
        ["git", "-C", str(repo_dir), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="surrogateescape",
        check=False,
    )


def _fetch_target(repo_dir: Path, run: Callable[..., Any]) -> str | None:
    fetched = _git(repo_dir, run, "fetch", "origin", "main")
    if fetched.returncode != 0:
        return None
    rev = _git(repo_dir, run, "rev-parse", "origin/main")
    if rev.returncode != 0:
        return None
    sha = (rev.stdout or "").strip()
    if not release.SHA_RE.match(sha):
        return None
    return sha


def _diff_files(
    repo_dir: Path,
    running: str,
    target: str,
    run: Callable[..., Any],
) -> list[str] | None:
    diff = _git(
        repo_dir,
        run,
        "diff",
        "--name-only",
        "--no-renames",
        "-z",
        running,
        target,
    )
    if diff.returncode != 0:
        return None
    return [entry for entry in (diff.stdout or "").split("\0") if entry]


def _make_prepare(
    settings: common.Settings,
    run: Callable[..., Any],
) -> Callable[[], None]:
    script = settings.repo_dir / "infra" / "server" / "bootstrap.sh"

    def _prepare() -> None:
        result = run(
            ["bash", str(script)],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise common.Refused(f"bootstrap.sh failed (exit {result.returncode})")

    return _prepare


def _is_healthy(
    settings: common.Settings,
    tag: str,
    run: Callable[..., Any],
) -> bool:
    try:
        return bool(common.healthy(settings, tag, run=run))
    except Exception:
        return False


def tick(
    settings: common.Settings,
    run: Callable[..., Any] = subprocess.run,
    release_fn: Callable[..., int] = release.release,
    notify: Callable[[common.Settings, str, str], bool] = send_alert,
) -> int:
    """Run one automatic release tick and return 0 when completed."""
    running = common.current_release(settings)
    if running is None:
        return 0

    state = _load_state(settings)
    _retry_pending_alerts(state, settings, notify)

    # A run killed inside release (such as by the unit timeout) never returned.
    cut_off = state.get("in_flight")
    if cut_off:
        state["in_flight"] = None
        _record_wait(state, settings, notify, cut_off)

    if _should_skip_wait(state, FETCH_WAIT_KEY):
        state["wait_ticks"] = int(state.get("wait_ticks", 0)) + 1
        _save_and_publish(
            settings,
            state,
            state.get("target") or running,
            "waiting",
            "waiting to retry",
        )
        return 0

    target = _fetch_target(settings.repo_dir, run)
    if target is None:
        _record_wait(state, settings, notify, FETCH_WAIT_KEY)
        _save_and_publish(
            settings,
            state,
            state.get("target") or running,
            "waiting",
            "waiting to retry",
        )
        return 0

    if state.get("handled") == target:
        _clear_wait(state)
        refreshed_state = state.get("handled_state") or state.get("state") or "live"
        refreshed_reason = state.get("handled_reason") or state.get("reason") or "released"
        _save_and_publish(settings, state, target, refreshed_state, refreshed_reason)
        return 0

    if state.get("wait_target") is not None and state.get("wait_target") != target:
        _clear_wait(state)

    if _should_skip_wait(state, target):
        state["wait_ticks"] = int(state.get("wait_ticks", 0)) + 1
        _save_and_publish(settings, state, target, "waiting", "waiting to retry")
        return 0

    prev_recover = state.get("recover")
    changed_files: list[str] | None = None
    if not prev_recover:
        changed_files = _diff_files(settings.repo_dir, running, target, run)
        if changed_files is None:
            _record_wait(state, settings, notify, target)
            _save_and_publish(settings, state, target, "waiting", "waiting to retry")
            return 0

    use_prepare = bool(prev_recover) or any(
        _needs_prepare(path) for path in (changed_files or ())
    )
    prepare_fn: Callable[[], None] | None = None
    host_unsettled = False
    if use_prepare:
        bootstrap = _make_prepare(settings, run)

        def prepare_fn() -> None:
            nonlocal host_unsettled
            host_unsettled = True
            bootstrap()
            host_unsettled = False

    state["recover"] = (
        RECOVER_BROKEN if prev_recover == RECOVER_BROKEN else RECOVER_INTERRUPTED
    )
    state["target"] = target
    state["in_flight"] = target
    _save_state(settings, state)

    try:
        rc = release_fn(target, settings, run=run, prepare=prepare_fn)
    except Exception:
        state["in_flight"] = None
        healthy = _is_healthy(settings, running, run)
        if healthy and prev_recover != RECOVER_BROKEN:
            state["recover"] = RECOVER_INTERRUPTED
            state["handled"] = target
            state["handled_state"] = "failed"
            state["handled_reason"] = (
                "release stopped unexpectedly; previous version healthy"
            )
            _clear_wait(state)
            _send_or_queue_alert(
                state,
                settings,
                notify,
                "earsburning release failed",
                f"Release of {target[:12]} stopped unexpectedly. "
                f"Previous version {running[:12]} passed health check.",
            )
            _save_and_publish(
                settings,
                state,
                target,
                "failed",
                "release stopped unexpectedly; previous version healthy",
            )
        else:
            state["recover"] = RECOVER_BROKEN
            state["handled"] = target
            state["handled_state"] = "broken"
            state["handled_reason"] = (
                "release stopped unexpectedly; site needs attention"
            )
            _clear_wait(state)
            if healthy:
                detail = (
                    f". Version {running[:12]} passed health check, but an earlier "
                    "failed rollback is not yet repaired."
                )
            else:
                detail = f" and previous version {running[:12]} failed health check."
            _send_or_queue_alert(
                state,
                settings,
                notify,
                "earsburning site needs attention",
                f"Release of {target[:12]} stopped unexpectedly{detail} "
                "The site needs attention.",
            )
            _save_and_publish(
                settings,
                state,
                target,
                "broken",
                "release stopped unexpectedly; site needs attention",
            )
        return 0

    state["in_flight"] = None
    if rc == 0:
        state["recover"] = None
        state["handled"] = target
        state["handled_state"] = "live"
        state["handled_reason"] = "released"
        _clear_wait(state)
        _save_and_publish(settings, state, target, "live", "released")
    elif rc == 1:
        state["recover"] = None
        state["handled"] = target
        state["handled_state"] = "failed"
        state["handled_reason"] = "previous version restored"
        _clear_wait(state)
        _send_or_queue_alert(
            state,
            settings,
            notify,
            "earsburning release failed",
            f"Release of {target[:12]} failed health check. "
            f"Previous version {running[:12]} is back.",
        )
        _save_and_publish(
            settings,
            state,
            target,
            "failed",
            "previous version restored",
        )
    elif rc == 3:
        state["recover"] = RECOVER_BROKEN
        state["handled"] = target
        state["handled_state"] = "broken"
        state["handled_reason"] = "rollback failed; site needs attention"
        _clear_wait(state)
        _send_or_queue_alert(
            state,
            settings,
            notify,
            "earsburning site needs attention",
            f"Release of {target[:12]} failed and restoring previous version "
            f"{running[:12]} also failed. The site needs attention.",
        )
        _save_and_publish(
            settings,
            state,
            target,
            "broken",
            "rollback failed; site needs attention",
        )
    else:
        # A failed bootstrap restore leaves the host unsettled: keep the marker.
        state["recover"] = prev_recover or (
            RECOVER_INTERRUPTED if host_unsettled else None
        )
        _record_wait(state, settings, notify, target)
        _save_and_publish(settings, state, target, "waiting", "waiting to retry")

    return 0


def main() -> int:
    """Entry point for eb-release.service."""
    try:
        settings = dataclasses.replace(common.load_settings(), repo_dir=LIVE_REPO_DIR)
    except common.Refused as exc:
        print(f"autorelease refused: {exc}", file=sys.stderr)
        return 2
    return tick(settings)


if __name__ == "__main__":
    raise SystemExit(main())
