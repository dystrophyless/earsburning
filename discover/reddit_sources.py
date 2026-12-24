"""Reddit transports for the collector (#187). Production reads through Monid only.

A transport has ``name``, ``supports_search``, ``community(name, token=None)`` and
``search(query, token=None)``. Each returns ``(raws, token)``: raw posts newest
first and the next paging token (``"before:<int epoch>"`` or ``"cursor:<opaque>"``) or None.

A raw is either live (``id``, ``title``, ``selftext``, ``subreddit``,
``permalink``, ``created_utc``, ``removed_by_category`` None) or gone (``id``,
``removed_by_category`` non-empty, ``created_utc``). Author names are never copied.
"""
from datetime import datetime, timezone
import json
import logging
import os
import random
import re
from http.client import HTTPException
import socket
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from . import db as database, events, reddit, reddit_fetch, reddit_html
from .reddit import Unavailable

LOG = logging.getLogger("discover.reddit")

REASONS = ("403", "429", "timeout", "connection", "unreadable", "challenge", "budget", "key")
STOPPING = ("challenge", "403", "429", "budget", "key")
BACKOFF = 3600
HOLD = "monid:hold"
CLAIM_FAILED = "monid key alert claim failed error=%s"
PAGE_LIMIT = 100
MONID = "https://api.monid.ai"
LISTING, LISTING_PRICE = "/reddit.subreddit_posts", 0.00035  # anyapi, a cheap route with post text
SEARCH, SEARCH_PRICE = "/reddit/search", 0.0002  # litescrape, $0.00015 a call, titles only, one page
DAILY_USD = 2.0
GONE = ("[removed]", "[deleted]")
MAX_BYTES = 8_000_000


class SourceFailure(Unavailable):
    def __init__(self, source, reason, message="", *, billed=None, cause=None):
        super().__init__(message or f"{source}: {reason}")
        self.source, self.reason = source, reason
        self.billed, self.cause = billed, cause


_KEYS = {}
KEY_TTL = 3600


def monid_key(environ=None, clock=time.monotonic, secrets=None, log_failure=True):
    """The Monid key: MONID_API_KEY, else the Secrets Manager value named by MONID_SECRET_ID.

    A secret value is cached for an hour so a rotated key is picked up. Returns "" when no key
    is available. The value is never logged.
    """
    environ = os.environ if environ is None else environ
    key = (environ.get("MONID_API_KEY") or "").strip()
    secret_id = (environ.get("MONID_SECRET_ID") or "").strip()
    if key or not secret_id:
        return key
    cached = _KEYS.get(secret_id)
    if cached and cached[1] > clock():
        return cached[0]
    try:
        if secrets is None:
            from . import aws_secrets
            secrets = aws_secrets.Client(environ=environ)
        value = secrets.get(secret_id).strip()
    except Exception as error:  # noqa: BLE001 - a missing key turns Monid off, never the collector
        log = LOG.warning if log_failure else LOG.debug
        log("Monid is off: the AWS lookup failed (%s)", type(error).__name__)
        return ""
    _KEYS[secret_id] = (value, clock() + KEY_TTL)
    return value


