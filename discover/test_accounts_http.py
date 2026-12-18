import http.client
import io
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from http.server import ThreadingHTTPServer
from threading import Thread
from unittest import mock

from discover import __main__ as cli
from discover.__main__ import handler
from discover.feed import Store

OWNER, SECOND = "fixture-owner", "fixture-second"


def hit(key):
    return dict(objectID=key, title="Looking for a CRM tool", story_text="", created_at_i=1700000000)


class AccountHttpTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "d.sqlite")
        self.owner = Store(self.path, account=OWNER)
        self.owner.configure("p", ["CRM"])
        self.owner.refresh("p", lambda term: [hit("123")])

    def serve(self, store):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler(store, "p"))
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server.server_port

    def request(self, port, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", port)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            res = conn.getresponse()
            return res.status, res.read()
        finally:
            conn.close()

    def post(self, port, payload, headers=None, path="/api/discover/decisions"):
        h = {"Content-Type": "application/json"}
        h.update(headers or {})
        return self.request(port, "POST", path, json.dumps(payload).encode(), h)

    def test_second_account_server_gets_404_and_stores_nothing(self):
        port = self.serve(Store(self.path, account=SECOND))
        spoof = {"X-Discover-Account": OWNER, "X-Account": OWNER, "Account": OWNER}
        status, _ = self.request(port, "GET", "/api/discover", headers=spoof)
        self.assertEqual(status, 404)
        status, _ = self.request(port, "GET", "/api/discover?account=" + OWNER, headers=spoof)
        self.assertEqual(status, 404)
        status, _ = self.post(port, {"item": "hn:123", "decision": "watch", "account": OWNER}, spoof)
        self.assertEqual(status, 404)
        status, _ = self.post(port, {"item": "hn:123", "decision": "watch", "account": OWNER}, spoof,
                              "/api/discover/decisions?account=" + OWNER)
        self.assertEqual(status, 404)
        self.assertEqual(self.owner.history("p", "hn:123"), [])
        self.assertIsNone(self.owner.feed("p")["items"][0]["decision"])
        self.assertEqual(Store(self.path, account=SECOND).history("p", "hn:123"), [])

    def test_owner_server_still_works_and_ignores_request_account(self):
        port = self.serve(self.owner)
        status, body = self.post(port, {"item": "hn:123", "decision": "watch", "account": SECOND},
                                 {"X-Discover-Account": SECOND})
        self.assertEqual(status, 200)
        item = json.loads(body)
        self.assertEqual(item["decision"], "watch")
        self.assertNotIn("account", item)
        status, body = self.request(port, "GET", "/api/discover", headers={"X-Discover-Account": SECOND})
        self.assertEqual(status, 200)
        got = json.loads(body)
        self.assertNotIn("account", got)
        self.assertEqual(got["items"][0]["decision"], "watch")
        self.assertEqual(len(self.owner.history("p", "hn:123")), 1)
        self.assertEqual(Store(self.path, account=SECOND).history("p", "hn:123"), [])


class AccountCliTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.db = os.path.join(self.dir.name, "sub", "d.sqlite")
        original = Store.refresh
        patcher = mock.patch.object(Store, "refresh", autospec=True,
                                    side_effect=lambda s, p, **kw: original(s, p, lambda term: [hit("123")]))
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_main(self, args, env):
        argv = ["discover", "p", "CRM", "--once", "--db", self.db, *args]
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "argv", argv), mock.patch.dict(os.environ, env, clear=False), \
                redirect_stdout(out), redirect_stderr(err):
            if "DISCOVER_ACCOUNT" not in env:
                os.environ.pop("DISCOVER_ACCOUNT", None)
            cli.main()
        return json.loads(out.getvalue())

    def accounts(self):
        with closing(sqlite3.connect(self.db)) as db:
            return [r[0] for r in db.execute("SELECT account FROM feeds ORDER BY account")]

    def test_default_is_owner(self):
        got = self.run_main([], {})
        self.assertEqual(len(got["items"]), 1)
        self.assertEqual(self.accounts(), ["owner"])
        self.assertEqual(Store(self.db).feed("p")["items"][0]["id"], "hn:123")

    def test_env_selects_account(self):
        self.run_main([], {"DISCOVER_ACCOUNT": SECOND})
        self.assertEqual(self.accounts(), [SECOND])

    def test_flag_wins_over_env(self):
        self.run_main(["--account", OWNER], {"DISCOVER_ACCOUNT": SECOND})
        self.assertEqual(self.accounts(), [OWNER])

    def test_invalid_account_exits_before_db_is_created(self):
        for args, env in ((["--account", "Bad Name"], {}), ([], {"DISCOVER_ACCOUNT": "-bad"}),
                          (["--account", ""], {"DISCOVER_ACCOUNT": SECOND})):
            with self.subTest(args=args, env=env), self.assertRaises(SystemExit) as raised:
                self.run_main(args, env)
            self.assertEqual(raised.exception.code, 2)
        self.assertFalse(os.path.exists(os.path.dirname(self.db)))


if __name__ == "__main__":
    unittest.main()
