"""Send trial reminders with database leases and bounded Resend retries."""
import logging
import time
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from . import db
from .access import _iso, _parse, payments_on
from .account_guard import hold_existing
from .billing import BillingError
from .mailer import (
    RESEND_IDEMPOTENCY_WINDOW,
    MailAmbiguous,
    MailDefinite,
    MailLookupUnavailable,
    trial_reminder_message,
)

LOG = logging.getLogger(__name__)
LEAD_TIME = timedelta(hours=48)
LEASE = timedelta(minutes=10)
RETRY_WINDOW = RESEND_IDEMPOTENCY_WINDOW - timedelta(hours=1)


def send_due(access, auth_path, mailer, app_url, clock=time.time):
    """Process due reminders for the poll loop. Both clocks should use UTC."""
    if payments_on(access.environ):
        _Reminders(access, auth_path, mailer, app_url, clock).run()


class _Reminders:
    def __init__(self, access, auth_path, mailer, app_url, clock):
        self.access, self.auth_path, self.mailer, self.app_url = access, auth_path, mailer, app_url
        self.clock = clock

    def _now(self):
        now = self.clock()
        return now.astimezone(timezone.utc) if isinstance(now, datetime) else datetime.fromtimestamp(now, timezone.utc)

    @contextmanager
    def _connection(self):
        with closing(db.connect(self.access.path)) as conn, conn:
            conn.row_factory = db.NAMED_ROWS
            yield conn

    def _due(self):
        now = self._now()
        eligible = """status = 'trialing' AND cancel_at_period_end = 0
                      AND subscription_id IS NOT NULL AND access_until > ?
                      AND trial_end > ? AND trial_end <= ?"""
        times = (_iso(now), _iso(now), _iso(now + LEAD_TIME))
        with self._connection() as conn:
            if not db.is_postgres(self.access.path):
                conn.execute("BEGIN IMMEDIATE")
                migration = Path(__file__).with_name("migrations") / "0006_paid_access.sql"
                statements = migration.read_text(encoding="utf-8").split(";")
                conn.execute(next(sql for sql in statements if "CREATE TABLE IF NOT EXISTS trial_reminders" in sql))
            accounts = conn.execute(f"SELECT DISTINCT account FROM billing_access WHERE {eligible}", times)
            alive = sorted(hold_existing(conn, (account for (account,) in accounts)))
            # Keep the insert below both databases' bound-parameter limits.
            for offset in range(0, len(alive), 500):
                batch = alive[offset:offset + 500]
                placeholders = ", ".join("?" for _ in batch)
                conn.execute(f"""INSERT INTO trial_reminders(subscription_id, trial_end, account, state)
                                 SELECT subscription_id, trial_end, account, 'pending' FROM billing_access
                                 WHERE {eligible} AND account IN ({placeholders})
                                 ON CONFLICT (subscription_id, trial_end) DO NOTHING""", (*times, *batch))
            return [tuple(row) for row in conn.execute(
                """SELECT subscription_id, trial_end FROM trial_reminders
                   WHERE state IN ('pending', 'sending', 'uncertain') AND (lease_until IS NULL OR lease_until <= ?)
                   ORDER BY trial_end, subscription_id""", (_iso(now),)
            )]

    def run(self):
        for key in self._due():
            row = self._claim(key)
            if row and self._process(key, row):
                # A confirmed absence released the row with a new suffix.
                # Claim it again so the new send gets its own revalidation.
                row = self._claim(key)
                if row:
                    self._process(key, row)

    def _claim(self, key):
        now = self._now()
        with self._connection() as conn:
            claim = conn.execute(
                """UPDATE trial_reminders
                   SET state = CASE WHEN state = 'uncertain' THEN state ELSE 'sending' END,
                       lease_until = ?, attempts = attempts + 1,
                       error = CASE WHEN state = 'sending' AND first_attempt_at IS NOT NULL
                                    THEN 'send_unconfirmed' ELSE error END
                   WHERE subscription_id = ? AND trial_end = ?
                     AND state IN ('pending', 'sending', 'uncertain')
                     AND (lease_until IS NULL OR lease_until <= ?)
                   RETURNING *""", (_iso(now + LEASE), *key, _iso(now))
            ).fetchone()
        return claim

    def _finish(self, key, row, state, error=None, *, email_id=None, reset=False, keep_lease=False):
        with self._connection() as conn:
            return conn.execute(
                """UPDATE trial_reminders
                   SET state = ?, error = ?, email_id = ?, sent_at = ?, lease_until = ?,
                       first_attempt_at = ?, key_suffix = ?
                   WHERE subscription_id = ? AND trial_end = ? AND attempts = ?
                   RETURNING subscription_id""",
                (state, error, email_id, _iso(self._now()) if email_id else None,
                 row["lease_until"] if keep_lease else None, None if reset else row["first_attempt_at"],
                 row["key_suffix"] + int(reset), *key, row["attempts"])
            ).fetchone() is not None

    def _expired(self, key, row):
        if self._now() < _parse(row["trial_end"]):
            return False
        if self._finish(key, row, "expired", "trial_ended"):
            LOG.warning("trial_reminder_expired")
        return True

    def _process(self, key, row):
        if self._expired(key, row):
            return False
        account = row["account"]
        first_attempt = _parse(row["first_attempt_at"])
        ambiguous = row["error"] == "send_unconfirmed"
        recovering = row["state"] == "uncertain" or (
            first_attempt is not None and self._now() >= first_attempt + RETRY_WINDOW
        )
        retry_state = "uncertain" if recovering else "sending" if ambiguous else "pending"
        try:
            self.access.sync(account, force=True)
        except BillingError:
            self._finish(key, row, retry_state, row["error"])
            return False
        state = self.access.state(account)
        if self._expired(key, row):
            return False
        if not state["payments"]:
            self._finish(key, row, retry_state, row["error"])
            return False
        sub = state["subscription"]
        if (not sub or state["mode"] != "active" or sub["status"] != "trialing" or sub["cancel_at_period_end"]
                or (sub["id"], sub["trial_end"]) != key):
            self._finish(key, row, "skipped", "trial_changed")
            return False
        with closing(db.connect(self.auth_path)) as conn:
            user = conn.execute("SELECT email FROM users WHERE account = ?", (account,)).fetchone()
        if not user:
            self._finish(key, row, "skipped", "account_missing")
            return False
        if type(sub["amount"]) is not int:
            self._finish(key, row, retry_state, row["error"])
            return False
        email = user[0]
        trial_end = _parse(row["trial_end"])
        date = f"{trial_end:%b} {trial_end.day}, {trial_end.year}"
        currency = sub["currency"]
        symbol = {"USD": "$", "EUR": "€", "GBP": "£"}.get(currency, f"{currency} ")
        amount = f"{symbol}{Decimal(sub['amount']) / 100:,.2f}"
        message = trial_reminder_message(sub["plan"].capitalize(), amount, date, self.app_url)

        if recovering or (first_attempt is not None and self._now() >= first_attempt + RETRY_WINDOW):
            return self._reconcile(key, row, email, message[0], first_attempt)
        if self._expired(key, row):
            return False
        row = self._start_attempt(key, row)
        if row:
            self._send(key, row, email, message, ambiguous)
        return False

    def _start_attempt(self, key, row):
        now = _iso(self._now())
        with self._connection() as conn:
            return conn.execute(
                """UPDATE trial_reminders SET first_attempt_at = COALESCE(first_attempt_at, ?)
                   WHERE subscription_id = ? AND trial_end = ? AND attempts = ? AND lease_until > ?
                     AND EXISTS (
                         SELECT 1 FROM billing_access b WHERE b.account = trial_reminders.account
                           AND b.subscription_id = trial_reminders.subscription_id
                           AND b.trial_end = trial_reminders.trial_end AND b.trial_end > ?
                           AND b.status = 'trialing' AND b.cancel_at_period_end = 0 AND b.access_until > ?
                     ) RETURNING *""", (now, *key, row["attempts"], now, now, now)
            ).fetchone()

    def _send(self, key, row, email, message, ambiguous):
        now = self._now()
        if now >= _parse(row["lease_until"]) or self._expired(key, row):
            return
        if now >= _parse(row["first_attempt_at"]) + RETRY_WINDOW:
            self._finish(key, row, "uncertain", "send_unconfirmed")
            return
        mail_key = f"trial-reminder/{key[0]}/{key[1]}/{row['key_suffix']}"
        try:
            email_id = self.mailer.send_message(email, *message, idempotency_key=mail_key)
        except MailDefinite:
            state = "uncertain" if ambiguous else "pending"
            error = "send_unconfirmed" if ambiguous else "send_rejected"
            self._finish(key, row, state, error)
        except MailAmbiguous:
            retryable = self._now() < _parse(row["first_attempt_at"]) + RETRY_WINDOW
            state = "sending" if retryable else "uncertain"
            self._finish(key, row, state, "send_unconfirmed", keep_lease=retryable)
        else:
            self._finish(key, row, "sent", email_id=email_id)

    def _reconcile(self, key, row, email, subject, first_attempt):
        try:
            email_id = self.mailer.find_sent(email, subject, since=first_attempt)
        except MailLookupUnavailable:
            if self._finish(key, row, "uncertain", "lookup_unavailable"):
                LOG.warning("trial_reminder_uncertain")
            return False
        if email_id:
            self._finish(key, row, "sent", email_id=email_id)
            return False
        if self._expired(key, row):
            return False
        if self._now() < first_attempt + RETRY_WINDOW:
            self._finish(key, row, "uncertain", "send_unconfirmed")
            return False
        return self._finish(key, row, "pending", reset=True)