class MonidClient:
    """POST one Monid run and wait for its result. Reads the key from MONID_API_KEY; never logs it."""

    log_lookup = True  # False: a failed secret lookup is not logged as a warning

    def __init__(self, key=None, opener=urlopen, sleep=time.sleep, clock=time.monotonic,
                 timeout=60, wait=90, poll=2.0, jitter=random.uniform):
        self.key = key  # None: resolved from MONID_API_KEY or the rotating AWS secret cache
        self.opener, self.sleep, self.clock = opener, sleep, clock
        self.timeout, self.wait, self.poll, self.jitter = timeout, wait, poll, jitter

    def _send(self, key, path, body=None):
        headers = {"Authorization": "Bearer " + key, "Accept": "application/json",
                   "User-Agent": reddit.USER_AGENT}
        data = None
        if body is not None:
            data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
        request = Request(MONID + path, data=data, headers=headers, method="POST" if body is not None else "GET")
        with self.opener(request, timeout=self.timeout) as response:
            raw = response.read(MAX_BYTES)
        try:
            return json.loads(raw)
        except ValueError as error:
            raise SourceFailure("monid", "unreadable") from error

    def _attempt(self, key, path, body=None, *, retry=True):
        """One request with one retry on a server error, timeout or broken connection."""
        reason = "connection"
        attempts = 2 if retry else 1
        for attempt in range(attempts):
            try:
                return self._send(key, path, body)
            except SourceFailure:
                raise
            except HTTPError as error:
                error.close()
                if error.code == 429:
                    raise SourceFailure("monid", "429", billed=0 if body is not None else None) from error
                if error.code == 402:
                    raise SourceFailure("monid", "budget", "Monid wallet is empty",
                                        billed=0 if body is not None else None, cause="wallet_empty") from error
                if error.code in (401, 403):
                    _KEYS.clear()  # the next check reads a rotated key
                    raise SourceFailure("monid", "key", billed=0 if body is not None else None,
                                        cause="key_rejected") from error
                if error.code == 408:
                    reason = "timeout"
                elif error.code < 500:
                    raise SourceFailure("monid", "unreadable") from error
                else:
                    reason = "connection"
            except HTTPException:
                reason = "connection"
            except (TimeoutError, socket.timeout):
                reason = "timeout"
            except (URLError, OSError) as error:
                reason = "timeout" if isinstance(getattr(error, "reason", None), (TimeoutError, socket.timeout)) \
                    else "connection"
            if attempt + 1 < attempts:
                self.sleep(1 + self.jitter(0, 1))
        raise SourceFailure("monid", reason)

    def run(self, provider, endpoint, given, max_cost, *, retry_post=True):
        """Run one endpoint with ``given`` (``{"body": ...}`` or ``{"queryParams": ...}``).

        Returns (output, cost in micro-dollars)."""
        key = self.key
        if key is None:
            key = monid_key() if self.log_lookup else monid_key(log_failure=False)
        if not key:
            raise SourceFailure("monid", "key", "no Monid key: set MONID_API_KEY or MONID_SECRET_ID", billed=0,
                                cause="key_missing")
        data = self._attempt(key, "/v1/run", {"provider": provider, "endpoint": endpoint, "maxCost": max_cost,
                                              "input": given}, retry=retry_post)
        deadline = self.clock() + self.wait
        while isinstance(data, dict) and data.get("status") in ("RUNNING", "PENDING", "QUEUED") \
                and isinstance(data.get("runId"), str) and re.fullmatch(r"[0-9A-Za-z]{1,64}", data["runId"]):
            if self.clock() >= deadline:
                raise SourceFailure("monid", "timeout")
            self.sleep(self.poll)
            data = self._attempt(key, "/v1/runs/" + data["runId"])
        cost = data.get("cost") if isinstance(data, dict) else None
        value = cost.get("value") if isinstance(cost, dict) else None
        micro = _micro(value)
        if not isinstance(data, dict) or data.get("status") != "COMPLETED":
            raise SourceFailure("monid", "connection", "Monid run did not complete", billed=micro)
        upstream = data.get("providerResponse")
        code = upstream.get("httpStatus") if isinstance(upstream, dict) else None
        if isinstance(code, int) and code >= 400:
            # A provider failure can report zero or a charge; use it when present.
            reason = {429: "429", 401: "key", 403: "key", 402: "budget", 408: "timeout"}.get(
                code, "connection" if code >= 500 else "unreadable")
            cause = {401: "key_rejected", 403: "key_rejected", 402: "wallet_empty"}.get(code)
            raise SourceFailure("monid", reason, f"provider answered {code}", billed=0 if micro is None else micro,
                                cause=cause)
        return data.get("output"), round(max_cost * 1_000_000) if micro is None else micro


def _micro(value):
    if type(value) in (int, float) and 0 <= value <= 1_000_000:
        return round(value * 1_000_000)
    return None


