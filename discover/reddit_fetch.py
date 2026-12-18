"""Opt-in, sequential retrieval for Discover's Reddit page parsers."""
import argparse
from http.client import HTTPException
import json
import random
import re
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = "https://www.reddit.com"
THREAD = re.compile(re.escape(ROOT) + r"/r/[A-Za-z0-9_]{1,32}/comments/([a-z0-9]{1,16})(?:/[\w-]+)?/?")
MAX_BYTES = 4_000_000
AGENT = "earsburning-Discover/1.0 (+https://github.com/dystrophyless/earsburning)"


class Unavailable(OSError):
    """The caller should keep the previous successful snapshot.

    ``reason`` is one of "403", "429", "timeout", "connection", "unreadable", "challenge".
    """

    def __init__(self, *args, reason="connection"):
        super().__init__(*args)
        self.reason = reason


def is_challenge(html):
    """True for Reddit's bot-check page: no posts, and a challenge script or solution form."""
    if "shreddit-post" in html or "search-post-unit" in html:
        return False
    form = re.search(r"<form\b", html, re.I) and re.search(
        r"<input\b[^>]*\bname\s*=\s*[\"']?solution\b", html, re.I)
    return "js_challenge" in html or bool(form)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def thread_id(url):
    match = THREAD.fullmatch(url)
    if not match:
        raise ValueError("Expected a canonical www.reddit.com discussion URL")
    return "reddit:" + match[1]


class Pages:
    """One instance per sequential run, sharing pacing across all page types."""

    def __init__(self, opener=None, sleep=time.sleep):
        self.open = opener or build_opener(NoRedirect()).open
        self.sleep = sleep
        self.started = False
        self.limited = False

    def _get(self, url):
        if self.limited:
            raise Unavailable("Reddit rate limit reached", reason="429")
        request = Request(url, headers={"User-Agent": AGENT, "Accept": "text/html"})
        for attempt in range(3):
            if self.started:
                self.sleep(2)
            self.started = True
            try:
                with self.open(request, timeout=10) as response:
                    if response.status != 200 or response.headers.get_content_type() != "text/html":
                        raise Unavailable("Unexpected Reddit response", reason="unreadable")
                    data = response.read(MAX_BYTES + 1)
                    if len(data) > MAX_BYTES or not data.strip():
                        raise Unavailable("Oversized or empty Reddit response", reason="unreadable")
                    html = data.decode("utf-8")
                    if is_challenge(html):
                        raise Unavailable("Reddit returned a challenge page", reason="challenge")
                    return html
            except HTTPError as error:
                error.close()
                if error.code == 429:
                    self.limited = True
                if not 500 <= error.code < 600:
                    raise Unavailable(f"Reddit HTTP {error.code}",
                                      reason="429" if error.code == 429 else "403") from error
                failure, reason = error, "connection"
            except Unavailable:
                raise
            except UnicodeError as error:
                raise Unavailable("Invalid Reddit encoding", reason="unreadable") from error
            except (HTTPException, OSError) as error:
                failure = error
                reason = "timeout" if isinstance(error, TimeoutError) else "connection"
            if attempt < 2:
                self.sleep(2 ** attempt + random.random())
        raise Unavailable("Reddit unavailable after three attempts", reason=reason) from failure

    def listings(self, phrases, communities=()):
        urls = {}
        for name in communities:
            if not re.fullmatch("[A-Za-z0-9_]{1,32}", name):
                raise ValueError("Expected a bare subreddit name")
            urls[f"{ROOT}/r/{name.lower()}/new/"] = None
        for phrase in phrases:
            phrase = phrase.strip()
            if not 1 <= len(phrase) <= 256:
                raise ValueError("Expected a search phrase of 1 to 256 characters")
            query = urlencode(dict(q=phrase, sort="new", type="posts"))
            urls[f"{ROOT}/search/?{query}"] = None
        if len(urls) > 20:
            raise ValueError("At most 20 listing pages per run")
        for url in urls:
            yield self._get(url)

    def thread(self, url):
        thread_id(url)
        return self._get(url)


def collect(pages, parser, phrases=(), communities=(), urls=(), limit=5):
    """Prioritize explicit threads, then take unique listing hits in page order."""
    if not 1 <= limit <= 20:
        raise ValueError("Expected a discussion limit from 1 to 20")
    posts = {thread_id(url): {"id": thread_id(url), "url": url} for url in urls}
    if len(posts) > limit:
        raise ValueError("More explicit discussions than the limit")
    for html in pages.listings(phrases, communities):
        items = parser.parse_listing(html)
        if not items:
            raise Unavailable("No readable Reddit posts on a listing page")
        for post in items:
            key = thread_id(post["url"])
            if key != post["id"]:
                raise Unavailable("Reddit post and URL disagree")
            posts.setdefault(key, post)

    result = []
    for key, post in list(posts.items())[:limit]:
        html = pages.thread(post["url"])
        current = next((p for p in parser.parse_listing(html) if p["id"] == key), None)
        if current is None:
            raise Unavailable("Discussion unavailable or missing its expected post")
        result.append(dict(post=current, comments=parser.parse_thread([html])))
    return dict(coverage="initial_html_only", truncated=len(posts) > limit, discussions=result)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--search", action="append", default=[])
    cli.add_argument("--subreddit", action="append", default=[])
    cli.add_argument("--thread", action="append", default=[])
    cli.add_argument("--limit", type=int, default=5)
    args = cli.parse_args()
    if not (args.search or args.subreddit or args.thread):
        cli.error("Supply --search, --subreddit or --thread")
    from . import reddit_html
    try:
        data = collect(Pages(), reddit_html, args.search, args.subreddit, args.thread, args.limit)
    except (Unavailable, ValueError) as error:
        cli.error(str(error))
    print(json.dumps(data))


if __name__ == "__main__":
    main()
