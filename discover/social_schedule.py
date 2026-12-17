"""Scheduled Threads and X collection for the deployed service.

Each platform has one server-wide daily budget per UTC day and one round-robin queue of
the unique phrases of every saved product. Both live in the shared database, so every
instance draws from the same budget. A query reserves its largest possible cost before
the request under the database write lock, then settles to the billed amount.

Feed refreshes never call the APIs directly: they read the latest results per phrase.
A failing platform therefore never stops the other sources.
"""
from contextlib import closing
from datetime import datetime, timedelta, timezone
from http.client import HTTPException
import json
from threading import Lock
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

from . import db as database, events, social, status
from .db import connect

# Largest billed amount of one request: X bills each returned Post (max_results=10);
# Meta counts each Threads query once.
COST = {"x": 10, "threads": 1}
DEFAULTS = {"x": dict(cap=200, interval=6 * 3600), "threads": dict(cap=2000, interval=3600)}
FAILURES = (OSError, HTTPException, KeyError, TypeError, ValueError, OverflowError, AttributeError)


def utcnow():
    return datetime.now(timezone.utc)


def _create(db):
    db.execute("""CREATE TABLE IF NOT EXISTS social_budget (
        platform TEXT NOT NULL, day TEXT NOT NULL, used INTEGER NOT NULL DEFAULT 0,
        alerted INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(platform, day))""")
    db.execute("""CREATE TABLE IF NOT EXISTS social_phrases (
        platform TEXT NOT NULL, phrase TEXT NOT NULL, queried TEXT, fetched TEXT,
        items TEXT NOT NULL DEFAULT '[]', PRIMARY KEY(platform, phrase))""")


def ensure(path):
    if not database.once(path, "social_schedule", _create):
        with closing(connect(path)) as db, db:
            _create(db)


def saved_phrases(path, extra=()):
    """Unique phrases of every product saved through setup, plus extra (account, product) pairs."""
    with closing(connect(path)) as db:
        rows = list(db.execute("""SELECT f.terms FROM feeds f JOIN setups s
            ON f.account = s.account AND f.product = s.product ORDER BY f.account"""))
        for account, product in extra:
            rows += list(db.execute("SELECT terms FROM feeds WHERE account=? AND product=?", (account, product)))
    return list(dict.fromkeys(term for (terms,) in rows for term in json.loads(terms)))


class Scheduler:
    def __init__(self, path, platform, cap=None, interval=None, extra=(), search=None, clock=utcnow,
                 before_tick=None, on_rejected=None, tick_every=60):
        self.path, self.platform = path, platform
        self.cap = DEFAULTS[platform]["cap"] if cap is None else cap
        self.interval = DEFAULTS[platform]["interval"] if interval is None else interval
        self.cost = COST[platform]
        self.extra = list(extra)
        self.search = search or social.search
        self.clock = clock
        self.before_tick = before_tick
        self.on_rejected = on_rejected
        self.tick_every = tick_every
        self._lock, self._last = Lock(), None
        ensure(path)

    # --- budget and queue -------------------------------------------------
    def _claim(self, phrases):
        """Reserve the next due phrase in round-robin order; None when none is due or affordable."""
        now = self.clock()
        day, stamp = now.date().isoformat(), now.isoformat()
        due_before = (now - timedelta(seconds=self.interval)).isoformat()
        alert = None
        db = connect(self.path, isolation_level=None)
        try:
            db.execute("BEGIN IMMEDIATE")
            try:
                for phrase in phrases:
                    db.execute("""INSERT INTO social_phrases(platform, phrase) VALUES (?, ?)
                        ON CONFLICT(platform, phrase) DO NOTHING""", (self.platform, phrase))
                queue = {p: q for p, q in db.execute(
                    "SELECT phrase, queried FROM social_phrases WHERE platform=?", (self.platform,))}
                # Least recently queried first; never-queried phrases keep their saved order.
                due = sorted((queue.get(p) or "", i, p) for i, p in enumerate(phrases)
                             if (queue.get(p) or "") <= due_before)
                claim = None
                if due:
                    db.execute("""INSERT INTO social_budget(platform, day) VALUES (?, ?)
                        ON CONFLICT(platform, day) DO NOTHING""", (self.platform, day))
                    used, alerted = db.execute("SELECT used, alerted FROM social_budget WHERE platform=? AND day=?",
                                               (self.platform, day)).fetchone()
                    if used + self.cost <= self.cap:
                        phrase = due[0][2]
                        db.execute("UPDATE social_budget SET used=used+? WHERE platform=? AND day=?",
                                   (self.cost, self.platform, day))
                        db.execute("UPDATE social_phrases SET queried=? WHERE platform=? AND phrase=?",
                                   (stamp, self.platform, phrase))
                        claim = (phrase, day)
                    elif not alerted:
                        db.execute("UPDATE social_budget SET alerted=1 WHERE platform=? AND day=?",
                                   (self.platform, day))
                        alert = (used, day)
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
        finally:
            db.close()
        if alert:
            events.emit(f"{self.platform}_daily_cap_reached", source=self.platform, used=alert[0],
                        cap=self.cap, day=alert[1])
        return claim

    def _settle(self, day, billed):
        with closing(connect(self.path)) as db, db:
            db.execute("UPDATE social_budget SET used=used-? WHERE platform=? AND day=?",
                       (self.cost - billed, self.platform, day))

    def used(self, day=None):
        day = day or self.clock().date().isoformat()
        with closing(connect(self.path)) as db:
            row = db.execute("SELECT used FROM social_budget WHERE platform=? AND day=?",
                             (self.platform, day)).fetchone()
        return row[0] if row else 0

    # --- collection -------------------------------------------------------
    def tick(self, phrases=None):
        """Query due phrases until none is due, the budget is spent or a request fails."""
        if self.before_tick is not None:
            self.before_tick()
        phrases = saved_phrases(self.path, self.extra) if phrases is None else list(dict.fromkeys(phrases))
        for _ in range(len(phrases)):
            claim = self._claim(phrases)
            if claim is None:
                return
            phrase, day = claim
            try:
                posts = self.search(self.platform, phrase)
                hits = social.matches(self.platform, phrase, posts)
            except HTTPError as error:
                self._settle(day, 0)
                self._failed(f"HTTP {error.code}", error.code)
                return
            except FAILURES as error:
                self._settle(day, 0)
                self._failed(type(error).__name__)
                return
            self._settle(day, len(posts) if self.platform == "x" else self.cost)
            with closing(connect(self.path)) as db, db:
                db.execute("UPDATE social_phrases SET fetched=?, items=? WHERE platform=? AND phrase=?",
                           (self.clock().isoformat(), json.dumps(hits), self.platform, phrase))
            status.record(self.path, self.platform)

    def _failed(self, reason, code=None):
        status.record(self.path, self.platform, reason)
        if code in (401, 403):
            events.emit(f"{self.platform}_credential_rejected", source=self.platform, status=code)
            if self.on_rejected is not None:
                self.on_rejected()  # Another instance may have renewed the token.
        else:
            events.emit("source_failed", source=self.platform, reason=reason)

    def maybe_tick(self):
        if not self._lock.acquire(blocking=False):
            return  # Another thread of this process is collecting.
        try:
            if self._last is not None and time.monotonic() - self._last < self.tick_every:
                return
            self._last = time.monotonic()
            try:
                self.tick()
            except (*FAILURES, *database.Error) as error:
                self._failed(type(error).__name__)
        finally:
            self._lock.release()

    def cached(self, terms):
        with closing(connect(self.path)) as db:
            stored = {p: json.loads(items) for p, items in db.execute(
                "SELECT phrase, items FROM social_phrases WHERE platform=?", (self.platform,))}
        return [(term, hit) for term in dict.fromkeys(terms) for hit in stored.get(term, [])]

    def source(self):
        """Feed source: run due queries for all products, then return stored matches for these terms."""
        def collect(product, terms):
            self.maybe_tick()
            return social.merge(self.platform, product, self.cached(terms))
        collect.prefix = self.platform
        return collect


