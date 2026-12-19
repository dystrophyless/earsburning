"""Offline tests of historical DEV preview lookup."""

import os
from pathlib import Path
import unittest
from unittest.mock import call, patch

from orchestrator import delivery


class PreviewForTests(unittest.TestCase):
    def setUp(self):
        self.sha = "a" * 40
        self.url = "https://dev.example.org"
        self.enterContext(patch.dict(os.environ, EB_DEV_URL=self.url, EB_REPOSITORY=delivery.REPO))
        self.item = delivery.Delivery(Path.cwd(), 286)
        self.api = self.enterContext(patch.object(self.item, "_api"))
        self.ours = {"id": 27, "sha": self.sha, "environment": "dev"}
        self.newer = self.ours | {"id": 28, "sha": "b" * 40}
        self.status = {"state": "success", "environment_url": self.url}
        self.lookup = f"deployments?environment=dev&sha={self.sha}&per_page=10"
        self.latest = "deployments?environment=dev&per_page=1"

    def test_preview_finds_highest_matching_deployment_behind_newer_sha(self):
        self.api.side_effect = [[self.newer, self.ours | {"id": 26}, self.ours,
                                 self.ours | {"id": 29, "environment": "production"}], [self.status]]
        self.assertEqual(self.item.preview_for(self.sha), self.url)
        self.assertEqual(self.api.call_args_list, [call(self.lookup), call("deployments/27/statuses?per_page=1")])

    def test_preview_requires_success_at_exact_url(self):
        for statuses in ([], [{"state": "success"}], [self.status | {"state": "pending"}],
                         [self.status | {"environment_url": self.url + "/"}]):
            with self.subTest(statuses=statuses):
                self.api.side_effect = [[self.ours], statuses]
                self.assertEqual(self.item.preview_for(self.sha), "")

    def test_invalid_url_skips_api(self):
        with patch.dict(os.environ, EB_DEV_URL="https://example.org/dev"):
            self.assertEqual(self.item.preview_for(self.sha), "")
        self.api.assert_not_called()

    def test_missing_sha_skips_status_lookup(self):
        self.api.return_value = [self.newer]
        self.assertEqual(self.item.preview_for(self.sha), "")
        self.api.assert_called_once_with(self.lookup)

    def test_failed_read_has_no_preview(self):
        for result in ([RuntimeError()], [[self.ours], RuntimeError()]):
            with self.subTest(result=result):
                self.api.side_effect = result
                self.assertEqual(self.item.preview_for(self.sha), "")

    def test_superseded_requires_higher_id_and_different_sha(self):
        for latest, expected in ((self.newer, True), (self.ours, False),
                                 (self.newer | {"sha": self.sha}, False),
                                 (self.newer | {"id": 26}, False)):
            with self.subTest(latest=latest):
                self.api.reset_mock()
                self.api.side_effect = [[self.ours], [latest]]
                self.assertIs(self.item.superseded(self.sha), expected)
                self.assertEqual(self.api.call_args_list, [call(self.lookup), call(self.latest)])

    def test_superseded_failed_or_empty_read(self):
        for result in ([RuntimeError()], [[self.ours], RuntimeError()], [[self.ours], []], [[]]):
            with self.subTest(result=result):
                self.api.side_effect = result
                self.assertFalse(self.item.superseded(self.sha))

    def test_old_preview_still_makes_original_two_calls(self):
        self.api.side_effect = [[self.ours], [self.status]]
        self.assertEqual(self.item._preview(self.sha), self.url)
        self.assertEqual(self.api.call_args_list, [call(self.latest), call("deployments/27/statuses?per_page=1")])
