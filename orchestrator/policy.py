"""Standalone role policy validation, catalog checks and bb CLI invocation."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

POLICY = Path(__file__).resolve().parents[1] / ".bb" / "roles.json"
# Review role changes alongside this pin. Independent of JSON indentation and CRLF.
POLICY_SHA256 = "a693e5343542c57bcb28c1045774adabcb2c1eb485c40c3369a7ca084972412a"
ROLES = frozenset({"pm", "consistency_review", "dev", "qa", "designer", "design_critic"})
PAIRS = (("dev", "qa"), ("pm", "consistency_review"), ("designer", "design_critic"))
PROVIDERS = frozenset({"claude-code", "codex"})
KEYS = frozenset({"provider", "model", "reasoning"})
LEVELS = frozenset({"low", "medium", "high"})
STRIP_PREFIXES = ("EB_", "GH_", "GITHUB_", "ANTHROPIC_", "OPENAI_", "OPENROUTER_")


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def _valid(spec: object) -> bool:
    return (
        isinstance(spec, dict)
        and set(spec) == KEYS
        and isinstance(spec["provider"], str)
        and spec["provider"] in PROVIDERS
        and isinstance(spec["model"], str)
        and bool(re.fullmatch(r"[a-z0-9][a-z0-9.-]+", spec["model"]))
        and spec["reasoning"] in LEVELS
    )


def _candidates(entry: dict) -> list[dict]:
    return [{key: entry[key] for key in KEYS}, entry["fallback"]]


def policy() -> dict:
    """Load and validate the reviewed role policy."""
    roles = json.loads(POLICY.read_text(encoding="utf8"))
    digest = hashlib.sha256(json.dumps(roles, sort_keys=True).encode()).hexdigest()
    _require(
        isinstance(roles, dict) and set(roles) == ROLES and digest == POLICY_SHA256,
        "Unreviewed role policy",
    )
    for role, entry in roles.items():
        _require(
            isinstance(entry, dict)
            and set(entry) == KEYS | {"fallback"}
            and all(_valid(spec) for spec in _candidates(entry))
            and entry["fallback"]["provider"] != entry["provider"],
            f"Invalid role settings: {role}",
        )
    for author, reviewer in PAIRS:
        first = {spec["model"] for spec in _candidates(roles[author])}
        second = {spec["model"] for spec in _candidates(roles[reviewer])}
        _require(not (first & second), f"{author} and {reviewer} share a model")
    return roles


def table(roles: dict) -> list[str]:
    """Return one sorted summary line per role."""
    lines = []
    for role in sorted(roles):
        entry = roles[role]
        fb = entry["fallback"]
        lines.append(
            f"{role} {entry['provider']}/{entry['model']} {entry['reasoning']}"
            f" -> {fb['provider']}/{fb['model']} {fb['reasoning']}"
        )
    return lines


def command(*args: str, prompt: str | None = None, timeout: int = 30) -> dict:
    """Invoke the installed bb CLI with --json and stripped credential variables."""
    exe = shutil.which("bb") or os.environ.get("BB_CLI")
    _require(bool(exe), "Missing bb CLI")
    prefix = [exe]
    if os.name == "nt" and Path(exe).suffix.lower() in ("", ".cmd"):
        entry = Path(exe).with_suffix("")
        _require(entry.is_file(), "Missing bb entry point")
        prefix = ["node", str(entry)]
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(STRIP_PREFIXES)}
    # Run the installed bb CLI with separate argv entries and pass prompt text via stdin.
    proc = subprocess.run(  # nosemgrep: python.lang.security.audit.dangerous-subprocess-use-tainted-env-args.dangerous-subprocess-use-tainted-env-args
        [*prefix, *args, "--json"],
        input=prompt or "",
        capture_output=True,
        text=True,
        encoding="utf8",
        timeout=timeout,
        env=env,
    )
    _require(proc.returncode == 0, f"bb {args[0]} {args[1]} failed")
    return json.loads(proc.stdout)


def check_catalog(roles: dict, call=command) -> dict:
    """Confirm every primary and fallback model and reasoning effort exists in bb."""
    env_id = os.environ.get("BB_ENVIRONMENT_ID", "")
    _require(bool(env_id), "Run in a bb project thread")
    catalogs: dict[str, list[dict]] = {}
    for role, entry in roles.items():
        for spec in _candidates(entry):
            provider = spec["provider"]
            if provider not in catalogs:
                catalogs[provider] = call("provider", "models", provider, "--environment", env_id)
            _require(
                any(
                    row["id"] == spec["model"]
                    and any(
                        effort["reasoningEffort"] == spec["reasoning"]
                        for effort in row["supportedReasoningEfforts"]
                    )
                    for row in catalogs[provider]
                ),
                f"Unavailable model or reasoning for {role}",
            )
    return roles


def cli_roles() -> int:
    """Print the role policy table or report a policy error."""
    try:
        roles = policy()
    except RuntimeError as err:
        print(f"Role policy error: {err}", file=sys.stderr)
        return 1
    for line in table(roles):
        print(line)
    return 0


def cli_bb_check() -> int:
    """Validate the role policy against the live bb provider catalog."""
    try:
        roles = check_catalog(policy())
    except RuntimeError as err:
        print(f"Role policy error: {err}", file=sys.stderr)
        return 1
    for line in table(roles):
        print(line)
    return 0
