"""Unified zero-token PreToolUse and Stop command hooks for Claude, Codex and Antigravity."""
import os
import sys

SHELL_TOOLS = frozenset({"bash", "run_command", "shell", "command"})
WRITE_TOOLS = frozenset({"edit", "write", "edit_file", "write_file", "multiedit", "notebookedit"})
DEV_ROLES = frozenset({"dev", "dev-critical", "dev_critical"})
FAST_SHELL_TOKENS = ("bb thread spawn", "gh pr ", "git push")


def _load_gates():
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)
    from orchestrator import gates

    return gates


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


def _cwd_from_payload(payload: dict) -> str:
    raw = payload.get("cwd") or ""
    if raw and os.path.exists(raw):
        return raw
    return os.getcwd()


def _role_environment(payload: dict, env: dict[str, str]) -> dict[str, str]:
    thread_id = env.get("BB_THREAD_ID")
    if not thread_id:
        return env
    import json
    from pathlib import Path

    cwd = Path(_cwd_from_payload(payload))
    for root in (cwd, *cwd.parents):
        folder = root / ".runtime" / "gates"
        if folder.is_dir():
            for ledger in folder.glob("issue-*.json"):
                try:
                    runs = json.loads(ledger.read_text(encoding="utf8"))["runs"]
                    for run in reversed(runs):
                        if run["thread_id"] == thread_id:
                            result = {**env, "EB_ROLE": run["role"]}
                            if run.get("readonly", run["role"] not in DEV_ROLES | {"designer"}):
                                result["EB_ROLE_READONLY"] = "1"
                            return result
                except (OSError, ValueError, KeyError, TypeError):
                    return {**env, "EB_ROLE_READONLY": "1"}
        if (root / ".git").exists():
            break
    return env


def _check_gitleaks(cwd: str) -> str | None:
    import shutil
    import subprocess

    if not os.path.isfile(os.path.join(cwd, ".gitleaks.toml")) or not shutil.which("gitleaks"):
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


def _check_clean_tree(cwd: str) -> str | None:
    import subprocess

    safe_cwd = cwd.replace("\\", "/")
    proc = subprocess.run(
        ["git", "-c", f"safe.directory={safe_cwd}", "status", "--porcelain"],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf8",
        timeout=15,
    )
    if proc.returncode != 0:
        return "Blocked gh pr merge/ready: git status failed."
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


def _detect_issue_number(cwd: str, cmd: str) -> int | None:
    import re
    import subprocess

    safe_cwd = cwd.replace("\\", "/")
    proc = subprocess.run(
        ["git", "-c", f"safe.directory={safe_cwd}", "rev-parse", "--abbrev-ref", "HEAD"],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf8",
        timeout=10,
    )
    if proc.returncode == 0:
        branch_match = re.search(r"\bissue-(\d+)/", proc.stdout.strip())
        if branch_match:
            return int(branch_match.group(1))
    cmd_match = re.search(r"#(\d+)\b", cmd)
    return int(cmd_match.group(1)) if cmd_match else None


def _check_merge_audit(cwd: str, cmd: str) -> str | None:
    issue_num = _detect_issue_number(cwd, cmd)
    if issue_num is None:
        return "Blocked gh pr merge/ready: cannot determine the Issue."
    gate_file = os.path.join(cwd, ".runtime", "gates", f"issue-{issue_num}.json")
    if not os.path.isfile(gate_file):
        return f"Blocked unverified gh pr merge/ready: missing gate state for #{issue_num}."
    from pathlib import Path

    gates = _load_gates()
    res = gates.audit_run(Path(cwd), issue_num)
    if not res["ok"]:
        return "Blocked unverified gh pr merge/ready: " + "; ".join(res["errors"])
    return None


