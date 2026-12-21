"""Single-operator Ask HN feed. A refresh replaces one product snapshot atomically."""
from contextlib import closing
from datetime import datetime, timezone
from html import unescape
from http.client import HTTPException
import json
import re
import threading
from urllib.parse import urlencode
from urllib.request import urlopen

from . import db as database, events, fit_cache, status
from .account_guard import hold_account
from .db import connect


DECISIONS = ("pass", "watch", "ready", "replied")
PASS_REASONS = ("not_request", "no_fit", "too_late", "advertising", "other")
ACCOUNT_RE = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")


def excerpt(text, limit=500):
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "\u2026"


def now():
    return datetime.now(timezone.utc).isoformat()


def search(term):
    query = urlencode(dict(query=term, tags="ask_hn", hitsPerPage=50))
    with urlopen("https://hn.algolia.com/api/v1/search_by_date?" + query, timeout=10) as r:
        hits = json.loads(r.read(2_000_000))["hits"]
    if not isinstance(hits, list):
        raise ValueError("Expected a list")
    if len(hits) > 50:
        raise ValueError("Unexpected result size")
    return hits


def classify(text, term=None):
    if re.search(r"^(ask hn:\s*)?(who (needs contributors|wants to be hired|is hiring)|"
                 r"freelancer|seeking work)|security incident", text, re.I):
        return "uncertain"
    for kind, pattern in (
        ("closed", r"\b(solved|resolved|we chose|i chose|went with|found a solution|no longer looking)\b"),
        ("promotion", r"\b(show hn|i built|we built|we launched|try our|looking for feedback)\b"),
        ("request", r"\b(recommend(ations?)?|alternatives? to|looking for|in search of|"
                    r"what (do you|are you) us(e|ing)|any good|best (tools?|software|app)|"
                    r"need (a|an) (solution|tool|app|service|system))\b"),
    ):
        for match in re.finditer(pattern, text, re.I):
            if kind == "request" and term:
                nearby = text[max(0, match.start() - 100):match.end() + 100]
                if term.casefold() not in nearby.casefold():
                    continue
            return kind
    return "uncertain"


def collect(product, terms, fetch):
    rows = {}
    for term in terms:
        for hit in fetch(term):
            key = hit["objectID"]
            if not re.fullmatch("[0-9]{1,16}", key):
                raise ValueError("Invalid item ID")
            title = hit["title"]
            if not isinstance(title, str) or not title.strip():
                raise ValueError("Invalid title")
            title = title.strip()
            body = unescape(re.sub("<[^>]*>", " ", hit.get("story_text") or ""))
            text = " ".join((title + " " + body).split())
            if not re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", text, re.I):
                continue
            if key not in rows:
                rows[key] = dict(id="hn:" + key, productId=product, title=title,
                                 platform="Hacker News", community="Ask HN",
                                 url="https://news.ycombinator.com/item?id=" + key,
                                 posted=datetime.fromtimestamp(hit["created_at_i"], timezone.utc).isoformat(),
                                 intent=classify(text, term), matched_terms=[],
                                 excerpt=excerpt(body))
            elif rows[key]["intent"] == "uncertain":
                rows[key]["intent"] = classify(text, term)
            if term not in rows[key]["matched_terms"]:
                rows[key]["matched_terms"].append(term)
    return sorted(rows.values(), key=lambda item: item["posted"], reverse=True)


_LOCKS, _LOCKS_GUARD = {}, threading.Lock()


def _refresh_lock(path, account, product):
    """One lock per (database, account, product); a single process only."""
    key = (str(path), account, product)
    with _LOCKS_GUARD:
        return _LOCKS.setdefault(key, threading.Lock())


