"""Run bounded free checks and keep their results and drafts apart from the feed."""

import hashlib
import json
import logging
import sqlite3
import time
from contextlib import closing
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
from threading import BoundedSemaphore, Thread
from types import SimpleNamespace

from . import db as database, events, feed, lemmy, reddit_collect, reddit_window, scoring, social, stackexchange
from .account_guard import hold_account
from .db import connect
from .reddit_sources import Budget, MonidClient, MonidTransport, SourceFailure


LOG = logging.getLogger(__name__)
WINDOW = 30 * 86400
STALE_AFTER = 20 * 60
RETRY_MARGIN = 180
SOURCE_LABELS = {
    "hn": "Hacker News", "stackexchange": "Stack Exchange", "lemmy": "Lemmy",
    "reddit": "Reddit", **social.LABELS,
}
MONID_SOURCES = frozenset({"reddit", *social.PLATFORMS})


class FreeCheckRefused(ValueError):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


class NoSourceCompleted(RuntimeError):
    """Every configured source failed for a free check attempt."""


class SourceFailed(RuntimeError):
    """A source failed after its retries, carrying any failed Reddit channel ids."""

    def __init__(self, failed_channels):
        super().__init__("source failed")
        self.failed_channels = list(failed_channels)


@dataclass
class Collected:
    posts: list
    failed_channels: list


@dataclass(frozen=True)
class DraftReservation:
    check_id: int
    drafts_used: int


def snapshot(store, profile):
    """Copy the confirmed facts and the current feed's normalized search terms."""
    product = store.current()
    if not product or not profile or profile.get("product") != product:
        raise FreeCheckRefused("profile_required")
    try:
        phrases = store.feed(product)["terms"]
    except KeyError:
        raise FreeCheckRefused("profile_required") from None
    saved = deepcopy(profile)
    del saved["product"]
    saved["description"] = " ".join(saved["description"].split())
    terms = {}
    for phrase in phrases:
        term = " ".join(phrase.split())
        if term:
            terms.setdefault(term.casefold(), term)
    return dict(saved, terms=list(terms.values()))


def digest(settings):
    value = [settings["description"], sorted(term.casefold() for term in settings["terms"])]
    return hashlib.sha256(json.dumps(value).encode()).hexdigest()


