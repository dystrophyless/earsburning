"""Email-first signup enrollments, shared start/send quotas and atomic completion."""
from dataclasses import dataclass
import hashlib
import hmac
import math
import secrets
import time

from . import db as database
from .auth import (
    DatabaseSignupLimiter,
    SignupLimited,
    UTM_NAMES,
    _client_keys,
    _hash,
    _write,
    clean_attribution,
    normalize_email,
    validate_password,
)
from .db import connect
from .mailer import MailError, MailDefinite, MailAmbiguous, code_message, existing_account_message
from .verify import (
    CODE_SECONDS,
    EmailSendLimited as EmailSendLimited,
    MAX_ATTEMPTS,
    RESEND_SECONDS,
    SEND_WINDOW,
    TooMany,
    ensure_email_sends,
    reserve_email_send,
)
from contextlib import closing

SIGNUP_COOKIE = "eb_signup"
SIGNUP_HEADER = "X-Signup-Enrollment-Id"
PASSWORD_WINDOW_SECONDS = 15 * 60
ENROLLMENT_SECONDS = 3600
EXPIRED_GRACE_SECONDS = 3600
START_LIMIT = 5
START_WINDOW = 3600


class SignupError(Exception):
    pass


class EnrollmentIdRequired(SignupError):
    pass


class EnrollmentMissing(SignupError):
    pass


class EnrollmentChanged(SignupError):
    pass


class EnrollmentExpired(SignupError):
    pass


class EnrollmentUsed(SignupError):
    pass


class EnrollmentNotVerified(SignupError):
    pass


class SignupStartLimited(SignupLimited):
    def __init__(self, message="Too many signup requests", *, retry_after=START_WINDOW):
        super().__init__(message)
        self.retry_after = int(retry_after)


class DeliveryFailed(SignupError):
    def __init__(
        self,
        message="Could not send email",
        *,
        ambiguous=False,
        enrollment_id=None,
        cookie=None,
        email=None,
        resend_at=None,
    ):
        super().__init__(message)
        self.ambiguous = bool(ambiguous)
        self.enrollment_id = enrollment_id
        self.cookie = cookie
        self.email = email
        self.resend_at = resend_at


@dataclass(frozen=True)
class StatusResult:
    stage: str
    enrollment_id: str | None = None
    email: str | None = None
    resend_at: float | None = None
    code_expires_at: float | None = None
    password_expires_at: float | None = None


@dataclass(frozen=True)
class StartResult:
    stage: str
    enrollment_id: str
    cookie: str | None
    email: str
    resend_at: float
    code_expires_at: float


@dataclass(frozen=True)
class VerifyResult:
    status: str
    stage: str
    enrollment_id: str
    email: str
    password_expires_at: float | None = None
    attempts_remaining: int | None = None


@dataclass(frozen=True)
class CompleteResult:
    email: str
    account: str
    token: str


def _cookie_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _enrollment_code_hash(enrollment_id, email, code):
    return hashlib.sha256(f"{enrollment_id}:{email}:{code}".encode()).hexdigest()


def _valid_cookie(token):
    return isinstance(token, str) and 1 <= len(token) <= 128


def _require_enrollment_id(enrollment_id):
    if not isinstance(enrollment_id, str) or not enrollment_id or len(enrollment_id) > 128:
        raise EnrollmentIdRequired("Enrollment ID required")
    return enrollment_id


def _reserve_start_slots(db, keys, now):
    if not keys:
        return
    cutoff = now - START_WINDOW
    db.execute("DELETE FROM signup_start_slots WHERE at<=?", (cutoff,))
    wait = 0
    for key in keys:
        rows = db.execute("SELECT at FROM signup_start_slots WHERE client=? AND at>? ORDER BY at ASC",
                          (key, cutoff)).fetchall()
        if len(rows) >= START_LIMIT:
            oldest = rows[0][0]
            wait = max(wait, math.ceil(oldest + START_WINDOW - now))
    if wait > 0:
        raise SignupStartLimited(retry_after=wait)
    db.executemany("INSERT INTO signup_start_slots (client, at) VALUES (?, ?)",
                   [(key, now) for key in keys])


