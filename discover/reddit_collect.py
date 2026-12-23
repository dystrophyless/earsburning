"""Wide collection of Reddit posts for a confirmed product profile (#155, #187).

Three channels feed one pool of candidate posts per product and account:

* ``community:<name>``: every new post of each profile community, no phrase filter;
* ``phrase:<text>``: a Reddit-wide search for each profile request phrase;
* ``competitor:<name>``: a Reddit-wide search for "alternative to <name>".

Meaning is never judged here (scoring is #145). Only removed or deleted posts
are dropped, and a post found through several channels is kept once with every
channel recorded. Author names are never read into storage. Phrases and
competitor names are also matched locally against every stored post.

The transport is replaceable: any object with ``community(name, token)`` and
``search(query, token)``, each returning ``(posts, token)`` where ``posts`` are
raw post dicts newest first and ``token`` is the next-page token or ``None``.
``default_transport`` builds the production chain (Monid only, with a daily
spending cap; see reddit_sources.py). A transport may set ``last_source`` (the
source of its last call), ``last_lagging`` (that source lags Reddit, so recent
intervals are re-read) and ``supports_search``. Tests use recorded fixtures.
Search channels are read at most once an hour; communities every cycle.

A ``Scheduler`` collects confirmed products for eligible accounts, one product
at a time, each no sooner than 15 minutes after its previous cycle started.
``FeedSource`` serves the stored posts to the feed without any network access.
"""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
import logging
import math
import os
import re
import time

from . import access, db as database, feed
from .account_guard import AccountGone, hold_account
from .profile import ProfileStore
from .reddit import Unavailable, excerpt
from .reddit_sources import BACKOFF, Budget, Failover, Health, Hold, MonidTransport

LOG = logging.getLogger("discover.reddit")

INTERVAL = 900
BACKFILL_DAYS = 30
LAG_GUARD = 12 * 3600
SEARCH_INTERVAL = 3600
ROOT = "https://www.reddit.com"
GONE = ("[removed]", "[deleted]")
ID_RE = re.compile("[0-9a-z]{1,16}")


def default_transport(db, clock=time.time):
    """The one place that builds the production chain: Monid only, under the daily budget."""
    return Failover([MonidTransport(budget=Budget(db, clock))], Health(db, clock), clock)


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


def is_gone(raw):
    return bool(raw.get("removed_by_category") or raw.get("selftext") in GONE
                or raw.get("title") in GONE or raw.get("author") == "[deleted]")


def normalize(raw):
    """A feed-shaped row, or None when the post is removed or deleted. Never reads the author."""
    key, title = raw["id"], raw["title"]
    if not isinstance(key, str) or not ID_RE.fullmatch(key):
        raise ValueError("Invalid post ID")
    body = raw.get("selftext") or ""
    if is_gone(raw):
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


def _epoch(token):
    match = re.fullmatch(r"before:(\d{1,12})", token) if isinstance(token, str) else None
    return int(match[1]) if match else None


def _reason(error):
    reason = getattr(error, "reason", None)
    return reason if isinstance(reason, str) else ("unreadable" if isinstance(error, ValueError) else "connection")


def _served(transport):
    return getattr(transport, "last_source", None) or getattr(transport, "name", "custom")


def _merge(ranges):
    """Merge overlapping or touching ranges: min low, max high, max until, next reset."""
    out = []
    for item in sorted(ranges, key=lambda r: (r["low"], r["high"])):
        if out and item["low"] <= out[-1]["high"]:
            last = out[-1]
            last["high"] = max(last["high"], item["high"])
            last["until"] = max(last["until"], item["until"])
            last["next"] = None
        else:
            out.append(dict(item))
    return out


