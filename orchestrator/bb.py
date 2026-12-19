"""Single-turn bb dispatch. A mismatched child cannot advance the managed graph."""
from __future__ import annotations

import copy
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
POLICY_SHA256 = "19b5a7f190de34f94f1e0d6eee0664bb781f3dbcbaee215b1825f6a4d97683d2"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def mode():
    keys = ("BB_PROJECT_ID", "BB_THREAD_ID", "BB_ENVIRONMENT_ID")
    if not any(key in os.environ for key in (*keys, "BB_CLI", "BB_THREAD_TOKEN")):
        return "live"
    require(all(os.environ.get(k) for k in keys), "Incomplete bb context")
    return "bb"


# Token classes and the variable that sets each class rate in USD per million tokens.
# EB_BB_USD_PER_MTOK is the required flat rate. Class rates left unset default to it.
RATE_ENV = {"input": "EB_BB_USD_PER_MTOK", "cache_read": "EB_BB_USD_PER_MTOK_CACHE_READ",
            "cache_write": "EB_BB_USD_PER_MTOK_CACHE_WRITE", "output": "EB_BB_USD_PER_MTOK_OUTPUT"}


def planning_rate():
    rates = {}
    for name, key in RATE_ENV.items():
        raw = os.environ.get(key, "").strip()
        if name != "input" and not raw:
            rates[name] = rates["input"]
            continue
        try:
            rates[name] = float(raw or "0")
        except ValueError:
            rates[name] = 0.0
        require(math.isfinite(rates[name]) and rates[name] > 0, f"Set a positive rate in {key}")
    return rates


def token_classes(total):
    """Provider-neutral token counts from a bb usage total, or None without a usable breakdown.

    Claude reports uncached input separately. Codex input includes cached tokens. Either way
    the fresh input is the total minus output, cache reads and cache writes. Any other shape
    is unknown, so its tokens are priced at the highest rate.
    """
    try:
        parts = dict(cache_read=total["cacheReadInputTokens"], cache_write=total["cacheWriteInputTokens"],
                     output=total["outputTokens"])
        everything, reported = total["totalTokens"], total["inputTokens"]
    except (KeyError, TypeError):
        return None
    if not all(type(v) is int and v >= 0 for v in (everything, reported, *parts.values())):
        return None
    fresh = everything - sum(parts.values())
    if fresh < 0 or reported not in (fresh, fresh + parts["cache_read"]):
        return None
    return dict(input=fresh, **parts)


def price(tokens, classes, rates):
    """Estimated USD. Tokens without a known breakdown cost the highest configured rate."""
    if classes is None:
        return tokens * max(rates.values()) / 1_000_000
    return sum(classes[name] * rates[name] for name in RATE_ENV) / 1_000_000


def add_classes(first, second):
    return None if first is None or second is None else {k: first[k] + second[k] for k in RATE_ENV}


def excluded_providers():
    """Providers the operator keeps out of this run, as sorted bb provider ids."""
    ids = {**{key: key for key in POOL}, **{name: key for key, name in POOL.items()}}
    names = [n.strip() for n in os.environ.get("EB_BB_EXCLUDE_PROVIDERS", "").split(",") if n.strip()]
    require(all(n in ids for n in names), "Unknown provider in EB_BB_EXCLUDE_PROVIDERS")
    return sorted({ids[n] for n in names})


KEYS = {"provider", "model", "reasoning"}
# bb provider id -> provider name in the bb account pool.
POOL = {"claude-code": "claude", "codex": "codex"}


def _valid(spec):
    return (isinstance(spec, dict) and set(spec) == KEYS and spec["provider"] in POOL
            and bool(re.fullmatch(r"[a-z0-9][a-z0-9.-]+", spec["model"]))
            and spec["reasoning"] in ("low", "medium", "high"))


def candidates(entry):
    """The primary setting first, then the declared fallback on the other provider."""
    return [{key: entry[key] for key in KEYS}, entry["fallback"]]


