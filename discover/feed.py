"""Single-operator Ask HN feed. A refresh replaces one product snapshot atomically."""
from contextlib import closing
from datetime import datetime, timezone
from html import unescape
from http.client import HTTPException
import json
import re
import sqlite3
from urllib.parse import urlencode
from urllib.request import urlopen


DECISIONS = ("pass", "watch", "ready")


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
                                 intent=classify(text, term), matched_terms=[])
            elif rows[key]["intent"] == "uncertain":
                rows[key]["intent"] = classify(text, term)
            if term not in rows[key]["matched_terms"]:
                rows[key]["matched_terms"].append(term)
    return sorted(rows.values(), key=lambda item: item["posted"], reverse=True)


class Store:
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS feeds (
                product TEXT PRIMARY KEY, terms TEXT NOT NULL, state TEXT DEFAULT 'pending',
                checked TEXT, success TEXT, items TEXT DEFAULT '[]')""")
            db.execute("""CREATE TABLE IF NOT EXISTS decisions (
                seq INTEGER PRIMARY KEY AUTOINCREMENT, product TEXT NOT NULL, item TEXT NOT NULL,
                decision TEXT NOT NULL CHECK (decision IN ('pass','watch','ready')),
                saved TEXT NOT NULL)""")
            db.execute("CREATE INDEX IF NOT EXISTS decisions_item ON decisions(product, item, seq)")

    def configure(self, product, terms):
        terms = list(dict.fromkeys(" ".join(q.split()) for q in terms if q.strip()))
        if not product.strip() or not 1 <= len(terms) <= 8 or any(len(q) > 80 for q in terms):
            raise ValueError("Supply a product and 1 to 8 short search phrases")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""INSERT INTO feeds(product, terms) VALUES (?, ?)
                ON CONFLICT(product) DO UPDATE SET terms=excluded.terms, state='pending',
                items='[]', checked=NULL, success=NULL WHERE feeds.terms != excluded.terms""",
                       (product, json.dumps(terms)))

    def feed(self, product):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT terms,state,checked,success,items FROM feeds WHERE product=?",
                             (product,)).fetchone()
            latest = {item: (decision, saved) for item, decision, saved in db.execute(
                """SELECT item, decision, saved FROM decisions WHERE seq IN
                   (SELECT MAX(seq) FROM decisions WHERE product=? GROUP BY item)""", (product,))}
        if row is None:
            raise KeyError(product)
        terms, state, checked, success, items = row
        items = json.loads(items)
        for item in items:
            item["decision"], item["decided"] = latest.get(item["id"], (None, None))
        return dict(productId=product, terms=json.loads(terms), state=state,
                    checked=checked, last_success=success, items=items)

    def decide(self, product, item, decision):
        if not isinstance(decision, str) or decision not in DECISIONS:
            raise ValueError("Unknown decision")
        db = sqlite3.connect(self.path, isolation_level=None)
        try:
            db.execute("BEGIN IMMEDIATE")
            try:
                row = db.execute("SELECT items FROM feeds WHERE product=?", (product,)).fetchone()
                if row is None:
                    raise KeyError(product)
                found = next((i for i in json.loads(row[0]) if i.get("id") == item), None)
                if found is None:
                    raise KeyError(item)
                last = db.execute("""SELECT decision, saved FROM decisions
                    WHERE product=? AND item=? ORDER BY seq DESC LIMIT 1""", (product, item)).fetchone()
                if last is None or last[0] != decision:
                    last = (decision, now())
                    db.execute("INSERT INTO decisions(product, item, decision, saved) VALUES (?, ?, ?, ?)",
                               (product, item, *last))
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
        finally:
            db.close()
        found["decision"], found["decided"] = last
        return found

    def history(self, product, item):
        with closing(sqlite3.connect(self.path)) as db:
            return [dict(decision=d, saved=s) for d, s in db.execute(
                "SELECT decision, saved FROM decisions WHERE product=? AND item=? ORDER BY seq",
                (product, item))]

    def refresh(self, product, fetch=search, sources=None):
        """sources: callables (product, terms) -> items; default is Ask HN via fetch."""
        terms = self.feed(product)["terms"]
        params = (product, json.dumps(terms))
        sources = sources or [lambda p, t: collect(p, t, fetch)]
        try:
            items = sorted((i for source in sources for i in source(product, terms)),
                           key=lambda item: item["posted"], reverse=True)
        except (OSError, HTTPException, KeyError, TypeError, ValueError, OverflowError, AttributeError):
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute("""UPDATE feeds SET checked=?, state=CASE WHEN success IS NULL
                    THEN 'unavailable' ELSE 'stale' END WHERE product=? AND terms=?""",
                           (now(), *params))
        else:
            stamp = now()
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute("""UPDATE feeds SET state=?, checked=?, success=?, items=?
                    WHERE product=? AND terms=?""",
                           ("ready" if items else "empty", stamp, stamp, json.dumps(items), *params))
