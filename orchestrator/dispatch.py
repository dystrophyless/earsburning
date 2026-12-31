"""Deterministic role dispatch: pre-spawn gates, model selection, and prompt assembly."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from . import gates, policy, watchdog

ROLE_MAP = {
    "pm": ("pm", "docs/agents/team/pm.md", True),
    "plan-review": ("consistency_review", "docs/agents/team/reviewer.md", True),
    "plan-review-complex": ("plan_review_complex", "docs/agents/team/reviewer.md", True),
    "designer": ("designer", "docs/agents/team/designer.md", False),
    "designer-senior": ("designer_senior", "docs/agents/team/designer.md", False),
    "design-critic": ("design_critic", "docs/agents/team/design-critic.md", True),
    "dev": ("dev", "docs/agents/team/dev.md", False),
    "dev-critical": ("dev_critical", "docs/agents/team/dev.md", False),
    "qa": ("qa", "docs/agents/team/qa.md", True),
    "final-review": ("consistency_review", "docs/agents/team/reviewer.md", True),
}

OPPOSITE_ROLES = {
    "pm": ("plan-review", "plan-review-complex"),
    "dev": ("qa", "final-review"),
    "dev-critical": ("qa", "final-review"),
    "qa": ("dev", "dev-critical"),
    "final-review": ("dev", "dev-critical"),
    "plan-review": ("pm",),
    "plan-review-complex": ("pm",),
    "designer": ("design-critic",),
    "designer-senior": ("design-critic",),
    "design-critic": ("designer", "designer-senior"),
}

REVIEWER_ROLES = frozenset({
    "plan-review",
    "plan-review-complex",
    "design-critic",
    "qa",
    "final-review",
})


def _role_family(role: str) -> set[str]:
    base = role
    for suffix in ("-critical", "-complex", "-senior"):
        if base.endswith(suffix):
            base = base[: -len(suffix)]
            break
    return {role, base} | {
        candidate
        for candidate in (f"{base}-critical", f"{base}-complex", f"{base}-senior")
        if candidate in ROLE_MAP
    }


def parse_owner_model(raw: str) -> dict:
    """Parse and validate an explicit owner override '<provider>/<model>:<reasoning>'."""
    if not isinstance(raw, str) or raw != raw.strip() or raw.count("/") != 1 or raw.count(":") != 1:
        raise ValueError("Invalid --owner-model format; expected '<provider>/<model>:<reasoning>'")
    provider, rest = raw.split("/", 1)
    model, reasoning = rest.split(":", 1)
    spec = {"provider": provider, "model": model, "reasoning": reasoning}
    if not policy._valid(spec):
        raise ValueError(
            f"Invalid --owner-model '{raw}': provider must be in {sorted(policy.PROVIDERS)}, "
            f"reasoning in {sorted(policy.LEVELS)}, and model a valid identifier."
        )
    return spec


def _gate_path(repo: Path, issue: int) -> Path:
    return repo / ".runtime" / "gates" / f"issue-{issue}.json"


def load_gate_state(repo: Path, issue: int) -> dict:
    path = _gate_path(repo, issue)
    if not path.is_file():
        return {"issue": issue, "runs": []}
    data = json.loads(path.read_text(encoding="utf8"))
    if not isinstance(data, dict) or data.get("issue") != issue or not isinstance(data.get("runs"), list):
        raise ValueError(f"Invalid gate state for #{issue}")
    return data


def save_gate_state(repo: Path, issue: int, state: dict) -> None:
    watchdog._write_json(_gate_path(repo, issue), state)


def _gate_lock(repo: Path, issue: int):
    path = _gate_path(repo, issue).with_suffix(".lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    return watchdog._exclusive(path)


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
    if role in ("plan-review", "plan-review-complex"):
        _, errors = gates.task_scope(repo, issue, [])
        if gates.is_fast_track(repo, issue):
            errors.append("No plan.md for plan review")
    elif role in ("dev", "dev-critical"):
        _, errors = gates.task_scope(repo, issue, [task] if task else [])
        if gates.is_fast_track(repo, issue):
            return errors
        if not task:
            errors.append("Dev needs a task ID")
        digest = planning_digest(repo, issue)
        review = gates._latest_role_pass(
            cur_state.get("runs", []), ("plan-review", "plan-review-complex"), call=call
        )
        if (not digest or not review or review.get("planning_hash") != digest
                or not gates._check_thread(review, issue, call)):
            errors.append(
                "Plan Review PASS not recorded for current plan.md + tasks.md. "
                "Run plan-review on the current planning files before dispatching Dev."
            )
    elif role in ("qa", "final-review"):
        if not _worktree_clean(repo):
            errors.append("Worktree has uncommitted changes; commit before QA or final review.")
        pre = precheck_fn(repo, issue=issue, base=base, fast=False)
        if not pre.get("ok"):
            failed = [c["name"] for c in pre.get("checks", []) if c.get("exit_code") != 0]
            errors.append(f"Local precheck failed: {', '.join(failed)}")
    return errors


def _check_reviewer_capacity(
    role: str,
    model: str,
    state: dict,
    roles: dict | None = None,
) -> str | None:
    """Return an error if adding author model would exhaust any paired reviewer's candidates."""
    if role in REVIEWER_ROLES:
        return None
    loaded = roles if roles is not None else policy.policy()
    family = _role_family(role)
    used_author_models = {model}
    for bucket in (state.get("runs", []), state.get("pending", [])):
        for run in bucket:
            if run.get("role") in family and run.get("model"):
                used_author_models.add(run["model"])
    for rev_role in OPPOSITE_ROLES.get(role, ()):
        rev_key = ROLE_MAP[rev_role][0]
        rev_models = {cand["model"] for cand in policy._candidates(loaded[rev_key])}
        if not (rev_models - used_author_models):
            return (
                f"Owner-requested model '{model}' for {role} would leave "
                f"no distinct model for {rev_role}"
            )
    return None