def routes():
    policy = json.loads(POLICY.read_text(encoding="utf8"))
    digest = hashlib.sha256(json.dumps(policy, sort_keys=True).encode()).hexdigest()
    require(set(policy) == set(ROLE_PROMPTS) and digest == POLICY_SHA256, "Unreviewed role policy")
    for entry in policy.values():
        require(isinstance(entry, dict) and set(entry) == KEYS | {"fallback"}
                and all(map(_valid, candidates(entry)))
                and entry["fallback"]["provider"] != entry["provider"], "Invalid role settings")
    # An author and its reviewer never share a model, on any route.
    for author, reviewer in (("dev", "qa"), ("pm", "consistency_review")):
        first, second = ({spec["model"] for spec in candidates(policy[role])} for role in (author, reviewer))
        require(not first & second, f"{author} and {reviewer} share a model")
    return policy


def available(provider, call=None, now=None):
    """True or False from the bb account pool. None when the pool cannot tell."""
    now = time.time() * 1000 if now is None else now

    def passed(moment):
        return isinstance(moment, (int, float)) and moment <= now

    def usable(account):
        # Rely on the limit windows, not the status label, which stays stale after a reset.
        held = account.get("heldUntil")
        return (account.get("enabled") is True and account.get("status") != "disabled"
                and not account.get("error") and (held is None or passed(held))
                and all(window.get("status") != "rejected" or passed(window.get("resetAt"))
                        for window in account.get("limitWindows") or []))

    try:
        accounts = (call or command)("pool", "account", "list")["accounts"]
        rows = [row for row in accounts if row.get("provider") == POOL[provider]]
        return any(map(usable, rows)) if rows else None
    except (RuntimeError, OSError, ValueError, KeyError, TypeError, AttributeError,
            subprocess.SubprocessError):
        return None  # missing or malformed pool data


def choose(entry, call=None, excluded=()):
    """Deterministic: the primary unless it is excluded or the pool reports its provider exhausted."""
    primary, fallback = candidates(entry)
    if primary["provider"] not in excluded and available(primary["provider"], call) is not False:
        return primary, "primary"
    require(fallback["provider"] not in excluded and available(fallback["provider"], call) is not False,
            "No provider available")
    return fallback, "fallback"


def failed_usage(error):
    """Keep each measured turn separate when only some have class counts."""
    if hasattr(error, "failed_usage"):
        return error.failed_usage
    tokens = getattr(error, "known_tokens", 0)
    if type(tokens) is not int or tokens <= 0:
        return []
    return [dict(tokens=tokens, token_classes=getattr(error, "known_classes", None))]


def combine_failures(error, attempts):
    usage = [turn for attempt in attempts for turn in failed_usage(attempt)]
    error.failed_usage = usage
    error.known_tokens = sum(turn["tokens"] for turn in usage)


class ProviderLimit(RuntimeError):
    def __init__(self, tokens, classes=None):
        super().__init__("Provider usage limit")
        self.tokens = tokens
        self.classes = classes
        self.known_tokens = tokens
        self.known_classes = classes


def live_routes():
    """Outside bb the headless Claude CLI runs every role on its pinned Claude setting."""
    chosen = {}
    for role, entry in routes().items():
        claude = [spec for spec in candidates(entry) if spec["provider"] == "claude-code"]
        require(claude, "Live mode needs a claude-code setting for every role")
        chosen[role] = claude[0]
    return chosen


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
           if not k.upper().startswith(("EB_", "GH_", "GITHUB_", "ANTHROPIC_", "OPENAI_", "OPENROUTER_"))}
    # Run the installed bb CLI with separate argv entries and pass prompt text via stdin.
    proc = subprocess.run([*prefix, *args, "--json"], input=prompt or "", capture_output=True,  # nosemgrep: python.lang.security.audit.dangerous-subprocess-use-tainted-env-args.dangerous-subprocess-use-tainted-env-args
                          text=True, encoding="utf8", timeout=timeout, env=env)
    require(proc.returncode == 0, f"bb {args[0]} {args[1]} failed")
    return json.loads(proc.stdout)


