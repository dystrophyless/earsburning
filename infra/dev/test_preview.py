import unittest
from unittest.mock import patch

from infra.dev import preview


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.sha = "a" * 40
        self.head = dict(sha=self.sha, repo=dict(full_name=preview.REPO))
        self.pr = dict(head=self.head, base=dict(ref="main"), draft=False,
                       state="open", user=dict(login="dystrophyless"))

    def test_reject_changed_head_and_fork(self):
        for key, value in [('sha', 'b' * 40), ('repo', dict(full_name='fork/project'))]:
            with patch.object(preview, 'gh', return_value=dict(self.pr, head={**self.head, key: value})):
                with self.assertRaises(ValueError):
                    preview.check(44, self.sha)

    def test_no_identity_or_ssh(self):
        resources = preview.template("ami-test", "test")["Resources"]
        instance = resources["Preview"]["Properties"]
        self.assertNotIn("IamInstanceProfile", instance)
        self.assertEqual(instance["InstanceInitiatedShutdownBehavior"], "terminate")
        rules = resources["Web"]["Properties"]["SecurityGroupIngress"]
        self.assertEqual([r["ToPort"] for r in rules], [80, 443])
        self.assertEqual(resources["Domain"]["Properties"]["Name"], "dev.earsburning.app.")

    def test_wrong_sha_at_live_endpoint(self):
        with patch.object(preview.urllib.request, 'urlopen') as request:
            response = request.return_value.__enter__.return_value
            response.status = 200
            response.url = preview.URL + "/healthz"
            response.headers = {"X-Preview-SHA": "b" * 40}
            with self.assertRaises(ValueError):
                preview.health(self.sha)
