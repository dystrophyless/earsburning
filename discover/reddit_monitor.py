"""Server-side Reddit collection for opted-in Discover products."""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import time

from .feed import classify

INTERVAL = 900


def setup(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS reddit_products(
            account TEXT, product TEXT, terms TEXT, pins TEXT,
            PRIMARY KEY(account, product));
        CREATE TABLE IF NOT EXISTS reddit_matches(
            account TEXT, product TEXT, post TEXT, matched TEXT,
            PRIMARY KEY(account, product, post));
        CREATE TABLE IF NOT EXISTS reddit_posts(
            id TEXT PRIMARY KEY, body TEXT, seen INTEGER);
        CREATE TABLE IF NOT EXISTS reddit_status(
            id INTEGER PRIMARY KEY, state TEXT, checked INTEGER, success INTEGER,
            due INTEGER, cursor INTEGER);
        INSERT OR IGNORE INTO reddit_status VALUES(1,'idle',0,NULL,0,0);
    """)


def configure(db, account, product, pins=None):
    with db:
        db.execute("DELETE FROM reddit_matches WHERE account=? AND product=?", (account, product))
        db.execute("DELETE FROM reddit_products WHERE account=? AND product=?", (account, product))
        if pins is not None:
            if len(pins) > 5 or any(not re.fullmatch("[a-zA-Z0-9_]{1,32}", p) for p in pins):
                raise ValueError("Supply up to five bare subreddit names")
            row = db.execute("SELECT terms FROM feeds WHERE account=? AND product=?",
                             (account, product)).fetchone()
            if not row:
                raise ValueError("Configure this Discover product first")
            db.execute("INSERT INTO reddit_products VALUES(?,?,?,?)",
                       (account, product, row[0], json.dumps(pins)))
        prune(db)


def prune(db):
    db.execute("""DELETE FROM reddit_posts WHERE NOT EXISTS
               (SELECT 1 FROM reddit_matches WHERE post=reddit_posts.id)""")


def results(db, account, product):
    rows = db.execute("""SELECT body,matched FROM reddit_matches
        JOIN reddit_posts ON post=id JOIN reddit_products USING(account,product)
        JOIN feeds USING(account,product,terms)
        WHERE account=? AND product=? ORDER BY seen DESC,post""", (account, product))
    for body, matched in rows:
        item = json.loads(body)
        post = item["post"]
        terms = json.loads(matched)
        text = post["title"] + " " + post["excerpt"]
        post.update(productId=product, matched_terms=terms, intent=classify(text, terms[0]))
        yield item


def matches(post, terms):
    text = post["title"] + " " + post["excerpt"]
    return [t for t in terms if re.search(r"(?<!\w)" + re.escape(t) + r"(?!\w)", text, re.I)]


def retrieve(pages, parser, products, cursor, history):
    # Rotate bounded batches so large accounts cannot monopolize the first page.
    terms = list(dict.fromkeys(t for phrases, _ in products.values() for t in phrases))
    start = cursor * 8 % len(terms)
    terms = (terms[start:] + terms[:start])[:8]
    candidates = {}
    partial = False
    scores = {key: Counter() for key in products}
    for term, html in zip(terms, pages.listings(terms), strict=True):
        items = parser.parse_listing(html)
        partial |= not items
        for post in items:
            if not matches(post, [term]):
                continue
            candidates[post["id"]] = post
            for key, (phrases, _) in products.items():
                if term in phrases:
                    scores[key][post["community"][2:].lower()] += 1

    communities = {}
    for key, (_, pins) in products.items():
        for name in pins + [name for name, _ in scores[key].most_common(3)] + history[key]:
            communities.setdefault(name.lower(), set()).add(key)
    names = list(communities)
    if names:
        start = cursor * 10 % len(names)
        names = (names[start:] + names[:start])[:10]
    for name, html in zip(names, pages.listings([], names), strict=True):
        items = parser.parse_listing(html)
        partial |= not items
        for post in items:
            if any(matches(post, products[key][0]) for key in communities[name]):
                candidates[post["id"]] = post

    posts = sorted(candidates.values(), key=lambda p: p["posted"], reverse=True)
    updates = []
    # Reserve part of each batch for older candidates and their edited replies.
    if len(posts) > 10:
        tail = posts[5:]
        offset = 5 * cursor % len(tail)
        posts = posts[:5] + (tail[offset:] + tail[:offset])[:5]
    for post in posts:
        html = pages.thread(post["url"])
        current = next((p for p in parser.parse_listing(html) if p["id"] == post["id"]), None)
        if current is None:
            partial = True
            continue
        item = dict(post=current, comments=parser.parse_thread([html]), coverage="initial_html_only")
        updates.append(item)
    return updates, partial


def cycle(db, pages, parser, clock=time.time):
    state, due, cursor = db.execute("SELECT state,due,cursor FROM reddit_status").fetchone()
    if clock() < due:
        return state
    active = db.execute("""SELECT account,product,terms,pins FROM reddit_products
                           JOIN feeds USING(account,product,terms) ORDER BY account,product""")
    products = {(a, p): (json.loads(t), json.loads(s)) for a, p, t, s in active}
    try:
        history = {key: [] for key in products}
        for account, product, body in db.execute(
            '''SELECT account,product,body FROM reddit_matches JOIN reddit_posts ON post=id
               JOIN reddit_products USING(account,product) JOIN feeds USING(account,product,terms)
               WHERE seen >= ? ORDER BY seen DESC''', (int(clock()) - 7 * 86400,)
        ):
            names = history.get((account, product))
            name = json.loads(body)["post"]["community"][2:].lower()
            if names is not None and len(names) < 3 and name not in names:
                names.append(name)
        updates, partial = retrieve(pages, parser, products, cursor, history) if products else ([], False)
        if partial and not updates:
            raise ValueError("No readable results")
    except (OSError, ValueError, KeyError, TypeError):
        state = "limited" if pages.limited else "unavailable"
        now = int(clock())
        with db:
            db.execute("UPDATE reddit_status SET state=?,checked=?,due=?,cursor=cursor+1",
                       (state, now, now + (3600 if pages.limited else INTERVAL)))
        return state

    now = int(clock())
    state = "partial" if partial else ("ready" if products else "idle")
    with db:
        db.execute('''DELETE FROM reddit_matches WHERE NOT EXISTS
            (SELECT 1 FROM reddit_products p JOIN feeds USING(account,product,terms)
             WHERE p.account=reddit_matches.account AND p.product=reddit_matches.product)''')
        db.execute("DELETE FROM reddit_posts WHERE seen < ?", (now - 7 * 86400,))
        db.execute("DELETE FROM reddit_matches WHERE post NOT IN (SELECT id FROM reddit_posts)")
        for item in updates:
            post = item["post"]
            db.execute("INSERT OR REPLACE INTO reddit_posts VALUES(?,?,?)",
                       (post["id"], json.dumps(item), now))
            db.execute("DELETE FROM reddit_matches WHERE post=?", (post["id"],))
            for (account, product), (terms, _) in products.items():
                found = matches(post, terms)
                if found:
                    db.execute("""INSERT INTO reddit_matches SELECT account,product,?,?
                        FROM reddit_products JOIN feeds USING(account,product,terms)
                        WHERE account=? AND product=? AND terms=?""",
                               (post["id"], json.dumps(found), account, product, json.dumps(terms)))
        prune(db)
        db.execute("""UPDATE reddit_status SET state=?,checked=?,
                   success=CASE WHEN ?='ready' THEN ? ELSE success END,due=?,cursor=cursor+1""",
                   (state, now, state, now, now + (INTERVAL if products else 60)))
    return state


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["enable", "disable", "show", "status", "run", "once"])
    cli.add_argument("--db", required=True, type=Path)
    cli.add_argument("--account")
    cli.add_argument("--product")
    cli.add_argument("--subreddit", action="append", default=[])
    args = cli.parse_args()
    if not args.db.is_file():
        cli.error("Expected the server Discover database")
    key = args.account, args.product
    if args.action in ("enable", "disable", "show") and not all(key):
        cli.error("Supply --account and --product")
    with closing(sqlite3.connect(args.db)) as db:
        setup(db)
        if args.action in ("enable", "disable"):
            configure(db, *key, args.subreddit if args.action == "enable" else None)
        elif args.action == "show":
            print(json.dumps(list(results(db, *key))))
        elif args.action == "status":
            db.row_factory = sqlite3.Row
            print(json.dumps(dict(db.execute("SELECT * FROM reddit_status").fetchone())))
        else:
            from . import reddit_html
            from .reddit_fetch import Pages
            # A separate SQLite lock prevents overlapping workers without locking Discover.
            with closing(sqlite3.connect(str(args.db.resolve()) + ".worker", timeout=0)) as lock:
                lock.execute("BEGIN IMMEDIATE")
                while True:
                    state = cycle(db, Pages(), reddit_html)
                    print(state, flush=True)
                    if args.action == "once":
                        return
                    due = db.execute("SELECT due FROM reddit_status").fetchone()[0]
                    time.sleep(max(1, due - time.time()))


if __name__ == "__main__":
    main()