def check_catalog(policy, call=command):
    require(mode() == "bb", "Run in a bb project thread")
    catalogs = {}
    for role, entry in policy.items():
        for spec in candidates(entry) if "fallback" in entry else [entry]:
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


def usage(events):
    rows = [e["data"]["tokenUsage"]["total"]["totalTokens"] for e in events
            if e["type"] == "thread/tokenUsage/updated"]
    return rows[-1] if rows and type(rows[-1]) is int else 0


def usage_classes(events):
    rows = [e["data"]["tokenUsage"]["total"] for e in events if e["type"] == "thread/tokenUsage/updated"]
    return token_classes(rows[-1]) if rows else None


def limited(events):
    return any(e["type"] == "provider/error"
               and (e["data"].get("errorInfo") or {}).get("category") == "rate-limit" for e in events)


def claude_models(session, tree, prompt, answer):
    """Recover missing model evidence from the exact local Claude Code session."""
    require(re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", session),
            "Invalid Claude session")
    projects = Path.home() / ".claude" / "projects"
    files = list(projects.glob(f"*/{session}.jsonl"))
    require(len(files) == 1 and not files[0].is_symlink(), "Missing or ambiguous Claude evidence")
    models = set()
    calls = set()
    pending = set()
    started = False
    last = None
    with files[0].open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            if row["type"] not in ("user", "assistant"):
                continue
            require(row["sessionId"] == session and Path(row["cwd"]).resolve() == tree,
                    "Unrelated Claude session")
            message = row["message"]
            content = message["content"]
            if row["type"] == "user" and not started:
                require(content == prompt, "Unrelated Claude request")
                started = True
            elif row["type"] == "user":
                # Claude records tool outputs as user rows within the same turn.
                last = None
                require(isinstance(content, list) and content, "Unexpected Claude input")
                for part in content:
                    require(part["type"] == "tool_result" and part.get("tool_use_id") in pending,
                            "Unmatched Claude tool result")
                    pending.remove(part["tool_use_id"])
            else:
                require(started, "Missing Claude request")
                models.add(message["model"])
                for part in content:
                    if part["type"] == "tool_use":
                        key = part.get("id")
                        require(isinstance(key, str) and key and key not in calls, "Invalid Claude tool ID")
                        calls.add(key)
                        pending.add(key)
                last = "".join(part["text"] for part in content if part["type"] == "text")
    require(not pending and last == answer, "Incomplete or unrelated Claude answer")
    return models


def codex_models(session, tree, prompt, answer, effort):
    """Bind a local Codex rollout to the single completed dispatch."""
    require(re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", session),
            "Invalid Codex session")
    root = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "sessions"
    files = list(root.glob(f"*/*/*/rollout-*-{session}.jsonl"))
    require(len(files) == 1 and not files[0].is_symlink()
            and files[0].resolve().is_relative_to(root.resolve()), "Missing or ambiguous Codex evidence")
    turn = model = None
    meta = requested = answered = complete = False
    with files[0].open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            kind, data = row["type"], row["payload"]
            if kind == "session_meta":
                require(not meta and data["id"] == session and Path(data["cwd"]).resolve() == tree,
                        "Unrelated Codex session")
                meta = True
            elif kind == "event_msg" and data["type"] == "task_started":
                require(meta and not turn and data["turn_id"], "Unexpected Codex turn")
                turn = data["turn_id"]
            elif kind == "turn_context":
                require(turn and data["turn_id"] == turn and not model and data["model"]
                        and data["effort"] == effort and Path(data["cwd"]).resolve() == tree,
                        "Unrelated Codex context")
                model = data["model"]
            elif kind == "response_item" and data["type"] == "message":
                if data["role"] == "user":
                    require(not requested, "Unexpected Codex follow-up")
                    # bb can prepend project instructions before the dispatch.
                    if [part.get("text") for part in data["content"]] == [prompt]:
                        require(model, "Missing Codex context")
                        requested = True
                elif data["role"] == "assistant":
                    require(requested and not answered, "Unexpected Codex response")
                    if data.get("phase") == "final_answer":
                        require([part.get("text") for part in data["content"]] == [answer],
                                "Unrelated Codex response")
                        answered = True
            elif kind == "event_msg" and data["type"] == "task_complete":
                require(answered and not complete and data["turn_id"] == turn
                        and data["last_agent_message"] == answer, "Unrelated Codex completion")
                complete = True
    require(complete, "Incomplete Codex evidence")
    return {model}