class Budget:
    """Monid spending per UTC day in micro-dollars, shared by every product on one database."""

    def __init__(self, db, clock=time.time, limit_usd=None):
        self.db, self.clock = db, clock
        if limit_usd is None:
            try:
                limit_usd = float(os.environ.get("MONID_DAILY_USD", DAILY_USD))
            except ValueError:
                limit_usd = DAILY_USD
        limit = _micro(limit_usd)
        self.limit = round(DAILY_USD * 1_000_000) if limit is None else limit

    def setup(self):
        if getattr(self.db, "dialect", "sqlite") == "postgres":
            self.db.execute("BEGIN IMMEDIATE")
        self.db.execute("CREATE TABLE IF NOT EXISTS collected_spend(day TEXT PRIMARY KEY, micro INTEGER)")

    def _day(self):
        return datetime.fromtimestamp(self.clock(), timezone.utc).date().isoformat()

    def spent(self):
        row = self.db.execute("SELECT micro FROM collected_spend WHERE day=?", (self._day(),)).fetchone()
        return int(row[0]) if row and row[0] is not None else 0

    def reserve(self, micro):
        """Commit the maximum charge before a request starts, returning its UTC billing day."""
        day = self._day()
        with self.db:
            reserved = self.db.execute("""
                INSERT INTO collected_spend(day, micro) SELECT ?, ? WHERE ? > 0 AND ? <= ?
                ON CONFLICT(day) DO UPDATE SET micro=COALESCE(collected_spend.micro, 0)+excluded.micro
                WHERE COALESCE(collected_spend.micro, 0) < ?
                    AND COALESCE(collected_spend.micro, 0)+excluded.micro <= ?
                RETURNING day
                """, (day, micro, self.limit, micro, self.limit, self.limit, self.limit)).fetchone()
        if reserved is None:
            raise SourceFailure("monid", "budget", "daily Monid budget reached", billed=0, cause="daily_limit")
        return day

    def settle(self, day, reserved, billed):
        with self.db:
            self.db.execute("UPDATE collected_spend SET micro=micro+? WHERE day=?", (billed - reserved, day))

    def claim(self, name):
        """True once per ``name`` per UTC day, across every process on the database."""
        with self.db:
            # A prefixed key cannot collide with a UTC spending row. Its amount is zero.
            claimed = self.db.execute("""
                INSERT INTO collected_spend(day, micro) VALUES (?, 0)
                ON CONFLICT(day) DO NOTHING RETURNING day
                """, (f"{name}:{self._day()}",)).fetchall()
        return bool(claimed)

    def alert(self, source):
        if self.claim("alert"):
            events.emit("monid_daily_budget_reached", source=source, day=self._day())


def run_monid(client, budget, provider, endpoint, given, price):
    if budget is None:
        return client.run(provider, endpoint, given, price)[0]
    reserved = round(price * 1_000_000)
    day = budget.reserve(reserved)
    try:
        # An interrupted POST may already have been billed. Polling the same run can still retry.
        if isinstance(client, MonidClient):
            output, billed = client.run(provider, endpoint, given, price, retry_post=False)
        else:
            output, billed = client.run(provider, endpoint, given, price)
    except SourceFailure as error:
        if error.billed is not None:
            budget.settle(day, reserved, error.billed)
        raise
    budget.settle(day, reserved, billed)
    return output


def _token(created):
    return f"before:{int(created)}" if created is not None else None


class PageTransport:
    """Our own page retrieval and parser. Kept for later use; not in the production chain."""
    name = "pages"
    supports_search = True
    continues = False
    lagging = False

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


