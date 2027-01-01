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

COMPONENT_ROLES = ("dev", "dev-critical")
# Bounds of the registered environment lookup before a component-only dispatch.
ENVIRONMENT_PAGE = 200
ENVIRONMENT_MAX_PAGES = 25
ENVIRONMENT_BUDGET_SECONDS = 60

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


def _run_models(run: dict) -> set[str]:
    return {run[key] for key in ("model", "requested_model") if run.get(key)}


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
            if run.get("role") in family:
                used_author_models.update(_run_models(run))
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
                    if run.get("role") == opp:
                        strict_avoid.update(_run_models(run))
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
                if run.get("role") == opp:
                    avoid.update(_run_models(run))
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
    component: dict | None = None,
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
    elif component:
        lines.append(
            f"Issue #{issue}, component-only task {task} (pre-approval COMPONENT REQUEST, no task card). "
            f"Worktree: {repo.as_posix()}."
        )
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
    if component:
        lines.extend(_component_lines(component, draft=(folder / "ui-spec.md").is_file()))
    elif task and (folder / "tasks.md").is_file():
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


def _component_lines(scope: dict, *, draft: bool) -> list[str]:
    kind = scope["component_kind"]
    checks = "npm test, npm run build, npm run verify" + (", npm run affect:check" if kind == "affect" else "")
    return [
        f"Component: {scope['component']} (kind: {kind}).",
        f"Dispatch revision {scope['dispatch_sha']}; baseline {scope['baseline_sha']}.",
        "Allowed files: " + ", ".join(scope["allowed_files"]),
        ("ui-spec.md is an unapproved draft. Read it for context only and do not edit it."
         if draft else "There is no ui-spec.md yet."),
        "Implement only this component. Leave page, view, prototype and planning files untouched.",
        "A new Catalog.tsx import goes on its own line. Keep every existing line of shared files.",
        *(["Every class of an added theme rule starts with the component's own selector prefix."]
          if kind == "affect" else []),
        f"Dev checks, run from design-system/: {checks}.",
        "File writes stay blocked until dispatch has activated this thread; retry shortly if one is refused.",
    ]


def _spawn_bb(
    repo: Path,
    title: str,
    spec: dict,
    prompt: str,
    *,
    project_id: str,
    call=policy.command,
) -> str:
    data = _spawn_request(title, spec, prompt, project_id=project_id, environment=str(repo), call=call)
    if not isinstance(data, dict):
        raise RuntimeError("bb thread spawn returned unexpected output")
    return data.get("id") or data.get("thread", {}).get("id") or ""


def _spawn_request(title, spec, prompt, *, project_id, environment, call):
    perm = "full" if spec["provider"] == "acp-antigravity" else "auto"
    return call(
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
        environment,
        "--prompt-file",
        "-",
        prompt=prompt,
        timeout=60,
    )


def _snapshot(repo: Path, issue: int) -> dict:
    folder = repo / "docs/specs/features" / f"issue-{issue}"
    digest = hashlib.sha256()
    for file in sorted(folder.rglob("*")):
        if file.is_file():
            digest.update(file.relative_to(folder).as_posix().encode() + b"\0")
            digest.update(hashlib.sha256(file.read_bytes()).digest())
    return {"sha": _head_sha(repo), "planning_hash": planning_digest(repo, issue),
            "artifacts_hash": digest.hexdigest()}


def _reserve(repo, issue, previous, entry, task, replacing=None):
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
        if entry.get("mode") == "component":
            overlap = _component_overlap(state, entry, replacing)
            if overlap:
                return overlap
        cap_err = _check_reviewer_capacity(entry["role"], entry["model"], state)
        if cap_err:
            return cap_err
        if not _still_current(repo, issue, entry):
            return "Inputs changed during validation"
        pending.append(entry)
        save_gate_state(repo, issue, state)
    return None


def _component_overlap(state, entry, replacing):
    """Any unfinished owner of the same task, component or file blocks another component author."""
    files = {path.casefold() for path in entry["allowed_files"]}

    def overlaps(other):
        return (other.get("task") == entry["task"] or other.get("component") == entry["component"]
                or bool(files & {str(path).casefold() for path in other.get("allowed_files") or []}))

    if any(row.get("role") in COMPONENT_ROLES and overlaps(row) for row in state.get("pending", [])):
        return "Component scope overlaps a pending dispatch; reconcile it first"
    for run in state["runs"]:
        # An invalid run stays owned until it is replaced, otherwise audit could never pass.
        if (gates.is_component_row(run) and run.get("thread_id") != replacing
                and run.get("status") not in ("done", "retired") and overlaps(run)):
            return (f"Component scope overlaps {run.get('status')} run {run.get('thread_id')}; "
                    "finish it or pass --replace-thread")
    return None


