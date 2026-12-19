"""Scheduled Monid collection for X, Threads, LinkedIn and G2 on the deployed service (#239).

Each platform has one server-wide call cap per UTC day and one round-robin queue: the unique
phrases of eligible saved products, or for G2 the competitors of eligible confirmed profiles. Both
live in the shared database, so every instance draws from the same queue. Spending is checked
against the Monid daily budget shared with Reddit before each call (``social.MonidSearch``).

Feed refreshes never call Monid directly: they read the latest results per phrase.
A failing platform therefore never stops the other sources.
"""
from contextlib import closing
from datetime import datetime, timedelta, timezone
from http.client import HTTPException
import json
import os
from threading import Lock
import time

from . import access, db as database, events, social, status
from .db import connect
from .reddit_sources import SourceFailure

# One unit is one Monid call. Caps are a second limit under the shared dollar budget.
COST = {platform: 1 for platform in social.PLATFORMS}
DEFAULTS = {"x": dict(cap=300, interval=3 * 3600), "threads": dict(cap=300, interval=6 * 3600),
            "linkedin": dict(cap=300, interval=12 * 3600), "g2": dict(cap=100, interval=24 * 3600)}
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


def _polling_accounts(path):
    if access.payments_on(os.environ):
        return access.Access(path, None, os.environ).polling_accounts()
    return None


def saved_phrases(path, extra=()):
    """Unique phrases of eligible saved products, including eligible extra (account, product) pairs."""
    allowed = _polling_accounts(path)
    with closing(connect(path)) as db:
        rows = list(db.execute("""SELECT f.account, f.terms FROM feeds f JOIN setups s
            ON f.account = s.account AND f.product = s.product ORDER BY f.account"""))
        for account, product in extra:
            if allowed is None or account in allowed:
                rows += list(db.execute("SELECT account, terms FROM feeds WHERE account=? AND product=?",
                                        (account, product)))
    return list(dict.fromkeys(term for account, terms in rows if allowed is None or account in allowed
                              for term in json.loads(terms)))


def saved_competitors(path):
    """Unique competitor names of eligible confirmed profiles, the G2 queue."""
    from .profile import ProfileStore
    allowed = _polling_accounts(path)
    with closing(connect(path)) as db:
        try:
            accounts = [account for (account,) in db.execute("SELECT account FROM profiles ORDER BY account")]
        except database.Error:
            return []  # No profile has been confirmed on this database yet.
    names = []
    for account in accounts:
        if allowed is not None and account not in allowed:
            continue
        profile = ProfileStore(path, account).get()
        names += [item["text"] for item in (profile or {}).get("competitors", [])]
    return list(dict.fromkeys(names))


class Scheduler:
    def __init__(self, path, platform, cap=None, interval=None, extra=(), search=None, clock=utcnow,
                 tick_every=60):
        self.path, self.platform = path, platform
        self.cap = DEFAULTS[platform]["cap"] if cap is None else cap
        self.interval = DEFAULTS[platform]["interval"] if interval is None else interval
        self.cost = COST[platform]
        self.extra = list(extra)
        self.search = search or social.MonidSearch(path, clock=lambda: self.clock().timestamp())
        self.clock = clock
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
                        claim = (phrase, day, stamp, queue[phrase])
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

    def _refund(self, day, phrase, stamp, previous, *, retry=False):
        with closing(connect(self.path)) as db, db:
            db.execute("UPDATE social_budget SET used=used-? WHERE platform=? AND day=?",
                       (self.cost, self.platform, day))
            if retry:
                db.execute("UPDATE social_phrases SET queried=? WHERE platform=? AND phrase=? AND queried=?",
                           (previous, self.platform, phrase, stamp))

    def used(self, day=None):
        day = day or self.clock().date().isoformat()
        with closing(connect(self.path)) as db:
            row = db.execute("SELECT used FROM social_budget WHERE platform=? AND day=?",
                             (self.platform, day)).fetchone()
        return row[0] if row else 0

    # --- collection -------------------------------------------------------
    def phrases(self):
        if self.platform == "g2":
            return saved_competitors(self.path)
        return saved_phrases(self.path, self.extra)

    def tick(self, phrases=None):
        """Query due phrases until none is due, the budget is spent or a request fails."""
        phrases = self.phrases() if phrases is None else list(dict.fromkeys(phrases))
        for _ in range(len(phrases)):
            claim = self._claim(phrases)
            if claim is None:
                return
            phrase, day, stamp, previous = claim
            try:
                hits = social.matches(self.platform, phrase, self.search(self.platform, phrase))
            except SourceFailure as error:
                self._refund(day, phrase, stamp, previous, retry=error.reason == "budget")
                self._failed(error.reason)
                return
            except (*FAILURES, *database.Error) as error:
                self._refund(day, phrase, stamp, previous)
                self._failed(type(error).__name__)
                return
            with closing(connect(self.path)) as db, db:
                db.execute("UPDATE social_phrases SET fetched=?, items=? WHERE platform=? AND phrase=?",
                           (self.clock().isoformat(), json.dumps(hits), self.platform, phrase))
            status.record(self.path, self.platform)

    def _failed(self, reason):
        status.record(self.path, self.platform, reason)
        try:
            social.report_failure(self.path, self.platform, reason, lambda: self.clock().timestamp())
        except database.Error:
            events.emit("source_failed", source=self.platform, reason="budget_event_unavailable")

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

    def cached_feed(self, product, terms, account):
        try:
            with closing(connect(self.path)) as db:
                stored = {phrase: (json.loads(items), queried, fetched)
                          for phrase, items, queried, fetched in db.execute(
                              "SELECT phrase, items, queried, fetched FROM social_phrases "
                              "WHERE platform=? AND fetched IS NOT NULL", (self.platform,))}
            hits, unresolved = [], set()
            for term in dict.fromkeys(terms):
                items, queried, fetched = stored.get(term, ([], None, None))
                hits.extend((term, hit) for hit in items)
                if fetched is None or (queried is not None and queried > fetched):
                    unresolved.add(term)
            return social.retain_unresolved(self.path, account, product, self.platform,
                                            social.merge(self.platform, product, hits), unresolved)
        except database.Error as error:
            raise SourceFailure("monid", "connection") from error

    def source(self):
        """Feed source: run due queries for all products, then return stored matches for this product.

        G2 matches belong to the competitors of the account's confirmed profile, not to phrases.
        """
        if self.platform == "g2":
            def collect(product, terms, account):
                from .profile import ProfileStore
                self.maybe_tick()
                profile = ProfileStore(self.path, account).get()
                names = [i["text"] for i in profile["competitors"]] if profile and profile["product"] == product else []
                return self.cached_feed(product, names, account)
        else:
            def collect(product, terms, account="owner"):
                self.maybe_tick()
                return self.cached_feed(product, terms, account)
        collect.per_account = True
        collect.prefix = self.platform
        return collect
