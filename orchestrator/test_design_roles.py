"""Offline coverage for the eight-role policy that adds the designer and design critic."""

import copy
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from orchestrator import __main__ as cli, bb
from orchestrator.backend import ROLE_PROMPTS

LEGACY = set(ROLE_PROMPTS)
ALL = LEGACY | {"designer", "design_critic"}


def policy():
    return json.loads(bb.POLICY.read_text(encoding="utf8"))


def spec(provider, model, reasoning):
    return {"provider": provider, "model": model, "reasoning": reasoning}


class PolicyTests(unittest.TestCase):
    def check(self, mutate):
        """Apply a change to a full eight-role copy, re-pin its digest and load it."""
        roles = copy.deepcopy(policy())
        self.assertEqual(set(roles), ALL)
        mutate(roles)
        directory = Path(self.enterContext(TemporaryDirectory()))
        path = directory / "roles.json"
        path.write_text(json.dumps(roles), encoding="utf8")
        digest = hashlib.sha256(json.dumps(roles, sort_keys=True).encode()).hexdigest()
        with patch.object(bb, "POLICY", path), patch.object(bb, "POLICY_SHA256", digest):
            return bb.policy()

    def test_policy_has_eight_roles_with_the_specified_settings(self):
        roles = bb.policy()
        self.assertEqual(set(roles), ALL)
        self.assertEqual(roles["designer"], {
            **spec("claude-code", "claude-opus-5-5", "medium"),
            "fallback": spec("codex", "gpt-6.2-astra", "medium")})
        self.assertEqual(roles["design_critic"], {
            **spec("codex", "gpt-6.3-astra", "high"),
            "fallback": spec("claude-code", "claude-sonnet-5-5", "high")})

    def test_routes_returns_only_the_legacy_roles(self):
        self.assertEqual(set(bb.routes()), LEGACY)
        self.assertEqual(set(bb.routes()), set(ROLE_PROMPTS))

    def test_unmodified_copy_passes_with_a_repinned_digest(self):
        self.assertEqual(set(self.check(lambda roles: None)), ALL)

    def test_critic_fallback_sharing_the_designer_model_is_rejected(self):
        def change(roles):
            roles["design_critic"]["fallback"]["model"] = roles["designer"]["model"]

        with self.assertRaisesRegex(RuntimeError, "designer and design_critic share a model"):
            self.check(change)

    def test_critic_primary_sharing_a_designer_fallback_model_is_rejected(self):
        def change(roles):
            roles["design_critic"]["model"] = roles["designer"]["fallback"]["model"]

        with self.assertRaisesRegex(RuntimeError, "designer and design_critic share a model"):
            self.check(change)

    def test_dev_and_qa_sharing_a_model_is_rejected(self):
        def change(roles):
            roles["qa"]["model"] = roles["dev"]["model"]

        with self.assertRaisesRegex(RuntimeError, "dev and qa share a model"):
            self.check(change)

    def test_dev_and_qa_sharing_a_fallback_model_is_rejected(self):
        def change(roles):
            roles["qa"]["fallback"]["model"] = roles["dev"]["fallback"]["model"]

        with self.assertRaisesRegex(RuntimeError, "dev and qa share a model"):
            self.check(change)

    def test_pm_and_consistency_review_sharing_a_model_are_rejected(self):
        def change(roles):
            roles["consistency_review"]["model"] = roles["pm"]["model"]

        with self.assertRaisesRegex(RuntimeError, "pm and consistency_review share a model"):
            self.check(change)

    def test_same_provider_fallback_is_rejected_for_the_new_roles(self):
        for role in ("designer", "design_critic"):
            def change(roles, role=role):
                roles[role]["fallback"]["provider"] = roles[role]["provider"]

            with self.subTest(role=role), self.assertRaisesRegex(RuntimeError, "Invalid role settings"):
                self.check(change)

    def test_missing_fallback_is_rejected_for_the_new_roles(self):
        for role in ("designer", "design_critic"):
            def change(roles, role=role):
                del roles[role]["fallback"]

            with self.subTest(role=role), self.assertRaisesRegex(RuntimeError, "Invalid role settings"):
                self.check(change)

    def test_invalid_setting_is_rejected_for_the_new_roles(self):
        for role in ("designer", "design_critic"):
            def change(roles, role=role):
                roles[role]["reasoning"] = "extreme"

            with self.subTest(role=role), self.assertRaisesRegex(RuntimeError, "Invalid role settings"):
                self.check(change)

    def test_missing_new_role_is_unreviewed(self):
        for role in ("designer", "design_critic"):
            def change(roles, role=role):
                del roles[role]

            with self.subTest(role=role), self.assertRaisesRegex(RuntimeError, "Unreviewed role policy"):
                self.check(change)

    def test_legacy_only_policy_is_unreviewed(self):
        def change(roles):
            del roles["designer"], roles["design_critic"]

        with self.assertRaisesRegex(RuntimeError, "Unreviewed role policy"):
            self.check(change)

    def test_unknown_extra_role_is_unreviewed(self):
        def change(roles):
            roles["extra"] = copy.deepcopy(roles["dev"])

        with self.assertRaisesRegex(RuntimeError, "Unreviewed role policy"):
            self.check(change)

    def test_drift_on_the_new_roles_is_unreviewed_without_a_new_pin(self):
        for role in ("designer", "design_critic"):
            roles = copy.deepcopy(policy())
            roles[role]["reasoning"] = "low"
            directory = Path(self.enterContext(TemporaryDirectory()))
            path = directory / "roles.json"
            path.write_text(json.dumps(roles), encoding="utf8")
            with self.subTest(role=role), patch.object(bb, "POLICY", path), \
                    self.assertRaisesRegex(RuntimeError, "Unreviewed role policy"):
                bb.policy()

    def test_unpinned_digest_is_unreviewed(self):
        with patch.object(bb, "POLICY_SHA256", "0" * 64), \
                self.assertRaisesRegex(RuntimeError, "Unreviewed role policy"):
            bb.policy()
        with patch.object(bb, "POLICY_SHA256", "0" * 64), \
                self.assertRaisesRegex(RuntimeError, "Unreviewed role policy"):
            bb.routes()


class RolesCommandTests(unittest.TestCase):
    def run_command(self, name):
        with patch("sys.argv", ["orchestrator", name]), \
                patch.object(cli.diagnostics, "configure"):
            return cli.main()

    def test_roles_command_lists_eight_roles(self):
        self.assertEqual(set(self.run_command("roles")), ALL)

    def test_roles_command_fails_when_only_the_full_policy_is_invalid(self):
        with patch.object(bb, "policy", side_effect=RuntimeError("Unreviewed role policy")), \
                self.assertRaisesRegex(RuntimeError, "Unreviewed role policy"):
            self.run_command("roles")

    def test_roles_command_checks_routes_first(self):
        with patch.object(bb, "routes", side_effect=RuntimeError("routes failed")) as routes, \
                patch.object(bb, "policy") as full, self.assertRaisesRegex(RuntimeError, "routes failed"):
            self.run_command("roles")
        routes.assert_called_once()
        full.assert_not_called()

    def test_bb_check_checks_the_whole_policy_after_routes(self):
        with patch.object(bb, "check_catalog", side_effect=lambda roles: roles) as check:
            result = self.run_command("bb-check")
        self.assertEqual(set(result), ALL)
        self.assertEqual(set(check.call_args.args[0]), ALL)


if __name__ == "__main__":
    unittest.main()
