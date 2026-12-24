"""Checks for the shared test helpers. No PostgreSQL or psycopg needed."""
import os
import socket
import socketserver
import threading
import time
import unittest
from contextlib import closing
from unittest.mock import patch

from discover import auth, db as database
from discover.test_signup_slots import postgres_path
from discover.test_support import FULL_ITERATIONS, cheap_hashing, full_hashing, serve


class RawConnection:
    closed = False

    def close(self):
        self.closed = True


class PooledConnection:
    """Like database.PgConnection: close() returns the raw connection to the pool."""

    def __init__(self, url, opened):
        self.url, self.raw = url, RawConnection()
        opened.append(self.raw)

    def execute(self, sql):
        pass

    def close(self):
        database._pool.idle.setdefault(self.url, []).append(self.raw)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class PostgresPathTests(unittest.TestCase):
    def check(self, finish):
        opened, pool = [], database._Pool()

        class Inner(unittest.TestCase):
            def test_inner(inner):
                path = postgres_path(inner)
                with closing(database.connect(path)):
                    pass
                finish(inner)

        result = unittest.TestResult()
        with patch.object(database, "_pool", pool), \
                patch.object(database, "connect", lambda url: PooledConnection(url, opened)), \
                patch.dict(os.environ, {"EB_TEST_DATABASE_URL": "postgresql://fake/db"}):
            Inner("test_inner").run(result)
        self.assertEqual(pool.idle, {})
        # schema creation, the test's own connection and schema removal
        self.assertEqual([conn.closed for conn in opened], [True] * 3)
        return result

    def test_passing_test_leaves_no_idle_connection(self):
        self.assertTrue(self.check(lambda inner: None).wasSuccessful())

    def test_failing_test_leaves_no_idle_connection(self):
        self.assertEqual(len(self.check(lambda inner: inner.fail("expected")).failures), 1)

    def test_erroring_test_leaves_no_idle_connection(self):
        def error(inner):
            raise RuntimeError("expected")

        self.assertEqual(len(self.check(error).errors), 1)


class ServeTests(unittest.TestCase):
    def test_cleanup_waits_for_a_handler_background_thread(self):
        jobs, finished, servers = [], [], []

        def job():
            time.sleep(0.2)
            finished.append(True)

        class Handler(socketserver.BaseRequestHandler):
            def handle(self):
                jobs.append(threading.Thread(target=job, daemon=True))
                jobs[-1].start()
                self.request.sendall(b"ok")

        class Inner(unittest.TestCase):
            def test_inner(inner):
                server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
                server.daemon_threads = True
                servers.append(server)
                port = serve(inner, server)
                with socket.create_connection(("127.0.0.1", port), timeout=5) as client:
                    inner.assertEqual(client.recv(2), b"ok")
                inner.assertEqual(finished, [])

        result = unittest.TestResult()
        Inner("test_inner").run(result)
        self.assertTrue(result.wasSuccessful(), result.errors + result.failures)
        self.assertEqual(finished, [True])
        self.assertFalse(jobs[0].is_alive())
        self.assertEqual(servers[0].socket.fileno(), -1)


class HashingTests(unittest.TestCase):
    def test_cheap_hashing_lasts_until_module_cleanups(self):
        self.addCleanup(unittest.doModuleCleanups)
        cheap_hashing()
        self.assertEqual(auth.ITERATIONS, 1_000)
        unittest.doModuleCleanups()
        self.assertEqual(auth.ITERATIONS, FULL_ITERATIONS)

    def test_full_hashing_applies_inside_a_cheap_module(self):
        self.addCleanup(unittest.doModuleCleanups)
        cheap_hashing()
        self.assertEqual(full_hashing(lambda: auth.ITERATIONS)(), FULL_ITERATIONS)
        self.assertEqual(auth.ITERATIONS, 1_000)
