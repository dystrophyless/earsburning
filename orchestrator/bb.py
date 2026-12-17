"""Single-turn bb dispatch. A mismatched child cannot advance the managed graph."""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import time

from .backend import (ALLOWED_VERDICTS, INCIDENT_CAUSES, ROLE_PROMPTS, _COMMON_RULES,
                      _valid_qa_pass, build_prompt)

POLICY = Path(__file__).resolve().parents[1] / ".bb" / "roles.json"
# Review role changes alongside this pin. Independent of JSON indentation and CRLF.
POLICY_SHA256 = "2a5a7ab1a975c2ae7cfa88ee12f56e1c46ece4e83ca042453d603721e558bc27"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def mode():
    keys = ("BB_PROJECT_ID", "BB_THREAD_ID", "BB_ENVIRONMENT_ID")
    if not any(key in os.environ for key in (*keys, "BB_CLI", "BB_THREAD_TOKEN")):
        return "live"
    require(all(os.environ.get(k) for k in keys), "Incomplete bb context")
    return "bb"


def planning_rate():
    rate = float(os.environ.get("EB_BB_USD_PER_MTOK", "0"))
    require(math.isfinite(rate) and rate > 0, "Set a positive bb planning rate")
    return rate


def routes():
    policy = json.loads(POLICY.read_text(encoding="utf8"))
    digest = hashlib.sha256(json.dumps(policy, sort_keys=True).encode()).hexdigest()
    require(set(policy) == set(ROLE_PROMPTS) and digest == POLICY_SHA256, "Unreviewed role policy")
    for spec in policy.values():
        require(set(spec) == {"provider", "model", "reasoning"} and spec["provider"] in ("claude-code", "codex")
                and re.fullmatch(r"[a-z0-9][a-z0-9.-]+", spec["model"])
                and spec["reasoning"] in ("low", "medium", "high"), "Invalid role settings")
    require(policy["dev"]["model"] != policy["qa"]["model"], "Dev and QA share a model")
    return policy


def live_routes():
    """Outside bb the headless Claude CLI runs every role, so every pin must be a Claude model."""
    policy = routes()
    require(all(spec["provider"] == "claude-code" for spec in policy.values()),
            "Live mode runs only claude-code roles")
    return policy


def command(*args, prompt=None, timeout=30):
    exe = shutil.which("bb") or os.environ.get("BB_CLI")
    require(exe, "Missing bb CLI")
    prefix = [exe]
    if os.name == "nt" and Path(exe).suffix.lower() in ("", ".cmd"):
        # Avoid cmd.exe interpreting paths or flags. Use the Node entry point.
        entry = Path(exe).with_suffix("")
        require(entry.is_file(), "Missing bb entry point")
        prefix = ["node", str(entry)]
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith(("EB_", "GH_", "GITHUB_", "ANTHROPIC_", "OPENAI_"))}
    proc = subprocess.run([*prefix, *args, "--json"], input=prompt or "", capture_output=True,
                          text=True, encoding="utf8", timeout=timeout, env=env)
    require(proc.returncode == 0, f"bb {args[0]} {args[1]} failed")
    return json.loads(proc.stdout)


def check_catalog(policy, call=command):
    require(mode() == "bb", "Run in a bb project thread")
    catalogs = {}
    for role, spec in policy.items():
        provider = spec["provider"]
        if provider not in catalogs:
            catalogs[provider] = call("provider", "models", provider,
                                      "--environment", os.environ["BB_ENVIRONMENT_ID"])
        require(any(row["id"] == spec["model"] and any(
            effort["reasoningEffort"] == spec["reasoning"]
            for effort in row["supportedReasoningEfforts"]
        ) for row in catalogs[provider]), f"Unavailable model or reasoning for {role}")
    return policy


def verify_options(options, spec):
    require(options.get("model") == spec["model"]
            and options.get("reasoningLevel") == spec["reasoning"]
            and options.get("permissionMode") == "accept-edits"
            and options.get("serviceTier") == "default", "bb execution options drifted")


