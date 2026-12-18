"""Shared JSON client for keyless public APIs (Stack Exchange, Lemmy)."""
import gzip
import json
from .telemetry import traced_open
import random
import re
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from . import fault
from .reddit import USER_AGENT, Unavailable, excerpt as _excerpt

__all__ = ["Client", "Unavailable", "excerpt"]


def excerpt(text):
    """Plain-text excerpt with u/ and @user(@instance) mentions masked."""
    return _excerpt(re.sub(r"(?<![\w/])@[\w-]+(?:[.@][\w-]+)*", "[user]", text or ""))


class Client:
    """Timeouts, minimum delay, retries with exponential backoff and jitter."""

    def __init__(self, name, timeout=10, retries=3, backoff=1.0, min_delay=1.0,
                 opener=fault.guarded(urlopen), sleep=time.sleep, clock=time.monotonic, jitter=random.uniform):
        self.name, self.timeout, self.retries, self.backoff, self.min_delay = name, timeout, retries, backoff, min_delay
        self.opener, self.sleep, self.clock, self.jitter = opener, sleep, clock, jitter
        self.last, self.hold = None, 0.0

    def _wait(self):
        if self.last is not None:
            gap = max(self.min_delay - (self.clock() - self.last), self.hold - self.clock())
            if gap > 0:
                self.sleep(gap)
        self.last = self.clock()

    def get(self, url):
        failure = None
        for attempt in range(self.retries + 1):
            self._wait()
            try:
                request = Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"})
                with traced_open(self.opener, request, timeout=self.timeout) as r:
                    raw = r.read(4_000_000)
                    if raw[:2] == b"\x1f\x8b":
                        raw = gzip.decompress(raw)
                    return json.loads(raw)
            except HTTPError as error:
                if error.code != 429 and error.code < 500:
                    raise Unavailable(f"{self.name} returned HTTP {error.code}") from error
                failure = error
            except (URLError, TimeoutError) as error:
                failure = error
            if attempt < self.retries:
                self.sleep(self.backoff * 2 ** attempt + self.jitter(0, self.backoff))
        raise Unavailable(f"{self.name} unavailable after {self.retries + 1} attempts") from failure
