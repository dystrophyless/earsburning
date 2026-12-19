"""Offline tests of deployment verification and phone preview gating for #286."""

from contextlib import closing
import os
from pathlib import Path
import sqlite3
import unittest
from unittest.mock import call, patch

from orchestrator import delivery, phone


class DevPreviewTests(unittest.TestCase):
    def setUp(self):
        self.url = "https://dev.example.org"
        self.sha = "a" * 40
        self.enterContext(patch.dict(os.environ, EB_DEV_URL=self.url, EB_REPOSITORY=phone.REPO))
        self.delivery = delivery.Delivery(Path.cwd(), 286)
        self.api = self.enterContext(patch.object(self.delivery, "_api"))
        self.deploy = dict(id=27, sha=self.sha, environment="dev")
        self.status = dict(state="success", environment_url=self.url)

    def test_returns_url_for_current_success_at_configured_origin(self):
        self.api.side_effect = [[self.deploy], [self.status]]
        self.assertEqual(self.delivery._preview(self.sha), self.url)
        self.assertEqual(self.api.call_args_list, [
            call("deployments?environment=dev&per_page=1"),
            call("deployments/27/statuses?per_page=1"),
        ])

    def test_unverified_deployment_cannot_send_a_preview(self):
        with closing(sqlite3.connect(":memory:")) as db, patch.object(phone, "_send") as send:
            db.execute("CREATE TABLE receipts (id INTEGER PRIMARY KEY, issue INTEGER, status TEXT)")
            db.execute("INSERT INTO receipts VALUES (1, 286, 'await_dev')")
            for case, deploy, status in (
                ("older SHA", self.deploy | {"sha": "b" * 40}, self.status),
                ("other origin", self.deploy, self.status | {"environment_url": "https://dev.other.org"}),
                ("failure", self.deploy, self.status | {"state": "failure"}),
            ):
                with self.subTest(case=case):
                    rows = [[deploy], [status]] if deploy["sha"] == self.sha else [[deploy]]
                    self.api.side_effect = rows
                    self.assertEqual(self.delivery._preview(self.sha), "")
                    self.api.side_effect = rows
                    # Even a result marked await_human needs a verified URL before claiming the receipt.
                    phone._previews(db, "fixture", 42, lambda number: {
                        "stage": "await_human", "dev_url": self.delivery._preview(self.sha),
                    })
                    send.assert_not_called()
                    self.assertEqual(db.execute("SELECT status FROM receipts").fetchone(), ("await_dev",))


if __name__ == "__main__":
    unittest.main()