def select_model(
    role: str,
    state: dict,
    *,
    avoid_models: set[str] | None = None,
    unavailable_providers: set[str] | None = None,
    owner_model: str | None = None,
) -> dict:
    """Pick the first allowed model spec from .bb/roles.json avoiding paired models."""
    policy_key, _role_file, _readonly = ROLE_MAP[role]
    roles = policy.policy()
    entry = roles[policy_key]
    blocked_providers = set(unavailable_providers or ())
    if owner_model is not None:
        spec = parse_owner_model(owner_model)
        if spec["provider"] in blocked_providers:
            raise RuntimeError(
                f"Owner-requested provider '{spec['provider']}' is unavailable for {role}"
            )
        strict_avoid = set(avoid_models or ())
        buckets = (
            (state.get("runs", []), state.get("pending", []))
            if role in REVIEWER_ROLES
            else (state.get("pending", []),)
        )
        for opp in OPPOSITE_ROLES.get(role, ()):
            for bucket in buckets:
                for run in bucket:
                    if run.get("role") == opp and run.get("model"):
                        strict_avoid.add(run["model"])
        if spec["model"] in strict_avoid:
            raise RuntimeError(
                f"Owner-requested model '{spec['model']}' conflicts with paired or avoided models "
                f"for {role} (avoid={sorted(strict_avoid)})"
            )
        cap_err = _check_reviewer_capacity(role, spec["model"], state, roles)
        if cap_err:
            raise RuntimeError(cap_err)
        return spec

    avoid = set(avoid_models or ())
    for opp in OPPOSITE_ROLES.get(role, ()):
        for bucket in (state.get("runs", []), state.get("pending", [])):
            for run in bucket:
                if run.get("role") == opp and run.get("model"):
                    avoid.add(run["model"])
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
    call=policy.command,
) -> str:
    perm = "full" if spec["provider"] == "acp-antigravity" else "auto"
    data = call(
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
        prompt=prompt,
        timeout=60,
    )
    if not isinstance(data, dict):
        raise RuntimeError("bb thread spawn returned unexpected output")
    return data.get("id") or data.get("thread", {}).get("id") or ""


def _snapshot(repo: Path, issue: int) -> dict:
    folder = repo / "docs/specs/features" / f"issue-{issue}"
    digest = hashlib.sha256()
    for file in sorted(folder.rglob("*")):
        if file.is_file():
            digest.update(file.relative_to(folder).as_posix().encode() + b"\0")
            digest.update(hashlib.sha256(file.read_bytes()).digest())
    return {"sha": _head_sha(repo), "planning_hash": planning_digest(repo, issue),
            "artifacts_hash": digest.hexdigest()}


