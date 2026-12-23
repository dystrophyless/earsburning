"""Signup admission across application instances on SQLite and PostgreSQL."""
import http.client
import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Barrier
from unittest.mock import patch
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import uuid4

from discover import db as database, migrate
from discover.__main__ import handler
from discover.auth import Auth, SignupLimited, SignupLimiter
from discover.feed import Store
from discover.test_support import cheap_hashing, close_idle_connections, full_hashing, serve

PASSWORD = "test-password"
CLIENT = "198.51.100.10"
OTHER = "198.51.100.20"


def setUpModule():
    cheap_hashing()


def postgres_path(test):
    url = os.environ.get("EB_TEST_DATABASE_URL", "")
    if not database.is_postgres(url):
        if os.environ.get("EB_REQUIRE_INTEGRATION") == "1":
            test.fail("EB_TEST_DATABASE_URL must name a disposable PostgreSQL database")
        test.skipTest("set EB_TEST_DATABASE_URL to a disposable PostgreSQL database")
    test.addCleanup(close_idle_connections)  # registered first, so it runs after the schema drop
    schema = "test_auth_" + uuid4().hex
    with closing(database.connect(url)) as db, db:
        db.execute(f"CREATE SCHEMA {schema}")

    def drop_schema():
        with closing(database.connect(url)) as db, db:
            db.execute(f"DROP SCHEMA {schema} CASCADE")

    test.addCleanup(drop_schema)
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query["options"] = f"{query.get('options', '')} -csearch_path={schema}".strip()
    return urlunsplit(parts._replace(query=urlencode(query)))


def start_server(test, auth):
    app = handler(Store(auth.path), None, auth=auth, trust_client_ip=True)
    server = ThreadingHTTPServer(("127.0.0.1", 0), app)
    return serve(test, server)


def auth_status(port, action, email, password=PASSWORD, client=CLIENT):
    with closing(http.client.HTTPConnection("127.0.0.1", port, timeout=15)) as conn:
        conn.request("POST", "/api/auth/" + action,
                     body=json.dumps({"email": email, "password": password}),
                     headers={"Content-Type": "application/json", "X-Real-IP": client})
        with conn.getresponse() as response:
            response.read()
            return response.status


class SignupChecks:
    def rows(self, sql):
        with closing(database.connect(self.path)) as db:
            return db.execute(sql).fetchall()

    def test_two_instances_share_a_limit_and_another_client_has_its_own(self):
        ports = [start_server(self, Auth(self.path)) for _ in range(2)]
        statuses = [auth_status(ports[i % 2], "signup", f"a{i}@example.test") for i in range(6)]
        self.assertEqual(statuses, [201] * 5 + [429])
        self.assertEqual(auth_status(ports[0], "signup", "other@example.test", client=OTHER), 201)
        self.assertEqual(self.rows("SELECT client, COUNT(*) FROM signup_slots GROUP BY client ORDER BY client"),
                         [(CLIENT, 5), (OTHER, 1)])

    @full_hashing
    def test_ten_simultaneous_signups_across_two_instances(self):
        ports = [start_server(self, Auth(self.path)) for _ in range(2)]
        start = Barrier(10, timeout=10)

        def attempt(i):
            start.wait()
            return auth_status(ports[i % 2], "signup", f"a{i}@example.test")

        with ThreadPoolExecutor(10) as pool:
            self.assertCountEqual(pool.map(attempt, range(10)), [201] * 5 + [429] * 5)
        for table in ("users", "sessions", "signup_slots"):
            self.assertEqual(self.rows(f"SELECT COUNT(*) FROM {table}"), [(5,)])

    def test_taken_email_and_invalid_input_keep_quota(self):
        auth = Auth(self.path)
        auth.signup("taken@example.test", PASSWORD, client=CLIENT)
        with self.assertRaises(KeyError):
            auth.signup("taken@example.test", PASSWORD, client=(CLIENT, OTHER))
        with self.assertRaises(ValueError):
            auth.signup("bad", PASSWORD, client=CLIENT)
        self.assertEqual(self.rows("SELECT client FROM signup_slots"), [(CLIENT,)])
        for i in range(4):
            auth.signup(f"a{i}@example.test", PASSWORD, client=CLIENT)
        with self.assertRaises(SignupLimited):
            auth.signup("sixth@example.test", PASSWORD, client=CLIENT)

    def test_failure_after_account_and_attribution_insert_rolls_back(self):
        auth = Auth(self.path)
        create_session = auth._session

        def fail(db, email, *, signup_account):
            self.assertIsNotNone(db.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone())
            self.assertEqual(db.execute("SELECT utm_source FROM signup_attribution").fetchone(), ("test",))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM signup_slots").fetchone(), (2,))
            create_session(db, email, signup_account=signup_account)
            self.assertEqual(db.execute("SELECT account FROM signup_sessions").fetchone(), (signup_account,))
            raise RuntimeError("injected before commit")

        with patch.object(auth, "_session", fail), self.assertRaisesRegex(RuntimeError, "injected"):
            auth.signup("retry@example.test", PASSWORD, {"utm_source": "test"}, client=(CLIENT, OTHER))
        for table in ("users", "signup_attribution", "sessions", "signup_sessions", "signup_slots"):
            self.assertEqual(self.rows(f"SELECT COUNT(*) FROM {table}"), [(0,)])
        self.assertEqual(auth.signup("retry@example.test", PASSWORD, client=CLIENT)[0], "retry@example.test")

    def test_rolling_window_boundary_prunes_expired_rows_for_all_clients(self):
        now = 100.0
        auth = Auth(self.path, clock=lambda: now)
        for i in range(5):
            auth.signup(f"a{i}@example.test", PASSWORD, client=CLIENT)
        auth.signup("other@example.test", PASSWORD, client=OTHER)
        now = 3699.5
        with self.assertRaises(SignupLimited):
            auth.signup("next@example.test", PASSWORD, client=CLIENT)
        now = 3700.0
        auth.signup("next@example.test", PASSWORD, client=CLIENT)
        self.assertEqual(self.rows("SELECT client, at FROM signup_slots"), [(CLIENT, 3700.0)])

    def test_two_keys_are_checked_and_charged_once_each(self):
        auth = Auth(self.path)
        auth.signup("both@example.test", PASSWORD, client=(CLIENT, OTHER, CLIENT))
        for i in range(4):
            auth.signup(f"a{i}@example.test", PASSWORD, client=OTHER)
        with self.assertRaises(SignupLimited):
            auth.signup("blocked@example.test", PASSWORD, client=(CLIENT, OTHER))
        self.assertEqual(self.rows("SELECT client, COUNT(*) FROM signup_slots GROUP BY client ORDER BY client"),
                         [(CLIENT, 1), (OTHER, 5)])

    def test_legacy_two_key_reservations_are_released_on_either_failure(self):
        limiter = SignupLimiter(limit=1)
        auth = Auth(self.path, signup_limiter=limiter)
        auth.signup("taken@example.test", PASSWORD, client=OTHER)
        with self.assertRaises(SignupLimited):
            auth.signup("blocked@example.test", PASSWORD, client=(CLIENT, OTHER))
        with self.assertRaises(KeyError):
            auth.signup("taken@example.test", PASSWORD, client=(CLIENT, "third"))
        auth.signup("retry@example.test", PASSWORD, client=(CLIENT, "third"))
        self.assertEqual(self.rows("SELECT client FROM signup_slots"), [])

    def previous_release_session_insert(self):
        """The previous release writes sessions with three positional values."""
        with closing(database.connect(self.path)) as db, db:
            db.execute("INSERT INTO sessions VALUES (?, ?, ?)", ("old-release", "old@example.test", 1))
        self.assertEqual(self.rows("SELECT token FROM sessions WHERE token='old-release'"), [("old-release",)])

    def test_previous_release_session_insert_works_on_the_upgraded_schema(self):
        auth = Auth(self.path)
        auth.signup("new@example.test", PASSWORD, client=CLIENT)
        self.previous_release_session_insert()
        self.assertEqual(self.rows("SELECT COUNT(*) FROM signup_sessions"), [(1,)])

    def test_no_client_bypasses_slot_storage(self):
        auth = Auth(self.path)
        for i in range(6):
            auth.signup(f"a{i}@example.test", PASSWORD)
        self.assertEqual(self.rows("SELECT client FROM signup_slots"), [])


