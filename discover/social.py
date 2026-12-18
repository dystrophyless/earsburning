"""X, Threads, LinkedIn and G2 through Monid for Discover (#239).

X, Threads and LinkedIn are keyword searches by profile phrase. G2 reads the newest reviews of
each profile competitor and keeps the reviews rated 3 or lower: people unhappy with an
alternative. Every call is checked against and charged to the server-wide Monid daily budget
shared with Reddit (``reddit_sources.Budget``).
"""
from contextlib import closing
from datetime import datetime, timezone
import re

from . import db as database, events
from .db import connect
from .feed import Store, classify
from .reddit_sources import Budget, MonidClient, SourceFailure, run_monid

LABELS = {"x": "X", "threads": "Threads", "linkedin": "LinkedIn", "g2": "G2"}
PLATFORMS = tuple(LABELS)
LOW_RATING = 3
MAX_ITEMS = 100
URLS = {
    "x": re.compile(r"https://(?:x|twitter)\.com/\w{1,20}/status/[0-9]{1,32}"),
    "threads": re.compile(r"https://(?:www\.)?threads\.(?:net|com)/@[\w.]{1,40}/post/[\w-]{1,40}/?"),
    "linkedin": re.compile(r"https://www\.linkedin\.com/(?:feed/update/urn:li:activity:[0-9]{1,32}|posts/[\w%-]{1,300})/?"),
    "g2": re.compile(r"https://www\.g2\.com/products/[\w-]{1,100}/reviews/[\w-]{1,200}"),
}


def _sft_x(term):
    return {"body": {"query": term[:500], "limit": 20}}


def _scrapecreators_x(term):
    return {"queryParams": {"query": term[:500]}}


def _anyapi(price):
    def build(term):
        return {"body": {"query": term[:500], "max_cost_usd": price}}
    return build


def _linkedin(term):
    return {"body": {"query": term[:500], "datePosted": "last-week", "max_cost_usd": 0.0035}}


def g2_slug(name):
    """G2 product slug guessed from a competitor name: 'HubSpot CRM' -> 'hubspot-crm'."""
    return re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")[:100]


def _g2(name):
    return {"body": {"product": g2_slug(name), "limit": 50, "sortBy": "recent", "max_cost_usd": 0.005}}


# Routes per platform in order: (provider, endpoint, largest billed amount in USD, input builder).
# X tries the free route first; a failure moves to the paid one.
ROUTES = {
    "x": [("sft", "/free/x/search", 0, _sft_x),
          ("scrapecreators", "/twitter/search-posts", 0.0025, _scrapecreators_x)],
    "threads": [("anyapi", "/threads.search", 0.0035, _anyapi(0.0035))],
    "linkedin": [("anyapi", "/linkedin.search_posts", 0.0035, _linkedin)],
    "g2": [("anyapi", "/g2.reviews", 0.005, _g2)],
}


def _when(value):
    """ISO UTC time from epoch seconds, an ISO string or an X date, or None."""
    try:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            when = datetime.fromtimestamp(value, timezone.utc)
        elif isinstance(value, str) and value[:1].isdigit():
            when = datetime.fromisoformat(value.replace("Z", "+00:00"))
        elif isinstance(value, str):
            when = datetime.strptime(value, "%a %b %d %H:%M:%S %z %Y")
        else:
            return None
    except (ValueError, OverflowError, OSError):
        return None
    return when.astimezone(timezone.utc).isoformat() if when.tzinfo else None


def _post(platform, key, url, posted, text, **extra):
    """A validated post dict, or None when a field is missing or malformed."""
    if not isinstance(key, str) or not re.fullmatch("[0-9]{1,32}", key):
        return None
    if not isinstance(url, str) or not URLS[platform].fullmatch(url) or posted is None:
        return None
    if not isinstance(text, str) or not text.strip():
        return None
    return dict(id=f"{platform}:{key}", url=url, posted=posted, text=" ".join(text.split()), **extra)


def _list(container, key):
    found = container.get(key) if isinstance(container, dict) else None
    if not isinstance(found, list):
        raise ValueError("Unexpected Monid output")
    return found[:MAX_ITEMS]


def parse(platform, endpoint, output):
    """Validated posts from one Monid output. Raises ValueError when the output shape is wrong."""
    if isinstance(output, dict) and output.get("found") is False:
        return []  # AnyAPI answers not_found, free of charge, for an unknown target or an empty result.
    posts = []
    if endpoint == "/free/x/search":
        for item in _list(output, "posts"):
            if isinstance(item, dict):
                posts.append(_post("x", item.get("id"), item.get("url"), _when(item.get("postedAt")),
                                   item.get("text")))
    elif endpoint == "/twitter/search-posts":
        for item in _list(output, "posts"):
            legacy = item.get("legacy") if isinstance(item, dict) else None
            if isinstance(legacy, dict):
                posts.append(_post("x", item.get("rest_id"), item.get("url"), _when(legacy.get("created_at")),
                                   legacy.get("full_text")))
    elif endpoint == "/g2.reviews":
        for item in _list(output.get("data") if isinstance(output, dict) else None, "items"):
            if not isinstance(item, dict):
                continue
            rating = item.get("rating")
            if isinstance(rating, bool) or not isinstance(rating, (int, float)) or rating > LOW_RATING:
                continue
            title, dislikes = item.get("title"), item.get("dislikes")
            parts = [p for p in (title, f"Dislikes: {dislikes}" if isinstance(dislikes, str) else None)
                     if isinstance(p, str) and p.strip()]
            posts.append(_post("g2", item.get("id"), item.get("url"), _when(item.get("createdUtc")),
                               " ".join(parts), rating=rating, product=str(item.get("productName") or "")[:80]))
    else:
        for item in _list(output.get("data") if isinstance(output, dict) else None, "posts"):
            if isinstance(item, dict):
                posts.append(_post(platform, item.get("id"), item.get("url"), _when(item.get("createdUtc")),
                                   item.get("text")))
    return [p for p in posts if p is not None]