def _still_current(repo, issue, entry):
    if any(entry[k] != v for k, v in _snapshot(repo, issue).items()):
        return False
    if entry.get("mode") == "component":
        _scope, errors = gates.component_scope(
            repo, issue, kind=entry["component_kind"], component=entry["component"], task=entry["task"],
            files=entry["allowed_files"], base=entry["baseline_sha"], head=entry["dispatch_sha"],
        )
        return not errors and _worktree_clean(repo)
    return entry["role"] not in ("qa", "final-review") or _worktree_clean(repo)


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
    component_only: bool = False,
    component_kind: str | None = None,
    component: str | None = None,
    files: list[str] | None = None,
) -> dict:
    """Validate gates, select distinct model, assemble prompt, and dispatch role."""
    if component_only:
        return _dispatch_component(
            repo, role, issue, task=task, kind=component_kind, component=component, files=files, base=base,
            prev_thread=prev_thread, replace_thread=replace_thread, note=note, dry_run=dry_run, call=call,
            avoid_models=avoid_models, unavailable_providers=unavailable_providers, owner_model=owner_model,
        )
    if component_kind is not None or component is not None or files is not None:
        return {"ok": False, "errors": ["Component arguments need --component-only"]}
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


def _same_root(path: str, root: str) -> bool:
    return os.path.isabs(path) and os.path.normcase(os.path.realpath(path)) == os.path.normcase(root)


def _registered_environment(repo: Path, project_id: str, call) -> dict:
    """Find the one ready bb environment of this host registered at the canonical Issue worktree."""
    root = os.path.realpath(repo)
    if not os.path.exists(os.path.join(root, ".git")):
        raise ValueError(f"{root} is not a Git worktree root")
    host_id = gates.local_host_id()
    fields = ("id", "projectId", "hostId", "path", "status")
    deadline = time.monotonic() + ENVIRONMENT_BUDGET_SECONDS
    seen: set[str] = set()
    matches = []
    for page in range(ENVIRONMENT_MAX_PAGES):
        if time.monotonic() > deadline:
            raise ValueError("Environment lookup exceeded its time budget")
        rows = call("environment", "list", "--project", project_id, "--host", host_id, "--status", "ready",
                    "--limit", str(ENVIRONMENT_PAGE), "--offset", str(page * ENVIRONMENT_PAGE))
        if not isinstance(rows, list) or len(rows) > ENVIRONMENT_PAGE:
            raise ValueError("Unusable environment list page")
        for row in rows:
            if not isinstance(row, dict) or not all(isinstance(row.get(k), str) and row[k] for k in fields):
                raise ValueError("Malformed environment list row")
            if row["id"] in seen:
                raise ValueError("Environment paging repeated a row")
            seen.add(row["id"])
            if ([row["projectId"], row["hostId"], row["status"]] == [project_id, host_id, "ready"]
                    and _same_root(row["path"], root)):
                matches.append(row)
        if len(rows) < ENVIRONMENT_PAGE:
            break
    else:
        raise ValueError("Environment list is longer than the bounded lookup")
    if len(matches) != 1:
        raise ValueError(f"Expected one ready environment registered at {root}, found {len(matches)}")
    chosen = matches[0]
    shown = call("environment", "show", chosen["id"])
    if (not isinstance(shown, dict) or shown.get("ok", True) is not True
            or any(shown.get(key) != chosen[key] for key in fields if key != "path")
            or not isinstance(shown.get("path"), str) or not _same_root(shown["path"], root)
            or os.path.normcase(os.path.abspath(shown["path"])) != os.path.normcase(root)):
        raise ValueError("Environment show does not confirm the listed environment")
    return {"environment_id": chosen["id"], "host_id": host_id, "root": root}


def _record_observed(run: dict, data: object, thread_id: str) -> None:
    """Keep the author that bb reports, so audit and reviewer selection see the real one."""
    try:
        if data["thread"]["id"] != thread_id:
            return
        observed = {"provider": data["thread"].get("providerId"),
                    "model": (data.get("executionOptions") or {}).get("model")}
    except (KeyError, TypeError, AttributeError):
        return
    for key, value in observed.items():
        if isinstance(value, str) and value and value != run[key]:
            run.setdefault(f"requested_{key}", run[key])
            run[key] = value


