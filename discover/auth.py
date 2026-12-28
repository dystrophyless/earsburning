"""Email and password sign-in with server-side sessions in the Discover database."""
from collections import deque
from contextlib import closing, contextmanager
import hashlib
import hmac
import re
import secrets
import threading
import time

from . import db as database
from .account_guard import AccountGone, hold_account, hold_email
from .db import connect

ITERATIONS = 200_000
SESSION_SECONDS = 7 * 24 * 3600
LOCK_FAILURES, LOCK_SECONDS = 5, 15 * 60
SIGNUP_LIMIT, SIGNUP_WINDOW = 5, 3600
EMAIL_RE = re.compile(r"[^@\s]{1,64}@[^@\s.]+(\.[^@\s.]+)+")


class Locked(Exception):
    pass


class SignupLimited(Locked):
    pass


class SignupLimiter:
    """In-memory rolling window of signups per client key. Thread-safe, per process."""

    def __init__(self, limit=SIGNUP_LIMIT, window=SIGNUP_WINDOW, clock=time.monotonic):
        self.limit, self.window, self.clock = limit, window, clock
        self._slots, self._lock, self._next = {}, threading.Lock(), 0

    def reserve(self, key):
        """Take a slot for key and return its token (truthy), or None when the window is full."""
        with self._lock:
            now = self.clock()
            slots = self._slots.setdefault(key, deque())
            while slots and slots[0][1] <= now - self.window:
                slots.popleft()
            if len(slots) >= self.limit:
                return None
            self._next += 1
            slots.append((self._next, now))
            return self._next

    def release(self, key, token):
        """Give back the slot that reserve returned token for; a no-op once it expired."""
        with self._lock:
            slots = self._slots.get(key)
            if slots:
                for slot in slots:
                    if slot[0] == token:
                        slots.remove(slot)
                        break
                if not slots:
                    del self._slots[key]


class DatabaseSignupLimiter:
    @staticmethod
    def admit(db, keys, now):
        """Reserve slots in the caller's write-locked signup transaction."""
        cutoff = now - SIGNUP_WINDOW
        db.execute("DELETE FROM signup_slots WHERE at<=?", (cutoff,))
        for key in keys:
            count = db.execute("SELECT COUNT(*) FROM signup_slots WHERE client=? AND at>?",
                               (key, cutoff)).fetchone()[0]
            if count >= SIGNUP_LIMIT:
                raise SignupLimited()
        db.executemany("INSERT INTO signup_slots (client, at) VALUES (?, ?)",
                       [(key, now) for key in keys])


@contextmanager
def _write(path, *, lock=True):
    """Commit a write transaction, optionally taking the shared write lock up front."""
    with closing(connect(path)) as db, db:
        if lock:
            db.execute("BEGIN IMMEDIATE")
        yield db


def _after_verify():
    """Test hook between password verification and the final write transaction."""


def _hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)


def _token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


UTM_NAMES = ("utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content")


def normalize_email(email):
    """Strip, lowercase and validate a signup email address."""
    if not isinstance(email, str):
        raise ValueError("Invalid email")
    normalized = email.strip().lower()
    if len(normalized) > 254 or not EMAIL_RE.fullmatch(normalized):
        raise ValueError("Invalid email")
    normalized.encode("utf-8")
    return normalized


def validate_password(password):
    """Validate signup password length and UTF-8 encodability."""
    if not isinstance(password, str) or len(password) < 8 or len(password) > 1024:
        raise ValueError("Invalid password")
    password.encode("utf-8")
    return password


def clean_attribution(attribution):
    """Return validated referral and UTM fields, or None values for invalid entries."""
    out = {"ref": None, **{name: None for name in UTM_NAMES}}
    if not isinstance(attribution, dict):
        return out
    ref = attribution.get("ref")
    if isinstance(ref, str) and len(ref) <= 64 and ref.isprintable() and ref.strip():
        out["ref"] = ref
    for name in UTM_NAMES:
        value = attribution.get(name)
        if isinstance(value, str) and len(value) <= 128 and value.isprintable() and value.strip():
            out[name] = value.strip()
    return out


def _client_keys(client):
    return (client,) if isinstance(client, str) else tuple(dict.fromkeys(client or ()))


