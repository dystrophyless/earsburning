"""Run commands using a provider-capped daily OpenRouter development key."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time
from typing import Callable, Mapping, Protocol, Sequence
import urllib.error
import urllib.request

from . import watchdog

KEY_ENV = "EB_DEV_OPENROUTER_API_KEY"
CHILD_KEY_ENV = "OPENROUTER_API_KEY"
KEY_ENDPOINT = "https://openrouter.ai/api/v1/key"
FETCH_TIMEOUT_SECONDS = 15
POLL_INTERVAL_SECONDS = 5
DEFAULT_MAX_USD = Decimal("0.5")
TASK_ID_RE = re.compile(r"[a-z0-9-]+")
LEDGER_NAME = "ledger.json"
LOCK_NAME = "paid.lock"
ZERO = Decimal("0")

FetchFn = Callable[[str], tuple[int, object]]
SleepFn = Callable[[float], None]


class RunningProcess(Protocol):
    def poll(self) -> int | None: ...

    def stop(self) -> None: ...


SpawnFn = Callable[[list[str], dict[str, str]], RunningProcess]


class _LedgerError(ValueError):
    """The ledger file exists but cannot be read or validated."""


@dataclass(frozen=True)
class _Args:
    task: str
    estimate: Decimal | None
    cap: Decimal | None
    max_usd: Decimal
    command: list[str]


class _SubprocessHandle:
    """Wrapper around Popen that terminates the whole process tree."""

    def __init__(self, proc: subprocess.Popen[bytes]):
        self._proc = proc

    def poll(self) -> int | None:
        return self._proc.poll()

    def stop(self) -> None:
        if self._proc.poll() is not None:
            return
        if os.name == "nt":
            try:
                subprocess.run(
                    ["taskkill", "/T", "/F", "/PID", str(self._proc.pid)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                    timeout=15,
                )
            except (OSError, subprocess.SubprocessError):
                pass
            try:
                self._proc.wait(timeout=10)
            except (OSError, subprocess.SubprocessError):
                pass
            return
        try:
            pgid = os.getpgid(self._proc.pid)
        except OSError:
            pgid = self._proc.pid
        for sig, wait_s in ((signal.SIGTERM, 5), (signal.SIGKILL, 5)):
            if self._proc.poll() is not None:
                return
            try:
                os.killpg(pgid, sig)
            except OSError:
                pass
            try:
                self._proc.wait(timeout=wait_s)
                return
            except subprocess.TimeoutExpired:
                continue
            except OSError:
                return


def _reject_constant(value: str) -> None:
    raise ValueError("Non-finite JSON constant")


def _default_fetch(key: str) -> tuple[int, object]:
    req = urllib.request.Request(
        KEY_ENDPOINT,
        headers={"Authorization": f"Bearer {key}", "Accept": "application/json"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT_SECONDS) as resp:
            status = int(resp.status)
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        status = int(exc.code)
        exc.close()
        return (status, None)
    if status != 200:
        return (status, None)
    try:
        data = json.loads(
            raw.decode("utf8"),
            parse_float=Decimal,
            parse_constant=_reject_constant,
        )
    except (UnicodeDecodeError, ValueError):
        return (status, None)
    return (status, data)


def _default_spawn(argv: list[str], env: dict[str, str]) -> RunningProcess:
    exe = shutil.which(argv[0], path=env.get("PATH"))
    if exe is None:
        raise FileNotFoundError(argv[0])
    kwargs: dict[str, object] = {"env": env}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    return _SubprocessHandle(subprocess.Popen([exe, *argv[1:]], **kwargs))  # type: ignore[arg-type]


def _default_state_dir() -> Path:
    return watchdog.main_checkout() / ".runtime" / "paid"


def _fmt_usd(value: Decimal) -> str:
    sign = "-" if value < ZERO else ""
    text = f"{abs(value).normalize():f}"
    if "." in text:
        whole, frac = text.split(".", 1)
        if len(frac) < 2:
            frac = frac.ljust(2, "0")
        return f"{sign}${whole}.{frac}"
    return f"{sign}${text}.00"


def _parse_decimal(value: object) -> Decimal | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, Decimal):
        return value if value.is_finite() else None
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(str(value)) if math.isfinite(value) else None
    return None


def _parse_cli_decimal(raw: str) -> Decimal | None:
    try:
        value = Decimal(raw)
    except InvalidOperation:
        return None
    return value if value.is_finite() else None


def _json_number(value: Decimal) -> int | float:
    return float(value)


def _out(message: str) -> None:
    print(message, flush=True)


def _err(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def _usage() -> str:
    return (
        "Usage: python -B -m orchestrator paid-keys run --task ID "
        "[--estimate USD --cap USD] [--max-usd 0.5] -- <command> [args...]"
    )


def _parse_args(argv: Sequence[str]) -> tuple[_Args | None, int]:
    items = list(argv)
    if not items or items[0] in ("-h", "--help"):
        _out(_usage())
        return (None, 0 if items else 1)
    if items[0] != "run":
        _err(_usage())
        return (None, 1)
    rest = items[1:]
    if len(rest) == 1 and rest[0] in ("-h", "--help"):
        _out(_usage())
        return (None, 0)
    try:
        sep = rest.index("--")
    except ValueError:
        _err("Missing '--' separator before command.")
        return (None, 1)
    opts = rest[:sep]
    command = rest[sep + 1 :]
    if not command:
        _err("Missing command after '--'.")
        return (None, 1)

    task: str | None = None
    estimate: Decimal | None = None
    cap: Decimal | None = None
    max_usd = DEFAULT_MAX_USD

    index = 0
    while index < len(opts):
        token = opts[index]
        if token in ("-h", "--help"):
            _out(_usage())
            return (None, 0)
        if "=" in token:
            flag, value = token.split("=", 1)
        else:
            flag = token
            if index + 1 >= len(opts):
                _err("Missing value for option.")
                return (None, 1)
            index += 1
            value = opts[index]
        if flag == "--task":
            if not TASK_ID_RE.fullmatch(value):
                _err("Invalid --task id: use lowercase letters, digits and hyphens.")
                return (None, 1)
            task = value
        elif flag == "--estimate":
            parsed = _parse_cli_decimal(value)
            if parsed is None:
                _err("Invalid --estimate value.")
                return (None, 1)
            estimate = parsed
        elif flag == "--cap":
            parsed = _parse_cli_decimal(value)
            if parsed is None:
                _err("Invalid --cap value.")
                return (None, 1)
            cap = parsed
        elif flag == "--max-usd":
            parsed = _parse_cli_decimal(value)
            if parsed is None or parsed <= ZERO:
                _err("Invalid --max-usd value.")
                return (None, 1)
            max_usd = parsed
        else:
            _err("Unknown option.")
            return (None, 1)
        index += 1

    if task is None:
        _err("Missing required --task option.")
        return (None, 1)
    return (_Args(task=task, estimate=estimate, cap=cap, max_usd=max_usd, command=command), 0)


def _new_ledger() -> dict:
    return {"last_usage": None, "last_task": None, "tasks": {}}


def _load_ledger(path: Path) -> dict:
    if not path.exists():
        return _new_ledger()
    try:
        raw = path.read_text(encoding="utf8")
        data = json.loads(raw, parse_float=Decimal, parse_constant=_reject_constant)
    except Exception as exc:
        raise _LedgerError(f"Unreadable or invalid ledger ({type(exc).__name__}).") from None
    if not isinstance(data, dict):
        raise _LedgerError("Invalid ledger: expected a JSON object.")
    if set(data.keys()) != {"last_usage", "last_task", "tasks"}:
        raise _LedgerError("Invalid ledger: unexpected or missing top-level keys.")

    raw_last_usage = data["last_usage"]
    if raw_last_usage is None:
        last_usage: Decimal | None = None
    else:
        last_usage = _parse_decimal(raw_last_usage)
        if last_usage is None or last_usage < ZERO:
            raise _LedgerError("Invalid ledger: last_usage must be null or a non-negative number.")

    last_task = data["last_task"]
    if last_task is not None and (
        not isinstance(last_task, str) or not TASK_ID_RE.fullmatch(last_task)
    ):
        raise _LedgerError("Invalid ledger: invalid last_task.")

    raw_tasks = data["tasks"]
    if not isinstance(raw_tasks, dict):
        raise _LedgerError("Invalid ledger: tasks must be an object.")
    tasks: dict[str, dict[str, Decimal]] = {}
    for task_id, entry in raw_tasks.items():
        if not isinstance(task_id, str) or not TASK_ID_RE.fullmatch(task_id):
            raise _LedgerError("Invalid ledger: invalid task id.")
        if not isinstance(entry, dict) or set(entry.keys()) != {"estimate", "cap", "spent"}:
            raise _LedgerError("Invalid ledger: invalid task entry.")
        estimate = _parse_decimal(entry["estimate"])
        cap = _parse_decimal(entry["cap"])
        spent = _parse_decimal(entry["spent"])
        if estimate is None or cap is None or spent is None:
            raise _LedgerError("Invalid ledger: task amounts must be numbers.")
        if estimate <= ZERO or cap < estimate or spent < ZERO:
            raise _LedgerError("Invalid ledger: task amounts are out of range.")
        tasks[task_id] = {"estimate": estimate, "cap": cap, "spent": spent}

    if last_task is not None and last_task not in tasks:
        raise _LedgerError("Invalid ledger: last_task is missing from tasks.")
    return {"last_usage": last_usage, "last_task": last_task, "tasks": tasks}


def _save_ledger(path: Path, ledger: dict) -> None:
    payload = {
        "last_usage": None if ledger["last_usage"] is None else _json_number(ledger["last_usage"]),
        "last_task": ledger["last_task"],
        "tasks": {
            task_id: {
                "estimate": _json_number(entry["estimate"]),
                "cap": _json_number(entry["cap"]),
                "spent": _json_number(entry["spent"]),
            }
            for task_id, entry in sorted(ledger["tasks"].items())
        },
    }
    watchdog._write_json(path, payload)


def _fetch_key_info(fetch: FetchFn, key: str) -> tuple[dict | None, str | None]:
    try:
        status, data = fetch(key)
    except Exception as exc:
        return (None, f"Could not read OpenRouter key status ({type(exc).__name__}).")
    if status != 200:
        return (None, f"Could not read OpenRouter key status (HTTP {status}).")
    if not isinstance(data, dict):
        return (None, "Could not read OpenRouter key status (invalid response).")
    info = data.get("data")
    if not isinstance(info, dict):
        return (None, "Could not read OpenRouter key status (missing data).")
    return (info, None)


def _validate_key(
    info: dict, max_usd: Decimal
) -> tuple[tuple[Decimal, Decimal, Decimal] | None, str | None]:
    is_mgmt = info.get("is_management_key")
    if is_mgmt is not False:
        return (None, "Refused: key is a management key or its type is not verifiable.")
    limit = _parse_decimal(info.get("limit"))
    if limit is None or limit < ZERO:
        return (None, "Refused: key has no valid numeric spending limit.")
    if limit > max_usd:
        return (
            None,
            f"Refused: key limit {_fmt_usd(limit)} exceeds --max-usd {_fmt_usd(max_usd)}.",
        )
    if info.get("limit_reset") != "daily":
        return (None, "Refused: key limit_reset must be 'daily'.")
    byok_usage = _parse_decimal(info.get("byok_usage"))
    if byok_usage != ZERO:
        return (None, "Refused: key reports non-zero own-provider (byok) usage.")
    usage = _parse_decimal(info.get("usage"))
    if usage is None or usage < ZERO:
        return (None, "Could not read OpenRouter key usage.")
    remaining = _parse_decimal(info.get("limit_remaining"))
    if remaining is None:
        return (None, "Could not read OpenRouter key limit_remaining.")
    return ((limit, remaining, usage), None)


def _reconcile_usage(ledger: dict, usage: Decimal, ledger_path: Path) -> bool:
    last_usage: Decimal | None = ledger["last_usage"]
    if last_usage is None:
        ledger["last_usage"] = usage
        _save_ledger(ledger_path, ledger)
        return True
    if usage < last_usage:
        ledger["last_usage"] = usage
        _save_ledger(ledger_path, ledger)
        return True
    if usage > last_usage:
        delta = usage - last_usage
        last_task = ledger["last_task"]
        if last_task is not None and last_task in ledger["tasks"]:
            ledger["tasks"][last_task]["spent"] += delta
        ledger["last_usage"] = usage
        _save_ledger(ledger_path, ledger)
        return True
    return False


def _poll_usage(
    fetch: FetchFn,
    key: str,
    last_limit: Decimal,
    last_remaining: Decimal,
) -> tuple[tuple[Decimal, Decimal, Decimal] | None, str | None]:
    info, err = _fetch_key_info(fetch, key)
    if err is not None or info is None:
        return (None, err or "Could not read OpenRouter key usage.")
    usage = _parse_decimal(info.get("usage"))
    if usage is None or usage < ZERO:
        return (None, "Could not read OpenRouter key usage.")
    limit = _parse_decimal(info.get("limit"))
    remaining = _parse_decimal(info.get("limit_remaining"))
    return (
        (
            last_limit if limit is None else limit,
            last_remaining if remaining is None else remaining,
            usage,
        ),
        None,
    )


def _resolve_task(args: _Args, ledger: dict) -> tuple[Decimal, Decimal, Decimal] | None:
    tasks = ledger["tasks"]
    if args.task in tasks:
        rec = tasks[args.task]
        if args.estimate is not None and args.estimate != rec["estimate"]:
            _err("Refused: --estimate does not match the recorded task value.")
            return None
        if args.cap is not None and args.cap != rec["cap"]:
            _err("Refused: --cap does not match the recorded task value.")
            return None
        return (rec["estimate"], rec["cap"], rec["spent"])
    if args.estimate is None or args.cap is None:
        _err("Refused: a new task requires both --estimate and --cap.")
        return None
    if args.estimate <= ZERO or args.estimate > args.cap:
        _err("Refused: a new task requires 0 < estimate <= cap.")
        return None
    return (args.estimate, args.cap, ZERO)


def _print_summary(
    task: str,
    spent: Decimal,
    cap: Decimal,
    estimate: Decimal,
    limit: Decimal,
    remaining: Decimal,
) -> None:
    _out(
        f"Task: {task}\n"
        f"Spent: {_fmt_usd(spent)} / cap {_fmt_usd(cap)} (estimate {_fmt_usd(estimate)})\n"
        f"Daily limit: {_fmt_usd(limit)} (remaining {_fmt_usd(remaining)})"
    )


def _print_refusal(
    reason: str,
    estimate: Decimal,
    unspent: Decimal,
    limit: Decimal,
    remaining: Decimal,
) -> None:
    needed = limit - remaining + unspent
    _out(
        f"Refused: {reason}\n"
        f"Estimate: {_fmt_usd(estimate)} (unspent: {_fmt_usd(unspent)})\n"
        f"Remaining today: {_fmt_usd(remaining)}\n"
        "Reset: 00:00 UTC\n"
        f"Daily limit needed: {_fmt_usd(needed)}"
    )


def run(
    argv: Sequence[str],
    *,
    environ: Mapping[str, str] | None = None,
    state: Path | str | None = None,
    fetch: FetchFn | None = None,
    spawn: SpawnFn | None = None,
    sleep: SleepFn | None = None,
) -> int:
    """Validate key and budget, run a command with the key, and track spend."""
    args, parse_code = _parse_args(argv)
    if args is None:
        return parse_code

    env = os.environ if environ is None else environ
    state_dir = _default_state_dir() if state is None else Path(state)
    fetch_fn = _default_fetch if fetch is None else fetch
    spawn_fn = _default_spawn if spawn is None else spawn
    sleep_fn = time.sleep if sleep is None else sleep

    ledger_path = state_dir / LEDGER_NAME
    lock_path = state_dir / LOCK_NAME

    try:
        state_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        _err(f"Could not create state directory ({type(exc).__name__}).")
        return 2

    try:
        with watchdog._exclusive(lock_path):
            try:
                ledger = _load_ledger(ledger_path)
            except _LedgerError as exc:
                _err(str(exc))
                return 2

            key = env.get(KEY_ENV, "")
            if not key:
                _err(f"Refused: {KEY_ENV} is not set.")
                return 1

            info, fetch_err = _fetch_key_info(fetch_fn, key)
            if fetch_err is not None or info is None:
                _err(fetch_err or "Could not read OpenRouter key status.")
                return 2

            key_values, key_err = _validate_key(info, args.max_usd)
            if key_err is not None or key_values is None:
                _err(key_err or "Refused: key failed policy checks.")
                return 2 if (key_err or "").startswith("Could not read") else 1

            limit, remaining, usage = key_values
            try:
                _reconcile_usage(ledger, usage, ledger_path)
            except OSError as exc:
                _err(f"Could not update ledger ({type(exc).__name__}).")
                return 2

            task_values = _resolve_task(args, ledger)
            if task_values is None:
                return 1
            estimate, cap, spent = task_values
            unspent = max(estimate - spent, ZERO)

            if spent >= cap:
                _print_refusal(
                    f"task '{args.task}' reached its cap "
                    f"(spent {_fmt_usd(spent)} >= cap {_fmt_usd(cap)}).",
                    estimate,
                    unspent,
                    limit,
                    remaining,
                )
                return 1
            if unspent > remaining:
                _print_refusal(
                    f"unspent estimate {_fmt_usd(unspent)} exceeds remaining daily limit "
                    f"{_fmt_usd(remaining)}.",
                    estimate,
                    unspent,
                    limit,
                    remaining,
                )
                return 1

            ledger["tasks"][args.task] = {"estimate": estimate, "cap": cap, "spent": spent}
            ledger["last_task"] = args.task
            try:
                _save_ledger(ledger_path, ledger)
            except OSError as exc:
                _err(f"Could not save ledger ({type(exc).__name__}).")
                return 2

            child_env = dict(env)
            child_env.pop(KEY_ENV, None)
            child_env[CHILD_KEY_ENV] = key
            try:
                proc = spawn_fn(list(args.command), child_env)
            except Exception as exc:
                _err(f"Could not start command ({type(exc).__name__}).")
                return 1

            exit_code: int | None = None
            try:
                while True:
                    exit_code = proc.poll()
                    if exit_code is not None:
                        break
                    sleep_fn(POLL_INTERVAL_SECONDS)
                    poll_values, poll_err = _poll_usage(fetch_fn, key, limit, remaining)
                    if poll_err is not None or poll_values is None:
                        proc.stop()
                        _err(poll_err or "Could not read OpenRouter key usage.")
                        return 2
                    limit, remaining, usage = poll_values
                    try:
                        _reconcile_usage(ledger, usage, ledger_path)
                    except OSError as exc:
                        proc.stop()
                        _err(f"Could not update ledger ({type(exc).__name__}).")
                        return 2
                    spent = ledger["tasks"][args.task]["spent"]
                    if spent >= cap:
                        proc.stop()
                        _out(
                            f"Stopped at cap: task '{args.task}' spent {_fmt_usd(spent)} "
                            f">= cap {_fmt_usd(cap)}."
                        )
                        _print_summary(args.task, spent, cap, estimate, limit, remaining)
                        return 3
            except BaseException:
                proc.stop()
                raise

            sleep_fn(POLL_INTERVAL_SECONDS)
            final_values, final_err = _poll_usage(fetch_fn, key, limit, remaining)
            if final_err is not None or final_values is None:
                _err(final_err or "Could not read OpenRouter key usage.")
                return 2
            limit, remaining, usage = final_values
            try:
                _reconcile_usage(ledger, usage, ledger_path)
            except OSError as exc:
                _err(f"Could not update ledger ({type(exc).__name__}).")
                return 2
            spent = ledger["tasks"][args.task]["spent"]
            _print_summary(args.task, spent, cap, estimate, limit, remaining)
            return int(exit_code)
    except watchdog.LockBusyError:
        _err("Refused: paid-keys lock is busy.")
        return 1
