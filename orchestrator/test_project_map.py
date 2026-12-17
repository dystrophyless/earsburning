"""Offline evidence selection and freshness checks."""
import json
import unittest
from unittest.mock import Mock, patch

from orchestrator import phone, project_map


SHA = "a" * 40


class MapTests(unittest.TestCase):
    def setUp(self):
        self.origin = self.enterContext(patch.object(project_map, "check_origin"))
        self.git = self.enterContext(patch.object(project_map, "command"))
        self.git.side_effect = [
            SHA, "docs/specs/voice.md\norchestrator/phone.py\n.env\norchestrator/test_phone.py",
            f"{SHA}:docs/specs/voice.md:# Voice requests\n"
            f"{SHA}:orchestrator/phone.py:def _voice_task(token, voice):",
        ]
        self.gh = Mock(side_effect=[
            json.dumps({"sha": SHA}),
            json.dumps([
                dict(title="Telegram notifications", state="open", number=51),
                dict(title="Voice requests", state="closed", number=44,
                     pull_request=dict(merged_at="2026-12-01")),
                dict(title="voice secret", state="open", number=52),
            ]),
            phone.PhoneError("Deployment lookup unavailable"),
        ])

    def collect(self):
        return project_map.collect(".", phone.REPO, self.gh, phone._public)

    def test_local_selection_and_optional_production(self):
        result = self.collect()
        self.origin.assert_called_once_with(".", phone.REPO)
        self.assertIsNone(result["production"])
        self.assertIn(SHA, result["map"])
        self.assertNotIn("test_phone", result["map"])
        self.assertNotIn(".env", result["map"])
        self.assertNotIn("token", result["map"])
        self.assertIn("_voice_task", result["map"])
        self.assertIn("Voice requests", result["map"])
        self.assertEqual(set(result["catalog"]), {"44", "51"})
        self.assertEqual(result["catalog"]["44"]["state"], "merged")
        self.assertEqual(result["catalog"]["51"]["state"], "open")
        self.assertTrue(result["partial_catalog"])

    def test_stale_main_must_refresh(self):
        self.git.side_effect = ["old", "", "stale"]
        with self.assertRaisesRegex(ValueError, "Main changed"):
            self.collect()
        self.assertIn("fetch", self.git.call_args_list[1].args)

    def test_only_latest_success_for_exact_revision_counts(self):
        for sha, status, expected in [(SHA, "success", 7), ("old", "success", None),
                                      (SHA, "failure", None), (SHA, "pending", None)]:
            api = Mock(side_effect=[[dict(sha=sha, id=7, environment="production")],
                                    [dict(state=status)]])
            self.assertEqual(project_map.production(api, SHA), expected)
        self.assertIsNone(project_map.production(Mock(return_value=[]), SHA))

    def test_titles_are_available_regardless_of_wording(self):
        self.gh.side_effect = [json.dumps({"sha": SHA}), json.dumps([
            dict(title=f"Independent task {n}", state="open", number=n)
            for n in range(1, 101)]), "[]"]
        result = self.collect()
        self.assertEqual(len(result["catalog"]), 100)
        self.assertTrue(result["partial_catalog"])

    def test_missing_required_evidence_is_sanitized(self):
        with patch.object(project_map, "collect", side_effect=RuntimeError("internal error")):
            with self.assertRaisesRegex(phone.PhoneError, "^Project lookup unavailable"):
                phone._project()
