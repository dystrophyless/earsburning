"""Test helpers for the two orders of account cleanup and guarded writes."""
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from threading import Event, get_ident
from unittest.mock import patch

from . import account_guard, db as database
from .auth import _hash


@contextmanager
def paused_writer(fn):
    """Run fn in a worker, yielding its future while the account hold is paused."""
    reached, resume = Event(), Event()
    writer = None

    def after_hold():
        if get_ident() == writer:
            reached.set()
            if not resume.wait(15):
                raise AssertionError("Account writer was not released")

    def run():
        nonlocal writer
        writer = get_ident()
        return fn()

    with patch.object(account_guard, "_after_hold", after_hold), ThreadPoolExecutor(1) as pool:
        future = pool.submit(run)
        future.add_done_callback(lambda _: reached.set())
        try:
            if not reached.wait(10):
                raise AssertionError("Account writer did not reach its hold")
            if future.done():
                future.result()
                raise AssertionError("Account writer finished without pausing at its hold")
            yield future
        finally:
            resume.set()


def _delete_account(db, account):
    lock = " FOR UPDATE" if getattr(db, "dialect", "sqlite") == "postgres" else ""
    row = db.execute("SELECT email FROM users WHERE account=?" + lock, (account,)).fetchone()
    if row is None:
        raise AssertionError("Test account does not exist")
    tables = account_guard._tables(db)
    for table in account_guard.AUTH_BY_EMAIL:
        if table in tables:
            db.execute(f"DELETE FROM {table} WHERE email=?", (row[0],))
    for table in account_guard.AUTH_BY_ACCOUNT:
        if table in tables:
            db.execute(f"DELETE FROM {table} WHERE account=?", (account,))
    db.execute("DELETE FROM users WHERE account=?", (account,))


@contextmanager
def deleting(path, account):
    """Yield after deleting a fixture user inside an open cleanup-style transaction."""
    with closing(database.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        _delete_account(db, account)
        yield db


def replacing(path, email):
    """Replace a fixture user with a fresh account and the password 'replacement'."""
    salt = secrets.token_bytes(16)
    digest = _hash("replacement", salt)
    replacement = "u" + secrets.token_hex(8)
    with closing(database.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        old, = db.execute("SELECT account FROM users WHERE email=?", (email,)).fetchone()
        _delete_account(db, old)
        db.execute("INSERT INTO users VALUES (?, ?, ?, ?, ?)", (email, replacement, salt, digest, time.time()))
    return replacement