def _iso(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat(timespec="microseconds")


def _epoch(value):
    posted = datetime.fromisoformat(value)
    if posted.tzinfo is None:
        posted = posted.replace(tzinfo=timezone.utc)
    return posted.timestamp()


def _background(job):
    Thread(target=job, daemon=True).start()


def _schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS free_checks (
        id INTEGER PRIMARY KEY AUTOINCREMENT, account TEXT NOT NULL, seq INTEGER NOT NULL CHECK (seq IN (1, 2)),
        product TEXT NOT NULL, digest TEXT NOT NULL, state TEXT NOT NULL, error TEXT,
        started TEXT NOT NULL, finished TEXT, window_start TEXT, window_end TEXT,
        sources TEXT, failed_sources TEXT, terms TEXT, items TEXT, qualifying INTEGER, unscored INTEGER,
        outcome TEXT, drafts_used INTEGER NOT NULL DEFAULT 0, cost TEXT, UNIQUE(account, seq)
    )""")
    columns = {row[1] for row in db.execute("PRAGMA table_info(free_checks)")}
    if "failed_sources" not in columns:
        try:
            db.execute("ALTER TABLE free_checks ADD COLUMN failed_sources TEXT")
        except sqlite3.OperationalError as error:
            if "duplicate column name" not in str(error):
                raise
    db.execute("""CREATE TABLE IF NOT EXISTS free_check_drafts (
        account TEXT NOT NULL, check_id BIGINT NOT NULL, item TEXT NOT NULL, post TEXT NOT NULL,
        text TEXT NOT NULL, kind TEXT NOT NULL, updated TEXT NOT NULL, PRIMARY KEY(account, check_id, item)
    )""")


class _MeteredMonid(MonidClient):
    def __init__(self, usage):
        super().__init__()
        self.usage = usage

    def run(self, provider, endpoint, given, max_cost, **options):
        self.usage["calls"] += 1
        try:
            output, billed = super().run(provider, endpoint, given, max_cost, **options)
        except SourceFailure as failure:
            billed = failure.billed
            if billed is None:
                billed = round(max_cost * 1_000_000)
            self.usage["micro_usd"] += billed
            raise
        self.usage["micro_usd"] += billed
        return output, billed


def default_collectors(path, source_names, *, se_source=None, lemmy_source=None,
                       sleep=time.sleep, clock=time.time):
    """Build readers with bounded page/term retries for the configured source names."""
    def plain(reader):
        def collect(product, settings, since, now, usage):
            return reader(product, settings["terms"])
        return collect

    def reddit(product, settings, since, now, usage):
        profile = dict(settings, phrases=[{"text": term} for term in settings["terms"]])
        deadline = now + STALE_AFTER - RETRY_MARGIN
        with closing(connect(path)) as db:
            budget = Budget(db)
            with db:
                budget.setup()
            transport = reddit_window.PageRetry(
                MonidTransport(client=_MeteredMonid(usage), budget=budget),
                sleep=sleep, clock=clock, deadline=deadline,
            )
            try:
                posts = reddit_window.read_window(transport, reddit_collect.channels(profile), since, now)
            except Exception as failure:
                raise SourceFailed(transport.failed) from failure
            return Collected(posts, list(transport.failed))

    def social_source(platform):
        def collect(product, settings, since, now, usage):
            terms = ([entry["text"] for entry in settings["competitors"]]
                     if platform == "g2" else settings["terms"])
            deadline = now + STALE_AFTER - RETRY_MARGIN
            lookup = social.MonidSearch(path, client=_MeteredMonid(usage))
            hits = []
            for term in terms:
                found = reddit_window.retry_page(
                    lambda t=term: lookup(platform, t),
                    sleep=sleep, clock=clock, deadline=deadline,
                )
                hits.extend((term, post) for post in social.matches(platform, term, found))
            return social.merge(platform, product, hits)
        return collect

    readers = {
        "hn": plain(lambda product, terms: feed.collect(product, terms, feed.search)),
        "stackexchange": plain(se_source or stackexchange.source()),
        "lemmy": plain(lemmy_source or lemmy.source()),
        "reddit": reddit,
        **{name: social_source(name) for name in social.PLATFORMS},
    }
    return {name: readers[name] for name in source_names}


class FreeChecks:
    """Account-scoped storage and a per-server limit on outstanding jobs."""

    def __init__(self, path, collectors, fit_check, clock=time.time, runner=_background, limit=2):
        self.path, self.collectors, self.fit_check = path, dict(collectors), fit_check
        self.clock, self.runner = clock, runner
        self._slots = BoundedSemaphore(limit)
        if not database.is_postgres(path):
            with closing(connect(path)) as db, db:
                _schema(db)

    def _connect(self):
        db = connect(self.path)
        db.row_factory = database.NAMED_ROWS
        return db

    @staticmethod
    def _rows(db, account):
        return db.execute("SELECT * FROM free_checks WHERE account=? ORDER BY seq DESC", (account,)).fetchall()

    @staticmethod
    def _result(rows):
        return next((row for row in rows if row["state"] == "done"), None)

    @staticmethod
    def _stale(row, now):
        return row["state"] == "running" and now > _epoch(row["started"]) + STALE_AFTER

    def start(self, account, store, profile):
        """Claim or retry a numbered check, schedule it, and return the account summary."""
        if store.account != account:
            raise FreeCheckRefused("profile_required")
        settings = snapshot(store, profile)
        version = digest(settings)
        product = profile["product"]
        acquired = False
        try:
            with closing(self._connect()) as db, db:
                db.execute("BEGIN IMMEDIATE")
                hold_account(db, account)
                rows = self._rows(db, account)
                now = self.clock()
                attempt = rows[0] if rows else None
                result = self._result(rows)
                if attempt and attempt["state"] == "running" and not self._stale(attempt, now):
                    raise FreeCheckRefused("running")
                if result is not None:
                    if result["seq"] == 2:
                        raise FreeCheckRefused("checks_used")
                    if result["digest"] == version:
                        raise FreeCheckRefused("rerun_unavailable")
                acquired = self._slots.acquire(blocking=False)
                if not acquired:
                    raise FreeCheckRefused("unavailable")
                started = _iso(now)
                seq = result["seq"] + 1 if result is not None else 1
                # A running row carries the snapshot. On success only its searched terms are needed.
                row = db.execute("""INSERT INTO free_checks
                    (account, seq, product, digest, state, started, window_start, window_end, sources, terms)
                    VALUES (?, ?, ?, ?, 'running', ?, ?, ?, ?, ?)
                    ON CONFLICT(account, seq) DO UPDATE SET product=excluded.product, digest=excluded.digest,
                    state='running', error=NULL, started=excluded.started, finished=NULL, cost=NULL,
                    window_start=excluded.window_start, window_end=excluded.window_end,
                    sources=excluded.sources, failed_sources=NULL, terms=excluded.terms RETURNING id
                    """, (account, seq, product, version, started, _iso(now - WINDOW), started,
                          json.dumps([SOURCE_LABELS.get(name, name) for name in self.collectors]),
                          json.dumps(settings))).fetchone()
                check_id = row["id"]
        except BaseException:
            if acquired:
                self._slots.release()
            raise

        def job():
            try:
                self.run(check_id, started=started)
            except database.Error as failure:
                LOG.warning("Free check %s could not persist its attempt (%s)", check_id, type(failure).__name__)
            finally:
                self._slots.release()

        try:
            self.runner(job)
        except Exception:
            self._slots.release()
            self._finish(check_id, started, "source", {})
            raise FreeCheckRefused("unavailable") from None
        return self.summary(account, version)

    def run(self, check_id, *, started=None):
        """Collect and score a claimed attempt, with no transaction open during external calls."""
        with closing(self._connect()) as db:
            row = db.execute("SELECT * FROM free_checks WHERE id=? AND state='running'", (check_id,)).fetchone()
        if row is None or (started is not None and row["started"] != started):
            return
        started = row["started"]
        if self._stale(row, self.clock()):
            self._finish(check_id, started, "source", {})
            return
        if not self.fit_check.enabled:
            self._finish(check_id, started, "scoring", {})
            return
        cost = {"monid": {}, "fit": {}}
        report = dict(completed=[], failed=[], failed_channels=[])
        error = "source"
        result = None
        try:
            settings = json.loads(row["terms"])
            items = self._collect(row, settings, cost["monid"], report)
            error = "scoring"
            result = self._score(row, settings, items, cost)
            if result is not None:
                error = None
        except Exception as failure:
            LOG.warning("Free check %s failed during %s (%s)", check_id, error, type(failure).__name__)
        self._finish(check_id, started, error, cost, result, report)

    def _collect(self, row, settings, usage, report):
        since, now = _epoch(row["window_start"]), _epoch(row["window_end"])
        posts = {}
        for name, collect in self.collectors.items():
            cost = usage[name] = dict(calls=0, micro_usd=0)
            label = SOURCE_LABELS.get(name, name)
            tries = 1 if name in MONID_SOURCES else 2
            batch = None
            failure = None
            for attempt in range(tries):
                try:
                    collected = collect(row["product"], settings, since, now, cost)
                    if isinstance(collected, Collected):
                        rows, failed_channels = collected.posts, collected.failed_channels
                    else:
                        rows, failed_channels = collected, ()
                    batch = {}
                    for post in rows:
                        posted = _epoch(post["posted"])
                        if since <= posted <= now:
                            batch[post["id"]] = dict(post, productId=row["product"],
                                                     decision=None, decided=None, reason=None)
                    report["completed"].append(label)
                    report["failed_channels"].extend(failed_channels)
                    failure = None
                    break
                except Exception as error:
                    failure = error
                    if attempt + 1 < tries:
                        continue
            if failure is not None:
                report["failed"].append(label)
                report["failed_channels"].extend(getattr(failure, "failed_channels", ()))
                LOG.warning("Free check %s source %s failed (%s)", row["id"], name, type(failure).__name__)
                continue
            posts.update(batch)
        if self.collectors and not report["completed"]:
            raise NoSourceCompleted("no source completed")
        return list(posts.values())

    def _score(self, row, settings, items, cost):
        product, account = row["product"], row["account"]
        profile = dict(settings, product=product)
        provider = self.fit_check.provider
        scoring.annotate(self.path, account, provider, dict(productId=product, items=items), profile=profile)
        # Free accounts have no scheduled scorer to populate #145's cache. Classify
        # unseen posts with the existing rules before spending on requirement checks.
        rules = scoring.RuleProvider()
        for item in items:
            if item["fit"]["request"] is None:
                score = rules.score(profile, item)
                item["fit"] = scoring.verdict(profile, item, (score.request, score.fit, score.matched))
        candidates = [item for item in items if scoring.is_request(item["fit"]["request"])]
        candidates.sort(key=lambda item: _epoch(item["posted"]), reverse=True)
        candidates = candidates[:60]
        store = SimpleNamespace(path=self.path, account=account, profile=profile)
        cost["fit"] = self.fit_check.check_items(store, product, candidates, attempts=3)
        checked = [item for item in candidates if item["match"]["state"] == "checked"]
        if len(checked) * 2 < len(candidates):
            return None
        checked.sort(key=lambda item: (item["match"]["percentage"], _epoch(item["posted"])), reverse=True)
        qualifying = sum(item["match"]["percentage"] >= 70 for item in checked)
        return dict(items=checked[:20], terms=settings["terms"], qualifying=qualifying,
                    unscored=len(candidates) - len(checked), outcome="offer" if qualifying >= 3 else "quiet")

    def _finish(self, check_id, started, error, cost, result=None, report=None):
        now = self.clock()
        if now > _epoch(started) + STALE_AFTER:
            error, result = "source", None
        state = "failed" if error else "done"
        values = result or {}
        completed = report["completed"] if report is not None else []
        failed = report["failed"] if report is not None else []
        failed_channels = report["failed_channels"] if report is not None else []
        sources_json = json.dumps(completed) if state == "done" and report is not None else None
        failed_json = json.dumps(failed) if report is not None else None
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            changed = db.execute("""UPDATE free_checks SET state=?, error=?, finished=?, cost=?,
                sources=COALESCE(?, sources), failed_sources=COALESCE(?, failed_sources),
                terms=COALESCE(?, terms), items=?, qualifying=?, unscored=?, outcome=?
                WHERE id=? AND state='running' AND started=? RETURNING id""",
                (state, error, _iso(now), json.dumps(cost), sources_json, failed_json,
                 json.dumps(values["terms"]) if result else None,
                 json.dumps(values["items"]) if result else None, values.get("qualifying"),
                 values.get("unscored"), values.get("outcome"), check_id, started)).fetchone()
        events.emit("free_check_finished", check_id=check_id, state=state, error=error,
                    applied=changed is not None, cost=cost,
                    failed_sources=list(failed), failed_channels=list(failed_channels))

    def view(self, account):
        with closing(self._connect()) as db:
            rows = self._rows(db, account)
        if not rows:
            return None
        attempt = rows[0]
        stale = self._stale(attempt, self.clock())
        view = dict(attempt=dict(check_id=attempt["id"], seq=attempt["seq"], started=attempt["started"],
                                 state="failed" if stale else attempt["state"],
                                 error="source" if stale else attempt["error"]), result=None)
        if (row := self._result(rows)) is not None:
            view["result"] = dict(check_id=row["id"], seq=row["seq"], finished=row["finished"],
                                  window=dict(start=row["window_start"], end=row["window_end"]),
                                  sources=json.loads(row["sources"]),
                                  failed_sources=json.loads(row["failed_sources"] or "[]"),
                                  terms=json.loads(row["terms"]),
                                  items=json.loads(row["items"]), qualifying=row["qualifying"],
                                  unscored=row["unscored"], outcome=row["outcome"], drafts_used=row["drafts_used"])
        return view

    def summary(self, account, digest):
        with closing(self._connect()) as db:
            rows = self._rows(db, account)
            saved = db.execute("SELECT count(*) FROM free_check_drafts WHERE account=?", (account,)).fetchone()[0]
        attempt, rerun = "none", "unavailable"
        result = self._result(rows)
        if rows:
            attempt = "failed" if self._stale(rows[0], self.clock()) else rows[0]["state"]
        if result is not None:
            if result["seq"] == 2:
                rerun = "used"
            elif digest is not None and result["digest"] != digest and attempt != "running":
                rerun = "available"
        return dict(attempt=attempt, rerun=rerun, saved_drafts=saved,
                    checks_used=result["seq"] if result is not None else 0,
                    drafts_used=result["drafts_used"] if result is not None else 0)

    @staticmethod
    def _post(row, item):
        if row is not None:
            for post in json.loads(row["items"]):
                if post["id"] == item:
                    return post
        raise KeyError(item)

    def reserve_draft(self, account, item):
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            result = self._result(self._rows(db, account))
            self._post(result, item)
            check_id = result["id"]
            row = db.execute("""UPDATE free_checks SET drafts_used=drafts_used+1
                WHERE id=? AND account=? AND drafts_used<3 RETURNING drafts_used""", (check_id, account)).fetchone()
            if row is None:
                raise FreeCheckRefused("draft_limit")
            return DraftReservation(check_id, row["drafts_used"])

    def release_draft(self, account, check_id):
        with closing(self._connect()) as db, db:
            row = db.execute("""UPDATE free_checks SET drafts_used=drafts_used-1
                WHERE id=? AND account=? AND drafts_used>0 RETURNING id""", (check_id, account)).fetchone()
            if row is None and db.execute("SELECT id FROM free_checks WHERE id=? AND account=? AND state='done'",
                                          (check_id, account)).fetchone() is None:
                raise KeyError(check_id)

    def save_draft(self, account, check_id, item, text, kind):
        with closing(self._connect()) as db, db:
            hold_account(db, account)
            row = db.execute("SELECT items FROM free_checks WHERE id=? AND account=? AND state='done'",
                             (check_id, account)).fetchone()
            item_post = self._post(row, item)
            if kind not in ("ai", "own") or not isinstance(text, str) or len(text) > 10_000:
                raise ValueError("Invalid draft")
            post = {key: item_post[key] for key in ("title", "url", "platform", "posted", "match")}
            if isinstance(item_post.get("author"), str) and item_post["author"]:
                post["author"] = item_post["author"]
            db.execute("""INSERT INTO free_check_drafts (account, check_id, item, post, text, kind, updated)
                VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(account, check_id, item) DO UPDATE SET
                text=excluded.text, kind=excluded.kind, updated=excluded.updated""",
                (account, check_id, item, json.dumps(post), text, kind, _iso(self.clock())))

    def draft_count(self, account, check_id):
        with closing(self._connect()) as db:
            rows = self._rows(db, account)
        result = self._result(rows)
        for row in rows:
            if row["id"] == check_id and row["state"] == "done":
                return row["drafts_used"], row["id"] == result["id"]
        raise KeyError(check_id)

    def drafts(self, account):
        with closing(self._connect()) as db:
            rows = db.execute("""SELECT d.check_id, d.item, d.post, d.text, d.kind, d.updated,
                    c.finished AS check_finished
                FROM free_check_drafts d LEFT JOIN free_checks c ON c.id=d.check_id AND c.account=d.account
                WHERE d.account=? ORDER BY d.updated DESC, d.check_id DESC, d.item""", (account,)).fetchall()
        return [dict(dict(row), post=json.loads(row["post"])) for row in rows]
