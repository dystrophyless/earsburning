"""Deterministic role dispatch: pre-spawn gates, model selection, and prompt assembly."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from . import gates, policy

ROLE_MAP = {
    "pm": ("pm", "docs/agents/team/pm.md", True),
    "plan-review": ("consistency_review", "docs/agents/team/reviewer.md", True),
    "plan-review-complex": ("plan_review_complex", "docs/agents/team/reviewer.md", True),
    "designer": ("designer", "docs/agents/team/designer.md", False),
    "design-critic": ("design_critic", "docs/agents/team/design-critic.md", True),
    "dev": ("dev", "docs/agents/team/dev.md", False),
    "dev-critical": ("dev_critical", "docs/agents/team/dev.md", False),
    "qa": ("qa", "docs/agents/team/qa.md", True),
    "final-review": ("consistency_review", "docs/agents/team/reviewer.md", True),
}

OPPOSITE_ROLES = {
    "dev": ("qa", "final-review"),
    "dev-critical": ("qa", "final-review"),
    "qa": ("dev", "dev-critical"),
    "final-review": ("dev", "dev-critical"),
    "plan-review": ("pm",),
    "plan-review-complex": ("pm",),
    "design-critic": ("designer",),
}


def _gate_path(repo: Path, issue: int) -> Path:
    return repo / ".runtime" / "gates" / f"issue-{issue}.json"


def load_gate_state(repo: Path, issue: int) -> dict:
    path = _gate_path(repo, issue)
    if not path.is_file():
        return {"issue": issue, "runs": []}
    try:
        data = json.loads(path.read_text(encoding="utf8"))
        if isinstance(data, dict) and isinstance(data.get("runs"), list):
            return data
    except (OSError, json.JSONDecodeError):
        pass
    return {"issue": issue, "runs": []}


def save_gate_state(repo: Path, issue: int, state: dict) -> None:
    path = _gate_path(repo, issue)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf8")


def planning_digest(repo: Path, issue: int) -> str | None:
    folder = repo / "docs" / "specs" / "features" / f"issue-{issue}"
    plan = folder / "plan.md"
    tasks = folder / "tasks.md"
    if not plan.is_file() or not tasks.is_file():
        return None
    h = hashlib.sha256()
    h.update(plan.read_bytes())
    h.update(b"\0")
    h.update(tasks.read_bytes())
    return h.hexdigest()


def _head_sha(repo: Path) -> str:
    proc = subprocess.run(
        ["git", "-c", f"safe.directory={repo.as_posix()}", "rev-parse", "HEAD"],
        cwd=repo,
        capture_output=True,
        text=True,
        encoding="utf8",
        timeout=30,
    )
    return proc.stdout.strip() if proc.returncode == 0 else ""


def _worktree_clean(repo: Path) -> bool:
    return not gates._uncommitted_files(repo)


def _discover_contracts(repo: Path, issue: int) -> list[str]:
    folder = repo / "docs" / "specs" / "features" / f"issue-{issue}"
    found: list[str] = []
    contracts_md = folder / "contracts.md"
    if contracts_md.is_file():
        found.append(contracts_md.relative_to(repo).as_posix())
    fixtures_dir = folder / "fixtures"
    if fixtures_dir.is_dir():
        for item in sorted(fixtures_dir.rglob("*")):
            if item.is_file():
                found.append(item.relative_to(repo).as_posix())
    return found


def _parse_verdict(text: str) -> str | None:
    match = re.search(r"^VERDICT:\s*(PASS WITH NOTES|PASS|FAIL|BLOCK)\b", text, re.MULTILINE)
    return match.group(1) if match else None


def _has_plan_pass(
    repo: Path, issue: int, digest: str, state: dict, call=policy.command
) -> bool:
    for run in reversed(state.get("runs", [])):
        if run.get("role") not in ("plan-review", "plan-review-complex"):
            continue
        if run.get("planning_hash") != digest:
            continue
        verdict = run.get("verdict")
        if verdict in ("PASS", "PASS WITH NOTES"):
            return True
        tid = run.get("thread_id")
        if tid:
            try:
                out = call("thread", "output", tid)
                text = out if isinstance(out, str) else json.dumps(out)
                parsed = _parse_verdict(text)
                if parsed in ("PASS", "PASS WITH NOTES"):
                    run["verdict"] = parsed
                    save_gate_state(repo, issue, state)
                    return True
            except Exception:
                pass
    return False


def check_pre_spawn(
    repo: Path,
    role: str,
    issue: int,
    *,
    task: str | None = None,
    base: str = "origin/main",
    state: dict | None = None,
    call=policy.command,
    precheck_fn=gates.run_precheck,
) -> list[str]:
    """Return a list of blocking gate errors preventing role dispatch."""
    errors: list[str] = []
    cur_state = state if state is not None else load_gate_state(repo, issue)
    folder = repo / "docs" / "specs" / "features" / f"issue-{issue}"
    plan_exists = (folder / "plan.md").is_file()

    if role in ("plan-review", "plan-review-complex"):
        if not plan_exists:
            errors.append(f"Missing docs/specs/features/issue-{issue}/plan.md")
        else:
            errors.extend(gates.validate_planning(repo, issue))
    elif role in ("dev", "dev-critical") and plan_exists:
        errors.extend(gates.validate_planning(repo, issue))
        digest = planning_digest(repo, issue)
        if digest and not _has_plan_pass(repo, issue, digest, cur_state, call=call):
            errors.append(
                "Plan Review PASS not recorded for current plan.md + tasks.md. "
                "Run plan-review on the current planning files before dispatching Dev."
            )
        if task and (folder / "tasks.md").is_file():
            cards = gates._parse_task_cards((folder / "tasks.md").read_text(encoding="utf8"), issue=issue)
            if not any(c["id"] == task for c in cards):
                errors.append(f"Task '{task}' not found in docs/specs/features/issue-{issue}/tasks.md")
    elif role in ("qa", "final-review"):
        if not _worktree_clean(repo):
            errors.append("Worktree has uncommitted changes; commit before QA or final review.")
        pre = precheck_fn(repo, issue=issue, base=base, fast=True)
        if not pre.get("ok"):
            failed = [c["name"] for c in pre.get("checks", []) if c.get("exit_code") != 0]
            errors.append(f"Local precheck failed: {', '.join(failed)}")
    return errors


def select_model(
    role: str,
    state: dict,
    *,
    avoid_models: set[str] | None = None,
    unavailable_providers: set[str] | None = None,
) -> dict:
    """Pick the first allowed model spec from .bb/roles.json avoiding paired models."""
    policy_key, _role_file, _readonly = ROLE_MAP[role]
    roles = policy.policy()
    entry = roles[policy_key]
    avoid = set(avoid_models or ())
    for opp in OPPOSITE_ROLES.get(role, ()):
        for run in state.get("runs", []):
            if run.get("role") == opp and run.get("model"):
                avoid.add(run["model"])
    blocked_providers = set(unavailable_providers or ())
    for spec in policy._candidates(entry):
        if spec["provider"] in blocked_providers:
            continue
        if spec["model"] in avoid:
            continue
        return spec
    raise RuntimeError(f"No available distinct model for {role} (avoid={sorted(avoid)})")


def assemble_prompt(
    repo: Path,
    role: str,
    issue: int,
    *,
    task: str | None = None,
    prev_thread: str | None = None,
    prev_output: str | None = None,
    note: str = "",
) -> str:
    """Build the canonical role prompt with worktree, planning artifacts, and contracts."""
    _policy_key, role_file, readonly = ROLE_MAP[role]
    sha = _head_sha(repo)
    folder = repo / "docs" / "specs" / "features" / f"issue-{issue}"
    lines = [f"Read {role_file} and act only as that role."]

    if role in ("plan-review", "plan-review-complex"):
        lines.append(f"Mode: plan review. Issue #{issue}. Worktree: {repo.as_posix()}.")
    elif role == "final-review":
        lines.append(
            f"Mode: final change review. Issue #{issue}. Head SHA {sha}. "
            f"Worktree: {repo.as_posix()}. Review `git diff origin/main...HEAD`."
        )
    elif role == "qa":
        lines.append(f"Issue #{issue}. Verify head SHA {sha}. Worktree: {repo.as_posix()}.")
    elif role in ("dev", "dev-critical"):
        suffix = f", task card {task}" if task else ""
        lines.append(f"Issue #{issue}{suffix}. Worktree: {repo.as_posix()}.")
    else:
        lines.append(f"Issue #{issue}. Worktree: {repo.as_posix()}.")

    artifacts = [
        f"docs/specs/features/issue-{issue}/{name}"
        for name in ("spec.md", "ui-spec.md", "plan.md", "tasks.md")
        if (folder / name).is_file()
    ]
    if artifacts:
        lines.append("Artifacts: " + ", ".join(artifacts))
    contracts = _discover_contracts(repo, issue)
    if contracts:
        lines.append("Recorded external contracts & fixtures (mandatory): " + ", ".join(contracts))
    if task and (folder / "tasks.md").is_file():
        cards = gates._parse_task_cards((folder / "tasks.md").read_text(encoding="utf8"), issue=issue)
        for card in cards:
            if card["id"] == task:
                lines.append("Allowed files: " + ", ".join(card["files"]))
                break
    if prev_thread and prev_output:
        lines.append(f"Previous round ({prev_thread}) findings:\n{prev_output.strip()}")
    if note:
        lines.append(note.strip())
    if readonly:
        lines.append("Do not edit files, spawn threads, contact GitHub/Telegram, or start Serena.")
    else:
        lines.append(
            "Do not commit, push, change branches, spawn threads, contact GitHub, or start Serena."
        )
    return "\n".join(lines) + "\n"


def _spawn_bb(
    repo: Path,
    title: str,
    spec: dict,
    prompt: str,
    *,
    project_id: str,
) -> str:
    perm = "full" if spec["provider"] == "acp-antigravity" else "auto"
    env = {**os.environ, "EB_DISPATCH_ACTIVE": "1"}
    resolved = os.environ.get("BB_CLI") or "bb"
    args = [
        resolved,
        "thread",
        "spawn",
        "--project",
        project_id,
        "--parent-self",
        "--permission-mode",
        perm,
        "--title",
        title,
        "--provider",
        spec["provider"],
        "--model",
        spec["model"],
        "--reasoning-level",
        spec["reasoning"],
        "--environment",
        str(repo),
        "--prompt-file",
        "-",
        "--json",
    ]
    proc = subprocess.run(
        args,  # nosemgrep: python.lang.security.audit.dangerous-subprocess-use-tainted-env-args.dangerous-subprocess-use-tainted-env-args
        input=prompt,
        capture_output=True,
        text=True,
        encoding="utf8",
        env=env,
        timeout=60,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or "bb thread spawn failed")
    data = json.loads(proc.stdout)
    return data.get("id") or data.get("thread", {}).get("id") or ""


def dispatch_role(
    repo: Path,
    role: str,
    issue: int,
    *,
    task: str | None = None,
    prev_thread: str | None = None,
    replace_thread: str | None = None,
    note: str = "",
    base: str = "origin/main",
    avoid_models: set[str] | None = None,
    unavailable_providers: set[str] | None = None,
    dry_run: bool = False,
    call=policy.command,
    spawn_fn=_spawn_bb,
    precheck_fn=gates.run_precheck,
) -> dict:
    """Validate gates, select distinct model, assemble prompt, and dispatch role."""
    state = load_gate_state(repo, issue)
    errors = check_pre_spawn(
        repo, role, issue, task=task, base=base, state=state, call=call, precheck_fn=precheck_fn
    )
    if errors:
        return {"ok": False, "errors": errors}

    spec = select_model(
        role, state, avoid_models=avoid_models, unavailable_providers=unavailable_providers
    )
    prev_out = None
    if prev_thread:
        try:
            raw_out = call("thread", "output", prev_thread)
            prev_out = raw_out if isinstance(raw_out, str) else json.dumps(raw_out)
        except Exception:
            prev_out = None

    prompt = assemble_prompt(
        repo,
        role,
        issue,
        task=task,
        prev_thread=prev_thread,
        prev_output=prev_out,
        note=note,
    )
    title = f"#{issue} {role}" + (f" {task}" if task else "")
    perm = "full" if spec["provider"] == "acp-antigravity" else "auto"

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "title": title,
            "spec": spec,
            "permission_mode": perm,
            "prompt": prompt,
        }

    if replace_thread:
        gates.cleanup_thread(replace_thread, call=call)

    project_id = os.environ.get("BB_PROJECT_ID", "")
    if not project_id:
        return {"ok": False, "errors": ["BB_PROJECT_ID is not set"]}

    thread_id = spawn_fn(repo, title, spec, prompt, project_id=project_id)
    entry = {
        "role": role,
        "task": task,
        "thread_id": thread_id,
        "provider": spec["provider"],
        "model": spec["model"],
        "reasoning": spec["reasoning"],
        "sha": _head_sha(repo),
        "planning_hash": planning_digest(repo, issue),
        "at": int(time.time()),
    }
    state.setdefault("runs", []).append(entry)
    save_gate_state(repo, issue, state)
    return {"ok": True, "thread_id": thread_id, "spec": spec, "title": title}


def record_verdict(repo: Path, issue: int, thread_id: str, verdict: str) -> bool:
    """Record a verified verdict onto an existing gate run entry."""
    state = load_gate_state(repo, issue)
    for run in reversed(state.get("runs", [])):
        if run.get("thread_id") == thread_id:
            run["verdict"] = verdict
            save_gate_state(repo, issue, state)
            return True
    return False


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m orchestrator dispatch", description=__doc__)
    parser.add_argument("role", choices=sorted(list(ROLE_MAP) + ["record"]))
    parser.add_argument("--issue", type=int, required=True)
    parser.add_argument("--task", default=None)
    parser.add_argument("--prev-thread", default=None)
    parser.add_argument("--replace-thread", default=None)
    parser.add_argument("--note", default="")
    parser.add_argument("--base", default="origin/main")
    parser.add_argument("--avoid-model", action="append", default=[])
    parser.add_argument("--unavailable-provider", action="append", default=[])
    parser.add_argument("--thread", default=None)
    parser.add_argument("--verdict", default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None, *, repo: Path | None = None) -> int:
    args = _build_parser().parse_args(argv)
    root = repo or Path.cwd()
    if args.role == "record":
        if not args.thread or not args.verdict:
            print("--thread and --verdict are required for record", file=sys.stderr)
            return 1
        ok = record_verdict(root, args.issue, args.thread, args.verdict)
        return 0 if ok else 1
    result = dispatch_role(
        root,
        args.role,
        args.issue,
        task=args.task,
        prev_thread=args.prev_thread,
        replace_thread=args.replace_thread,
        note=args.note,
        base=args.base,
        avoid_models=set(args.avoid_model),
        unavailable_providers=set(args.unavailable_provider),
        dry_run=args.dry_run,
    )
    if args.json:
        print(json.dumps(result, indent=2))
    elif not result["ok"]:
        for err in result["errors"]:
            print(f"GATE BLOCKED: {err}", file=sys.stderr)
    elif result.get("dry_run"):
        spec = result["spec"]
        print(f"DRY RUN {result['title']} -> {spec['provider']}/{spec['model']} ({spec['reasoning']}, {result['permission_mode']})")
        print(result["prompt"])
    else:
        spec = result["spec"]
        print(f"Spawned {result['thread_id']} ({spec['provider']}/{spec['model']} {spec['reasoning']})")
    return 0 if result["ok"] else 1
