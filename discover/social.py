"""Official Threads and X keyword searches for Discover."""
from datetime import datetime, timezone
import json
import os
import re
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .feed import classify

TOKENS = {"threads": "THREADS_ACCESS_TOKEN", "x": "X_BEARER_TOKEN"}
MAX_BYTES = 2_000_000
# Optional runtime token suppliers per platform (Secrets Manager on the deployed service).
# Without one, the token comes from the environment variable in TOKENS.
PROVIDERS = {}


def token_for(platform):
    name = TOKENS[platform]
    value = PROVIDERS[platform]() if platform in PROVIDERS else os.environ.get(name, "")
    if not value.isascii() or not value.isprintable() or not value or " " in value:
        raise ValueError(f"Set {name} for {platform}")
    return value


def search(platform, term):
    token = token_for(platform)
    if platform == "threads":
        endpoint = "https://graph.threads.net/keyword_search"
        params = dict(q=term, search_type="RECENT", fields="id,text,permalink,timestamp", limit=25)
    else:
        endpoint = "https://api.x.com/2/tweets/search/recent"
        if '"' in term or "\\" in term:
            raise ValueError("X phrases cannot contain double quotes or backslashes")
        params = {"query": f'"{term}" -is:retweet', "tweet.fields": "created_at", "max_results": 10}
    request = Request(endpoint + "?" + urlencode(params))
    request.add_unredirected_header("Authorization", "Bearer " + token)
    with urlopen(request, timeout=10) as response:
        if response.status != 200 or response.geturl() != request.full_url:
            raise ValueError("Unexpected API response")
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Oversized API response")
    payload = json.loads(raw)
    if not isinstance(payload, dict) or "error" in payload or "errors" in payload:
        raise ValueError("API error")
    if platform == "x" and "data" not in payload and payload.get("meta", {}).get("result_count") == 0:
        return []
    posts = payload["data"]
    if not isinstance(posts, list) or len(posts) > (25 if platform == "threads" else 10):
        raise ValueError("Invalid API results")
    return posts


def normalize(platform, post):
    key = post["id"]
    if not re.fullmatch("[0-9]{1,32}", key):
        raise ValueError("Invalid post ID")
    if platform == "threads":
        link = post["permalink"]
        if not re.fullmatch(r"https://(?:www\.)?threads\.(?:net|com)/@[\w.]+/post/[\w-]+/?", link):
            raise ValueError("Invalid Threads permalink")
        stamp = post["timestamp"]
    else:
        link = "https://x.com/i/status/" + key
        stamp = post["created_at"]
    when = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if when.tzinfo is None:
        raise ValueError("Missing timezone")
    return platform + ":" + key, link, when.astimezone(timezone.utc).isoformat()


def matches(platform, term, posts):
    """Validated posts whose text literally contains term, as dicts with id, url, posted and text."""
    found = []
    for post in posts:
        # Media-only Threads posts can omit text.
        if platform == "threads" and post.get("text") is None:
            normalize(platform, post)
            continue
        text = " ".join(post["text"].split())
        if not re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", text, re.I):
            continue
        key, url, posted = normalize(platform, post)
        found.append(dict(id=key, url=url, posted=posted, text=text))
    return found


def merge(platform, product, hits):
    """Feed items from (term, match) pairs, one item per post with every matched term."""
    label = {"x": "X", "threads": "Threads"}[platform]
    rows = {}
    for term, hit in hits:
        text = hit["text"]
        if hit["id"] not in rows:
            rows[hit["id"]] = dict(id=hit["id"], productId=product, platform=platform, community=label,
                                   title=text[:140], excerpt=text[:280], url=hit["url"], posted=hit["posted"],
                                   intent="uncertain", matched_terms=[])
        row = rows[hit["id"]]
        if row["intent"] == "uncertain":
            row["intent"] = classify(text, term)
        if term not in row["matched_terms"]:
            row["matched_terms"].append(term)
    return list(rows.values())


def source(platform):
    """Direct source for local runs: one request per unique phrase on every refresh."""
    def collect(product, terms):
        hits = [(term, hit) for term in dict.fromkeys(terms) for hit in matches(platform, term, search(platform, term))]
        return merge(platform, product, hits)

    return collect