def outcome(events, child, spec, stage, dispatch):
    require(all(row["threadId"] == child for row in events), "Mixed thread evidence")

    def collect(kind):
        return [event["data"] for event in events if event["type"] == kind]

    requests = collect("client/turn/requested")
    complete = collect("turn/completed")
    require(len(requests) == len(complete) == 1 and complete[0]["status"] == "completed",
            "Require one completed bb turn")
    request = requests[0]
    options = request["execution"]
    verify_options(options, spec)
    accepted = collect("turn/input/accepted")
    require(len(accepted) == 1 and request["requestId"]
            and accepted[0]["clientRequestId"] == request["requestId"]
            and len(request["input"]) == 1 and request["input"][0]["text"].startswith(dispatch + "\n"),
            "Unrelated bb request")
    session = accepted[0]["providerThreadId"]
    require(session and all(d["providerThreadId"] == session for kind in
            ("turn/completed", "item/completed", "thread/tokenUsage/updated")
            for d in collect(kind)), "Mixed provider sessions")
    observed = {snap["model"] for row in collect("thread/contextWindowUsage/updated")
                if (snap := row["contextWindowUsage"].get("snapshot")) and snap.get("model")}
    # The provider reports the model it ran but not the reasoning level; bb options back the latter.
    require(observed == {spec["model"]}, "Missing or mismatched provider model")
    usage = collect("thread/tokenUsage/updated")
    require(usage, "No bb usage")
    tokens = usage[-1]["tokenUsage"]["total"]["totalTokens"]
    require(type(tokens) is int and tokens > 0, "Invalid bb usage")
    messages = [d["item"]["text"] for d in collect("item/completed")
                if d["item"]["type"] == "agentMessage"]
    require(messages, "Missing bb verdict")
    result = json.loads(messages[-1])
    require(isinstance(result, dict) and set(result) == {"verdict", "summary"}
            and result["verdict"] in ALLOWED_VERDICTS[stage], "Invalid role verdict")
    summary = result["summary"]
    if stage == "qa" and result["verdict"] == "pass" and isinstance(summary, list):
        summary = json.dumps(summary, ensure_ascii=False)
    require(isinstance(summary, str) and summary.strip(), "Invalid summary")
    if stage == "incident":
        require(summary in INCIDENT_CAUSES, "Invalid classification")
    if stage == "qa" and result["verdict"] == "pass":
        require(_valid_qa_pass(summary), "Missing QA evidence")
    return dict(verdict=result["verdict"], summary=summary, tokens=tokens,
                provider_model=spec["model"],
                execution=dict(provider=spec["provider"], model=options["model"],
                               reasoning=options["reasoningLevel"], thread=child))


class BbAgent:
    def __init__(self, worktree, *, command=command, rate=None):
        self.tree = Path(worktree).resolve()
        self.call = command
        self.policy = routes()
        self.rate = planning_rate() if rate is None else rate
        self.seen = set()

    def __call__(self, stage, context, remaining_usd, remaining_tokens, timeout):
        require(remaining_tokens > 0 and remaining_usd > 0, "No allowance")
        require(math.isfinite(self.rate) and self.rate > 0, "Missing bb planning rate")
        spec = self.policy[stage]
        check_catalog({stage: spec}, self.call)
        dispatch = "Dispatch " + secrets.token_hex(16)
        prompt = "\n".join([
            dispatch,
            "Managed EarsBurning role. Do not delegate or change Git, GitHub or external state.",
            "Use only project files. No shell. Do not introduce yourself or send progress.",
            ROLE_PROMPTS[stage], _COMMON_RULES, build_prompt(stage, context),
            'Your complete final reply must be a JSON object with only "verdict" and "summary".',
            "Encode Markdown as a JSON string. No fences. QA may use a JSON array for its summary.",
        ])
        start = time.monotonic()
        project = os.environ["BB_PROJECT_ID"]
        launch = self.call("thread", "spawn", "--project", project, "--environment", str(self.tree),
                           "--parent-self", "--parent-notifications", "off",
                           "--provider", spec["provider"], "--model", spec["model"],
                           "--reasoning-level", spec["reasoning"], "--service-tier", "default",
                           "--permission-mode", "accept-edits", "--title", f"EarsBurning {stage}",
                           "--prompt-file", "-", prompt=prompt, timeout=min(timeout, 45))
        child = launch["id"]
        require(re.fullmatch(r"thr_[a-zA-Z0-9_-]+", child) and child not in self.seen
                and child != os.environ["BB_THREAD_ID"], "Expected a fresh thread")
        self.seen.add(child)
        owned = False
        try:
            for final in (False, True):
                view = self.call("thread", "show", child)
                thread = view["thread"]
                owned = (thread["id"] == child and thread["projectId"] == project
                         and thread["parentThreadId"] == os.environ["BB_THREAD_ID"])
                require(owned, "Unrelated thread")
                require(thread["providerId"] == spec["provider"]
                        and Path(view["environment"]["path"]).resolve() == self.tree,
                        "Incorrect bb provider or checkout")
                verify_options(view["executionOptions"], spec)
                if final:
                    require(thread["status"] == "idle" and not thread.get("failedTurn"),
                            "bb child did not finish")
                    break
                left = int(timeout - (time.monotonic() - start))
                require(left > 0, "Role timeout")
                wait = self.call("thread", "wait", child, "--status", "idle", "--timeout", f"{left}s",
                                 timeout=left + 5)
                require(wait.get("matched") and wait.get("threadId") == child, "Role did not finish")
            events = self.call("thread", "log", child, "--all")
            result = outcome(events, child, spec, stage, dispatch)
            # bb reports token usage but no invoice. Reserve a configurable amount per token.
            result.update(cost_usd=result["tokens"] * self.rate / 1_000_000, estimated=True)
            return result
        except BaseException:
            if owned:
                self.call("thread", "stop", child)
            raise
