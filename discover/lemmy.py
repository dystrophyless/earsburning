"""Lemmy source: public /api/v3/search on one instance without login, no author data."""
from datetime import datetime, timezone
import re
from urllib.parse import urlencode

from .feed import classify
from .live import Client, excerpt

INSTANCE = "lemmy.world"


def search(term, instance, client):
    query = urlencode(dict(q=term, type_="Posts", sort="New", limit=25))
    posts = client.get(f"https://{instance}/api/v3/search?" + query).get("posts")
    if not isinstance(posts, list) or len(posts) > 100:
        raise ValueError("Unexpected Lemmy response")
    return posts


def collect(product, terms, fetch=None, instance=INSTANCE):
    if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", instance):
        raise ValueError("Invalid instance")
    if fetch is None:
        client = Client("Lemmy")
        fetch = lambda term: search(term, instance, client)  # noqa: E731
    rows = {}
    for term in terms:
        for view in fetch(term):
            post, community = view["post"], view["community"]
            key = post["id"]
            if not isinstance(key, int) or isinstance(key, bool):
                raise ValueError("Invalid post ID")
            if post.get("removed") or post.get("deleted") or community.get("removed") or community.get("deleted"):
                continue
            title, body = post["name"], post.get("body") or ""
            if not isinstance(title, str) or not title.strip():
                raise ValueError("Invalid title")
            title = title.strip()
            blob = " ".join((title + " " + body).split())
            if not re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", blob, re.I):
                continue
            link, name = post.get("ap_id") or post.get("url"), community["name"]
            if not isinstance(link, str) or not link.startswith("https://") \
                    or not re.fullmatch(r"\w{1,64}", name):
                raise ValueError("Invalid community or link")
            posted = datetime.fromisoformat(post["published"])
            posted = (posted if posted.tzinfo else posted.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
            rid = f"lemmy:{instance}:{key}"
            if rid not in rows:
                rows[rid] = dict(id=rid, productId=product, title=title, platform="lemmy", community=name,
                                 url=link, posted=posted.isoformat(), intent=classify(blob, term),
                                 matched_terms=[], excerpt=excerpt(body))
            elif rows[rid]["intent"] == "uncertain":
                rows[rid]["intent"] = classify(blob, term)
            if term not in rows[rid]["matched_terms"]:
                rows[rid]["matched_terms"].append(term)
    return sorted(rows.values(), key=lambda item: item["posted"], reverse=True)


def source(instance=INSTANCE):
    return lambda product, terms: collect(product, terms, instance=instance)