def outcome(events, child, spec, stage, dispatch, route="primary", *, tree=None):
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
            and len(request["input"]) == 1
            and request["input"][0]["text"].startswith((dispatch + "\n", dispatch + "\r\n")),
            "Unrelated bb request")
    session = accepted[0]["providerThreadId"]
    require(session and all(d["providerThreadId"] == session for kind in
            ("turn/completed", "item/completed", "thread/tokenUsage/updated")
            for d in collect(kind)), "Mixed provider sessions")
    observed = {snap["model"] for row in collect("thread/contextWindowUsage/updated")
                if (snap := (row.get("contextWindowUsage") or {}).get("snapshot")) and snap.get("model")}
    usage = collect("thread/tokenUsage/updated")
    require(usage, "No bb usage")
    total = usage[-1]["tokenUsage"]["total"]
    tokens = total["totalTokens"]
    require(type(tokens) is int and tokens > 0, "Invalid bb usage")
    try:
        return dict(checked_answer(collect("item/completed"), spec, stage, observed, session, tree,
                                   request["input"][0]["text"], child, route, options, tokens),
                    token_classes=token_classes(total))
    except Exception as error:
        # The request and usage are bound even when its verdict cannot advance the graph.
        error.known_tokens = tokens
        error.known_classes = token_classes(total)
        raise


def checked_answer(items, spec, stage, observed, session, tree, prompt, child, route, options, tokens):
    messages = [d["item"]["text"] for d in items
                if d["item"]["type"] == "agentMessage"]
    require(messages, "Missing bb verdict")
    if not observed and spec["provider"] == "claude-code" and tree is not None:
        observed = claude_models(session, tree, prompt, messages[-1])
    if not observed and spec["provider"] == "codex" and tree is not None:
        observed = codex_models(session, tree, prompt, messages[-1], spec["reasoning"])
    require(observed == {spec["model"]}, "Missing or mismatched provider model")
    text = messages[-1]
    # bb may combine PM progress and the final answer into a single message.
    # Only strip prose before the first object. Parse the entire suffix.
    if stage == "pm":
        prefix, brace, rest = text.partition("{")
        if (brace and prefix.lstrip()[:1].isalpha() and prefix.rstrip(" \t").endswith("\n")
                and not any(marker in prefix for marker in ("[", "]", "}", "```"))):
            text = brace + rest
    result = json.loads(text)
    require(isinstance(result, dict) and set(result) == {"verdict", "summary"}
            and result["verdict"] in ALLOWED_VERDICTS[stage], "Invalid role verdict")
    summary = result["summary"]
    if stage == "qa" and isinstance(summary, list):
        summary = json.dumps(summary, ensure_ascii=False)
    require(isinstance(summary, str) and summary.strip(), "Invalid summary")
    if stage == "incident":
        require(summary in INCIDENT_CAUSES, "Invalid classification")
    if stage == "qa" and result["verdict"] == "pass":
        require(_valid_qa_pass(summary), "Missing QA evidence")
    return dict(verdict=result["verdict"], summary=summary, tokens=tokens,
                provider_model=spec["model"],
                execution=dict(provider=spec["provider"], model=options["model"],
                               reasoning=options["reasoningLevel"], thread=child, route=route))


