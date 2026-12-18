"""Shared JSON client for keyless public APIs (Stack Exchange, Lemmy)."""
from contextlib import contextmanager
from functools import lru_cache
from threading import Lock
import gzip
import json
from .telemetry import traced_open
import random
import re
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from . import fault
from .reddit import USER_AGENT, Unavailable, excerpt as _excerpt

__all__ = ["Client", "Unavailable", "excerpt"]


def excerpt(text):
    """Plain-text excerpt with u/ and @user(@instance) mentions masked."""
    return _excerpt(re.sub(r"(?<![\w/])@[\w-]+(?:[.@][\w-]+)*", "[user]", text or ""))


class CircuitBreaker:
    """Count exhausted calls. Admit one probe after cooldown, ignoring stale completions."""

    def __init__(self, threshold=3, cooldown=30, clock=time.monotonic):
        self.threshold, self.cooldown, self.clock = threshold, cooldown, clock
        self.lock = Lock()
        self.failures = self.generation = 0
        self.until = None

    @contextmanager
    def guard(self, rejected, transient):
        with self.lock:
            if self.until is not None:
                if self.clock() < self.until:
                    raise rejected
                self.until = float("inf")
            generation = self.generation
        failed = False
        try:
            yield
        except Exception as error:
            failed = transient(error)
            raise
        finally:
            with self.lock:
                if generation == self.generation:
                    self.failures = self.failures + 1 if failed else 0
                    if self.failures >= self.threshold:
                        self.until = self.clock() + self.cooldown
                        self.generation += 1
                    else:
                        self.until = None


@lru_cache(maxsize=64)
def provider_breaker(name):
    return CircuitBreaker()


class Client:
    """Timeouts, minimum delay, retries with exponential backoff and jitter."""

    def __init__(self, name, timeout=10, retries=3, backoff=1.0, min_delay=1.0,
                 opener=fault.guarded(urlopen), sleep=time.sleep, clock=time.monotonic, jitter=random.uniform,
                 breaker=None):
        self.breaker = breaker or provider_breaker(name)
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
        def transient(error):
            cause = error.__cause__
            if isinstance(cause, HTTPError):
                return cause.code == 429 or cause.code >= 500
            return isinstance(cause or error, OSError)

        with self.breaker.guard(Unavailable(f"{self.name} circuit open"), transient):
            return self._get(url)

    def _get(self, url):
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
            except OSError as error:
                failure = error
            if attempt < self.retries:
                self.sleep(self.backoff * 2 ** attempt + self.jitter(0, self.backoff))
        raise Unavailable(f"{self.name} unavailable after {self.retries + 1} attempts") from failure