class MonidTransport:
    """Reddit through Monid.

    ``community`` reads a subreddit's newest posts with their text (AnyAPI listing, cursor
    paging; tokens are ``cursor:<opaque>``, and a ``before:`` token restarts from the newest
    page because the collector stops once it passes the interval it asked for).
    ``search`` reads one page of the newest Reddit-wide matches of the last month
    (Litescrape search: titles only, no further pages).
    """
    name = "monid"
    supports_search = True
    lagging = False

    def __init__(self, client=None, budget=None):
        self.client, self.budget = client or MonidClient(), budget

    def _run(self, provider, endpoint, given, price):
        try:
            return run_monid(self.client, self.budget, provider, endpoint, given, price)
        except SourceFailure as error:
            if error.reason == "key":
                self._key_alarm()
            elif error.reason == "budget" and self.budget is not None:
                try:
                    self.budget.alert("reddit")
                except database.Error as alert_error:
                    LOG.warning("Monid budget event could not be recorded (%s)", type(alert_error).__name__)
            raise SourceFailure(self.name, error.reason, cause=error.cause) from error
        except database.Error as error:
            raise SourceFailure(self.name, "connection") from error

    def _key_alarm(self):
        """With a budget, the key event is raised once per UTC day."""
        if self.budget is not None:
            try:
                if not self.budget.claim("key-alert"):
                    return
            except database.Error as error:
                LOG.warning(CLAIM_FAILED, type(error).__name__)
                return
        events.emit("monid_key_rejected", source="reddit")

    def community(self, name, token=None):
        body = {"subreddit": name, "sort": "new", "limit": PAGE_LIMIT, "max_cost_usd": LISTING_PRICE}
        cursor = token[len("cursor:"):] if isinstance(token, str) and token.startswith("cursor:") else None
        if cursor is not None:
            if not re.fullmatch(r"[\w\-.~=+/]{1,512}", cursor):
                raise SourceFailure(self.name, "unreadable", "bad token")
            body["cursor"] = cursor
        output = self._run("anyapi", LISTING, {"body": body}, LISTING_PRICE)
        data = output.get("data") if isinstance(output, dict) else None
        posts = data.get("posts") if isinstance(data, dict) else None
        if not isinstance(posts, list):
            raise SourceFailure(self.name, "unreadable")
        raws = [r for r in (self._raw(post.get("id"), post.get("createdUtc"), post.get("title"),
                                      post.get("selftext") or "", post.get("subreddit"), post.get("permalink"),
                                      post.get("author")) if isinstance(post, dict) else self._bad()
                            for post in posts) if r is not None]
        nxt = data.get("nextCursor")
        more = f"cursor:{nxt}" if posts and isinstance(nxt, str) and nxt and nxt != cursor else None
        return raws, more

    def search(self, query, token=None):
        params = {"q": query[:500], "sort": "new", "time": "month", "limit": PAGE_LIMIT}
        output = self._run("litescrape", SEARCH, {"queryParams": params}, SEARCH_PRICE)
        posts = output.get("posts") if isinstance(output, dict) else None
        if not isinstance(posts, list):
            raise SourceFailure(self.name, "unreadable")
        raws = []
        for post in posts:
            if not isinstance(post, dict):
                self._bad()
            key, link, when = post.get("id"), post.get("link"), post.get("published_at")
            try:
                created = datetime.fromisoformat(when).timestamp() if isinstance(when, str) else None
            except ValueError:
                self._bad()
            raw = self._raw(key.removeprefix("t3_") if isinstance(key, str) else key, created, post.get("title"),
                            "", post.get("subreddit"),
                            link.removeprefix(reddit_fetch.ROOT) if isinstance(link, str) else link,
                            "[deleted]" if post.get("author") in ("[deleted]", "/u/[deleted]") else None)
            if raw is not None:
                raws.append(raw)
        return raws, None

    def _bad(self):
        raise SourceFailure(self.name, "unreadable")

    def _raw(self, key, created, title, body, sub, link, author):
        """A live or gone raw, or None for a post outside a subreddit (a user profile post)."""
        if not isinstance(key, str) or not re.fullmatch("[0-9a-z]{1,16}", key):
            self._bad()
        if created is not None and (isinstance(created, bool) or not isinstance(created, (int, float))):
            self._bad()
        created = None if created is None else float(created)
        if not isinstance(sub, str) or not re.fullmatch(r"\w{1,32}", sub) or sub.startswith("u_") \
                or not isinstance(link, str) or not link.startswith("/r/"):
            return None
        if title in GONE or body in GONE or author == "[deleted]":
            return dict(id=key, removed_by_category="deleted", created_utc=created)
        if not isinstance(title, str) or not isinstance(body, str) or created is None:
            self._bad()
        return dict(id=key, title=title, selftext=body, subreddit=sub, permalink=link,
                    created_utc=created, removed_by_category=None)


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
                "failures=collected_sources.failures+1, "
                "backoff_until=COALESCE(excluded.backoff_until, collected_sources.backoff_until)",
                (source, "failing", now, reason, until))

    def rows(self):
        names = ["source", "state", "success", "failure", "reason", "failures", "backoff_until"]
        cursor = self.db.execute(f"SELECT {', '.join(names)} FROM collected_sources ORDER BY source")
        return [dict(zip(names, row)) for row in cursor.fetchall()]


