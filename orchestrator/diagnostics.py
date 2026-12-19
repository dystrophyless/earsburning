"""Record failure diagnostics using fixed vocabulary."""

from collections.abc import Sequence
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
from threading import Lock
from typing import TypeVar


OPERATIONS = frozenset({
    "telegram:getUpdates", "telegram:sendMessage", "telegram:getFile",
    "telegram:download", "telegram:other", "openrouter:transcribe",
    "github:user", "github:issues", "github:issue", "github:pulls", "github:pull",
    "github:statuses", "github:deployments", "github:deployment_statuses",
    "github:check_runs", "github:git_ref", "github:repo", "github:attest", "github:other",
    "git:fetch", "git:push", "git:ls-remote", "git:rev-parse", "git:worktree",
    "git:status", "git:commit", "git:other",
    "ssh:auth", "docker:inspect", "docker:run", "gitleaks:scan", "command:other",
    "preflight:check_image", "preflight:tools", "preflight:roles",
    "preflight:agent_identity", "preflight:github_account", "preflight:ssh_account",
    "preflight:clean_checkout", "preflight:baseline", "dispatch",
    "cli:phone", "cli:start", "cli:resume", "cli:trace", "cli:retire", "cli:recover",
    "cli:alert", "cli:proof", "cli:roles", "cli:bb-check", "cli:other",
})
CODES = frozenset({
    "failed", "exception", "unauthorized",
    "check_image", "tools", "roles", "agent_identity", "github_account",
    "ssh_account", "clean_checkout", "baseline",
    "invalid_update", "unsafe_text", "voice_failed", "intake_conflict",
    "intake_failed", "preflight_failed", "github_failed", "issue_unverified",
    "dispatch_halted", "pr_url", "state", "draft", "base", "head_repo", "head_ref",
    "head_sha", "branch_ref",
})
ERROR_TYPES = frozenset({
    "RuntimeError", "ValueError", "KeyError", "TypeError", "IndexError",
    "AttributeError", "OSError", "PermissionError", "FileNotFoundError",
    "TimeoutError", "ConnectionError", "UnicodeError", "JSONDecodeError",
    "CalledProcessError", "TimeoutExpired", "SubprocessError", "HTTPException",
    "Error", "IntegrityError", "OperationalError", "PhoneError", "PreflightError",
    "Unauthorized", "ProviderLimit",
})
GITHUB_LABELS = (
    "Not Found", "Bad credentials", "Requires authentication",
    "Resource not accessible by integration", "Must have push access",
    "Validation Failed", "API rate limit exceeded", "Server Error", "other",
)

_GITHUB_ENDPOINTS = (
    (r"user", "github:user"),
    (r"issues", "github:issues"),
    (r"issues/[0-9]+", "github:issue"),
    (r"pulls", "github:pulls"),
    (r"pulls/[0-9]+", "github:pull"),
    (r"statuses/[0-9a-f]{40}|commits/[0-9a-f]{40}/statuses", "github:statuses"),
    (r"deployments", "github:deployments"),
    (r"deployments/[0-9]+/statuses", "github:deployment_statuses"),
    (r"commits/[0-9a-f]{40}/check-runs", "github:check_runs"),
    (r"git/ref/heads/.+", "github:git_ref"),
    (r"", "github:repo"),
)
_MAX_BYTES = 1024 * 1024
_WINDOWS = os.name == "nt"
_state_dir: Path | None = None
_log_lock = Lock()
_mark_lock = Lock()
_MARK = "_earsburning_diagnostic_recorded"
_Exception = TypeVar("_Exception", bound=BaseException)


def github_detail(stderr: bytes | str) -> tuple[int | None, str]:
    message = stderr.decode(errors="replace") if isinstance(stderr, bytes) else stderr
    status = re.search(r"HTTP ([0-9]{3})", message)
    label = next((label for label in GITHUB_LABELS[:-1] if label in message), "other")
    return int(status[1]) if status else None, label


def operation(args: Sequence[str]) -> str:
    if not args:
        return "command:other"
    command, *arguments = args
    if command == "gh" and arguments[:1] == ["api"]:
        arguments = arguments[1:]
        if arguments[:1] == ["--hostname"]:
            arguments = arguments[2:]
        elif arguments and arguments[0].startswith("--hostname="):
            arguments = arguments[1:]
        if not arguments:
            return "github:other"
        endpoint = arguments[0].split("?", 1)[0].removeprefix("/")
        endpoint = re.sub(r"^repos/[^/]+/[^/]+(?:/|$)", "", endpoint, count=1)
        return next((name for pattern, name in _GITHUB_ENDPOINTS
                     if re.fullmatch(pattern, endpoint)), "github:other")
    if command == "git":
        while arguments and arguments[0] in ("-c", "--config-env"):
            arguments = arguments[2:]
        while arguments and arguments[0].startswith("--config-env="):
            arguments = arguments[1:]
        name = f"git:{arguments[0]}" if arguments else "git:other"
        return name if name in OPERATIONS else "git:other"
    if command == "ssh":
        return "ssh:auth"
    if command == "docker" and arguments[:2] == ["image", "inspect"]:
        return "docker:inspect"
    if command == "docker" and arguments[:1] == ["run"]:
        return "docker:run"
    if command == "gitleaks":
        return "gitleaks:scan"
    return "command:other"


