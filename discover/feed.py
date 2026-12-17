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
        if row is None:
            raise KeyError(product)
        terms, state, checked, success, items = row
        return dict(productId=product, terms=json.loads(terms), state=state,
                    checked=checked, last_success=success, items=json.loads(items))

    def refresh(self, product, fetch=search):
        terms = self.feed(product)["terms"]
        params = (product, json.dumps(terms))
        try:
            items = collect(product, terms, fetch)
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
