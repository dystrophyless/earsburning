"""One-time email codes: only hashes stored, 10-minute expiry, 5 attempts, resend once a minute."""
from contextlib import closing
import hashlib
import hmac
import math
import secrets
import time

from . import db as database
from .account_guard import hold_email
from .db import connect

CODE_SECONDS, MAX_ATTEMPTS, RESEND_SECONDS = 10 * 60, 5, 60
SEND_LIMIT, SEND_WINDOW = 5, 3600


class TooMany(Exception):
    pass


class EmailSendLimited(TooMany):
    def __init__(self, message="Too many signup emails", *, retry_after=RESEND_SECONDS):
        super().__init__(message)
        self.retry_after = int(retry_after)


def _code_hash(email, code):
    return hashlib.sha256(f"{email}:{code}".encode()).hexdigest()


def ensure_email_sends(db):
    db.execute("""CREATE TABLE IF NOT EXISTS signup_email_sends (
        id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT NOT NULL, at REAL NOT NULL)""")
    db.execute("CREATE INDEX IF NOT EXISTS signup_email_sends_email_at ON signup_email_sends (email, at)")


def reserve_email_send(db, email, now):
    """Check cooldown and rolling hourly cap inside a write-locked transaction, then record one send."""
    cutoff = now - SEND_WINDOW
    db.execute("DELETE FROM signup_email_sends WHERE at<=?", (cutoff,))
    rows = db.execute("SELECT at FROM signup_email_sends WHERE email=? AND at>? ORDER BY at ASC",
                      (email, cutoff)).fetchall()
    wait = 0
    if rows:
        latest = rows[-1][0]
        if now - latest < RESEND_SECONDS:
            wait = max(wait, math.ceil(latest + RESEND_SECONDS - now))
        if len(rows) >= SEND_LIMIT:
            oldest = rows[0][0]
            wait = max(wait, math.ceil(oldest + SEND_WINDOW - now))
    if wait > 0:
        raise EmailSendLimited(retry_after=wait)
    db.execute("INSERT INTO signup_email_sends (email, at) VALUES (?, ?)", (email, now))


def record_email_send(db, email, now):
    """Record a legacy verification send in the shared ledger without rejecting immediate test starts."""
    cutoff = now - SEND_WINDOW
    db.execute("DELETE FROM signup_email_sends WHERE at<=?", (cutoff,))
    db.execute("INSERT INTO signup_email_sends (email, at) VALUES (?, ?)", (email, now))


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
        ensure_email_sends(db)

    def pending(self, email):
        with closing(connect(self.path)) as db:
            return db.execute("SELECT 1 FROM email_codes WHERE email=?", (email,)).fetchone() is not None

    def start(self, email):
        """Mark the address unverified and send a fresh code."""
        self._issue(email, enforce_send_limit=False)

    def resend(self, email):
        """Send a new code; TooMany if the last one went out under a minute ago or hourly cap hit. False if verified."""
        now = self.clock()
        code = f"{secrets.randbelow(10 ** 6):06d}"
        with closing(connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT sent FROM email_codes WHERE email=?", (email,)).fetchone()
            if row is None:
                return False
            if now - row[0] < RESEND_SECONDS:
                raise EmailSendLimited(retry_after=math.ceil(row[0] + RESEND_SECONDS - now))
            reserve_email_send(db, email, now)
            hold_email(db, email)
            db.execute("""INSERT INTO email_codes VALUES (?, ?, ?, 0, ?) ON CONFLICT(email) DO UPDATE SET
                hash=excluded.hash, expires=excluded.expires, attempts=0, sent=excluded.sent""",
                       (email, _code_hash(email, code), now + CODE_SECONDS, now))
        self.mailer.send_code(email, code)
        return True

    def _issue(self, email, *, enforce_send_limit=True):
        code = f"{secrets.randbelow(10 ** 6):06d}"
        now = self.clock()
        with closing(connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if enforce_send_limit:
                reserve_email_send(db, email, now)
            else:
                record_email_send(db, email, now)
            hold_email(db, email)
            db.execute("""INSERT INTO email_codes VALUES (?, ?, ?, 0, ?) ON CONFLICT(email) DO UPDATE SET
                hash=excluded.hash, expires=excluded.expires, attempts=0, sent=excluded.sent""",
                       (email, _code_hash(email, code), now + CODE_SECONDS, now))
        self.mailer.send_code(email, code)

    def check(self, email, code):
        """Return 'ok', 'wrong' or 'expired'. TooMany after MAX_ATTEMPTS wrong codes."""
        now = self.clock()
        with closing(connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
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