def default_dir() -> Path:
    return Path(__file__).resolve().parents[1] / ".runs"


def configure(state_dir: str | Path | None) -> None:
    global _state_dir
    _state_dir = Path(state_dir) if state_dir is not None else None


def _windows_private(path: Path, created: bool) -> bool:
    domain, username = os.environ["USERDOMAIN"], os.environ["USERNAME"]
    if not domain or not username:
        return False
    principal = f"{domain}\\{username}"
    env = {key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ}
    if created:
        subprocess.run(
            ["icacls", str(path), "/inheritance:r", "/grant:r", f"{principal}:(F)"],
            capture_output=True, check=True, timeout=10, env=env,
        )
    result = subprocess.run(
        ["icacls", str(path)], capture_output=True, text=True, errors="replace",
        check=True, timeout=10, env=env,
    )
    # icacls prints the path before the first ACE, then a blank line and a summary.
    header = result.stdout.splitlines()
    if not header or not header[0].startswith(f"{path} "):
        return False
    entries = [header[0][len(str(path)):].strip()]
    for line in header[1:]:
        if not line.strip():
            break
        entries.append(line.strip())
    return all(entry.partition(":")[0].casefold() == principal.casefold()
               and entry.endswith(")") for entry in entries)


def _private(path: Path) -> bool:
    try:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        try:
            fd = os.open(path, flags, 0o600)
        except FileExistsError:
            created = False
        else:
            os.close(fd)
            created = True
        info = path.lstat()
        regular = stat.S_ISREG(info.st_mode) and info.st_nlink == 1
        if regular and _WINDOWS and _windows_private(path, created):
            return True
        if regular and not _WINDOWS and info.st_mode & 0o077 == 0:
            return True
    except (OSError, KeyError, subprocess.SubprocessError):
        pass
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass
    return False


def _append(path: Path, line: bytes) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not _private(path):
        return False
    size = path.stat().st_size
    if size + len(line) <= _MAX_BYTES:
        with path.open("ab") as log:
            log.write(line)
        return True

    # Seek to the retained suffix, discarding a partial oldest line if needed.
    with path.open("rb") as log:
        log.seek(size + len(line) - _MAX_BYTES - 1)
        if log.read(1) != b"\n":
            log.readline()
        retained = log.read()
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        replacement = Path(folder) / path.name
        if not _private(replacement):
            return False
        with replacement.open("wb") as log:
            log.write(retained)
            log.write(line)
        os.replace(replacement, path)
    return True


def _allow(value: object, allowed: frozenset[str] | tuple[str, ...], fallback: str) -> str:
    return value if type(value) is str and value in allowed else fallback


def record(where: str, code: str, *, error_type: str | None = None,
           status: int | None = None, detail: str | None = None,
           state_dir: str | Path | None = None) -> Path | None:
    try:
        item: dict[str, str | int] = {
            "time": datetime.now(UTC).isoformat(timespec="microseconds"),
            "where": _allow(where, OPERATIONS, "invalid"),
            "code": _allow(code, CODES, "invalid"),
        }
        if error_type is not None:
            item["error_type"] = _allow(error_type, ERROR_TYPES, "other")
        if type(status) is int and 100 <= status <= 599:
            item["status"] = status
        if type(detail) is str and detail in GITHUB_LABELS:
            item["detail"] = detail
        line = json.dumps(item) + "\n"
    except Exception:
        return None
    try:
        sys.stderr.write(line)
    except Exception:
        pass
    try:
        directory = state_dir or _state_dir
        if directory is not None:
            path = Path(directory) / "diagnostics.log"
            with _log_lock:
                if _append(path, line.encode("ascii")):
                    return path
    except Exception:
        pass
    return None


def mark(error: BaseException) -> None:
    BaseException.__setattr__(error, _MARK, True)


def marked(error: BaseException) -> bool:
    try:
        return BaseException.__getattribute__(error, _MARK) is True
    except AttributeError:
        return False


def carry(source: BaseException, target: _Exception) -> _Exception:
    if marked(source):
        mark(target)
    return target


def record_once(error: BaseException, where: str, code: str, **kw) -> Path | None:
    with _mark_lock:
        if marked(error):
            return None
        mark(error)
    kw.setdefault("error_type", type(error).__name__)
    return record(where, code, **kw)
