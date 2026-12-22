"""The stores and the server on PostgreSQL. Skipped unless EB_TEST_DATABASE_URL names a disposable database.

Example with Docker:
  docker run -d --rm --name eb-pg -e POSTGRES_PASSWORD=test -p 127.0.0.1:55432:5432 postgres:17-alpine
  EB_TEST_DATABASE_URL=postgresql://postgres:test@127.0.0.1:55432/postgres \
    python -B -m unittest discover.test_postgres
Every test drops the Discover tables first, so never point it at a database with real data.
"""
import http.client
import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.server import ThreadingHTTPServer
from threading import Barrier, Thread
from unittest.mock import patch

from discover import db as database, migrate
from discover.__main__ import handler
from discover.auth import Auth, Locked
from discover.facts import FactStore
from discover.feed import Store
from discover.profile import ProfileStore
from discover.scoring import RuleProvider, annotate, score_items
from discover import test_signup_http as signup_http
from discover.test_product_setup import FakeSource
from discover.test_profile import confirmed
from discover.test_signup_slots import postgres_path
from discover.verify import Verifier

URL = os.environ.get("EB_TEST_DATABASE_URL", "")
TABLES = ("users", "sessions", "login_failures", "email_codes", "feeds", "setups", "decisions",
          "product_facts", "profiles", "post_scores", "signup_enrollments", "signup_start_slots",
          "signup_email_sends")


def close_idle_connections():
    """The pool keeps connections per URL, and every test schema has its own URL.

    Earlier modules' idle ones would otherwise use up the server's max_connections.
    """
    with database._pool.lock:
        idle = [conn for conns in database._pool.idle.values() for conn in conns]
        database._pool.idle.clear()
    for conn in idle:
        conn.close()


def setUpModule():
    close_idle_connections()


class Mailer:
    def __init__(self):
        self.codes = {}

    def send_code(self, email, code):
        self.codes[email] = code


@unittest.skipUnless(database.is_postgres(URL), "set EB_TEST_DATABASE_URL to a disposable PostgreSQL database")
class PostgresStoreTests(unittest.TestCase):
    def setUp(self):
        with closing(database.connect(URL)) as db, db:
            for table in TABLES:
                db.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
        database._once.clear()

    def test_translate_placeholders_and_types(self):
        self.assertEqual(database.translate("SELECT a FROM t WHERE b=? AND c LIKE '5%'"),
                         "SELECT a FROM t WHERE b=%s AND c LIKE '5%%'")
        self.assertIn("BIGSERIAL PRIMARY KEY", database.translate("CREATE TABLE x (seq INTEGER PRIMARY KEY AUTOINCREMENT, b BLOB, r REAL)"))
        self.assertTrue(database.ping(URL))
        self.assertFalse(database.ping("postgresql://nobody@127.0.0.1:1/none?connect_timeout=1"))

    def test_auth_signup_login_lock_password_and_logout(self):
        auth = Auth(URL)
        email, token = auth.signup(" Ann@Example.com ", "password1")
        self.assertEqual(email, "ann@example.com")
        with self.assertRaises(KeyError):
            auth.signup("ann@example.com", "password2")
        found = auth.lookup(token)
        self.assertEqual(found[0], "ann@example.com")
        self.assertEqual(auth.account("ann@example.com"), found[1])
        self.assertIsNone(auth.login("ann@example.com", "wrong-pass"))
        self.assertEqual(auth.login("ann@example.com", "password1")[0], "ann@example.com")
        other = auth.login("ann@example.com", "password1")[1]
        self.assertTrue(auth.change_password(token, "password1", "password9"))
        self.assertIsNone(auth.lookup(other))
        self.assertIsNotNone(auth.lookup(token))
        self.assertIsNone(auth.login("ann@example.com", "password1"))
        auth.logout(token)
        self.assertIsNone(auth.lookup(token))
        for _ in range(4):  # the old password above was the first failure
            self.assertIsNone(auth.login("ann@example.com", "nope-nope"))
        with self.assertRaises(Locked):
            auth.login("ann@example.com", "password9")

    def test_email_codes(self):
        mailer = Mailer()
        verifier = Verifier(URL, mailer)
        verifier.start("ann@example.com")
        self.assertTrue(verifier.pending("ann@example.com"))
        self.assertEqual(verifier.check("ann@example.com", "000000" if mailer.codes["ann@example.com"] != "000000"
                                        else "111111"), "wrong")
        verifier.start("ann@example.com")  # replaces the earlier code and resets attempts
        self.assertEqual(verifier.check("ann@example.com", mailer.codes["ann@example.com"]), "ok")
        self.assertFalse(verifier.pending("ann@example.com"))

    def test_feed_setup_refresh_decisions_and_isolation(self):
        source = FakeSource()
        ann, bob = Store(URL, account="ann"), Store(URL, account="bob")
        self.assertIsNone(ann.current())
        ann.setup("Planner", ["post scheduler", "post scheduler", "schedule tweets"])
        self.assertEqual(ann.current(), "Planner")
        self.assertEqual(Store.setup_accounts(URL), ["ann"])
        ann.refresh("Planner", sources=[source])
        feed = ann.feed("Planner")
        self.assertEqual((feed["state"], len(feed["items"])), ("ready", 2))
        item = feed["items"][0]["id"]
        ann.decide("Planner", item, "pass", "no_fit")
        ann.decide("Planner", item, "pass", "no_fit")  # unchanged decision is not repeated
        ann.decide("Planner", item, "replied")
        self.assertEqual([h["decision"] for h in ann.history("Planner", item)], ["pass", "replied"])
        self.assertEqual(ann.feed("Planner")["items"][0]["decision"], "replied")
        with self.assertRaises(KeyError):
            bob.feed("Planner")
        with self.assertRaises(ValueError):
            ann.decide("Planner", item, "pass", "bogus")

    def test_profile_facts_and_scores(self):
        store = Store(URL, account="ann")
        profiles = ProfileStore(URL, "ann")
        saved = profiles.confirm(confirmed())
        self.assertEqual(saved["phrases"][0]["text"], "post scheduler")
        again = profiles.confirm(confirmed(phrases=[{"text": "post scheduler", "source": "founder"},
                                                    {"text": "buffer alternative", "source": "founder"}]))
        self.assertEqual(len(again["phrases"]), 2)
        self.assertEqual(FactStore(URL).capability("profile:ann:2", "Schedules posts")["value"], "supported")
        store.setup(again["product"], [p["text"] for p in again["phrases"]])
        store.refresh("Planner", sources=[FakeSource()])
        items = store.feed("Planner")["items"]
        provider = RuleProvider()
        self.assertEqual(score_items(URL, "ann", items, provider, again)[1], 0)
        self.assertEqual(score_items(URL, "ann", items, provider, again), (0, 0))  # already scored
        result = annotate(URL, "ann", provider, store.feed("Planner"))
        self.assertTrue(all("fit" in i for i in result["items"]))


