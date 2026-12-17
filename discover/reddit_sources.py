"""Reddit transports for the collector: Reddit pages first, Arctic Shift second (#187).

A transport has ``name``, ``supports_search``, ``community(name, token=None)`` and
``search(query, token=None)``. Each returns ``(raws, token)``: raw posts newest
first and the next paging token (``"before:<int epoch>"``) or None.

A raw is either live (``id``, ``title``, ``selftext``, ``subreddit``,
``permalink``, ``created_utc``, ``removed_by_category`` None) or gone (``id``,
``removed_by_category`` non-empty, ``created_utc``). Author names are never copied.
"""
from datetime import datetime
import json
import logging
import random
import re
from http.client import HTTPException
import socket
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from . import reddit, reddit_fetch, reddit_html
from .reddit import Unavailable

LOG = logging.getLogger("discover.reddit")

REASONS = ("403", "429", "timeout", "connection", "unreadable", "challenge")
STOPPING = ("challenge", "403", "429")
BACKOFF = 3600
PAGE_LIMIT = 100
ARCTIC = "https://arctic-shift.photon-reddit.com/api/posts/search"
GONE = ("[removed]", "[deleted]")
MAX_BYTES = 8_000_000


class SourceFailure(Unavailable):
    def __init__(self, source, reason, message=""):
        super().__init__(message or f"{source}: {reason}")
        self.source, self.reason = source, reason


class JsonGetter:
    """Paced JSON GET with an honest User-Agent and nothing else."""

    def __init__(self, opener=urlopen, sleep=time.sleep, clock=time.monotonic,
                 min_delay=2.0, timeout=10, jitter=random.uniform):
        self.opener, self.sleep, self.clock = opener, sleep, clock
        self.min_delay, self.timeout, self.jitter = min_delay, timeout, jitter
        self.last = None

    def _wait(self):
        if self.last is not None:
            gap = self.min_delay - (self.clock() - self.last)
            if gap > 0:
                self.sleep(gap)
        self.last = self.clock()

    def get(self, url):
        reason = "connection"
        for attempt in range(2):
            self._wait()
            request = Request(url, headers={"User-Agent": reddit.USER_AGENT, "Accept": "application/json"})
            try:
                with self.opener(request, timeout=self.timeout) as response:
                    data = response.read(MAX_BYTES)
                try:
                    return json.loads(data)
                except ValueError as error:
                    raise SourceFailure("json", "unreadable") from error
            except SourceFailure:
                raise
            except HTTPError as error:
                error.close()
                if error.code == 429:
                    raise SourceFailure("json", "429") from error
                if error.code < 500:
                    raise SourceFailure("json", "403") from error
                reason = "connection"
            except HTTPException:
                reason = "connection"
            except (TimeoutError, socket.timeout):
                reason = "timeout"
            except (URLError, OSError) as error:
                reason = "timeout" if isinstance(getattr(error, "reason", None), (TimeoutError, socket.timeout)) \
                    else "connection"
            if attempt == 0:
                self.sleep(1 + self.jitter(0, 1))
        raise SourceFailure("json", reason)


def _token(created):
    return f"before:{int(created)}" if created is not None else None


def _epoch(token):
    match = re.fullmatch(r"before:(\d{1,12})", token or "")
    return int(match[1]) if match else None


class PageTransport:
    name = "pages"
    supports_search = True

    def __init__(self, pages=None, parser=reddit_html):
        self.pages, self.parser = pages or reddit_fetch.Pages(), parser
        self.stopped = False

    def _read(self, phrases, communities, token, community):
        if self.stopped:
            raise SourceFailure(self.name, "403", "page source stopped for this run")
        if token is not None:
            raise SourceFailure(self.name, "unreadable", "pages cannot continue a token")
        try:
            html = next(iter(self.pages.listings(phrases, communities)))
        except reddit_fetch.Unavailable as error:
            reason = error.reason if error.reason in REASONS else "connection"
            self.stopped = self.stopped or reason in STOPPING
            raise SourceFailure(self.name, reason) from error
        try:
            items = self.parser.parse_listing(html, include_gone=True)
        except Exception as error:
            raise SourceFailure(self.name, "unreadable") from error
        if not items:
            raise SourceFailure(self.name, "unreadable", "no readable posts")
        raws, oldest = [], None
        for item in items:
            created = datetime.fromisoformat(item["posted"]).timestamp() if item.get("posted") else None
            key = item["id"].removeprefix("reddit:")
            if item.get("gone"):
                raws.append(dict(id=key, removed_by_category="deleted", created_utc=created))
                continue
            raws.append(dict(
                id=key, title=item["title"], selftext=item["excerpt"],
                subreddit=item["community"][2:],
                permalink=item["url"].removeprefix(reddit_fetch.ROOT),
                created_utc=created, removed_by_category=None))
            oldest = created if oldest is None else min(oldest, created)
        return raws, (_token(oldest) if community else None)

    def community(self, name, token=None):
        return self._read((), (name,), token, True)

    def search(self, query, token=None):
        raws, _ = self._read((query,), (), token, False)
        return raws, None


