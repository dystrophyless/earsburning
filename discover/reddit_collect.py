"""Wide collection of Reddit posts for a confirmed product profile (#155).

Three channels feed one pool of candidate posts per product and account:

* ``community:<name>``: every new post of each profile community, no phrase filter;
* ``phrase:<text>``: a Reddit-wide search for each profile request phrase;
* ``competitor:<name>``: a Reddit-wide search for "alternative to <name>".

Meaning is never judged here (scoring is #145). Only removed or deleted posts
are dropped, and a post found through several channels is kept once with every
channel recorded. Author names are never read into storage.

The transport is replaceable: any object with ``community(name, after)`` and
``search(query, after)``, each returning ``(posts, after)`` where ``posts`` are
Reddit listing ``data`` dicts newest first and ``after`` is the next-page token
or ``None``. ``ListingTransport`` below reads public ``.json`` listings through
``reddit.Client`` (User-Agent, timeout, pacing, backoff on 429 and 5xx). Reddit
requires a written agreement and issued credentials for commercial use (see
docs/product/source-access/reddit-api.md), so production must swap in an
approved API client with the same two methods. Tests use recorded fixtures.
"""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
import time
from urllib.parse import quote, urlencode

from .profile import ProfileStore
from .reddit import BASE, Client, Unavailable, excerpt

INTERVAL = 900
BACKFILL_DAYS = 30
BACKFILL_PAGES = 15
NEW_PAGES = 3
PAGE_SIZE = 100
ROOT = "https://www.reddit.com"
GONE = ("[removed]", "[deleted]")


class ListingTransport:
    """Public JSON listings with the shared client's limits. Needs an agreement for production."""

    def __init__(self, client=None):
        self.client = client or Client()

    def _read(self, url):
        data = self.client.get(url)["data"]
        children = data["children"]
        if not isinstance(children, list) or len(children) > PAGE_SIZE:
            raise ValueError("Unexpected Reddit listing")
        return [c["data"] for c in children if c.get("kind") == "t3"], data.get("after")

    def community(self, name, after=None):
        query = dict(limit=PAGE_SIZE, raw_json=1, **({"after": after} if after else {}))
        return self._read(f"{ROOT}/r/{quote(name)}/new.json?{urlencode(query)}")

    def search(self, query, after=None):
        params = dict(q=query, sort="new", t="month", limit=PAGE_SIZE, type="link", raw_json=1,
                      **({"after": after} if after else {}))
        return self._read(BASE + urlencode(params))


def channels(profile):
    """Ordered channel names for a confirmed profile: (channel, kind, argument)."""
    out = []
    for item in profile["communities"]:
        out.append((f"community:{item['text'].lower()}", "community", item["text"]))
    for item in profile["phrases"]:
        out.append((f"phrase:{item['text']}", "search", item["text"]))
    for item in profile["competitors"]:
        out.append((f"competitor:{item['text']}", "search", f"alternative to {item['text']}"))
    return out


def normalize(raw):
    """A feed-shaped row, or None when the post is removed or deleted. Never reads the author."""
    key, title = raw["id"], raw["title"]
    if not isinstance(key, str) or not re.fullmatch("[0-9a-z]{1,16}", key):
        raise ValueError("Invalid post ID")
    body = raw.get("selftext") or ""
    if raw.get("removed_by_category") or body in GONE or raw.get("author") == "[deleted]" \
            or title in GONE:
        return None
    if not isinstance(title, str) or not title.strip():
        raise ValueError("Invalid title")
    community, permalink = raw["subreddit"], raw["permalink"]
    if not re.fullmatch(r"\w{1,32}", community) or not permalink.startswith("/r/"):
        raise ValueError("Invalid community or link")
    return dict(id="reddit:" + key, title=" ".join(title.split()), platform="reddit",
                community="r/" + community, url=ROOT + permalink,
                posted=datetime.fromtimestamp(raw["created_utc"], timezone.utc).isoformat(),
                excerpt=excerpt(body), created=float(raw["created_utc"]))


def read_channel(transport, kind, argument, since, floor):
    """New posts of one channel, newest first. Stops at the watermark or the backfill floor."""
    after, rows, newest = None, [], since
    for _ in range(BACKFILL_PAGES if since is None else NEW_PAGES):
        raws, after = (transport.community if kind == "community" else transport.search)(argument, after)
        oldest = None
        for raw in raws:
            created = float(raw["created_utc"])
            newest = created if newest is None else max(newest, created)
            oldest = created if oldest is None else min(oldest, created)
            if created <= (since if since is not None else floor):
                continue
            rows.append((raw, normalize(raw)))
        if not raws or not after or oldest <= (since if since is not None else floor):
            break
    return rows, newest


