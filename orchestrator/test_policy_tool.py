"""Tests for the standalone orchestrator.policy module."""
import ast
import copy
import hashlib
import io
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from orchestrator import policy

REMOVED_MODULES = frozenset({
    "backend", "bb", "delivery", "graph", "phone", "preflight",
    "project_map", "proof", "reasons", "recovery", "sdd", "tasks",
})


def load_raw_policy():
    return json.loads(policy.POLICY.read_text(encoding="utf8"))


def make_policy_file(directory: Path, roles: dict, repin: bool = True):
    path = directory / "roles.json"
    path.write_text(json.dumps(roles, indent=2), encoding="utf8")
    digest = hashlib.sha256(json.dumps(roles, sort_keys=True).encode()).hexdigest() if repin else "0" * 64
    return path, digest


class PolicyToolTests(unittest.TestCase):
    def run_mutated(self, mutate, *, repin=True):
        roles = copy.deepcopy(load_raw_policy())
        mutate(roles)
        directory = Path(self.enterContext(TemporaryDirectory()))
        path, digest = make_policy_file(directory, roles, repin=repin)
        out, err = io.StringIO(), io.StringIO()
        with (
            patch.object(policy, "POLICY", path),
            patch.object(policy, "POLICY_SHA256", digest),
            patch("sys.stdout", out),
            patch("sys.stderr", err),
        ):
            code = policy.cli_roles()
        return code, out.getvalue(), err.getvalue()

    def test_current_policy_passes_and_table_matches_roles_json(self):
        raw = load_raw_policy()
        self.assertEqual(set(raw), policy.ROLES)
        out, err = io.StringIO(), io.StringIO()
        with patch("sys.stdout", out), patch("sys.stderr", err):
            code = policy.cli_roles()
        self.assertEqual(code, 0)
        self.assertEqual(err.getvalue(), "")
        expected = []
        for role in sorted(raw):
            entry = raw[role]
            specs = [entry, *entry["fallbacks"]]
            route = " -> ".join(f"{s['provider']}/{s['model']} {s['reasoning']}" for s in specs)
            expected.append(f"{role} {route}")
        self.assertEqual(out.getvalue().splitlines(), expected)

    def test_shared_author_reviewer_models_are_rejected(self):
        cases = [
            ("dev and qa share a model", lambda r: r["qa"].__setitem__("model", r["dev"]["model"])),
            (
                "dev and qa share a model",
                lambda r: r["qa"]["fallbacks"][0].__setitem__("model", r["dev"]["fallbacks"][0]["model"]),
            ),
            (
                "dev and qa share a model",
                lambda r: r["qa"]["fallbacks"][1].__setitem__("model", r["dev"]["model"]),
            ),
            (
                "pm and consistency_review share a model",
                lambda r: r["consistency_review"].__setitem__("model", r["pm"]["model"]),
            ),
            (
                "pm and consistency_review share a model",
                lambda r: r["pm"]["fallbacks"][1].__setitem__(
                    "model", r["consistency_review"]["fallbacks"][0]["model"]
                ),
            ),
            (
                "designer and design_critic share a model",
                lambda r: r["design_critic"]["fallbacks"][0].__setitem__("model", r["designer"]["model"]),
            ),
            (
                "designer and design_critic share a model",
                lambda r: r["design_critic"]["fallbacks"][1].__setitem__(
                    "model", r["designer"]["fallbacks"][0]["model"]
                ),
            ),
        ]
        for expected_error, mutate in cases:
            with self.subTest(expected_error=expected_error):
                code, _, err = self.run_mutated(mutate)
                self.assertEqual(code, 1)
                self.assertIn(f"Role policy error: {expected_error}", err)

    def test_runtime_distinct_pairs_rejects_same_primary_or_no_distinct_fallback(self):
        code, _, err = self.run_mutated(
            lambda r: r["designer_senior"].__setitem__("model", r["design_critic"]["model"])
        )
        self.assertEqual(code, 1)
        self.assertIn("designer_senior and design_critic share a primary model", err)

        def collapse_critic_models(roles):
            roles["design_critic"]["fallbacks"] = [
                {"provider": "codex", "model": roles["designer_senior"]["model"], "reasoning": "low"}
            ]
            roles["design_critic"]["provider"] = "claude-code"
            roles["design_critic"]["model"] = roles["designer_senior"]["model"]

        code, _, err = self.run_mutated(collapse_critic_models)
        self.assertEqual(code, 1)
        self.assertIn("designer_senior and design_critic share a primary model", err)

        def single_shared_fallback(roles):
            roles["designer_senior"]["fallbacks"] = [
                {"provider": "acp-antigravity", "model": "claude-opus-5-6", "reasoning": "xhigh"}
            ]
            roles["design_critic"]["model"] = "gpt-6.3-astra"
            roles["design_critic"]["fallbacks"] = [
                {"provider": "claude-code", "model": "claude-opus-5-6", "reasoning": "low"}
            ]
            # Valid when critic still has gpt-6.3-astra distinct from claude-opus-5-6,
            # but invalid if critic's only fallback equals senior's only model and primary matches.
            roles["designer_senior"]["model"] = "gpt-6.3-astra"
            roles["designer_senior"]["fallbacks"] = [
                {"provider": "acp-antigravity", "model": "gpt-6.3-astra", "reasoning": "xhigh"}
            ]
            roles["design_critic"]["model"] = "claude-opus-5-6"
            roles["design_critic"]["provider"] = "claude-code"
            roles["design_critic"]["fallbacks"] = [
                {"provider": "codex", "model": "gpt-6.3-astra", "reasoning": "medium"}
            ]

        code, _, err = self.run_mutated(single_shared_fallback)
        self.assertEqual(code, 1)
        self.assertIn("designer_senior and design_critic lack distinct fallback models", err)

    def test_wrong_digest_is_rejected(self):
        code, _, err = self.run_mutated(lambda r: None, repin=False)
        self.assertEqual(code, 1)
        self.assertIn("Role policy error: Unreviewed role policy", err)

    def test_extra_role_is_rejected(self):
        def add_extra(roles):
            roles["intake"] = copy.deepcopy(roles["dev"])

        code, _, err = self.run_mutated(add_extra)
        self.assertEqual(code, 1)
        self.assertIn("Role policy error: Unreviewed role policy", err)

    def test_missing_role_is_rejected(self):
        code, _, err = self.run_mutated(lambda r: r.pop("designer"))
        self.assertEqual(code, 1)
        self.assertIn("Role policy error: Unreviewed role policy", err)

    def test_missing_or_empty_fallbacks_are_rejected(self):
        for mutate in (
            lambda r: r["dev"].pop("fallbacks"),
            lambda r: r["dev"].__setitem__("fallbacks", []),
        ):
            code, _, err = self.run_mutated(mutate)
            self.assertEqual(code, 1)
            self.assertIn("Role policy error: Invalid role settings: dev", err)

    def test_oversized_fallbacks_list_is_rejected(self):
        def add_third(roles):
            roles["qa"]["fallbacks"].append(
                {"provider": "acp-antigravity", "model": "gemini-4-hydrogen", "reasoning": "medium"}
            )

        code, _, err = self.run_mutated(add_third)
        self.assertEqual(code, 1)
        self.assertIn("Role policy error: Invalid role settings: qa", err)

    def test_duplicate_provider_in_fallbacks_is_rejected(self):
        def same_as_primary(roles):
            roles["designer"]["fallbacks"][0]["provider"] = roles["designer"]["provider"]

        def duplicate_fallbacks(roles):
            roles["qa"]["fallbacks"][1]["provider"] = roles["qa"]["fallbacks"][0]["provider"]

        for role, mutate in (("designer", same_as_primary), ("qa", duplicate_fallbacks)):
            code, _, err = self.run_mutated(mutate)
            self.assertEqual(code, 1)
            self.assertIn(f"Role policy error: Invalid role settings: {role}", err)

    def test_xhigh_reasoning_is_accepted_and_invalid_rejected(self):
        code, _, err = self.run_mutated(lambda r: r["pm"].__setitem__("reasoning", "xhigh"))
        self.assertEqual(code, 0, err)
        code, _, err = self.run_mutated(lambda r: r["design_critic"].__setitem__("reasoning", "extreme"))
        self.assertEqual(code, 1)
        self.assertIn("Role policy error: Invalid role settings: design_critic", err)

    def test_check_catalog_refuses_outside_bb(self):
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "Run in a bb project thread"):
                policy.check_catalog(policy.policy(), call=lambda *a, **kw: [])

    def test_check_catalog_reports_missing_model_or_effort(self):
        def fake_call(*args, **kwargs):
            return [{"id": "other-model", "supportedReasoningEfforts": [{"reasoningEffort": "medium"}]}]

        with patch.dict("os.environ", {"BB_ENVIRONMENT_ID": "env_test"}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "Unavailable model or reasoning for"):
                policy.check_catalog(policy.policy(), call=fake_call)

    def test_check_catalog_rejects_mismatched_known_effort_and_accepts_unknown_discovery(self):
        roles = policy.policy()

        def fake_call_ok(*args, **kwargs):
            provider = args[2]
            models = {}
            for entry in roles.values():
                for spec in (entry, *entry["fallbacks"]):
                    if spec["provider"] == provider:
                        models.setdefault(spec["model"], set()).add(spec["reasoning"])
            rows = []
            for model, levels in models.items():
                if model == "gemini-helium":
                    rows.append({
                        "id": model,
                        "reasoningDiscovery": "unknown",
                        "supportedReasoningEfforts": [],
                    })
                else:
                    rows.append({
                        "id": model,
                        "reasoningDiscovery": "known",
                        "supportedReasoningEfforts": [{"reasoningEffort": level} for level in levels],
                    })
            return rows

        with patch.dict("os.environ", {"BB_ENVIRONMENT_ID": "env_test"}, clear=True):
            result = policy.check_catalog(roles, call=fake_call_ok)
        self.assertEqual(result, roles)

        def fake_call_bad_effort(*args, **kwargs):
            rows = fake_call_ok(*args, **kwargs)
            for row in rows:
                if row["id"] == "gpt-6.3-astra":
                    row["supportedReasoningEfforts"] = [{"reasoningEffort": "low"}]
            return rows

        with patch.dict("os.environ", {"BB_ENVIRONMENT_ID": "env_test"}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "Unavailable model or reasoning for"):
                policy.check_catalog(roles, call=fake_call_bad_effort)

    def test_command_strips_credential_variables(self):
        captured = {}

        def fake_run(argv, **kwargs):
            captured["argv"] = argv
            captured["env"] = kwargs["env"]
            return subprocess.CompletedProcess(argv, 0, stdout='{"ok": true}', stderr="")

        fake_env = {
            "PATH": "/usr/bin",
            "BB_ENVIRONMENT_ID": "env_123",
            "EB_TELEGRAM_TOKEN": "secret",
            "GH_TOKEN": "ghp_secret",
            "GITHUB_TOKEN": "ghs_secret",
            "ANTHROPIC_API_KEY": "sk-ant-secret",
            "OPENAI_API_KEY": "sk-openai-secret",
            "OPENROUTER_API_KEY": "sk-or-secret",
        }
        with (
            patch.dict("os.environ", fake_env, clear=True),
            patch("shutil.which", return_value="/usr/local/bin/bb"),
            patch("orchestrator.policy.os.name", "posix"),
            patch("subprocess.run", side_effect=fake_run),
        ):
            data = policy.command("provider", "models", "codex")
        self.assertEqual(data, {"ok": True})
        self.assertEqual(captured["argv"], ["/usr/local/bin/bb", "provider", "models", "codex", "--json"])
        self.assertEqual(captured["env"], {"PATH": "/usr/bin", "BB_ENVIRONMENT_ID": "env_123"})

    def test_policy_module_imports_no_removed_modules(self):
        source = Path(policy.__file__).read_text(encoding="utf8")
        tree = ast.parse(source)
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported.update(alias.name.split("."))
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    imported.update(node.module.split("."))
                for alias in node.names:
                    imported.add(alias.name)
        self.assertFalse(imported & REMOVED_MODULES, f"Unexpected imports: {imported & REMOVED_MODULES}")
        self.assertNotIn("orchestrator", imported)


if __name__ == "__main__":
    unittest.main()
