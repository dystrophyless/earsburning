"""Account access and durable checkout reservations for the paid feed."""

import json
import logging
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Lock
from uuid import uuid4

from . import billing as polar
from . import db
from .billing import BillingError, Created

LOG = logging.getLogger(__name__)
LEASE = timedelta(seconds=60)
CONFIRMATION = timedelta(minutes=15)
OUTAGE_EXTENSION = timedelta(hours=1)


@dataclass(frozen=True)
class Retry:
    token: str
    body: dict = field(repr=False)
    key: str


@dataclass(frozen=True)
class Create:
    token: str
    body: dict = field(repr=False)
    key: str
    trial: bool


@dataclass(frozen=True)
class Reuse:
    url: str = field(repr=False)


@dataclass(frozen=True)
class Pending:
    pass


@dataclass(frozen=True)
class Active:
    pass


@dataclass(frozen=True)
class Definite:
    pass


@dataclass(frozen=True)
class Ambiguous:
    pass


CheckoutDecision = Create | Retry | Reuse | Pending | Active
CheckoutOutcome = Created | Definite | Ambiguous


def payments_on(environ):
    return environ.get("EB_PAYMENTS") == "1"


def _parse(value):
    if not value:
        return None
    try:
        time = datetime.fromisoformat(value)
        if time.tzinfo is not None:
            return time.astimezone(timezone.utc)
    except (TypeError, ValueError, OverflowError):
        pass
    return None


def _iso(time):
    return time.isoformat(timespec="microseconds") if time is not None else None


def _has_trial(sub):
    return bool(sub.get("trial_start") or sub.get("trial_end") or sub.get("status") == "trialing")


def _subscription(sub, products):
    plan = next((plan for plan, product in products.items() if product == sub.get("product_id")), None)
    if plan is None:
        return None
    status = sub["status"]
    trial_end = _parse(sub.get("trial_end"))
    period_end = _parse(sub.get("current_period_end"))
    ended = _parse(sub.get("ended_at"))
    canceled = bool(sub.get("cancel_at_period_end"))
    if ended or status in ("revoked", "ended", "incomplete_expired"):
        until = None
    elif canceled and status in ("trialing", "active", "past_due", "canceled"):
        until = period_end
    elif status == "trialing":
        until = trial_end
    elif status in ("active", "past_due"):
        until = period_end
    else:
        until = None
    return {
        "status": status, "plan": plan, "subscription_id": sub["id"],
        "trial_end": _iso(trial_end), "period_end": _iso(period_end),
        "cancel_at_period_end": int(canceled), "access_until": _iso(until),
        "amount": sub.get("amount"), "currency": (sub.get("currency") or "USD").upper(),
        "ended_kind": "trial" if status == "trialing" or (trial_end and period_end == trial_end) else "plan",
        "ended_at": _iso(ended or until or _parse(sub.get("ends_at"))),
    }


def _active(row, now):
    return bool(row.get("access_until") and row["access_until"] > _iso(now))


def _confirming(row, now):
    return bool(row.get("return_confirming_until") and row["return_confirming_until"] > _iso(now))


def _retryable(row, now):
    start = _parse(row["checkout_started"])
    window = timedelta(seconds=polar.POLAR_IDEMPOTENCY_WINDOW, minutes=-5)
    return bool(row["checkout_body"] and start and now < start + window)


def _reservation_expired(row, now):
    start = _parse(row["checkout_started"])
    return bool(start and now >= start + timedelta(seconds=polar.CHECKOUT_MAX_LIFETIME, minutes=10))


def _pending(row, now):
    status = row.get("checkout_state")
    if _confirming(row, now) or status == "completed":
        return True
    if status not in ("creating", "uncertain"):
        return False
    lease = row["checkout_inflight_until"]
    if lease and lease > _iso(now):
        return True
    return not (_retryable(row, now) or _reservation_expired(row, now))


