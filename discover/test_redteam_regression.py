"""Regression tests for red-team findings RT-1 (login failure limit) and RT-2 (signup per client).

RT-1: parallel wrong passwords must cost at most LOCK_FAILURES password checks per email.
RT-2: with the trust setting on, one client may create at most 5 accounts per rolling hour.

The Postgres variant of the RT-1 cases is skipped unless EB_TEST_DATABASE_URL names a disposable
database. It drops only the auth tables first.
"""
import http.client
import json
import os
import tempfile
import threading
import time
import unittest
from contextlib import closing
from http.server import ThreadingHTTPServer
from unittest import mock

from discover import auth as auth_module
from discover import db as database
from discover.__main__ import handler
from discover.auth import Auth, Locked
from discover.feed import Store
from discover.test_support import cheap_hashing, close_idle_connections, full_hashing, serve

URL = os.environ.get("EB_TEST_DATABASE_URL", "")
AUTH_TABLES = ("users", "sessions", "login_failures", "referral_codes", "signup_attribution")
LIMITED = {"error": "Too many attempts, try again later"}
GOOD = "correct horse 1"


def setUpModule():
    cheap_hashing()


class Clock:
    def __init__(self, t=1_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


class HashCounter:
    """Wraps discover.auth._hash: counts calls and sleeps so parallel requests overlap."""

    def __init__(self, delay=0.03):
        self.real, self.delay, self.calls, self.lock = auth_module._hash, delay, 0, threading.Lock()

    def __call__(self, password, salt):
        with self.lock:
            self.calls += 1
        time.sleep(self.delay)
        return self.real(password, salt)


def parallel(jobs):
    """Run each callable in its own thread, released together. Return values or exceptions in order."""
    barrier, out = threading.Barrier(len(jobs)), [None] * len(jobs)

    def run(i, job):
        barrier.wait()
        try:
            out[i] = job()
        except BaseException as exc:  # noqa: BLE001 - the test inspects the type
            out[i] = exc

    threads = [threading.Thread(target=run, args=(i, job)) for i, job in enumerate(jobs)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(120)
    return out


class Server(ThreadingHTTPServer):
    # socketserver's default backlog is 5: a burst of 30 simultaneous connects overflows it on
    # Linux and the kernel resets the extra connections before the handler ever sees them.
    request_queue_size = 128
    daemon_threads = True


def request(port, method, path, payload=None, headers=None, token=None, attempts=5):
    """Return (status, body, set_cookie). Retries only a connection that failed before any response
    byte arrived (a refused or reset connect). A request that never gets a response raises."""
    h = dict(headers or {})
    body = None
    if payload is not None:
        body = json.dumps(payload).encode()
        h["Content-Type"] = "application/json"
    if token:
        h["Cookie"] = "eb_session=" + token
    for attempt in range(attempts):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
        try:
            try:
                conn.request(method, path, body=body, headers=h)
                res = conn.getresponse()
            except (ConnectionResetError, ConnectionRefusedError, BrokenPipeError) as exc:
                if attempt == attempts - 1:
                    raise AssertionError(f"{method} {path} got no response after {attempts} tries: {exc!r}") from exc
                time.sleep(0.05 * (attempt + 1))
                continue
            raw = res.read()
            parsed = json.loads(raw) if raw and res.getheader("Content-Type") == "application/json" else None
            return res.status, parsed, res.getheader("Set-Cookie")
        finally:
            conn.close()


def statuses(out):
    """Status codes of parallel() results; any exception becomes a clear failure instead of a TypeError."""
    bad = [r for r in out if not isinstance(r, tuple)]
    if bad:
        raise AssertionError(f"{len(bad)} request(s) got no response: {bad[:3]!r}")
    return sorted(r[0] for r in out)


class Base:
    """Shared fixtures. Subclasses set self.path in prepare()."""

    def prepare(self):
        raise NotImplementedError

    def setUp(self):
        self.prepare()
        self.clock = Clock()
        self.auth = Auth(self.path, clock=self.clock)
        self.owner = Store(self.path, account="owner")

    def serve(self, auth=None, **options):
        server = Server(("127.0.0.1", 0), handler(self.owner, "p", auth=auth or self.auth, **options))
        return serve(self, server)

    def failures(self):
        with closing(database.connect(self.path)) as db:
            return db.execute("SELECT COUNT(*) FROM login_failures").fetchone()[0]

    def users(self):
        with closing(database.connect(self.path)) as db:
            return db.execute("SELECT COUNT(*) FROM users").fetchone()[0]

    def counted(self):
        counter = HashCounter()
        patcher = mock.patch.object(auth_module, "_hash", counter)
        patcher.start()
        self.addCleanup(patcher.stop)
        return counter


class RT1Cases(Base):
    N = 30

    def make_user(self, email="ann@example.com"):
        return self.auth.signup(email, GOOD)

    def test_parallel_wrong_logins_check_at_most_five_times(self):
        self.make_user()
        counter = self.counted()
        out = parallel([lambda: self.auth.login("ann@example.com", "wrong-pass")] * self.N)
        self.assertEqual(sum(isinstance(r, Locked) for r in out), self.N - 5, out)
        self.assertEqual(sum(r is None for r in out), 5, out)
        self.assertEqual(counter.calls, 5)
        self.assertEqual(self.failures(), 5)

    def test_parallel_wrong_logins_over_http(self):
        self.make_user()
        port = self.serve()
        counter = self.counted()
        body = {"email": "ann@example.com", "password": "wrong-pass"}
        out = parallel([lambda: request(port, "POST", "/api/auth/login", body)] * self.N)
        got = statuses(out)
        self.assertEqual(got, [401] * 5 + [429] * (self.N - 5))
        self.assertEqual(counter.calls, 5)

    def test_correct_login_after_three_failures_resets_count(self):
        self.make_user()
        for _ in range(3):
            self.assertIsNone(self.auth.login("ann@example.com", "wrong-pass"))
        self.assertEqual(self.failures(), 3)
        result = self.auth.login("ann@example.com", GOOD)
        self.assertEqual(result[0], "ann@example.com")
        self.assertEqual(self.failures(), 0)
        for _ in range(5):
            self.assertIsNone(self.auth.login("ann@example.com", "wrong-pass"))
        with self.assertRaises(Locked):
            self.auth.login("ann@example.com", GOOD)

    def test_correct_login_while_locked_is_refused(self):
        self.make_user()
        port = self.serve()
        for _ in range(5):
            self.assertIsNone(self.auth.login("ann@example.com", "wrong-pass"))
        with self.assertRaises(Locked):
            self.auth.login("ann@example.com", GOOD)
        status, body, cookie = request(port, "POST", "/api/auth/login", {"email": "ann@example.com", "password": GOOD})
        self.assertEqual((status, body, cookie), (429, LIMITED, None))

    def test_parallel_logins_for_unknown_email_are_limited(self):
        counter = self.counted()
        out = parallel([lambda: self.auth.login("nobody@example.com", "wrong-pass")] * self.N)
        self.assertEqual(sum(isinstance(r, Locked) for r in out), self.N - 5, out)
        self.assertEqual(sum(r is None for r in out), 5, out)
        self.assertEqual(counter.calls, 5)

    def test_parallel_wrong_change_password_checks_at_most_five_times(self):
        _, token = self.make_user()
        counter = self.counted()
        out = parallel([lambda: self.auth.change_password(token, "wrong-pass", "new password 2")] * self.N)
        self.assertEqual(sum(isinstance(r, Locked) for r in out), self.N - 5, out)
        self.assertEqual(sum(r is False for r in out), 5, out)
        self.assertEqual(counter.calls, 5)
        self.assertEqual(self.failures(), 5)

    def test_correct_password_change_after_two_failures_revokes_other_sessions(self):
        _, token = self.make_user()
        other = self.auth.login("ann@example.com", GOOD)[1]
        for _ in range(2):
            self.assertFalse(self.auth.change_password(token, "wrong-pass", "new password 2"))
        self.assertTrue(self.auth.change_password(token, GOOD, "new password 2"))
        self.assertIsNotNone(self.auth.lookup(token))
        self.assertIsNone(self.auth.lookup(other))
        self.assertEqual(self.failures(), 0)
        self.assertEqual(self.auth.login("ann@example.com", "new password 2")[0], "ann@example.com")


class SqliteRT1(RT1Cases, unittest.TestCase):
    def prepare(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, "d.sqlite")


@unittest.skipUnless(database.is_postgres(URL), "set EB_TEST_DATABASE_URL to a disposable PostgreSQL database")
class PostgresRT1(RT1Cases, unittest.TestCase):
    def prepare(self):
        self.path = URL
        self.addCleanup(close_idle_connections)
        with closing(database.connect(URL)) as db, db:
            for table in AUTH_TABLES:
                db.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
        database._once.clear()


class SignupTrustTests(Base, unittest.TestCase):
    """RT-2: per-client signup limit, only when the trust setting is on."""

    def prepare(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, "d.sqlite")

    def setUp(self):
        super().setUp()
        from discover.auth import SignupLimiter

        self.limiter_clock = Clock(5000.0)
        self.limiter = SignupLimiter(clock=self.limiter_clock)
        self.auth = Auth(self.path, clock=self.clock, signup_limiter=self.limiter)

    def signup(self, port, n, ip="198.51.100.7", headers=None):
        h = dict(headers or {})
        if ip is not None:
            h["X-Real-IP"] = ip
        return request(port, "POST", "/api/auth/signup", {"email": f"u{n}@example.com", "password": GOOD}, headers=h)

    def trusted(self):
        return self.serve(trust_client_ip=True)

    def test_sixth_signup_from_one_client_is_limited(self):
        port = self.trusted()
        for n in range(5):
            self.assertEqual(self.signup(port, n)[0], 201)
        status, body, cookie = self.signup(port, 5)
        self.assertEqual((status, body, cookie), (429, LIMITED, None))
        self.assertEqual(self.users(), 5)

    @full_hashing
    def test_parallel_signups_from_one_client_create_five_accounts(self):
        port = self.trusted()
        out = parallel([lambda n=n: self.signup(port, n) for n in range(20)])
        self.assertEqual(statuses(out), [201] * 5 + [429] * 15, out)
        self.assertEqual(self.users(), 5)

    def test_other_client_unaffected_and_window_expires(self):
        port = self.trusted()
        for n in range(5):
            self.signup(port, n)
        self.assertEqual(self.signup(port, 5)[0], 429)
        self.assertEqual(self.signup(port, 6, ip="198.51.100.8")[0], 201)
        self.limiter_clock.t += 3600
        self.assertEqual(self.signup(port, 7)[0], 201)

    def test_invalid_and_taken_signups_do_not_use_slots(self):
        port = self.trusted()
        self.assertEqual(self.signup(port, 0, ip="198.51.100.99")[0], 201)  # makes u0 taken
        for _ in range(3):
            self.assertEqual(request(port, "POST", "/api/auth/signup", {"email": "bad", "password": GOOD},
                                     headers={"X-Real-IP": "198.51.100.7"})[0], 400)
            self.assertEqual(request(port, "POST", "/api/auth/signup", {"email": "x@example.com", "password": "short"},
                                     headers={"X-Real-IP": "198.51.100.7"})[0], 400)
            self.assertEqual(self.signup(port, 0)[0], 409)
        for n in range(1, 6):
            self.assertEqual(self.signup(port, n)[0], 201)
        self.assertEqual(self.signup(port, 6)[0], 429)

    def test_store_level_errors_release_the_slot(self):
        from discover.auth import SignupLimited

        self.auth.signup("taken@example.com", GOOD, client="other")
        for _ in range(3):
            with self.assertRaises(ValueError):
                self.auth.signup("bad", GOOD, client="c")
            with self.assertRaises(ValueError):
                self.auth.signup("y@example.com", "short", client="c")
            with self.assertRaises(KeyError):
                self.auth.signup("taken@example.com", GOOD, client="c")
        for n in range(5):
            self.auth.signup(f"v{n}@example.com", GOOD, client="c")
        with self.assertRaises(SignupLimited) as ctx:
            self.auth.signup("v5@example.com", GOOD, client="c")
        self.assertIsInstance(ctx.exception, Locked)

    def test_forwarded_for_rotation_does_not_reset_limit(self):
        port = self.trusted()
        statuses = [self.signup(port, n, headers={"X-Forwarded-For": f"203.0.113.{n}"})[0] for n in range(6)]
        self.assertEqual(statuses, [201] * 5 + [429])

    def test_missing_or_invalid_client_address_shares_one_bucket(self):
        port = self.trusted()
        ips = [None, "not-an-ip", None, "not-an-ip", None]
        self.assertEqual([self.signup(port, n, ip=ip)[0] for n, ip in enumerate(ips)], [201] * 5)
        self.assertEqual(self.signup(port, 5, ip=None)[0], 429)
        self.assertEqual(self.signup(port, 6, ip="not-an-ip")[0], 429)
        self.assertEqual(self.signup(port, 7, ip="198.51.100.7")[0], 201)

    def test_ipv6_is_keyed_by_its_64(self):
        port = self.trusted()
        for n in range(5):
            self.assertEqual(self.signup(port, n, ip=f"2001:db8:1:2::{n + 1}")[0], 201)
        self.assertEqual(self.signup(port, 5, ip="2001:db8:1:2:ffff::9")[0], 429)
        self.assertEqual(self.signup(port, 6, ip="2001:db8:1:3::1")[0], 201)

    def test_ipv4_mapped_ipv6_is_keyed_as_its_ipv4_address(self):
        port = self.trusted()
        for n in range(5):
            self.assertEqual(self.signup(port, n, ip="203.0.113.7")[0], 201)
        self.assertEqual(self.signup(port, 5, ip="::ffff:203.0.113.7")[0], 429)
        # Not one shared ::/64 bucket: another mapped address is a different client.
        self.assertEqual(self.signup(port, 6, ip="::ffff:203.0.113.8")[0], 201)

    def test_trust_off_never_limits(self):
        port = self.serve()
        statuses = [self.signup(port, n)[0] for n in range(8)]
        self.assertEqual(statuses, [201] * 8)
        self.assertEqual(self.users(), 8)


if __name__ == "__main__":
    unittest.main()
