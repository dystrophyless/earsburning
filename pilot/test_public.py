"""Exercise the actual public WSGI stack with disposable invitations and storage."""

from contextlib import contextmanager, closing
from pathlib import Path
import gzip
import json
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from waitress import create_server
import pilot
import public_app

ORIGIN = "https://pilot.example.com"


@contextmanager
def serving(path):
    server = create_server(public_app.make_app(path, ORIGIN), host="127.0.0.1", port=0)
    t = Thread(target=server.run, daemon=True)
    t.start()
    try:
        yield "http://127.0.0.1:" + str(server.effective_port)
    finally:
        server.close()
        t.join(3)


def post(base, data, origin=ORIGIN):
    req = Request(
        base + "/events/suite-v2",
        json.dumps(data).encode(),
        {"Content-Type": "application/json", "Origin": origin},
    )
    try:
        with urlopen(req, timeout=3) as res:
            return res.status
    except HTTPError as e:
        return e.code


class PilotTest(unittest.TestCase):
    def test_flow(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.db"
            with serving(path) as base:
                (code,) = pilot.issue(path, 1)
                with urlopen(base + "/?p=" + code) as r:
                    self.assertEqual(r.status, 200)
                    self.assertNotIn(code.encode(), r.read())
                    self.assertEqual(r.headers["Referrer-Policy"], "no-referrer")
                    self.assertIn("sha256-", r.headers["Content-Security-Policy"])
                with urlopen(
                    Request(base + "/", headers={"Accept-Encoding": "gzip, deflate"})
                ) as r:
                    self.assertEqual(r.headers["Content-Encoding"], "gzip")
                    self.assertIn(b"noindex", gzip.decompress(r.read()))
                for url in [
                    "/pilot.sqlite3",
                    "/report",
                    "/Caddyfile",
                    "/index.html/other",
                    "/pilot.py",
                ]:
                    with self.assertRaises(HTTPError) as ex:
                        urlopen(base + url)
                    self.assertEqual(ex.exception.code, 404)
                first = dict(
                    event="opened",
                    version=pilot.VERSION,
                    visit="0" * 24,
                    seq=1,
                    invite=code,
                )
                self.assertEqual(post(base, first, "https://other.example.com"), 403)
                self.assertEqual(post(base, dict(first, extra="a" * 1400)), 413)
                self.assertEqual(post(base, dict(first, email="test")), 400)
                for missing in ["", "A" * 16]:
                    self.assertEqual(post(base, dict(first, invite=missing)), 204)
                with closing(pilot.connect(path)) as db:
                    self.assertEqual(
                        db.execute("SELECT COUNT(*) FROM events").fetchone()[0], 0
                    )
                choice = dict(first, plan="Pro", x=True, extra=1, price=83)
                end = dict(choice, seq=4, event="intent_confirmed")
                self.assertEqual(post(base, dict(end, price=82)), 400)
                for data in [
                    end,
                    first,
                    dict(first, seq=3, event="network_preferred", network="X"),
                    dict(choice, seq=2, event="plan_chosen"),
                    end,
                ]:
                    self.assertEqual(post(base, data), 204)
            with serving(path) as base:
                with urlopen(base + "/healthz") as r:
                    self.assertEqual(r.read(), b"ok")
                self.assertNotIn(code.encode(), path.read_bytes())
                results = pilot.report(path)
                self.assertEqual(results["first_by_monthly_price_usd"], {83: 1})
                self.assertEqual(results["preferred_network"], {"X": 1})
                self.assertEqual(results["qualified_visitors"], 1)
                self.assertEqual(results["excluded_untagged_or_test_opens"], 0)

    def test_icons_are_embedded_and_allowed(self):
        with TemporaryDirectory() as tmp:
            with serving(Path(tmp) / "test.db") as base:
                with urlopen(base + "/") as r:
                    page = r.read()
                    csp = r.headers["Content-Security-Policy"]
        self.assertIn(b'rel="icon" type="image/svg+xml" href="data:image/svg+xml,', page)
        self.assertIn(b'rel="apple-touch-icon" href="data:image/png;base64,', page)
        self.assertIn("img-src 'self' data:", csp)

    def test_limit(self):
        cap = public_app.Throttle()
        for _ in range(120):
            self.assertTrue(cap.accept("user", 0))
        self.assertFalse(cap.accept("user", 10))
        self.assertTrue(cap.accept("other", 10))
        self.assertTrue(cap.accept("user", 61))

    def test_origin(self):
        with self.assertRaises(ValueError):
            public_app.make_app(None, "http://example.com")


if __name__ == "__main__":
    unittest.main()