def _walk(transport, kind, argument, token, stop, now, guard, inclusive, rows, gone, served):
    """Page through one interval. Returns (status, oldest live, guards).

    status is "done", "first" (the first request failed, with its reason) or "partial"
    (a later request failed or the tokens stopped progressing).
    """
    call = transport.community if kind == "community" else transport.search
    previous, seen, oldest, guards, pages = _epoch(token), set(), None, [], 0
    while True:
        try:
            raws, more = call(argument, token)
        except (Unavailable, OSError) as error:
            return ("partial" if pages else ("first", _reason(error))), oldest, guards
        pages += 1
        served.append(_served(transport))
        page_oldest = None
        reached = not raws
        for raw in raws:
            created = raw.get("created_utc")
            if is_gone(raw):
                if isinstance(raw.get("id"), str) and ID_RE.fullmatch(raw["id"]):
                    gone[raw["id"]] = created
                continue
            created = float(created)
            oldest = created if oldest is None else min(oldest, created)
            page_oldest = created if page_oldest is None else min(page_oldest, created)
            if created <= stop:
                reached = True
                if created < stop or not inclusive:
                    continue
            rows.append((raw, normalize(raw)))
        if guard and getattr(transport, "last_lagging", getattr(transport, "lagging", False)):
            top = _epoch(token) if token is not None else now
            bottom = stop
            if more and page_oldest is not None and not reached:
                bottom = page_oldest
            if top > now - LAG_GUARD:
                guards.append(dict(low=bottom, high=top, until=top + LAG_GUARD, next=None))
        if reached or not more:
            return "done", oldest, guards
        epoch = _epoch(more)
        if more in seen or (epoch is not None and previous is not None and epoch >= previous):
            return "partial", oldest, guards
        seen.add(more)
        previous = epoch if epoch is not None else previous
        token = more


def read_channel(transport, kind, argument, state, now):
    """Read one channel: range passes first, then the head read.

    ``state`` is ``{"watermark": float | None, "open": [range, ...]}``. Returns
    ``(rows, gone, watermark, open, served, failed)`` where rows are ``(raw, post)``
    pairs newest first, gone maps post IDs to a created time or None, ``served`` lists the
    sources that answered, and ``failed`` is the reason when the head's first request failed.
    """
    floor = now - BACKFILL_DAYS * 86400
    rows, gone, served, guards, kept = [], {}, [], [], []
    for item in sorted(state.get("open") or [], key=lambda r: -r["high"]):
        item = dict(item)
        guarded = item["until"] > 0
        if item["high"] < floor or (guarded and item["until"] <= now and item["next"] is None):
            continue
        begin = item["next"] if item["next"] is not None else item["high"]
        status, oldest, added = _walk(transport, kind, argument, f"before:{math.ceil(begin)}",
                                      item["low"], now, not guarded, True, rows, gone, served)
        guards += added
        if status == "done":
            if guarded:
                item["next"] = None
                if item["until"] > now:
                    kept.append(item)
        else:
            if status == "partial":
                item["next"] = oldest if oldest is not None else item["next"]
            kept.append(item)

    watermark = state.get("watermark")
    stop = watermark if watermark is not None else floor
    head_rows = []
    status, oldest, added = _walk(transport, kind, argument, None, stop, now, True, False, head_rows, gone, served)
    failed = None
    if isinstance(status, tuple):
        failed = status[1]
    else:
        rows += head_rows
        guards += added
        newest = max((float(r["created_utc"]) for r, _ in head_rows if not is_gone(r) and r.get("created_utc") is not None),
                     default=None)
        if newest is not None and (watermark is None or newest > watermark):
            watermark = newest
        if status == "partial":
            high = oldest if oldest is not None else now
            kept.append(dict(low=stop, high=high, until=0, next=None))
    return rows, gone, watermark, _merge(kept + guards), served, failed


