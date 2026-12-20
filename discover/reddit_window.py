"""Read a Reddit window independently of the scheduled collector's state."""

from . import feed, reddit_collect


class WindowFailed(RuntimeError):
    """A channel did not finish reading its window."""


def read_window(transport, channels, since, now):
    """Return deduplicated feed rows from completed channels, without opening a database."""
    posts, gone = {}, {}
    for channel, kind, argument in channels:
        rows = []
        status, _, _ = reddit_collect._walk(
            transport, kind, argument, None, since, now, False, True, rows, gone, [],
        )
        if status != "done":
            raise WindowFailed("Reddit channel did not complete")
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
    for key in gone:
        posts.pop(key, None)
    for post in posts.values():
        post["intent"] = feed.classify(post["title"] + " " + post["excerpt"])
        post["matched_terms"] = [channel.split(":", 1)[1] for channel in post["channels"]
                                 if channel.startswith(("phrase:", "competitor:"))]
    return list(posts.values())