def _reserve(repo, issue, previous, entry, task):
    """Compare-and-swap only after the slow precheck. Never hold the lock across bb calls."""
    with _gate_lock(repo, issue):
        state = load_gate_state(repo, issue)
        paired = set(OPPOSITE_ROLES.get(entry["role"], ())) | _role_family(entry["role"])
        if entry["role"] in ("dev", "dev-critical", "plan-review", "plan-review-complex"):
            paired.update(("dev", "dev-critical", "plan-review", "plan-review-complex"))
        paired.update(key for key, values in OPPOSITE_ROLES.items() if entry["role"] in values)

        def relevant(ledger):
            return [r for r in ledger["runs"] if r["role"] in paired]

        if relevant(state) != relevant(previous):
            return "Role evidence changed during validation"
        pending = state.setdefault("pending", [])
        def conflict(other):
            if other["role"] not in paired:
                return False
            both_dev = all(r["role"] in ("dev", "dev-critical") for r in (entry, other))
            return not (both_dev and task and other["task"] and other["task"] != task)

        if any(conflict(r) for r in pending):
            return "Conflicting dispatch in progress"
        cap_err = _check_reviewer_capacity(entry["role"], entry["model"], state)
        if cap_err:
            return cap_err
        if not _still_current(repo, issue, entry):
            return "Inputs changed during validation"
        pending.append(entry)
        save_gate_state(repo, issue, state)
    return None


def _still_current(repo, issue, entry):
    return (all(entry[k] == v for k, v in _snapshot(repo, issue).items())
            and (entry["role"] not in ("qa", "final-review") or _worktree_clean(repo)))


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
    owner_model: str | None = None,
    dry_run: bool = False,
    call=policy.command,
    spawn_fn=_spawn_bb,
    precheck_fn=gates.run_precheck,
) -> dict:
    """Validate gates, select distinct model, assemble prompt, and dispatch role."""
    snapshot = _snapshot(repo, issue)
    if not snapshot["sha"]:
        return {"ok": False, "errors": ["Cannot resolve HEAD"]}
    state = load_gate_state(repo, issue)
    errors = check_pre_spawn(
        repo, role, issue, task=task, base=base, state=state, call=call, precheck_fn=precheck_fn
    )
    if errors:
        return {"ok": False, "errors": errors}

    if replace_thread:
        family = _role_family(role)
        owned = next((run for run in state["runs"] if run.get("thread_id") == replace_thread
                      and run.get("role") in family and run.get("task") == task), None)
        if not owned:
            return {"ok": False, "errors": [f"{replace_thread} is not a recorded {role} run for this Issue and task"]}
        if not _owns_thread(owned, issue, call):
            return {"ok": False, "errors": [f"Cannot confirm that {replace_thread} is this Issue's thread in bb"]}
    try:
        spec = select_model(
            role,
            state,
            avoid_models=avoid_models,
            unavailable_providers=unavailable_providers,
            owner_model=owner_model,
        )
    except (ValueError, RuntimeError) as exc:
        return {"ok": False, "errors": [str(exc)]}
    prev_out = None
    if prev_thread:
        try:
            raw_out = call("thread", "output", prev_thread)
            prev_out = gates._extract_bb_output(raw_out)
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
    if role in ("plan-review", "plan-review-complex", "dev", "dev-critical", "qa", "final-review"):
        prompt += f"\nInput revision: {snapshot['sha']}. Planning hash: {snapshot['planning_hash']}. "
        prompt += "Stop and report if your inputs differ.\n"
    title = f"#{issue} {role}" + (f" {task}" if task else "")
    perm = "full" if spec["provider"] == "acp-antigravity" else "auto"

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "title": title,
            "spec": spec,
            "owner_override": owner_model is not None,
            "permission_mode": perm,
            "prompt": prompt,
        }

    project_id = os.environ.get("BB_PROJECT_ID", "")
    if not project_id:
        return {"ok": False, "errors": ["BB_PROJECT_ID is not set"]}

    entry = {
        **snapshot,
        "parent_thread_id": os.environ.get("BB_THREAD_ID"),
        "role": role,
        "readonly": ROLE_MAP[role][2],
        "task": task,
        "provider": spec["provider"],
        "model": spec["model"],
        "reasoning": spec["reasoning"],
        "at": int(time.time()),
    }
    if owner_model is not None:
        entry["owner_override"] = True
    if role in ("designer", "designer-senior"):
        # The design files of docs/agents/team/designer.md.
        entry["allowed_files"] = [
            f"docs/specs/features/issue-{issue}/ui-spec.md",
            f"docs/specs/features/issue-{issue}/design/screens/*",
            "app/src/views/*View.tsx",
            "app/src/views/*.css",
            f"app/src/prototypes/issue-{issue}.tsx",
            f"app/src/prototypes/issue-{issue}.mocks.ts",
        ]
    if task and role in ("dev", "dev-critical"):
        cards, errors = gates.task_scope(repo, issue, [task])
        if errors:
            return {"ok": False, "errors": errors}
        entry["allowed_files"] = cards[0]["files"]
    conflict = _reserve(repo, issue, state, entry, task)
    if conflict:
        return {"ok": False, "errors": [conflict]}
    if replace_thread:
        cleanup = gates.cleanup_thread(replace_thread, call=call)
        if not cleanup["ok"]:
            _release(repo, issue, entry)
            return {"ok": False, "errors": cleanup["errors"]}
    if not _still_current(repo, issue, entry):
        _release(repo, issue, entry)
        return {"ok": False, "errors": ["Inputs changed before spawn"]}
    # Unknown spawn outcome deliberately leaves a reservation. Reconcile before retrying.
    kwargs = {"project_id": project_id}
    if spawn_fn is _spawn_bb:
        kwargs["call"] = call
    thread_id = spawn_fn(repo, title, spec, prompt, **kwargs)
    if not thread_id:
        return {"ok": False, "errors": ["Missing thread ID; reconcile bb state before retrying."]}
    if not _release(repo, issue, entry, thread_id):
        return {"ok": False, "thread_id": thread_id, "errors": ["Inputs changed while starting role"]}
    return {
        "ok": True,
        "thread_id": thread_id,
        "spec": spec,
        "owner_override": owner_model is not None,
        "title": title,
    }


