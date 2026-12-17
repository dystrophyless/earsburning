"""bb protocol fixtures contain no connection settings, host IDs or real prompts."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from . import bb


class Host:
    def __init__(self, tree):
        self.tree = tree
        self.calls = []
        self.environments = [dict(id="env_test", projectId="proj_test", hostId="host_local",
                                  path=str(tree), status="ready")]
        self.child = "thr_test"
        self.children = []
        self.follow = False  # mirror the spawn arguments, for fallback scenarios
        self.limited = set()  # children whose turn hits a provider usage limit
        self.idle_on_failure = False  # a failed turn ends idle with failedTurn set
        self.pool = {"accounts": [dict(provider="claude", enabled=True, status="ready", limitWindows=[]),
                                  dict(provider="codex", enabled=True, status="ready", limitWindows=[])]}
        self.catalog = {"claude-code": [dict(id="claude-opus-5-5",
                                             supportedReasoningEfforts=[dict(reasoningEffort="medium")])]}
        self.options = dict(model="claude-opus-5-5", reasoningLevel="medium",
                            serviceTier="default", permissionMode="accept-edits")
        self.show = dict(thread=dict(id=self.child, projectId="proj_test", providerId="claude-code",
                                     parentThreadId="thr_parent", status="idle", environmentId="env_test"),
                         environment=dict(path=str(tree)), executionOptions=self.options.copy())
        answer = json.dumps({"verdict": "pass", "summary": "approved"})
        self.events = [
            ("client/turn/requested", {"execution": self.options, "requestId": "q", "input": []}),
            ("turn/input/accepted", {"clientRequestId": "q"}),
            ("item/completed", {"item": {"type": "agentMessage", "text": answer}}),
            ("thread/contextWindowUsage/updated",
             {"contextWindowUsage": {"snapshot": {"model": "claude-opus-5-5"}}}),
            ("thread/tokenUsage/updated", {"tokenUsage": {"total": {"totalTokens": 24}}}),
            ("turn/completed", {"status": "completed"}),
        ]

    def __call__(self, *args, **kwargs):
        self.calls.append(args)
        if args[:2] == ("environment", "list"):
            return self.environments
        if args[:2] == ("environment", "create"):
            self.created = dict(id="env_test", projectId="proj_test", hostId="host_local",
                                path=str(self.tree), status="ready", environmentProviderId="project-checkout")
            return dict(self.created, path=None, status="creating")
        if args[:2] == ("environment", "show"):
            return self.created
        if args[:2] == ("provider", "models"):
            return self.catalog.get(args[2], [])
        if args[:3] == ("pool", "account", "list"):
            if isinstance(self.pool, Exception):
                raise self.pool
            return self.pool
        if args[:2] == ("thread", "spawn"):
            if self.children:
                self.child = f"thr_test{len(self.children)}"
            self.children.append(self.child)
            self.show["thread"]["id"] = self.child
            if self.follow:
                flag = {name: args[args.index(name) + 1]
                        for name in ("--provider", "--model", "--reasoning-level")}
                self.options.update(model=flag["--model"], reasoningLevel=flag["--reasoning-level"])
                self.show["thread"]["providerId"] = flag["--provider"]
                self.show["executionOptions"] = self.options.copy()
                for kind, data in self.events:
                    if kind == "thread/contextWindowUsage/updated":
                        data["contextWindowUsage"]["snapshot"]["model"] = flag["--model"]
            if self.events[0][0] == "client/turn/requested":
                self.events[0][1]["input"] = [{"text": kwargs["prompt"]}]
            return {"id": self.child}
        if args[:2] == ("thread", "show"):
            if self.child in self.limited and self.idle_on_failure:
                return dict(self.show, thread=dict(self.show["thread"], failedTurn={"id": "t"}))
            return self.show
        if args[:2] == ("thread", "wait"):
            if self.child in self.limited and not self.idle_on_failure:
                raise RuntimeError("bb thread wait failed")
            return {"matched": True, "threadId": self.child}
        if args[:2] == ("thread", "log"):
            events = list(self.events)
            if self.child in self.limited:
                events = [("thread/tokenUsage/updated", {"tokenUsage": {"total": {"totalTokens": 7}}}),
                          ("provider/error", {"errorInfo": {"category": "rate-limit"}}),
                          ("turn/completed", {"status": "failed"})]
            return [dict(threadId=self.child, type=t, data=dict(providerThreadId="p", **d))
                    for t, d in events]
        if args[:2] == ("thread", "stop"):
            return {}
        raise AssertionError(args)


class BBTests(unittest.TestCase):
    def setUp(self):
        self.tree = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.host = Host(self.tree)
        self.enterContext(patch.dict(os.environ, BB_PROJECT_ID="proj_test", BB_THREAD_ID="thr_parent",
                                      BB_ENVIRONMENT_ID="env_test", EB_BB_USD_PER_MTOK="20"))
        self.agent = bb.BbAgent(self.tree, command=self.host)

    def invoke(self):
        return self.agent("pm", {"issue": {"number": 37, "title": "private demo"}}, 5, 100, 30)

    def test_bb_chooses_explicit_pm_and_never_passes_text_on_command_line(self):
        result = self.invoke()
        self.assertEqual(result["tokens"], 24)
        self.assertEqual(result["verdict"], "pass")
        self.assertEqual(result["execution"]["model"], "claude-opus-5-5")
        spawn = next(args for args in self.host.calls if args[1] == "spawn")
        for name, value in [("--provider", "claude-code"), ("--model", "claude-opus-5-5"),
                            ("--reasoning-level", "medium"), ("--service-tier", "default"),
                            ("--permission-mode", "accept-edits")]:
            self.assertEqual(spawn[spawn.index(name) + 1], value)
        self.assertNotIn("private demo", str(self.host.calls))

    def test_registered_worktree_uses_id_even_from_another_checkout(self):
        self.host.environments.append(dict(self.host.environments[0], id="env_parent",
                                           path=str(self.tree.parent)))
        with patch.dict(os.environ, BB_ENVIRONMENT_ID="env_parent"):
            self.invoke()
        spawn = next(args for args in self.host.calls if args[1] == "spawn")
        self.assertEqual(spawn[spawn.index("--environment") + 1], "env_test")

    def test_unregistered_worktree_is_registered_before_dispatch(self):
        self.host.environments[0]["path"] = str(self.tree.parent)
        self.host.environments.append(dict(self.host.environments[0], id="env_remote",
                                           hostId="host_other", path=str(self.tree)))
        self.invoke()
        create, = [args for args in self.host.calls if args[:2] == ("environment", "create")]
        self.assertEqual(create[create.index("--machine") + 1], "host_local")
        self.assertEqual(create[create.index("--provider") + 1], "project-checkout")
        self.assertEqual(json.loads(create[create.index("--inputs") + 1]), {"path": str(self.tree)})
        spawn = next(args for args in self.host.calls if args[1] == "spawn")
        self.assertEqual(spawn[spawn.index("--environment") + 1], "env_test")

    def test_registration_drift_stops_before_prompt(self):
        self.host.environments[0]["path"] = str(self.tree.parent)
        for field, value in (("status", "error"), ("hostId", "other"), ("projectId", "other"),
                             ("path", str(self.tree.parent)), ("id", "env_other"),
                             ("environmentProviderId", "git-worktree")):
            def drift(*args, **kwargs):
                row = self.host(*args, **kwargs)
                if args[:2] == ("environment", "show"):
                    return dict(row, **{field: value})
                return row

            self.agent.call = drift
            with self.subTest(field=field), self.assertRaises(RuntimeError):
                self.invoke()
        self.assertFalse(self.host.children)

    def test_ambiguous_checkout_stops_before_spawn(self):
        self.host.environments.append(dict(self.host.environments[0], id="env_duplicate"))
        with self.assertRaises(RuntimeError):
            self.invoke()
        self.assertFalse(self.host.children)

    def test_child_environment_must_match_registered_id(self):
        self.host.show["thread"]["environmentId"] = "env_other"
        with self.assertRaisesRegex(RuntimeError, "Incorrect bb environment"):
            self.invoke()

    def test_claude_tool_results_are_not_new_requests(self):
        session = "12345678-1234-1234-1234-123456789abc"
        folder = self.tree / ".claude" / "projects" / "test"
        folder.mkdir(parents=True)
        path = folder / (session + ".jsonl")

        def row(role, content):
            return dict(type=role, sessionId=session, cwd=str(self.tree),
                        message=dict(content=content, model="test"))

        prompt = row("user", "request")
        call = row("assistant", [dict(type="tool_use", id="a", name="Read")])
        result = row("user", [dict(type="tool_result", tool_use_id="a", content="file")])
        answer = row("assistant", [dict(type="text", text="done")])

        def check(*middle):
            path.write_text("\n".join(map(json.dumps, (prompt, *middle, answer))), encoding="utf8")
            with patch.object(Path, "home", return_value=self.tree):
                return bb.claude_models(session, self.tree, "request", "done")

        self.assertEqual(check(call, result), {"test"})
        for invalid in [(result,), (call,), (call, result, result), (call, prompt),
                        (call, result, call, result),
                        (call, row("user", [dict(type="tool_result", tool_use_id="other")])),
                        (call, row("user", result["message"]["content"] + [dict(type="text", text="extra")]))]:
            with self.subTest(invalid=invalid), self.assertRaises(RuntimeError):
                check(*invalid)

    def test_windows_claude_evidence_without_snapshot(self):
        session = "12345678-1234-1234-1234-123456789abc"
        prompt = "Dispatch abc\r\nprivate demo"
        events = self.host("thread", "log", "thr_test")
        for event in events:
            event["data"]["providerThreadId"] = session
        events[0]["data"]["input"] = [{"text": prompt}]
        events[3]["data"]["contextWindowUsage"] = {"estimated": True}
        answer = events[2]["data"]["item"]["text"]
        spec = bb.candidates(bb.routes()["pm"])[0]
        folder = self.tree / ".claude" / "projects" / "test"
        folder.mkdir(parents=True)
        path = folder / (session + ".jsonl")

        def replay():
            with patch.object(Path, "home", return_value=self.tree):
                return bb.outcome(events, "thr_test", spec, "pm", "Dispatch abc", tree=self.tree)

        with self.assertRaises(RuntimeError):
            replay()
        for field in ("prompt", "answer", "session", "tree", "model", None):
            with self.subTest(field=field):
                base = dict(sessionId="wrong" if field == "session" else session,
                            cwd=str(self.tree.parent if field == "tree" else self.tree))
                user = dict(base, type="user", message=dict(content="old" if field == "prompt" else prompt))
                text = dict(type="text", text="old" if field == "answer" else answer)
                model = "other" if field == "model" else spec["model"]
                reply = dict(base, type="assistant", message=dict(model=model, content=[text]))
                path.write_text(json.dumps(user) + "\n" + json.dumps(reply), encoding="utf-8")
                if field:
                    with self.assertRaises(RuntimeError):
                        replay()
                else:
                    self.assertEqual(replay()["verdict"], "pass")

    def test_policy_drift_before_dispatch(self):
        path = self.tree / "roles.json"
        for role in bb.routes():
            for field, value in (("model", "alt-model"), ("reasoning", "other")):
                policy = bb.routes()
                if field == "reasoning":
                    value = "medium" if policy[role][field] != "medium" else "high"
                policy[role][field] = value
                path.write_text(json.dumps(policy))
                with self.subTest(role=role, field=field), patch.object(bb, "POLICY", path):
                    with self.assertRaises(RuntimeError):
                        bb.routes()

    def test_stale_dispatch(self):
        def stale(*args, **kwargs):
            if args[1] == "spawn":
                kwargs["prompt"] = "unrelated old job"
            return self.host(*args, **kwargs)
        self.agent.call = stale
        with self.assertRaises(RuntimeError):
            self.invoke()

    def test_mismatched_request(self):
        self.host.events[1][1]["clientRequestId"] = "old"
        with self.assertRaises(RuntimeError):
            self.invoke()

    def test_mismatched_provider_model(self):
        self.host.events.append(("thread/contextWindowUsage/updated",
                                 {"contextWindowUsage": {"snapshot": {"model": "other-model"}}}))
        with self.assertRaises(RuntimeError):
            self.invoke()

    def test_mismatch_stops_owned_thread(self):
        self.host.show["executionOptions"]["reasoningLevel"] = "low"
        with self.assertRaises(RuntimeError):
            self.invoke()
        self.assertIn(("thread", "stop"), [args[:2] for args in self.host.calls])

    def test_drift_in_turn_even_if_settings_match(self):
        self.host.options["model"] = "wrong"
        with self.assertRaises(RuntimeError):
            self.invoke()

    def test_invalid_evidence_fails_closed(self):
        for i in range(len(self.host.events)):
            with self.subTest(i=i), self.assertRaises(RuntimeError):
                fake = Host(self.tree)
                del fake.events[i]
                bb.BbAgent(self.tree, command=fake)("pm", {}, 1, 100, 30)

    def test_never_stops_another_parents_thread(self):
        self.host.show["thread"]["parentThreadId"] = "thr_other"
        with self.assertRaises(RuntimeError):
            self.invoke()
        self.assertNotIn(("thread", "stop"), [args[:2] for args in self.host.calls])

    def test_foreign_checkout_rejected(self):
        self.host.show["environment"]["path"] = str(self.tree.parent)
        with self.assertRaises(RuntimeError):
            self.invoke()

    def test_extra_turn_rejected(self):
        self.host.events *= 2
        with self.assertRaises(RuntimeError):
            self.invoke()

    def test_different_model_unavailable_never_spawns(self):
        with self.assertRaises(RuntimeError):
            self.agent("dev", {}, 1, 100, 30)
        self.assertFalse(any(c[1] == "spawn" for c in self.host.calls))

    def test_partial_bb_context_cannot_use_personal_defaults(self):
        del os.environ["BB_PROJECT_ID"]
        with self.assertRaises(RuntimeError):
            bb.mode()

    def test_real_graph_never_accepts_unattributed_bb_work(self):
        from .graph import Budget, Journal, run
        from .proof import Fixture
        fixture = Fixture(self.tree)
        fixture.path.write_text("unchanged")
        ledger = Journal(self.tree / "test.db")
        self.addCleanup(ledger.close)
        ledger.start(fixture.read_issue(), Budget(100, 5), "bb")
        state = run(ledger, fixture, fixture, fixture.checks, "bb", max_steps=1)
        self.assertEqual(state["stage"], "escalate")

    def test_trace_persists_routing_and_marks_estimate(self):
        from .graph import Budget, Journal, run
        from .proof import Fixture
        fixture = Fixture(self.tree)
        fixture.path.write_text("unchanged")
        ledger = Journal(self.tree / "test.db")
        self.addCleanup(ledger.close)
        ledger.start(fixture.read_issue(), Budget(100, 5), "bb")
        def intake(*args):
            return dict(verdict="pass", summary="ok", estimated=True, tokens=10, cost_usd=0.01,
                        execution=dict(bb.candidates(bb.routes()["intake"])[0], thread="thr_intake",
                                       route="primary"))
        state = run(ledger, fixture, intake, fixture.checks, "bb", max_steps=1)
        self.assertEqual(state["stage"], "pm")
        self.assertTrue(state.get("estimated"))
        self.assertEqual(ledger.history()[0]["execution"]["thread"], "thr_intake")

    def test_missing_context_never_auto_selects_bb(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(bb.mode(), "live")

    def test_roles(self):
        self.assertEqual(set(bb.routes()), {"intake", "pm", "consistency_review", "dev", "qa", "incident"})
        self.assertNotEqual(bb.routes()["dev"]["model"], bb.routes()["qa"]["model"])

    def test_requested_primary_roles(self):
        policy = bb.routes()
        for role, model, effort in (
            ("pm", "claude-opus-5-5", "medium"),
            ("consistency_review", "gpt-6.3-astra", "medium"),
            ("dev", "gpt-6.2-sol", "high"),
            ("qa", "gpt-6.3-astra", "medium"),
        ):
            self.assertEqual((policy[role]["model"], policy[role]["reasoning"]), (model, effort))

    def test_live_mode_uses_pinned_role_models(self):
        from .backend import ClaudeCli
        roles = bb.live_routes()
        cli = ClaudeCli(self.tree, roles=roles)
        for stage in ("dev", "qa"):
            argv = cli.build_argv(stage, 1.0)
            self.assertEqual(argv[argv.index("--model") + 1], roles[stage]["model"])
            self.assertEqual(argv[argv.index("--effort") + 1], roles[stage]["reasoning"])
        dev, qa = (cli.build_argv(s, 1.0) for s in ("dev", "qa"))
        self.assertNotEqual(dev[dev.index("--model") + 1], qa[qa.index("--model") + 1])

    def test_live_mode_refuses_roles_without_claude(self):
        policy = bb.routes()
        policy["qa"] = dict(policy["qa"], provider="codex", fallback=dict(policy["qa"]["fallback"], provider="codex"))
        with patch.object(bb, "routes", return_value=policy), self.assertRaises(RuntimeError):
            bb.live_routes()


FUTURE, PAST = 4_000_000_000_000, 1


def exhausted(provider, reset=FUTURE):
    return dict(provider=provider, enabled=True, status="exhausted",
                limitWindows=[dict(status="rejected", resetAt=reset)])


class FallbackTests(unittest.TestCase):
    def setUp(self):
        BBTests.setUp(self)
        self.host.follow = True
        roles = bb.routes()
        for entry in roles.values():
            for spec in bb.candidates(entry):
                self.host.catalog.setdefault(spec["provider"], []).append(
                    dict(id=spec["model"], supportedReasoningEfforts=[dict(reasoningEffort=spec["reasoning"])]))
        self.qa = bb.candidates(roles["qa"])
        self.primary_pool = bb.POOL[self.qa[0]["provider"]]
        # A QA pass needs criterion evidence; routing is the subject here.
        for kind, data in self.host.events:
            if kind == "item/completed":
                data["item"]["text"] = json.dumps({"verdict": "fail", "summary": "returned to dev"})

    def block(self, reset=FUTURE):
        self.host.pool["accounts"] = [exhausted(row["provider"], reset)
                                      if row["provider"] == self.primary_pool else row
                                      for row in self.host.pool["accounts"]]

    def spawned(self):
        return [{name: c[c.index(name) + 1] for name in ("--provider", "--model", "--reasoning-level")}
                for c in self.host.calls if c[1:2] == ("spawn",)]

    def run_qa(self):
        return self.agent("qa", {}, 1, 100, 30)

    def test_exhausted_primary_uses_declared_fallback(self):
        self.block()
        result = self.run_qa()
        (spawn,) = self.spawned()
        self.assertEqual((spawn["--provider"], spawn["--model"], spawn["--reasoning-level"]),
                         (self.qa[1]["provider"], self.qa[1]["model"], self.qa[1]["reasoning"]))
        self.assertEqual(result["execution"], dict(self.qa[1], thread=self.host.child, route="fallback"))

    def test_both_exhausted_never_spawns(self):
        self.host.pool["accounts"] = [exhausted("claude"), exhausted("codex")]
        with self.assertRaises(RuntimeError):
            self.run_qa()
        self.assertEqual(self.spawned(), [])

    def test_unknown_pool_keeps_primary(self):
        self.host.pool = RuntimeError("no pool")
        self.assertEqual(self.run_qa()["execution"]["route"], "primary")

    def test_window_after_reset_counts_as_available(self):
        self.block(reset=PAST)
        self.assertEqual(self.run_qa()["execution"]["model"], self.qa[0]["model"])

    def test_disabled_accounts_do_not_count(self):
        self.host.pool["accounts"] = [dict(row, enabled=False, status="disabled")
                                      if row["provider"] == self.primary_pool else row
                                      for row in self.host.pool["accounts"]]
        self.assertEqual(self.run_qa()["execution"]["route"], "fallback")

    def test_limit_during_turn_switches_once_and_counts_tokens(self):
        self.host.limited.add("thr_test")
        result = self.run_qa()
        self.assertEqual([s["--provider"] for s in self.spawned()],
                         [self.qa[0]["provider"], self.qa[1]["provider"]])
        self.assertEqual(result["execution"]["route"], "fallback")
        self.assertEqual(result["tokens"], 7 + 24)
        self.assertIn(("thread", "stop", "thr_test"), self.host.calls)

    def test_fallback_limit_stops_without_looping(self):
        self.block()
        self.host.limited.add("thr_test")
        with self.assertRaises(RuntimeError):
            self.run_qa()
        self.assertEqual(len(self.spawned()), 1)

    def test_limit_on_both_turns_keeps_measured_tokens(self):
        self.host.limited.update({"thr_test", "thr_test1"})
        with self.assertRaises(RuntimeError) as caught:
            self.run_qa()
        self.assertEqual(len(self.spawned()), 2)
        self.assertEqual(caught.exception.known_tokens, 7 + 7)

    def test_idle_thread_with_failed_turn_still_switches(self):
        self.host.idle_on_failure = True
        self.host.limited.add("thr_test")
        result = self.run_qa()
        self.assertEqual((result["execution"]["route"], result["tokens"]), ("fallback", 7 + 24))

    def test_limits_that_stop_the_run_keep_measured_tokens(self):
        for case in ("fallback_route", "over_budget"):
            with self.subTest(case):
                self.setUp()
                self.host.limited.add("thr_test")
                if case == "fallback_route":
                    self.block()
                    call = self.run_qa
                else:
                    call = lambda: self.agent("qa", {}, 1, 5, 30)  # noqa: E731
                with self.assertRaises(RuntimeError) as caught:
                    call()
                self.assertEqual(caught.exception.known_tokens, 7)
                self.assertEqual(len(self.spawned()), 1)

    def test_malformed_or_blocked_pool(self):
        for accounts in (None, [None], [dict(provider="claude", enabled=True, limitWindows=[None])]):
            with self.subTest(accounts=accounts):
                self.host.pool = {"accounts": accounts}
                self.assertIsNone(bb.available("claude-code", self.host))
        for blocked in (dict(error="auth"), dict(heldUntil=FUTURE)):
            with self.subTest(blocked=blocked):
                self.host.pool = {"accounts": [dict(provider="claude", enabled=True, status="ready",
                                                    limitWindows=[], **blocked)]}
                self.assertFalse(bb.available("claude-code", self.host))

    def test_failed_stop_keeps_the_switch(self):
        self.host.limited.add("thr_test")
        host = self.host

        def stop_fails(*args, **kwargs):
            if args[:2] == ("thread", "stop"):
                raise RuntimeError("stop failed")
            return host(*args, **kwargs)
        self.agent.call = stop_fails
        self.assertEqual(self.run_qa()["execution"]["route"], "fallback")

    def test_graph_adds_known_tokens_from_failed_stage(self):
        from .graph import Budget, Journal, run
        from .proof import Fixture
        fixture = Fixture(self.tree)
        fixture.path.write_text("unchanged")
        ledger = Journal(self.tree / "known.db")
        self.addCleanup(ledger.close)
        ledger.start(fixture.read_issue(), Budget(100, 5), "bb")

        def agent(*args):
            error = RuntimeError("fallback failed")
            error.known_tokens = 14
            raise error
        state = run(ledger, fixture, agent, fixture.checks, "bb", max_steps=1)
        self.assertEqual((state["stage"], state["tokens"]), ("escalate", 14))
        self.assertTrue(ledger.history()[0]["usage_unknown"])

    def test_policy_requires_cross_provider_fallback_and_separate_dev_qa(self):
        path = self.tree / "roles.json"
        for change in ("same_provider", "shared_model", "plan_reviewer_shares_model", "missing"):
            policy = bb.routes()
            if change == "same_provider":
                policy["pm"]["fallback"]["provider"] = policy["pm"]["provider"]
            elif change == "shared_model":
                policy["dev"]["fallback"]["model"] = policy["qa"]["fallback"]["model"]
            elif change == "plan_reviewer_shares_model":
                policy["pm"]["fallback"]["model"] = policy["consistency_review"]["model"]
            else:
                del policy["intake"]["fallback"]
            path.write_text(json.dumps(policy))
            with self.subTest(change), patch.object(bb, "POLICY", path), \
                    patch.object(bb, "POLICY_SHA256", bb.hashlib.sha256(
                        json.dumps(policy, sort_keys=True).encode()).hexdigest()):
                with self.assertRaises(RuntimeError):
                    bb.routes()

    def test_graph_accepts_only_pinned_routes(self):
        from .graph import Budget, Journal, run
        from .proof import Fixture
        intake = bb.candidates(bb.routes()["intake"])
        for spec, route, stage in ((intake[1], "fallback", "pm"), (intake[0], "fallback", "escalate"),
                                   (intake[1], "other", "escalate")):
            with self.subTest(route=route, model=spec["model"]):
                fixture = Fixture(self.tree)
                fixture.path.write_text("unchanged")
                ledger = Journal(self.tree / f"{route}-{spec['model']}.db")
                self.addCleanup(ledger.close)
                ledger.start(fixture.read_issue(), Budget(100, 5), "bb")
                def agent(*args, spec=spec, route=route):
                    return dict(verdict="pass", summary="ok", estimated=True, tokens=10, cost_usd=0.01,
                                execution=dict(spec, thread="thr_intake", route=route))
                state = run(ledger, fixture, agent, fixture.checks, "bb", max_steps=1)
                self.assertEqual(state["stage"], stage)