class SQLiteSignupTests(SignupChecks, unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = str(Path(directory) / "signup.sqlite")

    def test_migration_discovery_keeps_checkout_and_signup_versions_distinct(self):
        steps = {version: file.name for version, file in migrate.migrations()}
        self.assertEqual(steps[7], "0007_checkout_lost_at.sql")
        self.assertEqual(steps[8], "0008_signup_slots.sql")

    def test_store_adds_slot_storage_to_an_existing_database(self):
        auth = Auth(self.path)
        email, token = auth.signup("existing@example.test", PASSWORD)
        with closing(database.connect(self.path)) as db, db:
            db.execute("DROP TABLE signup_slots")
            db.execute("DROP TABLE signup_sessions")
        upgraded = Auth(self.path)
        self.assertEqual(upgraded.lookup(token)[0], email)
        self.assertEqual(self.rows("SELECT COUNT(*) FROM signup_sessions"), [(0,)])
        upgraded.signup("next@example.test", PASSWORD, client=CLIENT)
        self.assertEqual(self.rows("SELECT client FROM signup_slots"), [(CLIENT,)])
        self.assertEqual([row[2] for row in self.rows("PRAGMA index_info(signup_slots_client_at)")],
                         ["client", "at"])


class PostgresSignupTests(SignupChecks, unittest.TestCase):
    def setUp(self):
        self.path = postgres_path(self)

    def test_migration_0008_applies_after_0007_checkout_lost_at(self):
        steps = migrate.migrations()
        with patch.object(migrate, "migrations", return_value=[step for step in steps if step[0] <= 7]):
            migrate.run(self.path)
        self.assertEqual(self.rows("SELECT MAX(version) FROM discover_schema_migrations"), [(7,)])
        self.assertEqual(self.rows("SELECT checkout_lost_at FROM billing_access"), [])
        self.assertEqual(self.rows("SELECT to_regclass('signup_slots')"), [(None,)])
        with closing(database.connect(self.path)) as db, db:
            db.execute("INSERT INTO sessions VALUES ('old-token', 'old@example.test', 1)")
        migrate.run(self.path)
        self.assertIn((8,), self.rows("SELECT version FROM discover_schema_migrations"))
        self.assertEqual(self.rows("SELECT COUNT(*) FROM signup_sessions"), [(0,)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM sessions"), [(1,)])
        self.previous_release_session_insert()
        with patch.dict(os.environ, {"EB_MANAGED_SCHEMA": "1"}):
            migrate.require_current(self.path)
            auth = Auth(self.path)
            _, token = auth.signup("migrated@example.test", PASSWORD, client=CLIENT)
        self.assertEqual(self.rows("SELECT account FROM signup_sessions"), [(auth.lookup(token)[1],)])
        migrate.run(self.path)
        self.assertEqual(self.rows("SELECT client FROM signup_slots"), [(CLIENT,)])
        self.assertEqual(self.rows("""SELECT indexname FROM pg_indexes
            WHERE schemaname=current_schema() AND indexname='signup_slots_client_at'"""),
                         [("signup_slots_client_at",)])
