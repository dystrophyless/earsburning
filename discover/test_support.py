"""Shared helpers for the discover tests. No tests here, and importing it changes nothing."""
import threading
import time
import unittest
from unittest.mock import patch

from discover import auth, db as database

FULL_ITERATIONS = auth.ITERATIONS


def cheap_hashing():
    """Call from setUpModule: password hashing stays cheap until the module's tests finish."""
    unittest.enterModuleContext(patch("discover.auth.ITERATIONS", 1_000))


def full_hashing(method):
    """Run one test method with the real iteration count."""
    return patch("discover.auth.ITERATIONS", FULL_ITERATIONS)(method)


def serve(test, server):
    """Serve in a daemon thread until test cleanup and return the port.

    Cleanup also waits, up to 5 s in total, for the threads started since this call,
    so request handlers and background jobs stop using the test's files and database.
    """
    before = set(threading.enumerate())

    def stop():
        server.shutdown()
        deadline = time.monotonic() + 5
        for thread in set(threading.enumerate()) - before:
            thread.join(max(0, deadline - time.monotonic()))
        server.server_close()

    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
    test.addCleanup(stop)
    return server.server_address[1]


def close_idle_connections():
    """The pool keeps connections per URL, and every test schema has its own URL.

    Idle ones would otherwise use up the server's max_connections.
    """
    with database._pool.lock:
        idle = [conn for conns in database._pool.idle.values() for conn in conns]
        database._pool.idle.clear()
    for conn in idle:
        conn.close()