@unittest.skipUnless(database.is_postgres(URL), "set EB_TEST_DATABASE_URL to a disposable PostgreSQL database")
class PostgresServerTests(unittest.TestCase):
    """Sign-up with a code, onboarding and the feed through the HTTP API on PostgreSQL."""

    def setUp(self):
        PostgresStoreTests.setUp(self)
        self.mailer = Mailer()
        self.auth, self.verifier = Auth(URL), Verifier(URL, self.mailer)
        app = handler(Store(URL), None, auth=self.auth, options={"sources": [FakeSource()]},
                      source_names=["fake"], verifier=self.verifier, app_dir=os.devnull)
        server = ThreadingHTTPServer(("127.0.0.1", 0), app)
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_port

    def request(self, method, path, payload=None, token=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port)
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Cookie"] = "eb_session=" + token
        try:
            conn.request(method, path, body=None if payload is None else json.dumps(payload), headers=headers)
            res = conn.getresponse()
            data = res.read()
            cookie = res.getheader("Set-Cookie")
            kind = res.getheader("Content-Type") or ""
            body = json.loads(data) if data and kind.startswith("application/json") else data
            return res.status, body, cookie and cookie.split(";")[0].split("=", 1)[1]
        finally:
            conn.close()

    def test_signup_verify_onboard_and_feed(self):
        self.assertEqual(self.request("GET", "/healthz")[:2], (200, b"ok\n"))
        # An account left unverified by the previous signup flow.
        _, token = self.auth.signup("ann@example.com", "password1")
        self.verifier.start("ann@example.com")
        self.assertEqual(self.request("GET", "/api/discover/product", token=token)[0], 403)
        code = self.mailer.codes["ann@example.com"]
        self.assertEqual(self.request("POST", "/api/auth/verify", {"code": code}, token)[0], 200)
        self.assertEqual(self.request("GET", "/api/discover/product", token=token)[0], 404)
        status, body, _ = self.request("PUT", "/api/discover/profile", confirmed(), token)
        self.assertEqual(status, 200)
        status, body, _ = self.request("GET", "/api/discover/product", token=token)
        self.assertEqual((status, body["product"]), (200, "Planner"))
        for _ in range(50):
            status, feed, _ = self.request("GET", "/api/discover", token=token)
            if feed["state"] != "pending":
                break
        self.assertEqual((status, feed["state"]), (200, "ready"))
        item = feed["items"][0]["id"]
        status, body, _ = self.request("POST", "/api/discover/decisions", {"item": item, "decision": "watch"}, token)
        self.assertEqual((status, body["decision"]), (200, "watch"))
        _, _, again = self.request("POST", "/api/auth/login", {"email": "ann@example.com", "password": "password1"})
        self.assertEqual(self.request("GET", "/api/auth/me", token=again)[1]["verified"], True)


