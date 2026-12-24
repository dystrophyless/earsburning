import http.client
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing, contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import patch

from discover import scoring
from discover.__main__ import COOKIE, handler, make_fit_check, refresh_all
from discover.auth import Auth
from discover.feed import Store
from discover.fit import confirmed_facts
from discover.fit_cache import FitCheck
from discover.fit_contract import FitCheckError
from discover.profile import ProfileStore
from discover.test_fit_refresh import PRODUCT, SECRET, FakeClient, RequestProvider, setup_store, support
from discover.test_scoring import post
from discover.test_support import cheap_hashing


def setUpModule():
    cheap_hashing()


class FitHttpTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "discover.sqlite"
        self.auth = Auth(self.path)
        first, self.first_token = self.auth.signup("first@example.test", "fixture-password")
        second, self.second_token = self.auth.signup("second@example.test", "fixture-password")
        self.first = setup_store(self.path, self.auth.account(first), description="Account one description")
        self.second = setup_store(
            self.path, self.auth.account(second), description="Account two description",
            capabilities=[dict(text="Spreadsheet sync", source="product page")],
        )

        self.provider = RequestProvider()
        self.client = FakeClient()
        self.match = FitCheck(self.provider, self.client)

    @contextmanager
    def serve(self, fit_check):
        options = dict(scorer=scoring.scorer(self.provider), fit_check=fit_check)
        with ThreadingHTTPServer(("127.0.0.1", 0), handler(
            Store(self.path), None, auth=self.auth, provider=self.provider, options=options,
        )) as server:
            worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
            worker.start()
            try:
                yield server.server_port
            finally:
                server.shutdown()
                worker.join()

    def get(self, port, token=None, expected=200):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            headers = {"Cookie": f"{COOKIE}={token}"} if token else {}
            conn.request("GET", "/api/discover", headers=headers)
            response = conn.getresponse()
            raw = response.read()
            self.assertEqual(response.status, expected)
            self.assertNotIn(SECRET.encode(), raw)
            return json.loads(raw)
        finally:
            conn.close()

    def test_authenticated_states_model_inputs_isolation_and_stable_legacy_order(self):
        item = dict(post("shared", "Recommend Calendar", "Read https://example.test/ref?tracking=123"),
                    author="private author", url="https://source.test?token=123")
        empty = post("empty", "Recommend any approach", hours=2)
        pending = dict(post("pending", "Not scored yet", hours=3), id="absent")
        self.client.answer = lambda title, *_: [support("Calendar")] if title == item["title"] else []

        def source(product, terms):
            return [empty, item, pending] if terms == [self.first.account] else [item]

        refresh_all(self.first, PRODUCT, sources=[source], scorer=scoring.scorer(self.provider),
                    fit_check=self.match)
        facts = [confirmed_facts(ProfileStore(self.path, store.account).get()) for store in (self.first, self.second)]
        self.assertIn("Product description: Account one description", facts[0])
        self.assertIn("Capability: Spreadsheet sync", facts[1])
        self.assertNotIn("Capability: Calendar", facts[1])
        self.assertEqual(self.client.calls, [
            ("Recommend Calendar", "Read https://example.test/ref", facts[0]),
            ("Recommend any approach", "", facts[0]),
            ("Recommend Calendar", "Read https://example.test/ref", facts[1]),
        ])
        with self.serve(self.match) as port:
            self.get(port, expected=401)
            items = self.get(port, self.first_token)["items"]
            second, = self.get(port, self.second_token)["items"]
            self.get(port, self.first_token)
        self.assertEqual([item["id"] for item in items], ["hn:shared", "hn:empty", "absent"])
        self.assertEqual([item["fit"]["verdict"] for item in items], ["no_fit", "no_fit", "unknown"])
        self.assertEqual([item["match"] for item in items], [
            dict(state="checked", percentage=100, band="strong", confirmed=1, total=1,
                 reason="All requirements are confirmed by your product facts."),
            dict(state="no_requirements", percentage=None, band=None, confirmed=0, total=0,
                 reason="The post names no requirement to check against your product facts."),
            dict(state="not_checked", percentage=None, band=None, confirmed=None, total=None,
                 reason="Not checked against your product facts yet."),
        ])
        self.assertEqual(second["match"],
                         dict(state="checked", percentage=0, band="weak", confirmed=0, total=1,
                              reason="No saved fact confirms Calendar."))
        self.assertEqual(len(self.client.calls), 3)

        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM fit_matches").fetchone()[0], 3)

    def test_opt_in_key_and_route_config_take_precedence_over_warm_cache(self):
        item = post("1", "Recommend something")
        self.first.refresh(PRODUCT, sources=[lambda *_: [item]], scorer=scoring.scorer(self.provider),
                           fit_check=self.match)
        with self.serve(self.match) as port:
            self.assertEqual(self.get(port, self.first_token)["items"][0]["match"]["state"], "no_requirements")

        key_env = {"OPENROUTER_API_KEY": SECRET}
        with patch("discover.__main__.OpenRouterClient.from_env") as factory:
            disabled = make_fit_check(False, self.provider, key_env)
            factory.assert_not_called()
        no_key = make_fit_check(True, self.provider, {})
        with (
            patch("discover.__main__.OpenRouterClient.from_env", side_effect=FitCheckError(SECRET)),
            self.assertLogs("discover.fit_cache", "ERROR") as logs,
        ):
            invalid = make_fit_check(True, self.provider, key_env)
        self.assertIn("invalid_route_config", logs.output[0])
        self.assertNotIn(SECRET, logs.output[0])

        for check, state, reason in (
            (disabled, "off", "The fit check is off."),
            (no_key, "off", "The fit check is off."),
            (invalid, "not_checked", "Not checked against your product facts yet."),
        ):
            with self.subTest(state=state), self.serve(check) as port:
                result, = self.get(port, self.first_token)["items"]
                self.assertEqual(result["match"], dict(state=state, reason=reason, percentage=None, band=None,
                                                       confirmed=None, total=None))
        self.assertEqual(len(self.client.calls), 1)