def _add_column(db, table, column, kind):
    """Additive column on SQLite or PostgreSQL."""
    if getattr(db, "dialect", "sqlite") == "postgres":
        db.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {column} {kind}")
    elif column not in {row[1] for row in db.execute(f"PRAGMA table_info({table})")}:
        db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")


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
        CREATE TABLE IF NOT EXISTS collected_gone(
            account TEXT, product TEXT, id TEXT, created REAL,
            PRIMARY KEY(account, product, id));
    """)
    for table, column, kind in (("collected_channels", "open", "TEXT DEFAULT '[]'"),
                                ("collected_channels", "read_at", "INTEGER"),
                                ("collected_status", "source", "TEXT"),
                                ("collected_status", "started", "INTEGER"),
                                ("collected_status", "duration", "REAL")):
        _add_column(db, table, column, kind)
    Health(db).setup()
    Budget(db).setup()
    db.commit()


def _fail(db, key, started, clock, reason, quiet=False):
    now = int(clock())
    if not quiet:
        LOG.warning("reddit cycle failed account=%s product=%s reason=%s at=%s", key[0], key[1], reason, now)
    with db:
        hold_account(db, key[0])
        db.execute("INSERT INTO collected_status(account, product, state, checked, started, duration, due) "
                   "VALUES(?,?,?,?,?,?,?) ON CONFLICT(account,product) DO UPDATE SET state=excluded.state, "
                   "checked=excluded.checked, started=excluded.started, duration=excluded.duration, "
                   "due=excluded.due", (*key, "unavailable", now, started, now - started, started + INTERVAL))
    collect.last_changed = False
    return "unavailable"


def _matcher(profile):
    """Local matchers: (channel, compiled pattern) for each phrase and competitor."""
    def pattern(text):
        return re.compile(r"(?<!\w)" + re.escape(text) + r"(?!\w)", re.I)
    return ([(f"phrase:{i['text']}", pattern(i["text"])) for i in profile["phrases"]]
            + [(f"competitor:{i['text']}", pattern(i["text"])) for i in profile["competitors"]])


def collect(db, account, profile, transport, clock=time.time):
    """One whole cycle for one confirmed profile. Returns the state; failures keep the last snapshot."""
    product = profile["product"]
    key = (account, product)
    started = int(clock())
    now = started
    floor = now - BACKFILL_DAYS * 86400
    collect.last_changed = False
    rows_state, read_at = {}, {}
    for c, w, o, r in db.execute("SELECT channel, watermark, open, read_at FROM collected_channels "
                                 "WHERE account=? AND product=?", key):
        rows_state[c], read_at[c] = (w, json.loads(o or "[]")), r
    found, gone, states, served = {}, {}, {}, []
    community_total = community_down = 0
    reason = "connection"
    search_ok = getattr(transport, "supports_search", True)
    try:
        for channel, kind, argument in channels(profile):
            if kind == "search" and (not search_ok or (read_at.get(channel) is not None
                                                        and now - read_at[channel] < SEARCH_INTERVAL)):
                continue
            mark, ranges = rows_state.get(channel, (None, []))
            rows, gone_ids, newest, ranges, seen, failed = read_channel(
                transport, kind, argument, {"watermark": mark, "open": ranges}, now)
            served += seen
            community_total += kind == "community"
            if failed and not seen:
                reason = failed
                community_down += kind == "community"
                if kind != "community" and not getattr(transport, "quiet", False):
                    LOG.warning("reddit channel skipped kind=%s reason=%s at=%s", kind, failed, int(clock()))
                continue
            gone.update(gone_ids)
            states[channel] = (newest, ranges)
            for raw, post in rows:
                entry = found.setdefault(post["id"], dict(post, channels=[], body=raw.get("selftext") or ""))
                if channel not in entry["channels"]:
                    entry["channels"].append(channel)
    except (Unavailable, OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        return _fail(db, key, started, clock, _reason(error), getattr(transport, "quiet", False))
    if community_total and community_down == community_total:
        return _fail(db, key, started, clock, reason, getattr(transport, "quiet", False))

    matchers = _matcher(profile)
    gone_ids = {"reddit:" + i: c for i, c in gone.items()}
    with db:
        hold_account(db, account)
        before = dict(db.execute("SELECT id, channels FROM collected_posts WHERE account=? AND product=?", key))
        current = {c for c, _, _ in channels(profile)}
        for channel in set(rows_state) - current:
            db.execute("DELETE FROM collected_channels WHERE account=? AND product=? AND channel=?", (*key, channel))
        for channel, (mark, ranges) in states.items():
            db.execute("INSERT INTO collected_channels(account, product, channel, watermark, open, read_at) "
                       "VALUES(?,?,?,?,?,?) ON CONFLICT(account, product, channel) DO UPDATE SET "
                       "watermark=excluded.watermark, open=excluded.open, read_at=excluded.read_at",
                       (*key, channel, mark, json.dumps(ranges), now))
        for post_id, created in gone_ids.items():
            db.execute("DELETE FROM collected_posts WHERE account=? AND product=? AND id=?", (*key, post_id))
            db.execute("INSERT INTO collected_gone VALUES(?,?,?,?) ON CONFLICT(account, product, id) "
                       "DO UPDATE SET created=excluded.created",
                       (*key, post_id, float(created) if created is not None else float(now)))
        tombstones = {r[0] for r in db.execute("SELECT id FROM collected_gone WHERE account=? AND product=?", key)}
        for post in found.values():
            if post["id"] in tombstones:
                continue
            old = db.execute("SELECT channels FROM collected_posts WHERE account=? AND product=? AND id=?",
                             (*key, post["id"])).fetchone()
            matched = [c for c, rx in matchers if rx.search(post["title"] + " " + post["body"])]
            merged = list(dict.fromkeys((json.loads(old[0]) if old else []) + post["channels"] + matched))
            db.execute("INSERT INTO collected_posts VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(account, product, id) DO UPDATE "
                       "SET title=excluded.title, community=excluded.community, url=excluded.url, "
                       "posted=excluded.posted, excerpt=excluded.excerpt, channels=excluded.channels, "
                       "created=excluded.created",
                       (*key, post["id"], post["title"], post["community"], post["url"],
                        post["posted"], post["excerpt"], json.dumps(merged), post["created"]))
        for post_id, title, text, channel_list in db.execute(
                "SELECT id, title, excerpt, channels FROM collected_posts WHERE account=? AND product=?", key).fetchall():
            have = json.loads(channel_list)
            extra = [c for c, rx in matchers if c not in have and rx.search(title + " " + text)]
            if extra:
                db.execute("UPDATE collected_posts SET channels=? WHERE account=? AND product=? AND id=?",
                           (json.dumps(have + extra), *key, post_id))
        db.execute("DELETE FROM collected_posts WHERE account=? AND product=? AND created < ?", (*key, floor))
        db.execute("DELETE FROM collected_gone WHERE account=? AND product=? AND created < ?", (*key, floor))
        after = dict(db.execute("SELECT id, channels FROM collected_posts WHERE account=? AND product=?", key))
        end = int(clock())
        db.execute("INSERT INTO collected_status(account, product, state, checked, success, due, source, "
                   "started, duration) VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(account,product) DO UPDATE SET "
                   "state=excluded.state, checked=excluded.checked, success=excluded.success, due=excluded.due, "
                   "source=excluded.source, started=excluded.started, duration=excluded.duration",
                   (*key, "ready", end, end, started + INTERVAL, ",".join(dict.fromkeys(served)) or None,
                    started, end - started))
    collect.last_changed = before != after
    return "ready"


collect.last_changed = False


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


def ranking(db, account, profile, clock=time.time, days=7):
    """Posts with a phrase or competitor match per profile community in the window, zeros included."""
    since = clock() - days * 86400
    counts = {f"r/{item['text']}": 0 for item in profile["communities"]}
    lowered = {name.lower(): name for name in counts}
    for community, channel_list in db.execute(
            "SELECT community, channels FROM collected_posts WHERE account=? AND product=? AND created >= ?",
            (account, profile["product"], since)):
        if community.lower() in lowered and any(
                c.startswith(("phrase:", "competitor:")) for c in json.loads(channel_list)):
            counts[lowered[community.lower()]] += 1
    return [{"community": name, "matches": n} for name, n in sorted(counts.items(), key=lambda i: (-i[1], i[0]))]


class Scheduler:
    """Collects the most overdue confirmed product, one at a time."""

    def __init__(self, path, transport_factory=default_transport, on_update=None, clock=time.time,
                 idle=60, gap=2.0):
        self.path, self.factory, self.on_update, self.clock = path, transport_factory, on_update, clock
        self.idle, self.gap = idle, gap

    def _profiles(self):
        allowed = (access.Access(self.path, None, os.environ, clock=self.clock).polling_accounts()
                   if access.payments_on(os.environ) else None)
        found = []
        for account in feed.Store.setup_accounts(self.path):
            if allowed is not None and account not in allowed:
                continue
            profile = ProfileStore(self.path, account).get()
            if profile is not None:
                found.append((account, profile))
        return found

    def step(self):
        """Collect one due product and return the seconds to wait before the next step.

        While the provider is held (see ``Hold``), only one check an hour collects.
        """
        with closing(database.connect(self.path)) as db:
            setup(db)
            due = []
            for account, profile in self._profiles():
                row = db.execute("SELECT due FROM collected_status WHERE account=? AND product=?",
                                 (account, profile["product"])).fetchone()
                due.append(((row[0] or 0) if row else 0, account, profile["product"], profile))
            due.sort(key=lambda item: item[:3])
            now = self.clock()
            if due and due[0][0] <= now:
                _, account, product, profile = due[0]
                hold, limit = Hold(db, self.clock), Budget(db, self.clock).limit
                if not limit:
                    hold.enter("limit_zero", 0, 0)
                    return self.idle
                held, checking = hold.current(), None
                if held:
                    checking, until, stored = held
                    if checking == "daily_limit" and limit > stored:
                        until = int(now)
                        hold.enter(checking, until, limit)
                    if now < until:
                        return min(self.idle, until - now)
                    if not hold.claim():
                        return self.idle
                try:
                    self._collect(db, account, profile, hold, limit, checking)
                except AccountGone:
                    LOG.info("Reddit collection skipped because the account was deleted")
                    return self.gap
                if collect.last_changed and self.on_update is not None:
                    self.on_update(account, product)
                return self.gap
        return min(self.idle, max(0, due[0][0] - now)) if due else self.idle

    def _collect(self, db, account, profile, hold, limit, checking):
        """One cycle, then remember what it showed about the provider.

        ``checking`` is the cause of the hold being checked, or None.
        """
        started = int(self.clock())
        transport = self.factory(db, self.clock)
        transport.quiet_holds, transport.single_check = True, checking is not None
        try:
            collect(db, account, profile, transport, self.clock)
        finally:
            db.rollback()  # collect commits its writes; drop open reads or a failed statement
            cause = getattr(transport, "hold", None)
            if cause:
                # The UTC day that refused the request began no later than this cycle.
                until = (started // 86400 + 1) * 86400 if cause == "daily_limit" else int(self.clock()) + BACKOFF
                hold.enter(cause, until, limit)
            elif checking and getattr(transport, "answered", False):
                hold.clear(checking)

    def run(self, stop):
        while not stop.is_set():
            try:
                wait = self.step()
            except Exception as error:  # noqa: BLE001 - one bad step must not end the scheduler
                LOG.warning("reddit scheduler step failed reason=%s at=%s", type(error).__name__, int(self.clock()))
                wait = self.idle
            stop.wait(wait)


class FeedSource:
    """Feed source over stored posts only; never touches the network."""

    per_account = True

    def __init__(self, path):
        self.path = path

    def __call__(self, product, terms, account):
        try:
            profile = ProfileStore(self.path, account).get()
            if profile is None or profile["product"] != product:
                return []
            with closing(database.connect(self.path)) as db:
                setup(db)
                stored = posts(db, account, product)
        except (*database.Error, ValueError, KeyError, TypeError) as error:
            # A silent [] would save a snapshot without Reddit items; Store.refresh keeps the old one.
            raise Unavailable("Reddit store unavailable") from error
        items = []
        for post in stored:
            text = post["title"] + " " + post["excerpt"]
            terms_found = [c.split(":", 1)[1] for c in post["channels"] if c.startswith(("phrase:", "competitor:"))]
            items.append(dict(post, platform="Reddit", intent=feed.classify(text), matched_terms=terms_found))
        return items


def _status(db, path):
    rows = db.execute("SELECT account, product, state, started, duration, checked, success, due, source "
                      "FROM collected_status ORDER BY account, product").fetchall()
    products = []
    for account, product, state, started, duration, checked, success, due, source in rows:
        marks, opened = {}, {}
        for channel, mark, ranges in db.execute(
                "SELECT channel, watermark, open FROM collected_channels WHERE account=? AND product=? "
                "ORDER BY channel", (account, product)):
            marks[channel] = mark
            if json.loads(ranges or "[]"):
                opened[channel] = json.loads(ranges)
        profile = ProfileStore(path, account).get()
        rank = ranking(db, account, profile) if profile and profile["product"] == product else []
        products.append(dict(account=account, product=product, state=state, started=started, duration=duration,
                             checked=checked, success=success, due=due, source=source, watermarks=marks,
                             open=opened, ranking=rank))
    return {"sources": Health(db).rows(), "products": products}


def live_check(community, query, transports=None, clock=time.time):
    """One request per source and kind, with no database. Never raises."""
    makers = transports or [MonidTransport]
    lines = []
    for maker in makers:
        for page, argument in (("community", community), ("search", query)):
            transport = maker() if isinstance(maker, type) or not hasattr(maker, "community") else maker  # fresh per line
            call = getattr(transport, page)
            line = dict(source=transport.name, page=page, real_posts=0, posts=0, reason=None, newest_lag_hours=None)
            try:
                raws, _ = call(argument, None)
                live = [r for r in raws if not is_gone(r) and r.get("created_utc") is not None]
                line.update(real_posts=len(live), posts=len(raws))
                if live:
                    line["newest_lag_hours"] = round((clock() - max(float(r["created_utc"]) for r in live)) / 3600, 2)
            except Exception as error:  # noqa: BLE001 - the check reports every failure and exits 0
                line["reason"] = _reason(error) if isinstance(error, (Unavailable, OSError)) \
                    else "error:" + type(error).__name__
            lines.append(line)
    return lines


def main():
    cli = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    cli.add_argument("action", choices=["once", "show", "counts", "status", "live-check"])
    cli.add_argument("--db", help="SQLite file path or postgresql:// URL")
    cli.add_argument("--account")
    cli.add_argument("--community")
    cli.add_argument("--query")
    args = cli.parse_args()
    if args.action == "live-check":
        if not args.community or not args.query:
            cli.error("live-check needs --community and --query")
        for line in live_check(args.community, args.query):
            print(json.dumps(line))
        return
    if args.db is None:
        cli.error("--db is required")
    if args.action == "status":
        with closing(database.connect(args.db)) as db:
            setup(db)
            print(json.dumps(_status(db, args.db)))
        return
    if not args.account:
        cli.error("--account is required")
    if args.action == "once" and access.payments_on(os.environ):
        if not access.Access(args.db, None, os.environ).allows(args.account):
            raise SystemExit("This account is excluded from collection")
    profile = ProfileStore(args.db, args.account).get()
    if profile is None:
        cli.error("Confirm a product profile first")
    with closing(database.connect(args.db)) as db:
        setup(db)
        if args.action == "once":
            print(cycle(db, args.account, profile, default_transport(db)))
        elif args.action == "show":
            print(json.dumps(posts(db, args.account, profile["product"])))
        else:
            print(json.dumps(community_counts(db, args.account, profile)))


if __name__ == "__main__":
    main()
