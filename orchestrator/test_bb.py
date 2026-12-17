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
        self.child = "thr_test"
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
        if args[:2] == ("provider", "models"):
            return [dict(id="claude-opus-5-5",
                         supportedReasoningEfforts=[dict(reasoningEffort="medium")])]
        if args[:2] == ("thread", "spawn"):
            if self.events[0][0] == "client/turn/requested":
                self.events[0][1]["input"] = [{"text": kwargs["prompt"]}]
            return {"id": self.child}
        if args[:2] == ("thread", "show"):
            return self.show
        if args[:2] == ("thread", "wait"):
            return {"matched": True, "threadId": self.child}
        if args[:2] == ("thread", "log"):
            return [dict(threadId=self.child, type=t, data=dict(providerThreadId="p", **d))
                    for t, d in self.events]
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
                        execution=dict(bb.routes()["intake"], thread="thr_intake"))
        state = run(ledger, fixture, intake, fixture.checks, "bb", max_steps=1)
        self.assertEqual(state["stage"], "pm")
        self.assertTrue(state.get("estimated"))
        self.assertEqual(ledger.history()[0]["execution"]["thread"], "thr_intake")

    def test_missing_context_never_auto_selects_bb(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(bb.mode(), "live")

    def test_roles(self):
        self.assertEqual(set(bb.routes()), {"intake", "pm", "eng_review", "dev", "qa", "incident"})
        self.assertNotEqual(bb.routes()["dev"]["model"], bb.routes()["qa"]["model"])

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

    def test_live_mode_refuses_non_claude_roles(self):
        policy = bb.routes()
        policy["qa"] = dict(policy["qa"], provider="codex")
        with patch.object(bb, "routes", return_value=policy), self.assertRaises(RuntimeError):
            bb.live_routes()
