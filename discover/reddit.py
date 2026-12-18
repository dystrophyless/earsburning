"""Shared Reddit HTTP client and text helpers; not a feed source."""
import json
import random
import re
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from . import fault

USER_AGENT = "earsburning-Discover/0.1 (public post search; +https://github.com/dystrophyless/earsburning)"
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


def excerpt(text):
    text = re.sub(r"(?<![\w/])/?u/[\w-]+", "[user]", text or "")
    text = " ".join(text.split())
    return text if len(text) <= EXCERPT else text[:EXCERPT - 1].rstrip() + "\u2026"
