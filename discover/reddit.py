"""Replaceable Reddit source: public search listings, no OAuth, no author data.

A source is any callable ``source(product, terms) -> items`` that returns feed
items in the shape built by ``feed.collect``. Swap ``Client`` or ``search`` to
use another Reddit data provider without touching the feed.
"""
from datetime import datetime, timezone
import json
import random
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from . import fault
from .feed import classify

USER_AGENT = "earsburning-Discover/0.1 (public post search; +https://github.com/dystrophyless/earsburning)"
BASE = "https://www.reddit.com/search.json?"
EXCERPT = 280


class Unavailable(OSError):
    """Reddit refused or failed after retries; the feed keeps its last snapshot."""


class Client:
    def __init__(self, timeout=10, retries=3, backoff=1.0, min_delay=2.0,
                 opener=fault.guarded(urlopen), sleep=time.sleep, clock=time.monotonic, jitter=random.uniform):
        self.timeout, self.retries, self.backoff, self.min_delay = timeout, retries, backoff, min_delay
        self.opener, self.sleep, self.clock, self.jitter = opener, sleep, clock, jitter
        self.last = None

    def _wait(self):
        if self.last is not None:
            gap = self.min_delay - (self.clock() - self.last)
            if gap > 0:
                self.sleep(gap)
        self.last = self.clock()

    def get(self, url):
        for attempt in range(self.retries + 1):
            self._wait()
            try:
                with self.opener(Request(url, headers={"User-Agent": USER_AGENT}), timeout=self.timeout) as r:
                    return json.loads(r.read(2_000_000))
            except HTTPError as error:
                if error.code != 429 and error.code < 500:
                    raise Unavailable(f"Reddit returned HTTP {error.code}") from error
                failure = error
            except (URLError, TimeoutError) as error:
                failure = error
            if attempt < self.retries:
                self.sleep(self.backoff * 2 ** attempt + self.jitter(0, self.backoff))
        raise Unavailable(f"Reddit unavailable after {self.retries + 1} attempts") from failure


def search(term, client=None):
    client = client or Client()
    query = urlencode(dict(q=term, sort="new", t="month", limit=25, type="link", raw_json=1))
    children = client.get(BASE + query)["data"]["children"]
    if not isinstance(children, list) or len(children) > 100:
        raise ValueError("Unexpected Reddit listing")
    return [child["data"] for child in children if child.get("kind") == "t3"]


def excerpt(text):
    text = re.sub(r"(?<![\w/])/?u/[\w-]+", "[user]", text or "")
    text = " ".join(text.split())
    return text if len(text) <= EXCERPT else text[:EXCERPT - 1].rstrip() + "\u2026"


def collect(product, terms, fetch=None):
    fetch = fetch or (lambda term, client=Client(): search(term, client))
    rows = {}
    for term in terms:
        for post in fetch(term):
            key = post["id"]
            if not re.fullmatch("[0-9a-z]{1,16}", key):
                raise ValueError("Invalid post ID")
            title, body = post["title"], post.get("selftext") or ""
            if post.get("removed_by_category") or body in ("[removed]", "[deleted]") \
                    or post.get("author") == "[deleted]" or title in ("[removed]", "[deleted]"):
                continue
            if not isinstance(title, str) or not title.strip():
                raise ValueError("Invalid title")
            title = title.strip()
            text = " ".join((title + " " + body).split())
            if not re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", text, re.I):
                continue
            community, permalink = post["subreddit"], post["permalink"]
            if not re.fullmatch(r"\w{1,32}", community) or not permalink.startswith("/r/"):
                raise ValueError("Invalid community or link")
            if key not in rows:
                rows[key] = dict(id="reddit:" + key, productId=product, title=title,
                                 platform="reddit", community="r/" + community,
                                 url="https://www.reddit.com" + permalink,
                                 posted=datetime.fromtimestamp(post["created_utc"], timezone.utc).isoformat(),
                                 intent=classify(text, term), matched_terms=[], excerpt=excerpt(body))
            elif rows[key]["intent"] == "uncertain":
                rows[key]["intent"] = classify(text, term)
            if term not in rows[key]["matched_terms"]:
                rows[key]["matched_terms"].append(term)
    return sorted(rows.values(), key=lambda item: item["posted"], reverse=True)


def html_source(provider):
    """Source built on caller-supplied page HTML: provider(phrases) -> list of HTML pages."""
    from . import reddit_html

    def source(product, terms):
        posts = {}
        for page in provider(list(terms)):
            for item in reddit_html.parse_listing(page):
                permalink = item["url"].removeprefix("https://www.reddit.com")
                posts.setdefault(item["id"], dict(
                    id=item["id"].removeprefix("reddit:"), title=item["title"], selftext=item["excerpt"],
                    subreddit=item["community"][2:], permalink=permalink,
                    created_utc=datetime.fromisoformat(item["posted"]).timestamp()))
        return collect(product, terms, lambda term: list(posts.values()))
    return source