def _check_write_guard(cwd: str, file_path: str, env: dict[str, str]) -> str | None:
    if env.get("EB_ROLE_READONLY") == "1":
        return "Blocked file write: active role is read-only."
    allowed_raw = env.get("EB_ALLOWED_FILES", "").strip()
    if not allowed_raw or not file_path:
        return None
    allowed = {p.strip().replace("\\", "/") for p in allowed_raw.split(",") if p.strip()}
    if os.path.isabs(file_path):
        try:
            rel = os.path.relpath(os.path.realpath(file_path), os.path.realpath(cwd)).replace("\\", "/")
        except ValueError:
            rel = file_path.replace("\\", "/")
    else:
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

    if tool_name in WRITE_TOOLS:
        cur_env = _role_environment(payload, cur_env)
        if cur_env.get("EB_ROLE_READONLY") != "1" and not cur_env.get("EB_ALLOWED_FILES"):
            return None
        return _check_write_guard(_cwd_from_payload(payload), file_path, cur_env)

    if tool_name not in SHELL_TOOLS or not cmd:
        return None

    # Fast path: ignore ordinary commands immediately without importing re/subprocess/pathlib.
    if not any(tok in cmd for tok in ("bb thread spawn", "gh pr ", "git push")):
        return None

    import re

    cwd = _cwd_from_payload(payload)
    if (
        cur_env.get("EB_DISPATCH_ACTIVE") != "1"
        and cur_env.get("EB_ALLOW_RAW_SPAWN") != "1"
        and re.search(
            r"\bbb\s+thread\s+spawn\b.*--title\s+[\"']?#\d+\s+"
            r"(?:pm|dev(?:[-_]critical)?|qa|plan[\s-]+review(?:[-_]complex)?|"
            r"final[\s-]+review|reviewer|designer|design[\s-]+critic)\b",
            cmd,
            re.IGNORECASE,
        )
    ):
        return (
            "Blocked raw role `bb thread spawn`. Use "
            "`python -B -m orchestrator dispatch <role> --issue <N>` so gates, contracts, "
            "and role policy are enforced automatically."
        )

    if re.search(r"\bgit\s+push\b", cmd):
        leak = gitleaks_fn(cwd)
        if leak:
            return leak

    if re.search(r"\bgh\s+pr\s+(?:merge|ready\b(?![^;&|\n]*--undo\b))\b", cmd):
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
    base: str = "origin/main",
) -> str | None:
    """Return a continuation reason if Dev left test-theater defects, else None."""
    cur_env = _role_environment(payload, env if env is not None else os.environ)
    if cur_env.get("EB_ROLE") not in DEV_ROLES:
        return None
    if payload.get("continuationActive") or payload.get("stop_hook_active"):
        return None
    from pathlib import Path

    cwd = Path(_cwd_from_payload(payload))
    gates = _load_gates()
    errors = gates.check_test_quality(cwd, base=base, include_uncommitted=True)
    if errors:
        return "Fix test-quality gate findings before finishing:\n" + "\n".join(errors)
    return None


def format_response(provider: str, event: str, block_reason: str | None) -> tuple[int, str, str]:
    """Return (exit_code, stdout, stderr) in the provider's exact hook protocol."""
    import json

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


def _fast_allow_raw(provider: str, event: str, raw: str) -> bool:
    """Return True when raw stdin can safely allow without importing json/re/subprocess."""
    if event == "Stop":
        return not os.environ.get("BB_THREAD_ID") and os.environ.get("EB_ROLE") not in DEV_ROLES
    if event != "PreToolUse":
        return True
    if os.environ.get("EB_ROLE_READONLY") == "1" or os.environ.get("EB_ALLOWED_FILES"):
        return False
    if "\\u" in raw:
        return False
    if os.environ.get("BB_THREAD_ID") and any(name in raw.casefold() for name in WRITE_TOOLS):
        return False
    return not any(tok in raw for tok in FAST_SHELL_TOKENS)


def main(argv: list[str] | None = None, *, stdin_text: str | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) < 2 or args[0] not in ("claude", "codex", "antigravity"):
        return 0
    provider, event = args[0], args[1]
    raw = stdin_text if stdin_text is not None else sys.stdin.read()
    if _fast_allow_raw(provider, event, raw):
        if provider == "antigravity":
            sys.stdout.write('{"decision": "allow"}')
        return 0

    import json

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
    raise SystemExit(main())