def _replacement(repo, issue, state, thread_id, wanted, project_id, call):
    """Confirm that the replaced thread is this component's unfinished author. Return (bb data, errors)."""
    rows = [run for run in state["runs"] if run.get("thread_id") == thread_id]
    old = rows[0] if len(rows) == 1 else {}
    if (old.get("role") not in _role_family(wanted["role"]) or old.get("status") not in ("active", "invalid")
            or any(old.get(k) != wanted[k] for k in ("task", "mode", "component_kind", "component"))):
        return None, [f"{thread_id} is not a replaceable component run for this Issue, task and component"]
    try:
        data = call("thread", "show", thread_id)
        if old["status"] == "active":
            binding = gates.thread_binding(data, thread_id)
            confirmed = (not gates.component_run_errors(issue, old)
                         and not gates.component_binding_errors(issue, old, binding)
                         and _same_root(binding["root"], os.path.realpath(repo)))
        else:
            # An invalid child already disagrees with its reservation. Confirm which thread it is.
            thread = data["thread"]
            confirmed = (data.get("ok", True) is True and thread["id"] == thread_id
                         and thread["title"].split()[:3] == [f"#{issue}", old["role"], old["task"]]
                         # A child in another project is ours only with the exact reserved title and digest.
                         and (not project_id or thread["projectId"] == project_id
                              or thread["title"] == gates.component_title(issue, old)))
    except Exception:
        confirmed = False
    if not confirmed:
        return None, [f"Cannot confirm that {thread_id} is this component run in bb"]
    return data, []


def _retire(repo, issue, thread_id, data):
    with _gate_lock(repo, issue):
        state = load_gate_state(repo, issue)
        for run in state["runs"]:
            if run.get("thread_id") == thread_id:
                run["status"] = "retired"
                run.pop("receipt", None)
                _record_observed(run, data, thread_id)
        save_gate_state(repo, issue, state)


def _activate(repo, issue, entry, thread_id, problems, data):
    """Turn the reservation into an active run, or into a read-only invalid one."""
    with _gate_lock(repo, issue):
        state = load_gate_state(repo, issue)
        if any(run.get("thread_id") == thread_id for run in state["runs"]):
            return [f"bb returned the already recorded thread {thread_id}; the reservation is kept"]
        state["pending"].remove(entry)
        errors = list(problems)
        if not _still_current(repo, issue, entry):
            errors.append("Inputs changed while starting role")
        run = {**entry, "thread_id": thread_id, "status": "active"}
        if errors:
            run.update(status="invalid", verdict="INVALID", readonly=True)
            _record_observed(run, data, thread_id)
        state["runs"].append(run)
        save_gate_state(repo, issue, state)
    return errors


def _dispatch_component(
    repo, role, issue, *, task, kind, component, files, base, prev_thread, replace_thread, note, dry_run, call,
    avoid_models, unavailable_providers, owner_model,
) -> dict:
    """Pre-approval component-only Dev dispatch: no page plan, one explicit file scope."""

    def blocked(*errors, **extra):
        return {"ok": False, "errors": list(errors), **extra}

    if role not in COMPONENT_ROLES:
        return blocked("--component-only is only for dev and dev-critical")
    snapshot = _snapshot(repo, issue)
    try:
        state = load_gate_state(repo, issue)
        scope, errors = gates.component_scope(
            repo, issue, kind=kind, component=component, task=task, files=files, base=base,
        )
        if errors:
            return blocked(*errors)
        if not _worktree_clean(repo):
            return blocked("Component-only dispatch needs a clean worktree")
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        return blocked(f"Cannot check the component dispatch inputs: {exc}")

    project_id = os.environ.get("BB_PROJECT_ID", "")
    old_data = None
    if replace_thread:
        old_data, errors = _replacement(repo, issue, state, replace_thread, {**scope, "role": role}, project_id, call)
        if errors:
            return blocked(*errors)
    try:
        spec = select_model(role, state, avoid_models=avoid_models,
                            unavailable_providers=unavailable_providers, owner_model=owner_model)
    except (ValueError, RuntimeError) as exc:
        return blocked(str(exc))
    prev_out = None
    if prev_thread:
        try:
            prev_out = gates._extract_bb_output(call("thread", "output", prev_thread))
        except Exception:
            prev_out = None
    prompt = assemble_prompt(repo, role, issue, task=task, prev_thread=prev_thread, prev_output=prev_out,
                             note=note, component=scope)
    prompt += f"\nInput revision: {snapshot['sha']}. Stop and report if your inputs differ.\n"
    result = {"ok": True, "spec": spec, "owner_override": owner_model is not None}
    if dry_run:
        return {**result, "dry_run": True, "prompt": prompt,
                "title": f"#{issue} {role} {task} component:{kind}:{component}",
                "permission_mode": "full" if spec["provider"] == "acp-antigravity" else "auto"}

    if not project_id:
        return blocked("BB_PROJECT_ID is not set")
    try:
        registered = _registered_environment(repo, project_id, call)
    except Exception as exc:
        return blocked(f"Cannot resolve the registered bb environment: {exc}")
    entry = {
        **snapshot, **scope,
        "parent_thread_id": os.environ.get("BB_THREAD_ID"),
        "role": role,
        "readonly": False,
        "project_id": project_id,
        "environment_id": registered["environment_id"],
        "host_id": registered["host_id"],
        "provider": spec["provider"],
        "model": spec["model"],
        "reasoning": spec["reasoning"],
        "at": int(time.time()),
    }
    entry["scope_digest"] = gates.component_digest(issue, entry)
    if owner_model is not None:
        entry["owner_override"] = True
    title = gates.component_title(issue, entry)

    conflict = _reserve(repo, issue, state, entry, task, replacing=replace_thread)
    if conflict:
        return blocked(conflict)
    if replace_thread:
        cleanup = gates.cleanup_thread(replace_thread, call=call)
        if not cleanup["ok"]:
            _release(repo, issue, entry)
            return blocked(*cleanup["errors"])
        _retire(repo, issue, replace_thread, old_data)
    if not _still_current(repo, issue, entry):
        _release(repo, issue, entry)
        return blocked("Inputs changed before spawn")
    # Unknown spawn outcome deliberately leaves a reservation. Reconcile before retrying.
    try:
        spawned = _spawn_request(title, spec, prompt, project_id=project_id,
                                 environment=registered["environment_id"], call=call)
        thread_id = spawned["id"]
        if not isinstance(thread_id, str) or not thread_id:
            raise ValueError("Missing thread ID")
    except Exception as exc:
        return blocked(f"Unknown spawn outcome ({exc}); the reservation is kept. Reconcile bb state before retrying.")

    problems, data = [], None
    if [spawned.get("projectId"), spawned.get("environmentId")] != [project_id, registered["environment_id"]]:
        problems.append("The spawn result names another project or environment")
    try:
        data = call("thread", "show", thread_id)
        binding = gates.thread_binding(data, thread_id)
        problems.extend(gates.component_binding_errors(issue, entry, binding))
        if not _same_root(binding["root"], registered["root"]):
            problems.append("The thread is bound to another worktree")
    except Exception:
        problems.append("Cannot corroborate the spawned thread in bb")
    errors = _activate(repo, issue, entry, thread_id, problems, data)
    if errors:
        return blocked(*errors, f"{thread_id} is not authorized; replace it with --replace-thread {thread_id}",
                       thread_id=thread_id)
    return {**result, "thread_id": thread_id, "title": title}