class Access:
    def __init__(self, path, billing, environ, clock=lambda: datetime.now(timezone.utc)):
        self.path, self.billing, self.environ, self.clock = path, billing, environ, clock
        self._sync_locks = tuple(Lock() for _ in range(32))
        self._failed = {}
        if not db.is_postgres(path):
            migration = Path(__file__).with_name("migrations") / "0006_paid_access.sql"
            # billing_access is first and uses types shared by SQLite and PostgreSQL.
            with self._connection() as conn:
                conn.execute(migration.read_text(encoding="utf-8").split(";", 1)[0])

    def _now(self):
        now = self.clock()
        if isinstance(now, (int, float)):
            return datetime.fromtimestamp(now, timezone.utc)
        return now.astimezone(timezone.utc)

    @contextmanager
    def _connection(self, write=False):
        with closing(db.connect(self.path)) as conn, conn:
            conn.row_factory = db.NAMED_ROWS
            if write:
                conn.execute("BEGIN IMMEDIATE")
            yield conn

    @staticmethod
    def _row(conn, account):
        return dict(conn.execute("SELECT * FROM billing_access WHERE account = ?", (account,)).fetchone() or ())

    @staticmethod
    def _ensure(conn, account):
        conn.execute("INSERT INTO billing_access(account) VALUES (?) ON CONFLICT (account) DO NOTHING", (account,))

    def _read(self, account):
        with self._connection() as conn:
            return self._row(conn, account)

    def state(self, account):
        now, enabled = self._now(), payments_on(self.environ)
        row = self._read(account) if enabled else {}
        active = _active(row, now)
        mode = ("active" if active else "restricted") if enabled else "open"
        status = row.get("status")
        ended = None
        if not active and row.get("plan") and row.get("ended_at"):
            ended = {"plan": row["plan"], "kind": row["ended_kind"], "date": row["ended_at"]}
        subscription = None
        if row.get("subscription_id"):
            subscription = {
                "id": row["subscription_id"], "status": status, "plan": row["plan"],
                "trial_end": row["trial_end"], "current_period_end": row["period_end"],
                "cancel_at_period_end": bool(row["cancel_at_period_end"]),
                "amount": row["amount"], "currency": row["currency"],
            }
        return {
            "payments": enabled, "mode": mode, "plan": row.get("plan"),
            "status": status if status in ("trialing", "active", "past_due", "canceled") else None,
            "access_until": row.get("access_until"), "ended": ended,
            "trial_eligible": not row.get("had_trial"), "pending_checkout": enabled and not active and _pending(row, now),
            "provider_error": enabled and account in self._failed, "subscription": subscription,
        }

    def allows(self, account):
        return not payments_on(self.environ) or _active(self._read(account), self._now())

    def polling_accounts(self):
        if not payments_on(self.environ):
            return None
        with self._connection() as conn:
            rows = conn.execute("SELECT account FROM billing_access WHERE access_until > ?", (_iso(self._now()),))
            return {row[0] for row in rows}

    def _subscriptions(self, subscriptions):
        return [item for sub in subscriptions if (item := _subscription(sub, self.billing.products))]

    def sync(self, account, force=False, *, min_interval=None):
        """Refresh from Polar and return whether the account gained access.

        Billing views can pass min_interval=3. Other callers default to 60 seconds
        (3 while pending). Forced webhook, reminder and reconcile reads bypass it.
        """
        if not payments_on(self.environ):
            return False
        with self._sync_locks[hash(account) % len(self._sync_locks)]:
            now, row = self._now(), self._read(account)
            interval = min_interval if min_interval is not None else (3 if _pending(row, now) else 60)
            last = max(filter(None, (_parse(row.get("synced")), self._failed.get(account))), default=None)
            if not force and last and now < last + timedelta(seconds=interval):
                return False
            try:
                subscriptions = self.billing.subscriptions(account)
            except BillingError:
                self._failed[account] = now
                self._extend_on_outage(account)
                raise
            self._failed.pop(account, None)
            return self._store_sync(account, subscriptions, now)

    def _extend_on_outage(self, account):
        now = self._now()
        LOG.warning("billing_sync_failed")
        with self._connection(write=True) as conn:
            conn.execute("""UPDATE billing_access SET access_until = ?
                            WHERE account = ? AND access_until <= ?""",
                         (_iso(now + OUTAGE_EXTENSION), account, _iso(now)))

    def _store_sync(self, account, subscriptions, started):
        now = self._now()
        candidates = self._subscriptions(subscriptions)
        active = [row for row in candidates if _active(row, now)]
        if len(active) > 1:
            LOG.warning("billing_duplicate_subscription")
        selected = max(active or candidates, key=lambda row: (
            row["access_until"] or row["ended_at"] or "", row["subscription_id"],
        ), default=None)
        with self._connection(write=True) as conn:
            self._ensure(conn, account)
            row = self._row(conn, account)
            if row["synced"] and row["synced"] > _iso(started):
                return False
            if selected is None:
                selected = {key: row[key] for key in (
                    "plan", "subscription_id", "trial_end", "period_end", "amount", "currency", "ended_kind", "ended_at",
                )}
                selected.update(status=None, cancel_at_period_end=0, access_until=None)
                if _active(row, now):
                    selected["ended_at"] = _iso(now)
            if not active:
                # A successful read confirming the period has ended supersedes outage grace.
                selected["access_until"] = None
            if active:
                selected["return_confirming_until"] = None
                if row["checkout_state"] == "completed":
                    self._clear(conn, account, row["checkout_token"])
            selected.update(had_trial=int(row["had_trial"] or any(map(_has_trial, subscriptions))), synced=_iso(started))
            assignments = ", ".join(f"{column} = ?" for column in selected)
            conn.execute(f"UPDATE billing_access SET {assignments} WHERE account = ?", (*selected.values(), account))
            return bool(active) and not _active(row, now)

    def trial_eligible(self, account):
        subscriptions = self.billing.subscriptions(account)
        return not (self._read(account).get("had_trial") or any(map(_has_trial, subscriptions)))

    def mark_return(self, account):
        if not payments_on(self.environ):
            return
        with self._connection(write=True) as conn:
            self._ensure(conn, account)
            now = self._now()
            if not _active(self._row(conn, account), now):
                conn.execute("UPDATE billing_access SET return_confirming_until = ? WHERE account = ?",
                             (_iso(now + CONFIRMATION), account))

    def pending(self, account):
        if not payments_on(self.environ):
            return False
        row, now = self._read(account), self._now()
        return not _active(row, now) and _pending(row, now)

    def reconcile(self):
        if not payments_on(self.environ):
            return set()
        with self._connection() as conn:
            rows = conn.execute("""SELECT account FROM billing_access
                                    WHERE access_until <= ? OR checkout_state = 'completed'""",
                                (_iso(self._now()),)).fetchall()
        activated = set()
        for (account,) in rows:
            try:
                if self.sync(account, force=True):
                    activated.add(account)
                row = self._read(account)
                if row["checkout_state"] == "completed" and not _confirming(row, self._now()):
                    self._resolve_known(account, row)
            except BillingError:
                continue
        return activated

    def begin_checkout(self, account, plan, *, email=None, return_url=None) -> CheckoutDecision:
        with self._connection(write=True) as conn:
            self._ensure(conn, account)
        while True:
            with self._connection(write=True) as conn:
                row, now = self._row(conn, account), self._now()
                if _active(row, now):
                    return Active()
                if _confirming(row, now):
                    return Pending()
                state, token = row["checkout_state"], row["checkout_token"]
                if state == "creating" and row["checkout_inflight_until"] <= _iso(now):
                    conn.execute("""UPDATE billing_access SET checkout_state = 'uncertain', checkout_ambiguous = 1
                                    WHERE account = ? AND checkout_token = ?""", (account, token))
                    continue
                if state == "creating":
                    return Pending()
                if state == "uncertain":
                    attempt = self._retry_uncertain(conn, account, row, now)
                    if attempt is None:
                        continue
                    return attempt
                if state == "none":
                    token, key = self._claim(conn, account, plan, now)
            if state == "none":
                return self._prepare_create(account, plan, token, key, email, return_url)
            decision = self._resolve_known(account, row, plan)
            if decision is not None:
                return decision

    @staticmethod
    def _clear(conn, account, token):
        conn.execute("""UPDATE billing_access SET checkout_state = 'none', checkout_token = NULL,
                        checkout_key = NULL, checkout_plan = NULL, checkout_trial = NULL, checkout_body = NULL,
                        checkout_ambiguous = 0, checkout_inflight_until = NULL, checkout_started = NULL,
                        checkout_id = NULL, checkout_url = NULL, checkout_expires = NULL
                        WHERE account = ? AND checkout_token = ?""", (account, token))

    def _retry_uncertain(self, conn, account, row, now):
        token = row["checkout_token"]
        if row["checkout_inflight_until"] and row["checkout_inflight_until"] > _iso(now):
            return Pending()
        if _retryable(row, now):
            conn.execute("""UPDATE billing_access SET checkout_inflight_until = ?
                            WHERE account = ? AND checkout_token = ?""", (_iso(now + LEASE), account, token))
            return Retry(token, json.loads(row["checkout_body"]), row["checkout_key"])
        if _reservation_expired(row, now):
            self._clear(conn, account, token)
            return None
        return Pending()

    @staticmethod
    def _claim(conn, account, plan, now):
        token = uuid4().hex
        key = f"checkout/{account}/{token}"
        conn.execute("""UPDATE billing_access SET checkout_state = 'creating', checkout_token = ?, checkout_key = ?,
                        checkout_plan = ?, checkout_trial = NULL, checkout_body = NULL, checkout_ambiguous = 0,
                        checkout_started = ?, checkout_inflight_until = ?, checkout_id = NULL, checkout_url = NULL,
                        checkout_expires = NULL WHERE account = ? AND checkout_state = 'none'""",
                     (token, key, plan, _iso(now), _iso(now + LEASE), account))
        return token, key

    def _prepare_create(self, account, plan, token, key, email, return_url):
        try:
            subscriptions = self.billing.subscriptions(account)
            active = any(_active(row, self._now()) for row in self._subscriptions(subscriptions))
            trial = not (self._read(account)["had_trial"] or any(map(_has_trial, subscriptions)))
            body = self.billing.checkout_body(plan, account, email, return_url, trial) if not active else None
        except BillingError:
            with self._connection(write=True) as conn:
                self._clear(conn, account, token)
            raise
        with self._connection(write=True) as conn:
            row, now = self._row(conn, account), self._now()
            if row["checkout_token"] != token or row["checkout_state"] != "creating":
                return Pending()
            if active or _active(row, now) or _confirming(row, now):
                self._clear(conn, account, token)
                return Active() if active or _active(row, now) else Pending()
            if trial and row["had_trial"]:
                trial = False
                body = self.billing.checkout_body(plan, account, email, return_url, trial)
            conn.execute("""UPDATE billing_access SET checkout_body = ?, checkout_trial = ?, checkout_started = ?,
                            checkout_inflight_until = ? WHERE account = ? AND checkout_token = ?""",
                         (json.dumps(body), int(trial), _iso(now), _iso(now + LEASE), account, token))
        return Create(token, body, key, trial)

    def _resolve_known(self, account, row, plan=None):
        try:
            status = self.billing.checkout_status(row["checkout_id"])
            url = (self.billing.select_checkout_product(row["checkout_id"], plan)
                   if status == "open" and plan is not None and row["checkout_state"] == "open" else None)
        except BillingError:
            return Pending()
        with self._connection(write=True) as conn:
            current, now = self._row(conn, account), self._now()
            token = row["checkout_token"]
            if current["checkout_token"] != token or current["checkout_state"] != row["checkout_state"]:
                return Pending()
            if _active(current, now):
                return Active()
            if status in ("expired", "failed"):
                self._clear(conn, account, token)
                return None
            if status in ("succeeded", "confirmed"):
                conn.execute("""UPDATE billing_access SET checkout_state = 'completed'
                                WHERE account = ? AND checkout_token = ?""", (account, token))
            return Reuse(url) if url and not _confirming(current, now) else Pending()

    def finish_checkout(self, account, token, outcome: CheckoutOutcome) -> bool:
        with self._connection(write=True) as conn:
            row = self._row(conn, account)
            if (not token or row.get("checkout_token") != token
                    or row["checkout_state"] not in ("creating", "uncertain")):
                return False
            if isinstance(outcome, Created):
                conn.execute("""UPDATE billing_access SET checkout_state = 'open', checkout_id = ?, checkout_url = ?,
                                checkout_expires = ?, checkout_inflight_until = NULL
                                WHERE account = ? AND checkout_token = ?""",
                             (outcome.id, outcome.url, outcome.expires, account, token))
            elif isinstance(outcome, Definite) and not row["checkout_ambiguous"]:
                self._clear(conn, account, token)
            elif isinstance(outcome, (Definite, Ambiguous)):
                conn.execute("""UPDATE billing_access SET checkout_state = 'uncertain', checkout_ambiguous = 1,
                                checkout_inflight_until = NULL WHERE account = ? AND checkout_token = ?""", (account, token))
            else:
                raise TypeError("Unknown checkout outcome")
            return True