def setup(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS collected_posts(
            account TEXT, product TEXT, id TEXT, title TEXT, community TEXT, url TEXT,
            posted TEXT, excerpt TEXT, channels TEXT, created REAL,
            PRIMARY KEY(account, product, id));
        CREATE TABLE IF NOT EXISTS collected_channels(
            account TEXT, product TEXT, channel TEXT, watermark REAL,
            PRIMARY KEY(account, product, channel));
        CREATE TABLE IF NOT EXISTS collected_status(
            account TEXT, product TEXT, state TEXT, checked INTEGER, success INTEGER, due INTEGER,
            PRIMARY KEY(account, product));
    """)


def collect(db, account, profile, transport, clock=time.time):
    """One run for one confirmed profile. Returns the state; failures keep the last snapshot."""
    product = profile["product"]
    key = (account, product)
    now = int(clock())
    floor = now - BACKFILL_DAYS * 86400
    marks = dict(db.execute("SELECT channel, watermark FROM collected_channels WHERE account=? AND product=?", key))
    found, gone, new_marks = {}, set(), {}
    try:
        for channel, kind, argument in channels(profile):
            rows, newest = read_channel(transport, kind, argument, marks.get(channel), floor)
            if newest is not None:
                new_marks[channel] = newest
            for raw, post in rows:
                if post is None:
                    gone.add("reddit:" + raw["id"])
                    continue
                entry = found.setdefault(post["id"], dict(post, channels=[]))
                if channel not in entry["channels"]:
                    entry["channels"].append(channel)
    except (Unavailable, OSError, ValueError, KeyError, TypeError):
        with db:
            db.execute("INSERT INTO collected_status VALUES(?,?,?,?,NULL,?) ON CONFLICT(account,product) "
                       "DO UPDATE SET state=excluded.state, checked=excluded.checked, due=excluded.due",
                       (*key, "unavailable", now, now + INTERVAL))
        return "unavailable"

    with db:
        for channel in set(marks) - {c for c, _, _ in channels(profile)}:
            db.execute("DELETE FROM collected_channels WHERE account=? AND product=? AND channel=?", (*key, channel))
        for channel, mark in new_marks.items():
            db.execute("INSERT OR REPLACE INTO collected_channels VALUES(?,?,?,?)", (*key, channel, mark))
        for post_id in gone:
            db.execute("DELETE FROM collected_posts WHERE account=? AND product=? AND id=?", (*key, post_id))
        for post in found.values():
            old = db.execute("SELECT channels FROM collected_posts WHERE account=? AND product=? AND id=?",
                             (*key, post["id"])).fetchone()
            merged = list(dict.fromkeys((json.loads(old[0]) if old else []) + post["channels"]))
            db.execute("INSERT OR REPLACE INTO collected_posts VALUES(?,?,?,?,?,?,?,?,?,?)",
                       (*key, post["id"], post["title"], post["community"], post["url"],
                        post["posted"], post["excerpt"], json.dumps(merged), post["created"]))
        db.execute("DELETE FROM collected_posts WHERE account=? AND product=? AND created < ?", (*key, floor))
        db.execute("INSERT INTO collected_status VALUES(?,?,?,?,?,?) ON CONFLICT(account,product) DO UPDATE SET "
                   "state=excluded.state, checked=excluded.checked, success=excluded.success, due=excluded.due",
                   (*key, "ready", now, now, now + INTERVAL))
    return "ready"


def cycle(db, account, profile, transport, clock=time.time):
    """Run only when the product is due (every 15 minutes); otherwise report the saved state."""
    row = db.execute("SELECT state, due FROM collected_status WHERE account=? AND product=?",
                     (account, profile["product"])).fetchone()
    if row and clock() < row[1]:
        return row[0]
    return collect(db, account, profile, transport, clock)


def posts(db, account, product):
    """Collected posts, newest first, each with the channels that found it."""
    rows = db.execute("""SELECT id,title,community,url,posted,excerpt,channels FROM collected_posts
                         WHERE account=? AND product=? ORDER BY created DESC, id""", (account, product))
    return [dict(id=i, productId=product, title=t, platform="reddit", community=c, url=u, posted=p,
                 excerpt=e, channels=json.loads(ch)) for i, t, c, u, p, e, ch in rows]


def community_counts(db, account, profile):
    """Collected posts per profile community, zeros included, so dead communities can be reviewed."""
    counts = {f"r/{item['text']}": 0 for item in profile["communities"]}
    lowered = {name.lower(): name for name in counts}
    for community, count in db.execute("""SELECT community, COUNT(*) FROM collected_posts
                                          WHERE account=? AND product=? GROUP BY community""",
                                       (account, profile["product"])):
        if community.lower() in lowered:
            counts[lowered[community.lower()]] = count
    return counts


def main():
    cli = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    cli.add_argument("action", choices=["once", "show", "counts"])
    cli.add_argument("--db", required=True, type=Path)
    cli.add_argument("--account", required=True)
    args = cli.parse_args()
    profile = ProfileStore(args.db, args.account).get()
    if profile is None:
        cli.error("Confirm a product profile first")
    with closing(sqlite3.connect(args.db)) as db:
        setup(db)
        if args.action == "once":
            print(cycle(db, args.account, profile, ListingTransport()))
        elif args.action == "show":
            print(json.dumps(posts(db, args.account, profile["product"])))
        else:
            print(json.dumps(community_counts(db, args.account, profile)))


if __name__ == "__main__":
    main()