def search(platform, term, client=None, budget=None):
    """Posts for one phrase (or one competitor name on G2), trying the platform's routes in order.

    A spent budget or a rejected key stops at once; any other failure tries the next route and
    the last failure is raised.
    """
    client = client or MonidClient()
    error = None
    for provider, endpoint, price, build in ROUTES[platform]:
        try:
            output = run_monid(client, budget, provider, endpoint, build(term), price)
        except SourceFailure as failure:
            if failure.reason in ("budget", "key"):
                raise
            error = failure
            continue
        try:
            return parse(platform, endpoint, output)
        except ValueError as failure:
            error = failure
    raise error


class MonidSearch:
    """``search(platform, term)`` under the shared Monid daily budget kept in the database at ``path``."""

    def __init__(self, path, client=None, clock=None):
        self.path, self.client = path, client or MonidClient()
        self.clock = clock

    def __call__(self, platform, term):
        with closing(connect(self.path)) as db:
            budget = Budget(db) if self.clock is None else Budget(db, clock=self.clock)
            with db:
                budget.setup()
            return search(platform, term, self.client, budget)


def report_failure(path, platform, reason, clock=None):
    if reason == "key":
        events.emit("monid_key_rejected", source=platform)
    elif reason == "budget":
        with closing(connect(path)) as db:
            budget = Budget(db) if clock is None else Budget(db, clock=clock)
            with db:
                budget.setup()
            budget.alert(platform)
    else:
        events.emit("source_failed", source=platform, reason=reason)


def matches(platform, term, posts):
    """Posts whose text literally contains term. G2 reviews belong to the competitor and are all kept."""
    if platform == "g2":
        return list(posts)
    pattern = re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)", re.I)
    return [post for post in posts if pattern.search(post["text"])]


def merge(platform, product, hits):
    """Feed items from (term, match) pairs, one item per post with every matched term."""
    rows = {}
    for term, hit in hits:
        text = hit["text"]
        if hit["id"] not in rows:
            community = LABELS[platform]
            if platform == "g2":
                community = f"G2 · {hit.get('product') or term}"
            rows[hit["id"]] = dict(id=hit["id"], productId=product, platform=platform, community=community,
                                   title=text[:140], excerpt=text[:280], url=hit["url"], posted=hit["posted"],
                                   intent="uncertain", matched_terms=[])
        row = rows[hit["id"]]
        if row["intent"] == "uncertain":
            row["intent"] = classify(text, term)
        if term not in row["matched_terms"]:
            row["matched_terms"].append(term)
    return list(rows.values())


def retain_unresolved(path, account, product, platform, items, unresolved):
    """Keep previous matches for phrases that have no confirmed replacement."""
    if not unresolved:
        return items
    previous = Store(path, account=account).feed(product)["items"]
    rows = {item["id"]: item for item in items}
    for item in previous:
        if not item["id"].startswith(platform + ":"):
            continue
        terms = item.get("matched_terms")
        retained = [term for term in terms or [] if term in unresolved]
        if terms and not retained:
            continue
        if item["id"] in rows:
            current = rows[item["id"]]
            current["matched_terms"] = list(dict.fromkeys([*current["matched_terms"], *retained]))
        elif terms:
            rows[item["id"]] = dict(item, matched_terms=retained)
        else:
            rows[item["id"]] = item
    return list(rows.values())


def source(platform, path):
    """One-shot source for local runs, using the shared Monid budget.

    For G2 the terms are competitor names.
    """
    lookup = MonidSearch(path)

    def collect(product, terms, account="owner"):
        unique = tuple(dict.fromkeys(terms))
        hits = []
        for index, term in enumerate(unique):
            try:
                hits.extend((term, hit) for hit in matches(platform, term, lookup(platform, term)))
            except (OSError, *database.Error, KeyError, TypeError, ValueError, OverflowError, AttributeError) as error:
                reason = error.reason if isinstance(error, SourceFailure) else type(error).__name__
                try:
                    report_failure(path, platform, reason)
                except database.Error:
                    events.emit("source_failed", source=platform, reason="budget_event_unavailable")
                if index == 0:
                    raise SourceFailure("monid", reason) from error
                return retain_unresolved(path, account, product, platform,
                                         merge(platform, product, hits), set(unique[index:]))
        return merge(platform, product, hits)

    collect.per_account = True
    return collect