class Store:
    def __init__(self, path, account="owner"):
        if not isinstance(account, str) or not ACCOUNT_RE.fullmatch(account):
            raise ValueError("Invalid account")
        self.path, self.account = path, account
        if database.once(path, "feed", self._create_postgres):
            return
        db = connect(path, isolation_level=None)
        try:
            db.execute("BEGIN IMMEDIATE")
            try:
                self._migrate(db)
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
        finally:
            db.close()

    @staticmethod
    def _create_postgres(db):
        """The current schema in one step; PostgreSQL databases never had the older SQLite layouts."""
        db.execute("""CREATE TABLE IF NOT EXISTS feeds (
            account TEXT NOT NULL, product TEXT NOT NULL, terms TEXT NOT NULL,
            state TEXT DEFAULT 'pending', checked TEXT, success TEXT, items TEXT DEFAULT '[]',
            PRIMARY KEY(account, product))""")
        db.execute("CREATE TABLE IF NOT EXISTS setups (account TEXT PRIMARY KEY, product TEXT NOT NULL)")
        db.execute("""CREATE TABLE IF NOT EXISTS decisions (
            seq INTEGER PRIMARY KEY AUTOINCREMENT, account TEXT NOT NULL DEFAULT 'owner',
            product TEXT NOT NULL, item TEXT NOT NULL,
            decision TEXT NOT NULL CHECK (decision IN ('pass','watch','ready','replied')),
            saved TEXT NOT NULL, reason TEXT)""")
        db.execute("CREATE INDEX IF NOT EXISTS decisions_item ON decisions(account, product, item, seq)")
        fit_cache.setup(db)

    @staticmethod
    def _migrate(db):
        feeds = """CREATE TABLE IF NOT EXISTS {} (
            account TEXT NOT NULL, product TEXT NOT NULL, terms TEXT NOT NULL,
            state TEXT DEFAULT 'pending', checked TEXT, success TEXT, items TEXT DEFAULT '[]',
            PRIMARY KEY(account, product))"""
        db.execute(feeds.format("feeds"))
        fit_cache.setup(db)
        db.execute("""CREATE TABLE IF NOT EXISTS setups (
            account TEXT PRIMARY KEY, product TEXT NOT NULL)""")
        decisions = """CREATE TABLE IF NOT EXISTS {} (
            seq INTEGER PRIMARY KEY AUTOINCREMENT, account TEXT NOT NULL DEFAULT 'owner',
            product TEXT NOT NULL, item TEXT NOT NULL,
            decision TEXT NOT NULL CHECK (decision IN ('pass','watch','ready','replied')),
            saved TEXT NOT NULL)"""
        db.execute(decisions.format("decisions"))
        if "account" not in {r[1] for r in db.execute("PRAGMA table_info(feeds)")}:
            db.execute("DROP TABLE IF EXISTS feeds_new")
            db.execute(feeds.format("feeds_new"))
            db.execute("""INSERT INTO feeds_new(account, product, terms, state, checked, success, items)
                SELECT 'owner', product, terms, state, checked, success, items FROM feeds""")
            db.execute("DROP TABLE feeds")
            db.execute("ALTER TABLE feeds_new RENAME TO feeds")
        if "account" not in {r[1] for r in db.execute("PRAGMA table_info(decisions)")}:
            db.execute("ALTER TABLE decisions ADD COLUMN account TEXT NOT NULL DEFAULT 'owner'")
        if "reason" not in {r[1] for r in db.execute("PRAGMA table_info(decisions)")}:
            db.execute("ALTER TABLE decisions ADD COLUMN reason TEXT")
        schema = db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='decisions'").fetchone()[0]
        widened = re.sub(r"(CHECK\s*\(\s*decision\s+IN\s*\([^)]*)\)", r"\1,'replied')", schema, count=1)
        if "'replied'" not in schema and widened != schema:
            # SQLite cannot widen a CHECK constraint: copy every column into a table whose
            # definition differs only in the allowed decisions.
            db.execute("DROP TABLE IF EXISTS decisions_new")
            db.execute(re.sub(r"^CREATE TABLE\s+(IF NOT EXISTS\s+)?\"?decisions\"?", "CREATE TABLE decisions_new", widened))
            db.execute("INSERT INTO decisions_new SELECT * FROM decisions")
            db.execute("DROP TABLE decisions")
            db.execute("ALTER TABLE decisions_new RENAME TO decisions")
        db.execute("DROP INDEX IF EXISTS decisions_item")
        db.execute("CREATE INDEX decisions_item ON decisions(account, product, item, seq)")

    def products(self):
        with closing(connect(self.path)) as db:
            return [r[0] for r in db.execute(
                "SELECT product FROM feeds WHERE account=? ORDER BY product", (self.account,))]

    def configure(self, product, terms):
        terms = list(dict.fromkeys(" ".join(q.split()) for q in terms if q.strip()))
        if not product.strip() or not 1 <= len(terms) <= 8 or any(len(q) > 80 for q in terms):
            raise ValueError("Supply a product and 1 to 8 short search phrases")
        with closing(connect(self.path)) as db, db:
            hold_account(db, self.account)
            db.execute("""INSERT INTO feeds(account, product, terms) VALUES (?, ?, ?)
                ON CONFLICT(account, product) DO UPDATE SET terms=excluded.terms, state='pending',
                items='[]', checked=NULL, success=NULL WHERE feeds.terms != excluded.terms""",
                       (self.account, product, json.dumps(terms)))

    @staticmethod
    def setup_accounts(path):
        """Accounts that saved a product through setup."""
        with closing(connect(path)) as db:
            return [r[0] for r in db.execute("SELECT account FROM setups ORDER BY account")]

    def current(self):
        """The product this account saved through setup, or None."""
        with closing(connect(self.path)) as db:
            row = db.execute("SELECT product FROM setups WHERE account=?", (self.account,)).fetchone()
        return row and row[0]

    def setup(self, product, phrases, reset=True):
        """Save the product and phrases, optionally keeping the saved feed and decisions."""
        if not isinstance(product, str) or not 1 <= len(product.strip()) <= 80:
            raise ValueError("Product name must have 1 to 80 characters")
        if not isinstance(phrases, list) or not all(isinstance(q, str) for q in phrases):
            raise ValueError("Phrases must be a list of text")
        terms = [" ".join(q.split()) for q in phrases]
        if not 1 <= len(terms) <= 10:
            raise ValueError("Enter 1 to 10 search phrases")
        if any(not 1 <= len(q) <= 100 for q in terms):
            raise ValueError("Each search phrase must have 1 to 100 characters")
        product, terms = product.strip(), list(dict.fromkeys(terms))
        with closing(connect(self.path)) as db, db:
            if not reset:
                db.execute("BEGIN IMMEDIATE")
            hold_account(db, self.account)
            if reset:
                db.execute("""INSERT INTO feeds(account, product, terms) VALUES (?, ?, ?)
                    ON CONFLICT(account, product) DO UPDATE SET terms=excluded.terms, state='pending',
                    items='[]', checked=NULL, success=NULL WHERE feeds.terms != excluded.terms""",
                           (self.account, product, json.dumps(terms)))
            else:
                self._save_without_reset(db, product, json.dumps(terms))
            db.execute("""INSERT INTO setups(account, product) VALUES (?, ?)
                ON CONFLICT(account) DO UPDATE SET product=excluded.product""", (self.account, product))
        return product, terms

    def _save_without_reset(self, db, product, terms):
        # A new name inherits the frozen snapshot and its decisions, including the item keys
        # used for saved reply text. A previously configured product keeps its own snapshot.
        copied = db.execute("""INSERT INTO feeds(account, product, terms, state, checked, success, items)
            SELECT f.account, ?, ?, f.state, f.checked, f.success, f.items FROM feeds f JOIN setups s
            ON f.account=s.account AND f.product=s.product WHERE f.account=? AND f.product<>?
            ON CONFLICT(account, product) DO NOTHING RETURNING product""",
                            (product, terms, self.account, product)).fetchone()
        if copied:
            db.execute("""INSERT INTO decisions(account, product, item, decision, saved, reason)
                SELECT d.account, ?, d.item, d.decision, d.saved, d.reason FROM decisions d JOIN setups s
                ON d.account=s.account AND d.product=s.product WHERE d.account=? ORDER BY d.seq""",
                       (product, self.account))
        else:
            db.execute("""INSERT INTO feeds(account, product, terms) VALUES (?, ?, ?)
                ON CONFLICT(account, product) DO UPDATE SET terms=excluded.terms""",
                       (self.account, product, terms))

    def feed(self, product):
        with closing(connect(self.path)) as db:
            row = db.execute("SELECT terms,state,checked,success,items FROM feeds WHERE account=? AND product=?",
                             (self.account, product)).fetchone()
            latest = {item: (decision, saved, reason) for item, decision, saved, reason in db.execute(
                """SELECT item, decision, saved, reason FROM decisions WHERE seq IN
                   (SELECT MAX(seq) FROM decisions WHERE account=? AND product=? GROUP BY item)""",
                (self.account, product))}
        if row is None:
            raise KeyError(product)
        terms, state, checked, success, items = row
        items = json.loads(items)
        for item in items:
            item["decision"], item["decided"], item["reason"] = latest.get(item["id"], (None, None, None))
        return dict(productId=product, terms=json.loads(terms), state=state,
                    checked=checked, last_success=success, items=items)

    def decide(self, product, item, decision, reason=None):
        if not isinstance(decision, str) or decision not in DECISIONS:
            raise ValueError("Unknown decision")
        if reason is not None and (decision != "pass" or reason not in PASS_REASONS):
            raise ValueError("Unknown reason")
        db = connect(self.path, isolation_level=None)
        try:
            db.execute("BEGIN IMMEDIATE")
            try:
                hold_account(db, self.account)
                row = db.execute("SELECT items FROM feeds WHERE account=? AND product=?",
                                 (self.account, product)).fetchone()
                if row is None:
                    raise KeyError(product)
                found = next((i for i in json.loads(row[0]) if i.get("id") == item), None)
                if found is None:
                    raise KeyError(item)
                last = db.execute("""SELECT decision, saved, reason FROM decisions
                    WHERE account=? AND product=? AND item=? ORDER BY seq DESC LIMIT 1""",
                    (self.account, product, item)).fetchone()
                if last is None or (last[0], last[2]) != (decision, reason):
                    last = (decision, now(), reason)
                    db.execute("""INSERT INTO decisions(account, product, item, decision, saved, reason)
                        VALUES (?, ?, ?, ?, ?, ?)""",
                               (self.account, product, item, decision, last[1], reason))
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
        finally:
            db.close()
        found["decision"], found["decided"], found["reason"] = last
        return found

    def history(self, product, item):
        with closing(connect(self.path)) as db:
            return [dict(decision=d, saved=s, reason=r) for d, s, r in db.execute(
                """SELECT decision, saved, reason FROM decisions WHERE account=? AND product=? AND item=?
                   ORDER BY seq""", (self.account, product, item))]

    def _kept(self, product, failed):
        """Previous items of failed named sources, so one failing source keeps its posts in the feed."""
        with closing(connect(self.path)) as db:
            row = db.execute("SELECT items FROM feeds WHERE account=? AND product=?",
                             (self.account, product)).fetchone()
        previous = json.loads(row[0]) if row else []
        kept = []
        for source, error in failed:
            prefix = getattr(source, "prefix", None)
            events.emit("source_failed", source=prefix or "unnamed", reason=type(error).__name__)
            if prefix:
                status.record(self.path, prefix, type(error).__name__)
                kept += [i for i in previous if str(i.get("id", "")).startswith(prefix + ":")]
        return kept

    def _read(self, source, product, terms):
        if getattr(source, "per_account", False):
            return source(product, terms, account=self.account)
        return source(product, terms)

    def refresh(self, product, fetch=search, sources=None, scorer=None, retry_errors=False,
                *, fit_check=None, match_targets=None):
        """sources: callables (product, terms) -> items; default is Ask HN via fetch.
        scorer: optional callable (store, product, items) run after a complete snapshot is saved.
        fit_check: optional match stage, batched when match_targets is provided.
        retry_errors: propagate a source failure after saving the feed status for queue redelivery.
        Sources marked per_account receive account=. Refreshes of one (database, account, product)
        read and write their snapshot one at a time, so a later refresh reads only after the earlier
        one wrote. The match stage runs after the lock is released, so a slow check never holds the
        next refresh. The lock covers a single process only.
        """
        with _refresh_lock(self.path, self.account, product):
            items = self._refresh(product, fetch, sources, scorer, retry_errors)
        if fit_check is not None and items:
            if match_targets is None:
                fit_check.refresh([(self, product)])
            else:
                match_targets.append((self, product))

    def _refresh(self, product, fetch, sources, scorer, retry_errors):
        """Read the sources and save one snapshot. Returns the saved items, or None when every source failed."""
        terms = self.feed(product)["terms"]
        params = (self.account, product, json.dumps(terms))
        sources = sources or [lambda p, t: collect(p, t, fetch)]
        results, failed = [], []
        for source in sources:
            try:
                results.append(list(self._read(source, product, terms)))
            except (OSError, HTTPException, KeyError, TypeError, ValueError, OverflowError, AttributeError) as error:
                failed.append((source, error))
        # Only named sources are isolated; an unnamed failure keeps the whole previous snapshot.
        errors = [error for _, error in failed]
        if any(getattr(source, "prefix", None) is None for source, _ in failed):
            failed = [(source, None) for source in sources]
        if len(failed) < len(sources):
            items = [i for found in results for i in found]
            if failed:
                items += self._kept(product, failed)
            items.sort(key=lambda item: item["posted"], reverse=True)
        if len(failed) == len(sources):
            with closing(connect(self.path)) as db, db:
                db.execute("""UPDATE feeds SET checked=?, state=CASE WHEN success IS NULL
                    THEN 'unavailable' ELSE 'stale' END WHERE account=? AND product=? AND terms=?""",
                           (now(), *params))
            if retry_errors:
                raise errors[0]
            return None
        else:
            stamp = now()
            with closing(connect(self.path)) as db, db:
                db.execute("""UPDATE feeds SET state=?, checked=?, success=?, items=?
                    WHERE account=? AND product=? AND terms=?""",
                           ("ready" if items else "empty", stamp, stamp, json.dumps(items), *params))
            if scorer is not None and items:
                try:
                    scorer(self, product, items)
                except (OSError, *database.Error, ValueError, KeyError, TypeError):
                    pass  # Scoring is retried on the next refresh and must never fail a refresh.
            return items