def _component_done_errors(repo, issue, rows, verdict, call) -> list[str]:
    """A component run finishes only with its own current receipt and a confirmed idle thread."""
    if verdict != "DONE":
        return ["A component run only accepts --verdict DONE"]
    run = rows[0]
    if (len(rows) != 1 or run.get("status") != "active" or run.get("verdict") == "INVALID"
            or run.get("readonly") is True):
        return ["Not the single active component run of this thread"]
    errors = gates.receipt_errors(repo, issue, run, current=False)
    if errors:
        return errors
    try:
        data = call("thread", "show", run["thread_id"])
        binding = gates.thread_binding(data, run["thread_id"])
        errors = gates.component_binding_errors(issue, run, binding)
        if not _same_root(binding["root"], os.path.realpath(repo)):
            errors.append("The thread is bound to another worktree")
        status, archived = data["thread"]["status"], data["thread"]["archivedAt"]
        if status != "idle" or not (archived is None or (type(archived) is int and archived > 0)):
            errors.append("The thread is not confirmed idle")
    except Exception:
        return ["Cannot verify the thread in bb"]
    return errors or gates.receipt_errors(repo, issue, run)


def record_verdict(repo: Path, issue: int, thread_id: str, verdict: str, *, call=policy.command) -> bool:
    """Record a verified verdict onto an existing gate run entry."""
    with _gate_lock(repo, issue):
        state = load_gate_state(repo, issue)
        rows = [run for run in state["runs"] if run.get("thread_id") == thread_id]
        if any(gates.is_component_row(run) for run in rows):
            try:
                errors = _component_done_errors(repo, issue, rows, verdict, call)
            except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as exc:
                errors = [f"Cannot verify completion: {exc}"]
            if errors:
                for error in errors:
                    print(f"GATE BLOCKED: {error}", file=sys.stderr)
                return False
            # Recording both together revokes write access before any redispatch.
            rows[0].update(verdict="DONE", status="done")
            save_gate_state(repo, issue, state)
            return True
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
    parser.add_argument("--component-only", action="store_true", help="Pre-approval component-only Dev dispatch")
    parser.add_argument("--component-kind", default=None, help="affect or custom")
    parser.add_argument("--component", default=None, help="Component slug")
    parser.add_argument("--files", action="append", default=None, help="Repeatable, comma-separated paths")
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
        component_only=args.component_only,
        component_kind=args.component_kind,
        component=args.component,
        # Empty entries stay, so that scope validation rejects them.
        files=None if args.files is None else [part for value in args.files for part in value.split(",")],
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
