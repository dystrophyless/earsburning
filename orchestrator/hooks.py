"""Unified zero-token PreToolUse and Stop command hooks for Claude, Codex and Antigravity."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

SHELL_TOOLS = frozenset({"bash", "run_command", "shell", "command"})
WRITE_TOOLS = frozenset({"edit", "write", "edit_file", "write_file", "multiedit", "notebookedit"})
RAW_ROLE_SPAWN_RE = re.compile(
    r"\bbb\s+thread\s+spawn\b.*--title\s+[\"']?#\d+\s+"
    r"(?:pm|dev(?:[-_]critical)?|qa|plan[\s-]+review(?:[-_]complex)?|"
    r"final[\s-]+review|reviewer|designer|design[\s-]+critic)\b",
    re.IGNORECASE,
)
MERGE_OR_READY_RE = re.compile(r"\bgh\s+pr\s+(?:merge|ready)\b")
GIT_PUSH_RE = re.compile(r"\bgit\s+push\b")
BRANCH_ISSUE_RE = re.compile(r"\bissue-(\d+)/")
CMD_ISSUE_RE = re.compile(r"#(\d+)\b")


def _extract_tool_info(provider: str, payload: dict) -> tuple[str, str, str]:
    """Return normalized (tool_name_lower, shell_command, target_file_path)."""
    if provider == "antigravity":
        tc = payload.get("toolCall") or {}
        name = str(tc.get("name") or "").lower()
        args = tc.get("args") or {}
        cmd = str(args.get("CommandLine") or args.get("command") or "")
        path = str(args.get("Path") or args.get("TargetFile") or args.get("file_path") or "")
        return name, cmd, path
    name = str(payload.get("tool_name") or payload.get("toolName") or "").lower()
    inp = payload.get("tool_input") or payload.get("toolInput") or {}
    if not isinstance(inp, dict):
        inp = {}
    cmd = str(inp.get("command") or inp.get("CommandLine") or "")
    path = str(inp.get("file_path") or inp.get("path") or inp.get("Path") or "")
    return name, cmd, path


def _cwd_from_payload(payload: dict) -> Path:
    raw = payload.get("cwd") or ""
    if raw:
        p = Path(raw)
        if p.exists():
            return p
    return Path.cwd()


def _check_gitleaks(cwd: Path) -> str | None:
    if not (cwd / ".gitleaks.toml").is_file() or not shutil.which("gitleaks"):
        return None
    proc = subprocess.run(
        [
            "gitleaks",
            "git",
            "--config",
            ".gitleaks.toml",
            "--log-opts=origin/main..HEAD",
            "--redact=100",
            "--exit-code",
            "1",
            ".",
        ],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf8",
        errors="replace",
        timeout=30,
    )
    if proc.returncode != 0:
        return "Blocked git push: gitleaks detected a potential secret in origin/main..HEAD."
    return None


def _check_clean_tree(cwd: Path) -> str | None:
    proc = subprocess.run(
        ["git", "-c", f"safe.directory={cwd.as_posix()}", "status", "--porcelain"],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf8",
        timeout=15,
    )
    if proc.returncode != 0:
        return None
    dirty = []
    for line in proc.stdout.splitlines():
        if len(line) < 4:
            continue
        rel = line[3:].strip().replace("\\", "/")
        if rel.startswith(".runtime/") or rel == ".runtime":
            continue
        dirty.append(rel)
    if dirty:
        return "Blocked gh pr merge/ready: worktree has uncommitted changes."
    return None


def _detect_issue_number(cwd: Path, cmd: str) -> int | None:
    proc = subprocess.run(
        ["git", "-c", f"safe.directory={cwd.as_posix()}", "rev-parse", "--abbrev-ref", "HEAD"],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf8",
        timeout=10,
    )
    if proc.returncode == 0:
        branch_match = BRANCH_ISSUE_RE.search(proc.stdout.strip())
        if branch_match:
            return int(branch_match.group(1))
    cmd_match = CMD_ISSUE_RE.search(cmd)
    return int(cmd_match.group(1)) if cmd_match else None


def _check_merge_audit(cwd: Path, cmd: str) -> str | None:
    issue_num = _detect_issue_number(cwd, cmd)
    if issue_num is None:
        return None
    gate_file = cwd / ".runtime" / "gates" / f"issue-{issue_num}.json"
    if not gate_file.is_file():
        return None
    from . import gates

    res = gates.audit_run(cwd, issue_num)
    if not res["ok"]:
        return "Blocked unverified gh pr merge/ready: " + "; ".join(res["errors"])
    return None


def _check_write_guard(cwd: Path, file_path: str, env: dict[str, str]) -> str | None:
    if env.get("EB_ROLE_READONLY") == "1":
        return "Blocked file write: active role is read-only."
    allowed_raw = env.get("EB_ALLOWED_FILES", "").strip()
    if not allowed_raw or not file_path:
        return None
    allowed = {p.strip().replace("\\", "/") for p in allowed_raw.split(",") if p.strip()}
    target = Path(file_path)
    try:
        rel = target.resolve().relative_to(cwd.resolve()).as_posix() if target.is_absolute() else file_path.replace("\\", "/")
    except ValueError:
        rel = file_path.replace("\\", "/")
    if rel not in allowed:
        return f"Blocked file write: '{rel}' is outside EB_ALLOWED_FILES ({', '.join(sorted(allowed))})."
    return None


def evaluate_pre_tool(
    provider: str,
    payload: dict,
    *,
    env: dict[str, str] | None = None,
    gitleaks_fn=_check_gitleaks,
    clean_tree_fn=_check_clean_tree,
    merge_audit_fn=_check_merge_audit,
) -> str | None:
    """Return a block reason string, or None to allow."""
    cur_env = env if env is not None else os.environ
    tool_name, cmd, file_path = _extract_tool_info(provider, payload)
    cwd = _cwd_from_payload(payload)

    if tool_name in WRITE_TOOLS:
        return _check_write_guard(cwd, file_path, cur_env)

    if tool_name not in SHELL_TOOLS or not cmd:
        return None

    # Fast path: ignore ordinary commands immediately (<5ms).
    if not any(tok in cmd for tok in ("bb thread spawn", "gh pr ", "git push")):
        return None

    if (
        cur_env.get("EB_DISPATCH_ACTIVE") != "1"
        and cur_env.get("EB_ALLOW_RAW_SPAWN") != "1"
        and RAW_ROLE_SPAWN_RE.search(cmd)
    ):
        return (
            "Blocked raw role `bb thread spawn`. Use "
            "`python -B -m orchestrator dispatch <role> --issue <N>` so gates, contracts, "
            "and role policy are enforced automatically."
        )

    if GIT_PUSH_RE.search(cmd):
        leak = gitleaks_fn(cwd)
        if leak:
            return leak

    if cur_env.get("EB_SKIP_HOOK_AUDIT") != "1" and MERGE_OR_READY_RE.search(cmd):
        dirty = clean_tree_fn(cwd)
        if dirty:
            return dirty
        audit_err = merge_audit_fn(cwd, cmd)
        if audit_err:
            return audit_err

    return None


def evaluate_stop(
    provider: str,
    payload: dict,
    *,
    env: dict[str, str] | None = None,
) -> str | None:
    """Return a continuation reason if Dev left test-theater defects, else None."""
    cur_env = env if env is not None else os.environ
    if cur_env.get("EB_ROLE") != "dev":
        return None
    if payload.get("continuationActive") or payload.get("stop_hook_active"):
        return None
    cwd = _cwd_from_payload(payload)
    from . import gates

    errors = gates.check_test_quality(cwd)
    if errors:
        return "Fix test-quality gate findings before finishing:\n" + "\n".join(errors)
    return None


def format_response(provider: str, event: str, block_reason: str | None) -> tuple[int, str, str]:
    """Return (exit_code, stdout, stderr) in the provider's exact hook protocol."""
    if provider == "antigravity":
        if event == "PreToolUse":
            if block_reason:
                return 0, json.dumps({"decision": "deny", "reason": block_reason}), ""
            return 0, json.dumps({"decision": "allow"}), ""
        if block_reason:
            return 0, json.dumps({"decision": "continue", "reason": block_reason}), ""
        return 0, json.dumps({"decision": "allow"}), ""

    if provider == "codex":
        if block_reason:
            return 0, json.dumps({"decision": "block", "reason": block_reason}), ""
        return 0, "", ""

    # Claude Code
    if block_reason:
        return 2, "", block_reason + "\n"
    return 0, "", ""


def main(argv: list[str] | None = None, *, stdin_text: str | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) < 2 or args[0] not in ("claude", "codex", "antigravity"):
        return 0
    provider, event = args[0], args[1]
    raw = stdin_text if stdin_text is not None else sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        payload = {}

    if event == "PreToolUse":
        reason = evaluate_pre_tool(provider, payload)
    elif event == "Stop":
        reason = evaluate_stop(provider, payload)
    else:
        reason = None

    code, out, err = format_response(provider, event, reason)
    if out:
        sys.stdout.write(out)
    if err:
        sys.stderr.write(err)
    return code


if __name__ == "__main__":
    _repo_root = str(Path(__file__).resolve().parent.parent)
    if _repo_root not in sys.path:
        sys.path.insert(0, _repo_root)
    from orchestrator.hooks import main as _pkg_main

    raise SystemExit(_pkg_main())
