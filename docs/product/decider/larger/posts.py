"""Fetch public posts by ID from Hacker News, Stack Exchange and Lemmy.

IDs look like `hn:123`, `se:softwarerecs:123`, `lemmy:lemmy.world:123`. Text is fetched
at run time into a local cache directory outside the repository and never committed.
"""
import gzip
import html
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

UA = {"User-Agent": "earsburning-research/1.0"}


def get(url):
    for attempt in range(4):
        try:
            request = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(request, timeout=30) as f:
                raw = f.read()
            if raw[:2] == b"\x1f\x8b":
                raw = gzip.decompress(raw)
            return json.loads(raw)
        except Exception:
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))


def clean(value):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", value or "")).split())


def fetch(pid):
    kind, *rest = pid.split(":")
    if kind == "hn":
        item = get(f"https://hn.algolia.com/api/v1/items/{rest[0]}")
        return clean(item.get("title")) + "\n\n" + clean(item.get("text"))
    if kind == "se":
        url = f"https://api.stackexchange.com/2.3/questions/{rest[1]}?site={rest[0]}&filter=withbody"
        item = get(url)["items"][0]
        return clean(item["title"]) + "\n\n" + clean(item.get("body"))
    if kind == "lemmy":
        post = get(f"https://{rest[0]}/api/v3/post?id={rest[1]}")["post_view"]["post"]
        return clean(post["name"]) + "\n\n" + clean(post.get("body"))
    raise ValueError(pid)


def cached(pid, cache, limit=1500):
    path = Path(cache) / (re.sub(r"\W", "_", pid) + ".txt")
    if not path.exists():
        path.write_text(fetch(pid), encoding="utf-8")
        time.sleep(0.3)
    return path.read_text(encoding="utf-8")[:limit]


def search_hn(query, pages=1):
    out = []
    for page in range(pages):
        q = urllib.parse.urlencode(dict(query=query, tags="ask_hn", hitsPerPage=50, page=page))
        out += [("hn:" + h["objectID"], clean(h["title"])) for h in get("https://hn.algolia.com/api/v1/search?" + q)["hits"]]
    return out


def search_se(query, site="softwarerecs"):
    q = urllib.parse.urlencode(dict(order="desc", sort="relevance", q=query, site=site, pagesize=50))
    return [(f"se:{site}:{i['question_id']}", clean(i["title"]))
            for i in get("https://api.stackexchange.com/2.3/search/advanced?" + q)["items"]]


def search_lemmy(query, instance="lemmy.world"):
    q = urllib.parse.urlencode(dict(q=query, type_="Posts", sort="TopAll", limit=50))
    return [(f"lemmy:{instance}:{v['post']['id']}", clean(v["post"]["name"]))
            for v in get(f"https://{instance}/api/v3/search?" + q)["posts"]]