class Auth:
    def __init__(self, path, clock=time.time, signup_limiter=None):
        self.path, self.clock = path, clock
        self.signup_limiter = signup_limiter
        if not database.once(path, "auth", self._create):
            with _write(path) as db:
                self._create(db)
        # Spent on unknown emails so both login failures take similar time.
        self._dummy = _hash("x", b"\0" * 16)

    @staticmethod
    def _create(db):
        db.execute("""CREATE TABLE IF NOT EXISTS users (
            email TEXT PRIMARY KEY, account TEXT NOT NULL UNIQUE,
            salt BLOB NOT NULL, hash BLOB NOT NULL, created REAL NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS sessions (
            token TEXT PRIMARY KEY, email TEXT NOT NULL, expires REAL NOT NULL)""")
        # Kept apart from sessions so the previous release's three-value session insert still works.
        db.execute("""CREATE TABLE IF NOT EXISTS signup_sessions (
            token_hash TEXT PRIMARY KEY, account TEXT NOT NULL, created REAL NOT NULL)""")
        db.execute("CREATE TABLE IF NOT EXISTS login_failures (email TEXT NOT NULL, at REAL NOT NULL)")
        db.execute("""CREATE TABLE IF NOT EXISTS signup_slots (
            id INTEGER PRIMARY KEY AUTOINCREMENT, client TEXT NOT NULL, at REAL NOT NULL)""")
        db.execute("CREATE INDEX IF NOT EXISTS signup_slots_client_at ON signup_slots (client, at)")

        db.execute("""CREATE TABLE IF NOT EXISTS referral_codes (
    account TEXT PRIMARY KEY, code TEXT NOT NULL UNIQUE)""")
        db.execute("""CREATE TABLE IF NOT EXISTS signup_attribution (
    account TEXT PRIMARY KEY, ref TEXT, utm_source TEXT, utm_medium TEXT,
    utm_campaign TEXT, utm_term TEXT, utm_content TEXT)""")

    def referral_code(self, account):
        with _write(self.path) as db:
            hold_account(db, account)
            db.execute("INSERT INTO referral_codes VALUES (?, ?) ON CONFLICT (account) DO NOTHING",
                       (account, secrets.token_urlsafe(16)))
            return db.execute("SELECT code FROM referral_codes WHERE account=?", (account,)).fetchone()[0]

    def _session(self, db, email, *, signup_account=None):
        token = secrets.token_urlsafe(32)
        token_hash = _token_hash(token)
        db.execute("INSERT INTO sessions VALUES (?, ?, ?)", (token_hash, email, self.clock() + SESSION_SECONDS))
        if signup_account is not None:
            db.execute("INSERT INTO signup_sessions VALUES (?, ?, ?)", (token_hash, signup_account, self.clock()))
        return token

    def signup(self, email, password, attribution=None, client=None):
        """Return (email, token). ValueError on invalid input, KeyError if taken.

        With client keys, every key must have quota; SignupLimited beyond it.
        """
        try:
            email = normalize_email(email)
            validate_password(password)
        except ValueError:
            raise ValueError("Invalid email or password") from None
        keys = _client_keys(client)
        if self.signup_limiter is None or not keys:
            return self._signup(email, password, attribution, keys)

        reservations = []
        try:
            for key in keys:
                token = self.signup_limiter.reserve(key)
                if not token:
                    raise SignupLimited()
                reservations.append((key, token))
            return self._signup(email, password, attribution, ())
        except BaseException:
            for key, token in reservations:
                self.signup_limiter.release(key, token)
            raise

    def _signup(self, email, password, attribution, keys):
        salt = secrets.token_bytes(16)
        digest = _hash(password, salt)
        with _write(self.path, lock=bool(keys)) as db:
            now = self.clock()
            if keys:
                DatabaseSignupLimiter.admit(db, keys, now)
            account = self._insert_user(db, email, salt, digest, attribution, now)
            return email, self._session(db, email, signup_account=account)

    @staticmethod
    def _insert_user(db, email, salt, digest, attribution, now):
        account = "u" + secrets.token_hex(8)
        try:
            db.execute("INSERT INTO users VALUES (?, ?, ?, ?, ?)", (email, account, salt, digest, now))
        except database.IntegrityError:
            raise KeyError("Email taken") from None
        if attribution:
            ref = attribution.get("ref")
            if not isinstance(ref, str) or len(ref) > 64 or not db.execute(
                    "SELECT 1 FROM referral_codes WHERE code=?", (ref,)).fetchone():
                ref = None
            tags = []
            for name in ("utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content"):
                value = attribution.get(name)
                tags.append(value.strip() if isinstance(value, str) and len(value) <= 128
                            and value.isprintable() and value.strip() else None)
            if ref or any(tags):
                db.execute("INSERT INTO signup_attribution VALUES (?, ?, ?, ?, ?, ?, ?)",
                           (account, ref, *tags))
        return account

    def _reserve_failure(self, email):
        """Record a failure for email before its password is checked; Locked at the limit.

        The count and the insert share one write-locked transaction, so parallel
        requests cannot all pass the check. A success later deletes the rows.
        """
        now = self.clock()
        with _write(self.path) as db:
            failures = db.execute("SELECT COUNT(*) FROM login_failures WHERE email=? AND at>?",
                                  (email, now - LOCK_SECONDS)).fetchone()[0]
            if failures >= LOCK_FAILURES:
                raise Locked(email)
            db.execute("DELETE FROM login_failures WHERE at<=?", (now - LOCK_SECONDS,))
            db.execute("INSERT INTO login_failures VALUES (?, ?)", (email, now))

    def login(self, email, password):
        """Return (email, token) or None. Raises Locked after repeated failures."""
        if not isinstance(email, str) or not isinstance(password, str) or len(password) > 1024:
            return None
        email = email.strip().lower()
        self._reserve_failure(email)
        with closing(connect(self.path)) as db:
            row = db.execute("SELECT salt, hash, account FROM users WHERE email=?", (email,)).fetchone()
        ok = row is not None and hmac.compare_digest(_hash(password, bytes(row[0])), bytes(row[1]))
        if row is None:
            hmac.compare_digest(_hash(password, b"\0" * 16), self._dummy)
        if not ok:
            return None
        _after_verify()
        try:
            with _write(self.path) as db:
                if hold_email(db, email) != row[2]:
                    return None
                db.execute("DELETE FROM login_failures WHERE email=?", (email,))
                return email, self._session(db, email)
        except AccountGone:
            return None

    def change_password(self, token, current, new):
        """Replace the password of the session's account and revoke its other sessions.

        Returns True on success, False when the session is unknown or the current
        password is wrong. ValueError for an invalid new password, Locked after
        repeated wrong current passwords (shared with sign-in failures).
        """
        found = self.lookup(token)
        if found is None:
            return False
        if not isinstance(current, str) or not isinstance(new, str) or len(current) > 1024:
            raise ValueError("Invalid input")
        if len(new) < 8 or len(new) > 1024:
            raise ValueError("Invalid password")
        email, account = found
        self._reserve_failure(email)
        with closing(connect(self.path)) as db:
            row = db.execute("SELECT salt, hash FROM users WHERE email=? AND account=?",
                             (email, account)).fetchone()
        if row is None or not hmac.compare_digest(_hash(current, bytes(row[0])), bytes(row[1])):
            return False
        _after_verify()
        salt = secrets.token_bytes(16)
        new_digest = _hash(new, salt)
        try:
            with _write(self.path) as db:
                if hold_email(db, email) != account:
                    return False
                db.execute("UPDATE users SET salt=?, hash=? WHERE account=?", (salt, new_digest, account))
                db.execute("DELETE FROM login_failures WHERE email=?", (email,))
                db.execute("DELETE FROM sessions WHERE email=? AND token<>?", (email, _token_hash(token)))
        except AccountGone:
            return False
        return True

    def lookup(self, token):
        """Return (email, account) for a live session token, else None."""
        if not isinstance(token, str) or not token or len(token) > 128:
            return None
        with closing(connect(self.path)) as db:
            return db.execute("""SELECT u.email, u.account FROM sessions s JOIN users u ON u.email=s.email
                WHERE s.token=? AND s.expires>?""", (_token_hash(token), self.clock())).fetchone()

    def logout(self, token):
        if isinstance(token, str) and token:
            with closing(connect(self.path)) as db, db:
                db.execute("DELETE FROM sessions WHERE token=?", (_token_hash(token),))

    def account(self, email):
        with closing(connect(self.path)) as db:
            row = db.execute("SELECT account FROM users WHERE email=?", (email.strip().lower(),)).fetchone()
        return row and row[0]
