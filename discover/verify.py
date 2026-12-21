"""One-time email codes: only hashes stored, 10-minute expiry, 5 attempts, resend once a minute."""
from contextlib import closing
import hashlib
import hmac
import secrets
import time

from . import db as database
from .account_guard import hold_email
from .db import connect

CODE_SECONDS, MAX_ATTEMPTS, RESEND_SECONDS = 10 * 60, 5, 60


class TooMany(Exception):
    pass


def _code_hash(email, code):
    return hashlib.sha256(f"{email}:{code}".encode()).hexdigest()


class Verifier:
    def __init__(self, path, mailer, clock=time.time):
        self.path, self.mailer, self.clock = path, mailer, clock
        if not database.once(path, "verify", self._create):
            with closing(connect(path)) as db, db:
                self._create(db)

    @staticmethod
    def _create(db):
        db.execute("""CREATE TABLE IF NOT EXISTS email_codes (
            email TEXT PRIMARY KEY, hash TEXT NOT NULL, expires REAL NOT NULL,
            attempts INTEGER NOT NULL, sent REAL NOT NULL)""")

    def pending(self, email):
        with closing(connect(self.path)) as db:
            return db.execute("SELECT 1 FROM email_codes WHERE email=?", (email,)).fetchone() is not None

    def start(self, email):
        """Mark the address unverified and send a fresh code."""
        self._issue(email)

    def resend(self, email):
        """Send a new code; TooMany if the last one went out under a minute ago. False if verified."""
        with closing(connect(self.path)) as db:
            row = db.execute("SELECT sent FROM email_codes WHERE email=?", (email,)).fetchone()
        if row is None:
            return False
        if self.clock() - row[0] < RESEND_SECONDS:
            raise TooMany(email)
        self._issue(email)
        return True

    def _issue(self, email):
        code = f"{secrets.randbelow(10 ** 6):06d}"
        now = self.clock()
        with closing(connect(self.path)) as db, db:
            hold_email(db, email)
            db.execute("""INSERT INTO email_codes VALUES (?, ?, ?, 0, ?) ON CONFLICT(email) DO UPDATE SET
                hash=excluded.hash, expires=excluded.expires, attempts=0, sent=excluded.sent""",
                       (email, _code_hash(email, code), now + CODE_SECONDS, now))
        self.mailer.send_code(email, code)

    def check(self, email, code):
        """Return 'ok', 'wrong' or 'expired'. TooMany after MAX_ATTEMPTS wrong codes."""
        now = self.clock()
        with closing(connect(self.path)) as db, db:
            row = db.execute("SELECT hash, expires, attempts FROM email_codes WHERE email=?",
                             (email,)).fetchone()
            if row is None:
                return "ok"
            if row[2] >= MAX_ATTEMPTS:
                raise TooMany(email)
            if row[1] <= now:
                return "expired"
            given = code if isinstance(code, str) and len(code) == 6 and code.isdigit() else ""
            if given and hmac.compare_digest(_code_hash(email, given), row[0]):
                db.execute("DELETE FROM email_codes WHERE email=?", (email,))
                return "ok"
            db.execute("UPDATE email_codes SET attempts=attempts+1 WHERE email=?", (email,))
            return "wrong"