class ThreadsToken:
    """Threads user token held in Secrets Manager and renewed before it expires.

    The secret holds JSON {"access_token": ..., "expires_at": ISO time} or a bare token.
    A bare token is assumed to expire 60 days after it is first seen and is rewritten as JSON.
    """
    REFRESH = "https://graph.threads.net/refresh_access_token"

    def __init__(self, secrets, secret_id, window_days=7, retry_seconds=3600, clock=utcnow, opener=urlopen):
        self.secrets, self.secret_id = secrets, secret_id
        self.window = timedelta(days=window_days)
        self.retry = retry_seconds
        self.clock, self.opener = clock, opener
        self.token, self.expires, self._attempt = "", None, None
        self._lock = Lock()

    def load(self):
        raw = self.secrets.get(self.secret_id).strip()
        try:
            data = json.loads(raw)
        except ValueError:
            data = raw
        if isinstance(data, dict):
            token, expires = data.get("access_token") or "", data.get("expires_at")
        else:
            token, expires = str(data), None
        if not token:
            raise ValueError("empty token")
        if expires is None:
            self.token, self.expires = token, self.clock() + timedelta(days=60)
            self._store()
        else:
            when = datetime.fromisoformat(expires.replace("Z", "+00:00"))
            if when.tzinfo is None:
                raise ValueError("expires_at needs a timezone")
            self.token, self.expires = token, when
        return self

    def _store(self):
        self.secrets.put(self.secret_id, json.dumps(
            {"access_token": self.token, "expires_at": self.expires.isoformat()}))

    def __call__(self):
        return self.token

    def reload(self):
        try:
            self.load()
        except Exception as error:  # noqa: BLE001 - keep the current token on any failure
            events.emit("threads_token_reload_failed", source="threads", reason=type(error).__name__)

    def maybe_renew(self):
        if not self._lock.acquire(blocking=False):
            return
        try:
            now = self.clock()
            if self.expires is None or now < self.expires - self.window:
                return
            if self._attempt is not None and (now - self._attempt).total_seconds() < self.retry:
                return
            self._attempt = now
            try:
                query = urlencode(dict(grant_type="th_refresh_token", access_token=self.token))
                with self.opener(self.REFRESH + "?" + query, timeout=10) as response:
                    data = json.loads(response.read(65536))
                token, seconds = data["access_token"], int(data["expires_in"])
                if not isinstance(token, str) or not token or seconds <= 0:
                    raise ValueError("invalid renewal response")
                previous = (self.token, self.expires)
                self.token, self.expires = token, now + timedelta(seconds=seconds)
                try:
                    self._store()
                except Exception:
                    self.token, self.expires = previous
                    raise
            except Exception as error:  # noqa: BLE001 - any failure keeps the current token
                reason = f"HTTP {error.code}" if isinstance(error, HTTPError) else type(error).__name__
                events.emit("threads_token_renewal_failed", source="threads", reason=reason,
                            expires_at=self.expires.isoformat())
                return
            events.emit("threads_token_renewed", source="threads", expires_at=self.expires.isoformat())
        finally:
            self._lock.release()