class PostgresCase(signup_http.ServerCase):
    """A private schema for each test."""

    def database_path(self):
        close_idle_connections()  # Also covers modules that borrow this case.
        url = postgres_path(self)
        self.addCleanup(close_idle_connections)
        return url


@unittest.skipUnless(database.is_postgres(URL), "set EB_TEST_DATABASE_URL to a disposable PostgreSQL database")
class PostgresSignupHttpTests(signup_http.SignupHttpChecks, PostgresCase):
    pass


@unittest.skipUnless(database.is_postgres(URL), "set EB_TEST_DATABASE_URL to a disposable PostgreSQL database")
class PostgresSignupConcurrencyTests(PostgresCase):
    """Two server instances share one database."""

    def together(self, calls):
        barrier = Barrier(len(calls), timeout=20)

        def run(call):
            barrier.wait()
            return call()[0]

        with ThreadPoolExecutor(len(calls)) as pool:
            return sorted(pool.map(run, calls))

    def test_one_enrollment_completes_once(self):
        first, second = self.serve(), self.serve()
        browser = signup_http.Browser(first)
        enrollment = self.verified(browser)
        browsers = []
        for i in range(8):
            copy = signup_http.Browser((first, second)[i % 2])
            copy.cookies, copy.paths = dict(browser.cookies), dict(browser.paths)
            browsers.append(copy)
        statuses = self.together([lambda b=b, i=i: self.complete(b, enrollment, f"password-{i}")
                                  for i, b in enumerate(browsers)])
        self.assertEqual(statuses, [201] + [409] * 7)
        for table in ("users", "sessions", "signup_sessions", "signup_slots"):
            self.assertEqual(self.rows(f"SELECT COUNT(*) FROM {table}"), [(1,)], table)

    def test_completion_limit_holds_across_instances(self):
        ports = [self.serve(), self.serve()]
        ready = []
        for i in range(6):
            browser = signup_http.Browser(ports[i % 2], client=f"198.51.100.{100 + i}")
            ready.append((browser, self.verified(browser, f"a{i}@example.com")))
            browser.client = signup_http.CLIENT
        statuses = self.together([lambda b=b, e=e: self.complete(b, e) for b, e in ready])
        self.assertEqual(statuses, [201] * 5 + [429])
        for table in ("users", "sessions", "signup_slots"):
            self.assertEqual(self.rows(f"SELECT COUNT(*) FROM {table}"), [(5,)], table)

    def test_start_and_send_limits_hold_across_instances(self):
        ports = [self.serve(), self.serve()]

        def start(i, email, client):
            browser = signup_http.Browser(ports[i % 2], client=client)
            return lambda: browser.request("POST", "/api/auth/signup/start", {"email": email})

        statuses = self.together([start(i, f"a{i}@example.com", signup_http.CLIENT) for i in range(10)])
        self.assertEqual(statuses, [202] * 5 + [429] * 5)
        self.assertEqual(len(self.mailer.messages), 5)
        statuses = self.together([start(i, "same@example.com", f"203.0.113.{i}") for i in range(8)])
        self.assertEqual(statuses, [202] + [429] * 7)
        self.assertEqual(len(self.mailer.messages), 6)


@unittest.skipUnless(database.is_postgres(URL), "set EB_TEST_DATABASE_URL to a disposable PostgreSQL database")
class PostgresSignupMigrationTests(PostgresCase):
    def test_populated_0009_database_migrates_and_keeps_its_accounts(self):
        steps = migrate.migrations()
        with patch.object(migrate, "migrations", lambda: [s for s in steps if s[0] <= 9]):
            migrate.run(self.path)
        salt, account = b"s" * 16, "u" + "0" * 16
        with closing(database.connect(self.path)) as db, db:
            for email, owner in (("done@example.com", account), ("waiting@example.com", "u" + "1" * 16)):
                db.execute("INSERT INTO users VALUES (?, ?, ?, ?, ?)",
                           (email, owner, salt, b"h" * 32, 1.0))
            db.execute("INSERT INTO email_codes VALUES (?, ?, ?, 0, ?)", ("waiting@example.com", "x", 2.0, 1.0))
        users = self.rows("SELECT email, account FROM users ORDER BY email")
        migrate.run(self.path)
        migrate.run(self.path)
        self.assertEqual(self.rows("SELECT MAX(version) FROM discover_schema_migrations"), [(10,)])
        self.assertEqual(self.rows("SELECT email, account FROM users ORDER BY email"), users)
        self.assertEqual(self.rows("SELECT email FROM email_codes"), [("waiting@example.com",)])
        # Managed deployments rely on the migration alone for the signup tables.
        with patch.dict(os.environ, {"EB_MANAGED_SCHEMA": "1"}):
            migrate.require_current(self.path)
            browser = signup_http.Browser(self.serve())
            enrollment = self.verified(browser, "new@example.com")
            self.assertEqual(self.complete(browser, enrollment)[0], 201)


if __name__ == "__main__":
    unittest.main()