class BbAgent:
    caps_spend = False  # a bb thread has no per-call spend cap

    def __init__(self, worktree, *, command=command, rate=None, excluded=None):
        self.tree = Path(worktree).resolve()
        self.call = command
        self.policy = routes()
        self.rate = planning_rate() if rate is None else rate
        self.excluded = excluded_providers() if excluded is None else excluded
        self.seen = set()

    def at(self, worktree):
        """The same dispatcher bound to a task copy. Thread ids stay unique across copies."""
        clone = copy.copy(self)
        clone.tree = Path(worktree).resolve()
        return clone

    def __call__(self, stage, context, remaining_usd, remaining_tokens, timeout):
        require(remaining_tokens > 0 and remaining_usd > 0, "No allowance")
        require(set(self.rate) == set(RATE_ENV) and all(
            math.isfinite(v) and v > 0 for v in self.rate.values()), "Missing bb planning rate")
        deadline = time.monotonic() + timeout
        spec, route = choose(self.policy[stage], self.call, self.excluded)
        spent, spent_usd, spent_classes = 0, 0.0, dict.fromkeys(RATE_ENV, 0)
        try:
            result = self.dispatch(stage, spec, route, context, deadline)
        except ProviderLimit as limit:
            # One deterministic switch: the primary hit its limit during the turn.
            spent = limit.tokens
            spent_usd = price(spent, limit.classes, self.rate)
            spent_classes = limit.classes if spent else spent_classes
            if route != "primary" or spent >= remaining_tokens or spent_usd >= remaining_usd:
                raise  # the limit carries its measured tokens to the graph
            spec = candidates(self.policy[stage])[1]
            try:
                require(spec["provider"] not in self.excluded
                        and available(spec["provider"], self.call) is not False, "No provider available")
                result = self.dispatch(stage, spec, "fallback", context, deadline)
            except Exception as error:
                # The graph adds these measured tokens; the rest of the attempt stays unknown.
                combine_failures(error, [limit, error])
                raise
        # bb reports token usage but no invoice. Reserve a configurable amount per token class.
        cost = spent_usd + price(result["tokens"], result["token_classes"], self.rate)
        result.update(tokens=result["tokens"] + spent, cost_usd=cost, estimated=True,
                      token_classes=add_classes(spent_classes, result["token_classes"]))
        return result

    def view(self, child, project):
        view = self.call("thread", "show", child)
        thread = view["thread"]
        require(thread["id"] == child and thread["projectId"] == project
                and thread["parentThreadId"] == os.environ["BB_THREAD_ID"], "Unrelated thread")
        return view

    def register_checkout(self, project, host, deadline):
        """Register the existing Git worktree once, then poll only its returned ID."""
        def remaining():
            left = deadline - time.monotonic()
            require(left > 0, "Checkout registration timed out")
            return min(left, 30)

        row = self.call("environment", "create", "--project", project, "--machine", host,
                        "--provider", "project-checkout", "--inputs", json.dumps({"path": str(self.tree)}),
                        timeout=remaining())
        environment = row["id"]
        require(re.fullmatch(r"env_[a-zA-Z0-9_-]+", environment), "Invalid bb environment")
        while True:
            require(row["id"] == environment and row["projectId"] == project and row["hostId"] == host
                    and row["environmentProviderId"] == "project-checkout", "Unexpected bb checkout")
            if row["status"] == "ready":
                require(row.get("path") and Path(row["path"]).resolve() == self.tree,
                        "Unexpected registered checkout path")
                return environment
            require(row["status"] in ("creating", "provisioning"), "Checkout registration failed")
            time.sleep(min(0.5, remaining()))
            row = self.call("environment", "show", environment, timeout=remaining())

    def environment_id(self, project, deadline=None):
        """Resolve an exact environment. Only a dispatch with a deadline may register one."""
        rows = []
        while True:
            page = self.call("environment", "list", "--project", project,
                             "--limit", "200", "--offset", str(len(rows)))
            require(isinstance(page, list), "Invalid bb environment list")
            rows.extend(page)
            if len(page) < 200:
                break
            require(len({r["id"] for r in rows}) == len(rows), "Repeated bb environments")
        local = [r for r in rows if r["projectId"] == project]
        current = [r for r in local if r["id"] == os.environ["BB_ENVIRONMENT_ID"]]
        require(len(current) == 1 and current[0]["hostId"], "Unknown bb host")
        matches = [r for r in local if r["hostId"] == current[0]["hostId"]
                   and r.get("path") and Path(r["path"]).resolve() == self.tree]
        if not matches:
            if deadline is None:
                return None
            return self.register_checkout(project, current[0]["hostId"], deadline)
        require(len(matches) == 1 and matches[0]["status"] == "ready",
                "Ambiguous or unavailable bb checkout")
        environment = matches[0]["id"]
        require(re.fullmatch(r"env_[a-zA-Z0-9_-]+", environment), "Invalid bb environment")
        return environment

    def verify(self, view, spec, final, environment=None):
        thread = view["thread"]
        require(environment is None or thread["environmentId"] == environment,
                "Incorrect bb environment")
        require(thread["providerId"] == spec["provider"]
                and Path(view["environment"]["path"]).resolve() == self.tree,
                "Incorrect bb provider or checkout")
        verify_options(view["executionOptions"], spec)
        if final:
            require(thread["status"] == "idle" and not thread.get("failedTurn"),
                    "bb child did not finish")

    def wait(self, child, deadline, *flags):
        left = int(deadline - time.monotonic())
        require(left > 0, "Role timeout")
        done = self.call("thread", "wait", child, *flags, "--timeout", f"{left}s", timeout=left + 5)
        require(done.get("matched") and done.get("threadId") == child, "Role did not finish")

    def dispatch(self, stage, spec, route, context, deadline):
        check_catalog({stage: spec}, self.call)
        dispatch = "Dispatch " + secrets.token_hex(16)
        prompt = "\n".join([
            dispatch,
            "Managed earsburning role. Do not delegate or change Git, GitHub or external state.",
            "Use only project files. No shell. Do not introduce yourself or send progress.",
            ROLE_PROMPTS[stage], _COMMON_RULES, build_prompt(stage, context),
            'Your complete final reply must be a JSON object with only "verdict" and "summary".',
            "Encode Markdown as a JSON string. No fences. QA may use a JSON array for its summary.",
        ])
        project = os.environ["BB_PROJECT_ID"]
        environment = self.environment_id(project, deadline)
        left = int(deadline - time.monotonic())
        require(left > 0, "Role timeout")
        launch = self.call("thread", "spawn", "--project", project, "--environment", environment,
                           "--parent-self", "--parent-notifications", "off",
                           "--provider", spec["provider"], "--model", spec["model"],
                           "--reasoning-level", spec["reasoning"], "--service-tier", "default",
                           "--permission-mode", "accept-edits", "--title", f"earsburning {stage}",
                           "--prompt-file", "-", prompt=prompt, timeout=min(left, 45))
        child = launch["id"]
        require(re.fullmatch(r"thr_[a-zA-Z0-9_-]+", child) and child not in self.seen
                and child != os.environ["BB_THREAD_ID"], "Expected a fresh thread")
        self.seen.add(child)
        owned = False
        try:
            view = self.view(child, project)
            owned = True
            self.verify(view, spec, final=False, environment=environment)
            def check_limit():
                events = self.call("thread", "log", child, "--all")
                if limited(events):
                    raise ProviderLimit(usage(events), usage_classes(events))

            try:
                self.wait(child, deadline, "--status", "idle")
            except RuntimeError:
                # A failed turn usually leaves the thread in error, so the idle wait fails.
                check_limit()
                raise
            view = self.view(child, project)
            if view["thread"].get("failedTurn") or view["thread"]["status"] != "idle":
                check_limit()  # an idle thread can still carry a failed turn
            self.verify(view, spec, final=True, environment=environment)
            events = self.call("thread", "log", child, "--all")
            return outcome(events, child, spec, stage, dispatch, route, tree=self.tree)
        except BaseException:
            if owned:
                try:
                    self.call("thread", "stop", child)
                except Exception:  # keep the original error; it decides fallback or escalation
                    pass
            raise