def _prune(db, now):
    db.execute("DELETE FROM signup_start_slots WHERE at<=?", (now - START_WINDOW,))
    db.execute("DELETE FROM signup_email_sends WHERE at<=?", (now - SEND_WINDOW,))
    db.execute("DELETE FROM signup_enrollments WHERE expires_at<=?", (now,))


class SignupStore:
    def __init__(self, path, auth, mailer, clock=time.time, app_url=""):
        self.path = path
        self.auth = auth
        self.mailer = mailer
        self.clock = clock
        self.app_url = app_url
        if not database.once(path, "signup", self._create):
            with _write(path) as db:
                self._create(db)
        # Used when verifying an existing-account enrollment so timing matches a code check.
        self._dummy_code_hash = _enrollment_code_hash("dummy", "dummy@example.test", "000000")

    @staticmethod
    def _create(db):
        db.execute("""CREATE TABLE IF NOT EXISTS signup_enrollments (
            enrollment_id TEXT PRIMARY KEY,
            cookie_hash TEXT NOT NULL UNIQUE,
            email TEXT NOT NULL,
            kind TEXT NOT NULL CHECK (kind IN ('new', 'existing')),
            stage TEXT NOT NULL CHECK (stage IN ('code', 'password', 'consumed', 'revoked')),
            code_hash TEXT,
            code_expires REAL,
            attempts INTEGER NOT NULL DEFAULT 0,
            resend_at REAL NOT NULL,
            verified_at REAL,
            password_expires REAL,
            ref TEXT,
            utm_source TEXT,
            utm_medium TEXT,
            utm_campaign TEXT,
            utm_term TEXT,
            utm_content TEXT,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL,
            expires_at REAL NOT NULL)""")
        db.execute("CREATE INDEX IF NOT EXISTS signup_enrollments_email_idx ON signup_enrollments (email)")
        db.execute("CREATE INDEX IF NOT EXISTS signup_enrollments_expires_at_idx ON signup_enrollments (expires_at)")
        db.execute("""CREATE TABLE IF NOT EXISTS signup_start_slots (
            id INTEGER PRIMARY KEY AUTOINCREMENT, client TEXT NOT NULL, at REAL NOT NULL)""")
        db.execute("CREATE INDEX IF NOT EXISTS signup_start_slots_client_at ON signup_start_slots (client, at)")
        ensure_email_sends(db)

    def _has_table(self, db, name):
        if getattr(db, "dialect", "sqlite") == "postgres":
            return db.execute("SELECT to_regclass(?) IS NOT NULL", (name,)).fetchone()[0]
        return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None

    def _account_kind(self, db, email):
        """Return (kind, unverified) without leaking account existence publicly."""
        row = db.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone()
        if row is None:
            return "new", False
        unverified = False
        if self._has_table(db, "email_codes"):
            unverified = db.execute("SELECT 1 FROM email_codes WHERE email=?", (email,)).fetchone() is not None
        return "existing", unverified

    def _load_for_cookie(self, db, cookie_token):
        if not _valid_cookie(cookie_token):
            return None
        return db.execute("""SELECT enrollment_id, email, kind, stage, code_hash, code_expires,
                attempts, resend_at, verified_at, password_expires,
                ref, utm_source, utm_medium, utm_campaign, utm_term, utm_content, expires_at
            FROM signup_enrollments WHERE cookie_hash=?""", (_cookie_hash(cookie_token),)).fetchone()

    def _match_enrollment(self, db, cookie_token, enrollment_id, *, allow_missing=False):
        row = self._load_for_cookie(db, cookie_token)
        if row is None:
            if allow_missing:
                return None
            raise EnrollmentMissing("No active signup enrollment")
        # compare_digest accepts only ASCII text, and the header can carry any Latin-1 character.
        if not hmac.compare_digest(row[0].encode(), enrollment_id.encode("utf-8", "surrogatepass")):
            raise EnrollmentChanged("Signup enrollment changed")
        return row

    def _dispatch(self, email, kind, unverified, code, delivery_id):
        if kind == "new":
            subject, text, html = code_message(code)
        else:
            subject, text, html = existing_account_message(self.app_url, unverified=unverified)
        self.mailer.send_message(email, subject, text, html, idempotency_key=delivery_id)

    def _clear_challenge_if_current(self, enrollment_id, code_expires):
        """Drop a rejected challenge. Matched by expiry because existing accounts have no code hash."""
        with _write(self.path) as db:
            db.execute("""UPDATE signup_enrollments
                SET code_hash=NULL, code_expires=NULL, updated_at=?
                WHERE enrollment_id=? AND stage='code' AND code_expires=?""",
                       (self.clock(), enrollment_id, code_expires))

    def status(self, cookie_token):
        if not _valid_cookie(cookie_token):
            return StatusResult(stage="idle")
        now = self.clock()
        with closing(connect(self.path)) as db:
            row = self._load_for_cookie(db, cookie_token)
            # Another enrollment may have created the account, which ends this one's password step.
            ended = row is not None and row[3] == "password" and self._account_kind(db, row[1])[0] == "existing"
        if row is None or ended or now >= row[16] or row[3] in ("consumed", "revoked"):
            return StatusResult(stage="idle")
        enrollment_id, email, _, stage, _, code_expires, _, resend_at, _, password_expires = row[:10]
        if stage == "code":
            return StatusResult(
                stage="code",
                enrollment_id=enrollment_id,
                email=email,
                resend_at=resend_at,
                code_expires_at=code_expires,
            )
        if stage == "password":
            if password_expires is None or now >= password_expires:
                return StatusResult(
                    stage="expired",
                    enrollment_id=enrollment_id,
                    email=email,
                    password_expires_at=password_expires,
                )
            return StatusResult(
                stage="password",
                enrollment_id=enrollment_id,
                email=email,
                password_expires_at=password_expires,
            )
        return StatusResult(stage="idle")

    def start(self, email, attribution=None, *, client=None, previous_cookie=None):
        email = normalize_email(email)
        if "\0" in email:  # PostgreSQL text cannot hold NUL
            raise ValueError("Invalid email")
        attr = clean_attribution(attribution)
        keys = _client_keys(client)
        enrollment_id = "enr_" + secrets.token_urlsafe(18)
        cookie_token = secrets.token_urlsafe(32)
        cookie_digest = _cookie_hash(cookie_token)
        code = f"{secrets.randbelow(10 ** 6):06d}"
        delivery_id = "signup/" + secrets.token_hex(16)
        with _write(self.path) as db:
            now = self.clock()
            _prune(db, now)
            _reserve_start_slots(db, keys, now)
            reserve_email_send(db, email, now)
            kind, unverified = self._account_kind(db, email)
            code_hash = _enrollment_code_hash(enrollment_id, email, code) if kind == "new" else None
            code_expires = now + CODE_SECONDS
            resend_at = now + RESEND_SECONDS
            expires_at = now + ENROLLMENT_SECONDS
            if _valid_cookie(previous_cookie):
                db.execute("""UPDATE signup_enrollments
                    SET stage='revoked', code_hash=NULL, code_expires=NULL, password_expires=NULL,
                        updated_at=?, expires_at=?
                    WHERE cookie_hash=? AND stage IN ('code', 'password')""",
                           (now, now + EXPIRED_GRACE_SECONDS, _cookie_hash(previous_cookie)))
            db.execute("""INSERT INTO signup_enrollments (
                enrollment_id, cookie_hash, email, kind, stage, code_hash, code_expires,
                attempts, resend_at, verified_at, password_expires,
                ref, utm_source, utm_medium, utm_campaign, utm_term, utm_content,
                created_at, updated_at, expires_at
            ) VALUES (?, ?, ?, ?, 'code', ?, ?, 0, ?, NULL, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                       (enrollment_id, cookie_digest, email, kind, code_hash, code_expires,
                        resend_at, attr["ref"], *(attr[name] for name in UTM_NAMES),
                        now, now, expires_at))
        try:
            self._dispatch(email, kind, unverified, code, delivery_id)
        except MailDefinite:
            self._clear_challenge_if_current(enrollment_id, code_expires)
            raise DeliveryFailed(
                "Could not send the code, try again later",
                ambiguous=False,
                enrollment_id=enrollment_id,
                cookie=cookie_token,
                email=email,
                resend_at=resend_at,
            ) from None
        except (MailAmbiguous, MailError):
            raise DeliveryFailed(
                "Could not confirm email delivery, try again later",
                ambiguous=True,
                enrollment_id=enrollment_id,
                cookie=cookie_token,
                email=email,
                resend_at=resend_at,
            ) from None
        return StartResult(
            stage="code",
            enrollment_id=enrollment_id,
            cookie=cookie_token,
            email=email,
            resend_at=resend_at,
            code_expires_at=code_expires,
        )

    def resend(self, cookie_token, enrollment_id):
        enrollment_id = _require_enrollment_id(enrollment_id)
        code = f"{secrets.randbelow(10 ** 6):06d}"
        delivery_id = "signup/" + secrets.token_hex(16)
        with _write(self.path) as db:
            now = self.clock()
            _prune(db, now)
            row = self._match_enrollment(db, cookie_token, enrollment_id)
            _, email, _, stage, _, _, _, _, _, _ = row[:10]
            if stage == "consumed":
                raise EnrollmentUsed("Signup enrollment already used")
            if stage == "revoked":
                raise EnrollmentMissing("No active signup enrollment")
            if stage != "code":
                raise EnrollmentExpired("Email verification already completed or expired")
            reserve_email_send(db, email, now)
            kind, unverified = self._account_kind(db, email)
            code_hash = _enrollment_code_hash(enrollment_id, email, code) if kind == "new" else None
            code_expires = now + CODE_SECONDS
            resend_at = now + RESEND_SECONDS
            expires_at = max(row[16], now + ENROLLMENT_SECONDS)
            db.execute("""UPDATE signup_enrollments
                SET kind=?, code_hash=?, code_expires=?, attempts=0, resend_at=?,
                    updated_at=?, expires_at=?
                WHERE enrollment_id=? AND stage='code'""",
                       (kind, code_hash, code_expires, resend_at, now, expires_at, enrollment_id))
        try:
            self._dispatch(email, kind, unverified, code, delivery_id)
        except MailDefinite:
            self._clear_challenge_if_current(enrollment_id, code_expires)
            raise DeliveryFailed(
                "Could not send the code, try again later",
                ambiguous=False,
                enrollment_id=enrollment_id,
                email=email,
                resend_at=resend_at,
            ) from None
        except (MailAmbiguous, MailError):
            raise DeliveryFailed(
                "Could not confirm email delivery, try again later",
                ambiguous=True,
                enrollment_id=enrollment_id,
                email=email,
                resend_at=resend_at,
            ) from None
        return StartResult(
            stage="code",
            enrollment_id=enrollment_id,
            cookie=None,
            email=email,
            resend_at=resend_at,
            code_expires_at=code_expires,
        )

    def verify(self, cookie_token, enrollment_id, code):
        enrollment_id = _require_enrollment_id(enrollment_id)
        with _write(self.path) as db:
            now = self.clock()
            row = self._match_enrollment(db, cookie_token, enrollment_id)
            _, email, kind, stage, code_hash, code_expires, attempts, _, _, password_expires = row[:10]
            if stage == "consumed":
                raise EnrollmentUsed("Signup enrollment already used")
            if stage == "revoked":
                raise EnrollmentMissing("No active signup enrollment")
            if stage == "password":
                if self._account_kind(db, email)[0] == "existing":
                    raise EnrollmentUsed("Signup enrollment already used")
                if password_expires is None or now >= password_expires:
                    raise EnrollmentExpired("Email verification expired")
                return VerifyResult(
                    status="ok",
                    stage="password",
                    enrollment_id=enrollment_id,
                    email=email,
                    password_expires_at=password_expires,
                )
            if attempts >= MAX_ATTEMPTS:
                raise TooMany("Too many attempts, ask for a new code")
            if code_expires is None or now >= code_expires:
                return VerifyResult(
                    status="expired",
                    stage="code",
                    enrollment_id=enrollment_id,
                    email=email,
                )
            given = code if isinstance(code, str) and len(code) == 6 and code.isdigit() else ""
            if given:
                expected = code_hash if (kind == "new" and code_hash is not None) else self._dummy_code_hash
                matched = hmac.compare_digest(_enrollment_code_hash(enrollment_id, email, given), expected)
                if kind == "new" and code_hash is not None and matched:
                    # Another enrollment may have created the account since this code was sent.
                    if self._account_kind(db, email)[0] == "existing":
                        db.execute("""UPDATE signup_enrollments SET kind='existing', code_hash=NULL
                            WHERE enrollment_id=? AND stage='code'""", (enrollment_id,))
                        matched = False
                if kind == "new" and code_hash is not None and matched:
                    password_expires = now + PASSWORD_WINDOW_SECONDS
                    expires_at = password_expires + EXPIRED_GRACE_SECONDS
                    db.execute("""UPDATE signup_enrollments
                        SET stage='password', code_hash=NULL, code_expires=NULL,
                            verified_at=?, password_expires=?, updated_at=?, expires_at=?
                        WHERE enrollment_id=? AND stage='code'""",
                               (now, password_expires, now, expires_at, enrollment_id))
                    return VerifyResult(
                        status="ok",
                        stage="password",
                        enrollment_id=enrollment_id,
                        email=email,
                        password_expires_at=password_expires,
                    )
            next_attempts = attempts + 1
            db.execute("UPDATE signup_enrollments SET attempts=?, updated_at=? WHERE enrollment_id=?",
                       (next_attempts, now, enrollment_id))
            return VerifyResult(
                status="wrong",
                stage="code",
                enrollment_id=enrollment_id,
                email=email,
                attempts_remaining=max(0, MAX_ATTEMPTS - next_attempts),
            )

    def _completable(self, db, cookie_token, enrollment_id, now):
        row = self._match_enrollment(db, cookie_token, enrollment_id)
        _, _, kind, stage, _, _, _, _, _, password_expires = row[:10]
        if stage == "consumed":
            raise EnrollmentUsed("Signup enrollment already used")
        if stage == "revoked":
            raise EnrollmentMissing("No active signup enrollment")
        if stage != "password" or kind != "new":
            raise EnrollmentNotVerified("Verify your email before setting a password")
        if password_expires is None or now >= password_expires:
            raise EnrollmentExpired("Email verification expired")
        return row

    def complete(self, cookie_token, enrollment_id, password, *, client=None):
        enrollment_id = _require_enrollment_id(enrollment_id)
        password = validate_password(password)
        keys = _client_keys(client)
        # Hashing is expensive: refuse unusable enrollments first, outside the write lock.
        with closing(connect(self.path)) as db:
            self._completable(db, cookie_token, enrollment_id, self.clock())
        salt = secrets.token_bytes(16)
        digest = _hash(password, salt)
        with _write(self.path) as db:
            now = self.clock()
            row = self._completable(db, cookie_token, enrollment_id, now)
            email = row[1]
            if keys:
                DatabaseSignupLimiter.admit(db, keys, now)
            attribution = {
                "ref": row[10],
                **{name: row[11 + i] for i, name in enumerate(UTM_NAMES)},
            }
            account = self.auth._insert_user(db, email, salt, digest, attribution, now)
            token = self.auth._session(db, email, signup_account=account)
            db.execute("""UPDATE signup_enrollments
                SET stage='consumed', code_hash=NULL, code_expires=NULL, password_expires=NULL,
                    updated_at=?, expires_at=?
                WHERE enrollment_id=? AND stage='password'""",
                       (now, now + EXPIRED_GRACE_SECONDS, enrollment_id))
            return CompleteResult(email=email, account=account, token=token)

    def cancel(self, cookie_token, enrollment_id):
        enrollment_id = _require_enrollment_id(enrollment_id)
        with _write(self.path) as db:
            now = self.clock()
            row = self._match_enrollment(db, cookie_token, enrollment_id, allow_missing=True)
            if row is None or row[3] in ("consumed", "revoked"):
                return
            db.execute("""UPDATE signup_enrollments
                SET stage='revoked', code_hash=NULL, code_expires=NULL, password_expires=NULL,
                    updated_at=?, expires_at=?
                WHERE enrollment_id=? AND stage IN ('code', 'password')""",
                       (now, min(row[16], now + EXPIRED_GRACE_SECONDS), enrollment_id))

    def prune(self):
        with _write(self.path) as db:
            _prune(db, self.clock())
