"""Offline tests for the DEV node's independent QA routing (#286)."""

import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, call

from .graph import Budget, Journal, run
from .proof import Fixture
from .reasons import reason_code


PR_URL = "https://example.org/repo/pull/286"
SHA = "a" * 40
DEV_URL = "https://dev.example.org"


class GraphAttestTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.delivery = Fixture(self.directory)
        self.budget = Budget(100, 1)

    def add_attestation(self, status="posted", **result):
        calls = Mock()
        self.delivery.publish = calls.publish
        calls.publish.return_value = dict(pr_url=PR_URL, sha=SHA, dev_url="") | result
        self.delivery.attest = calls.attest
        calls.attest.return_value = status
        self.delivery.preview_for = calls.preview_for
        calls.preview_for.return_value = DEV_URL
        self.delivery.superseded = calls.superseded
        calls.superseded.return_value = 1
        return calls

    def deploy(self, *, compact=True):
        with closing(Journal(Path(":memory:"))) as journal:
            journal.start(self.delivery.read_issue(), self.budget, "fixture")
            state = journal.load()
            state.update(stage="deploy_dev", plan=dict(criteria=[self.delivery.criterion]),
                         digest=self.delivery.snapshot(), checks=[], compact=compact)
            journal.save(state)
            result = run(journal, self.delivery, None, None, "fixture")
            self.assertEqual(run(journal, self.delivery, None, None, "fixture"), result)
            self.assertEqual(journal.load(), result)
            event, = journal.history()
            return result, event

    def test_compact_run_attests_once_after_publish_and_looks_up_missing_preview(self):
        calls = self.add_attestation()
        state, event = self.deploy()
        self.assertEqual(calls.mock_calls, [
            call.publish("QA PASS. 1 criteria verified.\nReviewed changes SHA-256: absent", "absent"),
            call.attest(PR_URL, SHA),
            call.preview_for(SHA),
            call.superseded(SHA),
        ])
        self.assertEqual((state["stage"], state["dev_url"]), ("await_human", DEV_URL))
        self.assertIs(state["dev_superseded"], True)
        self.assertEqual((state["qa_status"], event["qa_status"]), ("posted", "posted"))

    def test_existing_status_uses_fallback_only_if_publish_has_no_url(self):
        for original_url in ("", DEV_URL):
            with self.subTest(original_url=original_url):
                calls = self.add_attestation("exists", dev_url=original_url)
                calls.superseded.return_value = False
                state, event = self.deploy()
                calls.attest.assert_called_once_with(PR_URL, SHA)
                if original_url:
                    calls.preview_for.assert_not_called()
                else:
                    calls.preview_for.assert_called_once_with(SHA)
                calls.superseded.assert_called_once_with(SHA)
                self.assertEqual((state["stage"], state["dev_url"]), ("await_human", DEV_URL))
                self.assertIs(state["dev_superseded"], False)
                self.assertEqual((state["qa_status"], event["qa_status"]), ("exists", "exists"))

    def test_non_compact_run_skips_attestation_and_fallback(self):
        calls = self.add_attestation()
        state, event = self.deploy(compact=False)
        calls.attest.assert_not_called()
        calls.preview_for.assert_not_called()
        calls.superseded.assert_not_called()
        self.assertEqual(state["stage"], "await_dev")
        self.assertEqual((state["qa_status"], event["qa_status"]), ("skipped", "skipped"))

    def test_compact_run_supports_legacy_two_argument_publish(self):
        state, event = self.deploy()
        self.assertEqual((state["stage"], state["summary"]), ("await_dev", "QA PASS"))
        self.assertEqual((state["qa_status"], event["qa_status"]), ("skipped", "skipped"))

    def test_compact_run_requires_pr_url_and_sha_to_attest(self):
        for field in ("pr_url", "sha"):
            with self.subTest(missing=field):
                calls = self.add_attestation()
                calls.publish.return_value.pop(field)
                state, event = self.deploy()
                calls.attest.assert_not_called()
                calls.preview_for.assert_not_called()
                self.assertEqual(state["stage"], "await_dev")
                self.assertEqual((state["qa_status"], event["qa_status"]), ("skipped", "skipped"))

    def test_refused_attestation_escalates_with_deploy_pending_code(self):
        calls = self.add_attestation("refused")
        state, event = self.deploy()
        self.assertEqual((state["stage"], state["summary"]), ("escalate", "Independent QA status refused"))
        self.assertEqual((state["qa_status"], event["qa_status"]), ("refused", "refused"))
        self.assertEqual(reason_code(event["stage"], event["target"], event["reason"]), "deploy_pending")
        calls.attest.assert_called_once_with(PR_URL, SHA)
        calls.preview_for.assert_not_called()
        calls.superseded.assert_not_called()

    def test_failed_attestation_waits_for_dev_and_clears_published_url(self):
        calls = self.add_attestation("failed", dev_url=DEV_URL)
        state, event = self.deploy()
        self.assertEqual((state["stage"], state["summary"]), ("await_dev", "Independent QA status not posted"))
        self.assertEqual(state["dev_url"], "")
        self.assertEqual((state["qa_status"], event["qa_status"]), ("failed", "failed"))
        self.assertEqual(reason_code(event["stage"], event["target"], event["reason"]), "deploy_pending")
        calls.attest.assert_called_once_with(PR_URL, SHA)
        calls.preview_for.assert_not_called()
        calls.superseded.assert_not_called()

    def test_preview_lookup_keeps_pending_ci_route(self):
        calls = self.add_attestation(ci=[])
        state, event = self.deploy()
        calls.preview_for.assert_called_once_with(SHA)
        self.assertEqual((state["stage"], state["dev_url"]), ("await_dev", DEV_URL))
        self.assertEqual(event["ci"], [])
