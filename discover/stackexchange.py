"""Stack Exchange source: public /search/advanced API without a key, no author data."""
from datetime import datetime, timezone
from html import unescape
from html.parser import HTMLParser
import re
from urllib.parse import urlencode

from .feed import classify
from .live import Client, Unavailable, excerpt

SITES = ("softwarerecs",)
BASE = "https://api.stackexchange.com/2.3/search/advanced?"


class SEClient(Client):
    """Honours the API's `backoff` seconds and stops when `quota_remaining` hits 0."""

    def __init__(self, **kwargs):
        super().__init__("Stack Exchange", **kwargs)
        self.quota = None

    def get(self, url):
        if self.quota == 0:
            raise Unavailable("Stack Exchange quota exhausted")
        data = super().get(url)
        if not isinstance(data, dict) or "error_id" in data:
            raise Unavailable("Stack Exchange returned an error")
        if isinstance(data.get("backoff"), int) and data["backoff"] > 0:
            self.hold = self.clock() + data["backoff"]
        if isinstance(data.get("quota_remaining"), int):
            self.quota = data["quota_remaining"]
        return data


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def text(html):
    parser = _Text()
    parser.feed(html or "")
    parser.close()
    return " ".join("".join(parser.parts).split())


def search(term, site, client):
    query = urlencode(dict(order="desc", sort="creation", q=term, site=site, pagesize=25, filter="withbody"))
    items = client.get(BASE + query).get("items")
    if not isinstance(items, list) or len(items) > 100:
        raise ValueError("Unexpected Stack Exchange response")
    return items


def collect(product, terms, fetch=None, sites=SITES):
    if fetch is None:
        client = SEClient()
        fetch = lambda term, site: search(term, site, client)  # noqa: E731
    rows = {}
    for site in sites:
        if not re.fullmatch(r"[a-z0-9.-]{1,64}", site):
            raise ValueError("Invalid site")
        for term in terms:
            for q in fetch(term, site):
                key = q["question_id"]
                if not isinstance(key, int) or isinstance(key, bool):
                    raise ValueError("Invalid question ID")
                title = unescape(q["title"]).strip()
                if not title:
                    raise ValueError("Invalid title")
                body = text(q.get("body"))
                blob = " ".join((title + " " + body).split())
                if not re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", blob, re.I):
                    continue
                link = q["link"]
                if not isinstance(link, str) or not link.startswith("https://"):
                    raise ValueError("Invalid link")
                rid = f"stackexchange:{site}:{key}"
                if rid not in rows:
                    rows[rid] = dict(id=rid, productId=product, title=title, platform="stackexchange",
                                     community=site, url=link,
                                     posted=datetime.fromtimestamp(q["creation_date"], timezone.utc).isoformat(),
                                     intent=classify(blob, term), matched_terms=[], excerpt=excerpt(body))
                elif rows[rid]["intent"] == "uncertain":
                    rows[rid]["intent"] = classify(blob, term)
                if term not in rows[rid]["matched_terms"]:
                    rows[rid]["matched_terms"].append(term)
    return sorted(rows.values(), key=lambda item: item["posted"], reverse=True)


def source(sites=SITES):
    return lambda product, terms: collect(product, terms, sites=sites)