def _owns_thread(run, issue, call):
    """The ledger can be wrong. Ask bb before anything destructive."""
    try:
        thread = call("thread", "show", run["thread_id"])["thread"]
        expected = [f"#{issue}", run["role"]] + ([run["task"]] if run.get("task") else [])
        project = os.environ.get("BB_PROJECT_ID")
        return (thread["id"] == run["thread_id"] and thread["title"].split() == expected
                and (not project or thread["projectId"] == project))
    except Exception:
        return False


def _release(repo, issue, entry, thread_id=None):
    with _gate_lock(repo, issue):
        state = load_gate_state(repo, issue)
        state["pending"].remove(entry)
        valid = _still_current(repo, issue, entry)
        if thread_id:
            run = {**entry, "thread_id": thread_id}
            if not valid:
                run.update(verdict="INVALID", readonly=True)
            state["runs"].append(run)
        save_gate_state(repo, issue, state)
    return valid


def record_verdict(repo: Path, issue: int, thread_id: str, verdict: str) -> bool:
    """Record a verified verdict onto an existing gate run entry."""
    with _gate_lock(repo, issue):
        state = load_gate_state(repo, issue)
        for run in reversed(state["runs"]):
            if run.get("thread_id") == thread_id and run.get("verdict") != "INVALID":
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
    parser.add_argument(
        "--owner-model",
        default=None,
        help="Explicit owner-requested override '<provider>/<model>:<reasoning>' (never autonomous or from Telegram)",
    )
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
        owner_model=args.owner_model,
        dry_run=args.dry_run,
    )
    if args.json:
        print(json.dumps(result, indent=2))
    elif not result["ok"]:
        for err in result["errors"]:
            print(f"GATE BLOCKED: {err}", file=sys.stderr)
    elif result.get("dry_run"):
        spec = result["spec"]
        tag = " [owner-override]" if result.get("owner_override") else ""
        print(
            f"DRY RUN {result['title']} -> {spec['provider']}/{spec['model']} "
            f"({spec['reasoning']}, {result['permission_mode']}){tag}"
        )
        print(result["prompt"])
    else:
        spec = result["spec"]
        tag = " [owner-override]" if result.get("owner_override") else ""
        print(f"Spawned {result['thread_id']} ({spec['provider']}/{spec['model']} {spec['reasoning']}){tag}")
    return 0 if result["ok"] else 1