class Hold:
    """The provider-wide pause or key fault, one row ``monid:hold`` in ``collected_sources``.

    The columns are reused, and ``status`` prints them: ``state`` is ``paused`` or ``fault``,
    ``reason`` is the cause, ``failure`` is the time, ``backoff_until`` is the next check and
    ``failures`` is the daily limit in micro-dollars, not a count. A line is logged only by
    the writer whose own statement changed the state.
    """

    def __init__(self, db, clock=time.time):
        self.db, self.clock = db, clock

    def current(self):
        """``(cause, until, limit)``, or None without a hold."""
        with self.db:
            rows = self.db.execute("SELECT reason, backoff_until, failures FROM collected_sources WHERE source=?",
                                   (HOLD,)).fetchall()
        return tuple(rows[0]) if rows else None

    def claim(self):
        """True for the one caller that may run the check which is due now."""
        now = int(self.clock())
        with self.db:
            rows = self.db.execute("UPDATE collected_sources SET backoff_until=? WHERE source=? AND backoff_until<=? "
                                   "RETURNING source", (now + BACKOFF, HOLD, now)).fetchall()
        return bool(rows)

    def enter(self, cause, until, limit):
        now, until = int(self.clock()), int(until)
        fault = cause.startswith("key_")
        with self.db:
            changed = self.db.execute(
                "INSERT INTO collected_sources VALUES(?,?,NULL,?,?,?,?) ON CONFLICT(source) DO UPDATE SET "
                "state=excluded.state, failure=excluded.failure, reason=excluded.reason, "
                "failures=excluded.failures, backoff_until=excluded.backoff_until "
                "WHERE collected_sources.reason <> excluded.reason RETURNING source",
                (HOLD, "fault" if fault else "paused", now, cause, limit, until)).fetchall()
            if not changed:
                self.db.execute("UPDATE collected_sources SET failure=?, backoff_until=?, failures=? "
                                "WHERE source=? AND reason=?", (now, until, limit, HOLD, cause))
        if changed:
            if fault:
                LOG.warning("reddit provider key fault reason=%s at=%s", cause, now)
            else:
                LOG.info("reddit provider paused reason=%s at=%s", cause, now)

    def clear(self, cause):
        with self.db:
            rows = self.db.execute("DELETE FROM collected_sources WHERE source=? AND reason=? RETURNING reason",
                                   (HOLD, cause)).fetchall()
        if rows:
            LOG.info("reddit provider resumed previous=%s at=%s", cause, int(self.clock()))


class Failover:
    name = "failover"

    def __init__(self, transports, health, clock=time.time, quiet_holds=False, single_check=False):
        self.transports, self.health, self.clock = list(transports), health, clock
        self.quiet_holds, self.single_check = quiet_holds, single_check
        self.hold, self.answered = None, False
        self.supports_search = any(getattr(t, "supports_search", True) for t in self.transports)
        self.last_source, self.last_lagging = None, False
        self.stopped = set()

    @property
    def quiet_holds(self):
        return self._quiet_holds

    @quiet_holds.setter
    def quiet_holds(self, value):
        self._quiet_holds = value
        for transport in self.transports:
            client = getattr(transport, "client", None)
            if isinstance(client, MonidClient):
                client.log_lookup = not value

    @property
    def quiet(self):
        return self.quiet_holds and self.hold is not None

    def _call(self, kind, argument, token):
        candidates = self.transports
        if token is not None:
            candidates = [t for t in self.transports if getattr(t, "continues", True)]
        reason, cause = "connection", None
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
                if reason in STOPPING or self.single_check:
                    self.stopped.add(source)
                self.health.failed(source, reason)
                cause = getattr(error, "cause", None)
                self.hold = cause or self.hold
                log = LOG.debug if cause and self.quiet_holds else LOG.warning
                log("reddit request failed source=%s kind=%s reason=%s at=%s",
                    source, kind, reason, int(self.clock()))
                continue
            self.answered = True
            self.health.ok(source)
            self.last_source, self.last_lagging = source, bool(getattr(transport, "lagging", False))
            return result
        raise SourceFailure("failover", reason, cause=cause)

    def community(self, name, token=None):
        return self._call("community", name, token)

    def search(self, query, token=None):
        return self._call("search", query, token)