class ArcticShiftTransport:
    name = "arctic_shift"
    supports_search = True

    def __init__(self, getter=None):
        self.getter = getter or JsonGetter()

    def _fetch(self, params, token):
        params = dict(params, limit=PAGE_LIMIT, sort="desc")
        if token is not None:
            before = _epoch(token)
            if before is None:
                raise SourceFailure(self.name, "unreadable", "bad token")
            params["before"] = before
        try:
            data = self.getter.get(ARCTIC + "?" + urlencode(params))
        except SourceFailure as error:
            raise SourceFailure(self.name, error.reason) from error
        posts = data.get("data") if isinstance(data, dict) else None
        if not isinstance(posts, list):
            raise SourceFailure(self.name, "unreadable")
        raws = [self._raw(post) for post in posts]
        times = [r["created_utc"] for r in raws if r["created_utc"] is not None]
        more = _token(min(times)) if len(posts) >= PAGE_LIMIT and times else None
        return raws, more

    def _raw(self, post):
        try:
            key, created = post["id"], post.get("created_utc")
            if not isinstance(key, str) or not re.fullmatch("[0-9a-z]{1,16}", key):
                raise ValueError
            if created is not None and (isinstance(created, bool) or not isinstance(created, (int, float))):
                raise ValueError
            created = None if created is None else float(created)
            title, body = post.get("title"), post.get("selftext") or ""
            removed = post.get("removed_by_category")
            if removed or title in GONE or body in GONE or post.get("author") == "[deleted]":
                return dict(id=key, removed_by_category=removed if isinstance(removed, str) and removed
                            else "deleted", created_utc=created)
            sub, link = post["subreddit"], post["permalink"]
            if not isinstance(title, str) or not isinstance(body, str) or created is None \
                    or not isinstance(sub, str) or not re.fullmatch(r"\w{1,32}", sub) \
                    or not isinstance(link, str) or not link.startswith("/r/"):
                raise ValueError
            return dict(id=key, title=title, selftext=body, subreddit=sub, permalink=link,
                        created_utc=created, removed_by_category=None)
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            raise SourceFailure(self.name, "unreadable") from error

    def community(self, name, token=None):
        return self._fetch({"subreddit": name}, token)

    def search(self, query, token=None):
        return self._fetch({"query": query}, token)


class Health:
    def __init__(self, db, clock=time.time):
        self.db, self.clock = db, clock

    def setup(self):
        self.db.execute("""CREATE TABLE IF NOT EXISTS collected_sources(
            source TEXT PRIMARY KEY, state TEXT, success INTEGER, failure INTEGER,
            reason TEXT, failures INTEGER, backoff_until INTEGER)""")

    def blocked(self, source):
        row = self.db.execute("SELECT backoff_until FROM collected_sources WHERE source=?", (source,)).fetchone()
        return bool(row and row[0] and self.clock() < row[0])

    def ok(self, source):
        now = int(self.clock())
        with self.db:
            self.db.execute(
                "INSERT INTO collected_sources VALUES(?,?,?,NULL,NULL,0,NULL) ON CONFLICT(source) DO UPDATE SET "
                "state='ready', success=excluded.success, failures=0", (source, "ready", now))

    def failed(self, source, reason):
        now = int(self.clock())
        until = now + BACKOFF if reason == "429" else None
        with self.db:
            self.db.execute(
                "INSERT INTO collected_sources VALUES(?,?,NULL,?,?,1,?) ON CONFLICT(source) DO UPDATE SET "
                "state='failing', failure=excluded.failure, reason=excluded.reason, "
                "failures=failures+1, backoff_until=COALESCE(excluded.backoff_until, backoff_until)",
                (source, "failing", now, reason, until))

    def rows(self):
        names = ["source", "state", "success", "failure", "reason", "failures", "backoff_until"]
        cursor = self.db.execute(f"SELECT {', '.join(names)} FROM collected_sources ORDER BY source")
        return [dict(zip(names, row)) for row in cursor.fetchall()]


class Failover:
    name = "failover"

    def __init__(self, transports, health, clock=time.time):
        self.transports, self.health, self.clock = list(transports), health, clock
        self.supports_search = any(getattr(t, "supports_search", True) for t in self.transports)
        self.last_source = None
        self.stopped = set()

    def _call(self, kind, argument, token):
        candidates = self.transports
        if token is not None:
            candidates = [t for t in self.transports if t.name == "arctic_shift"]
        reason = "connection"
        for transport in candidates:
            source = transport.name
            if kind == "search" and not getattr(transport, "supports_search", True):
                continue
            if source in self.stopped or self.health.blocked(source):
                reason = "429" if self.health.blocked(source) else reason
                continue
            try:
                result = getattr(transport, kind)(argument, token)
            except Unavailable as error:
                reason = getattr(error, "reason", "connection")
                if reason not in REASONS:
                    reason = "connection"
                if reason in STOPPING:
                    self.stopped.add(source)
                self.health.failed(source, reason)
                LOG.warning("reddit request failed source=%s kind=%s reason=%s at=%s",
                            source, kind, reason, int(self.clock()))
                continue
            self.health.ok(source)
            self.last_source = source
            return result
        raise SourceFailure("failover", reason)

    def community(self, name, token=None):
        return self._call("community", name, token)

    def search(self, query, token=None):
        return self._call("search", query, token)
