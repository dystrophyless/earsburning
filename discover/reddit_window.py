"""Read a Reddit window independently of the scheduled collector's state."""

import time

from . import feed, reddit_collect

RETRY_WAITS = (2.0, 5.0)
PAGE_RETRIES = len(RETRY_WAITS)
NO_RETRY = frozenset({"budget", "key"})


class WindowFailed(RuntimeError):
    """A channel did not finish reading its window."""


def retry_page(call, *, sleep=time.sleep, clock=time.time, deadline=None):
    """Run one page or term call, retrying transient OSErrors up to PAGE_RETRIES times."""
    for attempt in range(PAGE_RETRIES + 1):
        try:
            return call()
        except OSError as error:
            if getattr(error, "reason", None) in NO_RETRY or attempt >= PAGE_RETRIES:
                raise
            wait = RETRY_WAITS[attempt]
            if deadline is not None and clock() + wait >= deadline:
                raise
            sleep(wait)


class PageRetry:
    """Wrap a Reddit transport so each page call retries in place and failures are recorded."""

    def __init__(self, inner, *, sleep=time.sleep, clock=time.time, deadline=None):
        self.inner = inner
        self.sleep = sleep
        self.clock = clock
        self.deadline = deadline
        self.failed = []

    def community(self, name, token=None):
        return retry_page(
            lambda: self.inner.community(name, token),
            sleep=self.sleep, clock=self.clock, deadline=self.deadline,
        )

    def search(self, query, token=None):
        return retry_page(
            lambda: self.inner.search(query, token),
            sleep=self.sleep, clock=self.clock, deadline=self.deadline,
        )

    def __getattr__(self, name):
        return getattr(self.inner, name)


def read_window(transport, channels, since, now):
    """Return deduplicated feed rows from completed channels, without opening a database."""
    posts, gone = {}, {}
    partial = isinstance(getattr(transport, "failed", None), list)
    failed_here = 0
    for channel, kind, argument in channels:
        rows, channel_gone = [], {}
        status, _, _ = reddit_collect._walk(
            transport, kind, argument, None, since, now, False, True, rows, channel_gone, [],
        )
        if status != "done":
            if partial:
                transport.failed.append(channel)
                failed_here += 1
                continue
            raise WindowFailed("Reddit channel did not complete")
        gone.update(channel_gone)
        for raw, post in rows:
            if not since <= post["created"] <= now:
                continue
            key = raw["id"]
            previous = posts.get(key)
            found = previous["channels"] if previous else []
            if previous is None or (post["excerpt"] and not previous["excerpt"]):
                posts[key] = dict(post, platform="Reddit")
                del posts[key]["created"]
            posts[key]["channels"] = list(dict.fromkeys([*found, channel]))
    if partial and channels and failed_here == len(channels):
        raise WindowFailed("every Reddit channel failed")
    for key in gone:
        posts.pop(key, None)
    for post in posts.values():
        post["intent"] = feed.classify(post["title"] + " " + post["excerpt"])
        post["matched_terms"] = [channel.split(":", 1)[1] for channel in post["channels"]
                                 if channel.startswith(("phrase:", "competitor:"))]
    return list(posts.values())
