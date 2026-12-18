"""Parse Reddit page HTML supplied by the caller; this module never fetches.

``parse_listing`` reads subreddit feed and search result pages (modern
``shreddit-post`` markup and search post units). ``parse_thread`` rebuilds a
comment tree from page chunks using each comment's explicit ``parentid``.
Author names are never read into the output.

Ideas adapted from reddit-thread-extractor (https://github.com/azg-dev/reddit-thread-extractor),
MIT License, Copyright (c) azg-dev. Permission is hereby granted, free of charge,
to any person obtaining a copy of this software and associated documentation
files, to deal in the Software without restriction, subject to the condition
that the above copyright notice and this permission notice be included in all
copies or substantial portions of the Software. THE SOFTWARE IS PROVIDED "AS IS",
WITHOUT WARRANTY OF ANY KIND. Unlike that project, the tree is built from the
explicit parent id rather than chunk order, and the latest copy of a comment wins.
"""
from datetime import datetime, timezone
from html.parser import HTMLParser
import re

from .reddit import excerpt

GONE = ("[removed]", "[deleted]")
GONE_FLAGS = ("is-removed", "is-deleted", "removed", "deleted")
MENTION = re.compile(r"(?<![\w/])/?u/[\w-]+")


def _utc(value):
    try:
        moment = datetime.fromisoformat((value or "").strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def _key(thing, prefix):
    thing = (thing or "").strip()
    if thing.startswith(prefix):
        thing = thing[len(prefix):]
    return thing if re.fullmatch("[0-9a-z]{1,16}", thing) else None


def _clean(parts):
    return " ".join(MENTION.sub("[user]", " ".join(parts)).split())


class _Collector(HTMLParser):
    """Track nested elements of interest and the text inside their slot regions."""

    def __init__(self, record, slot):
        super().__init__(convert_charrefs=True)
        self.record, self.slot = record, slot
        self.open = []      # [tag, nesting count, entry]
        self.capture = []   # [tag, nesting count, entry, key]

    def handle_starttag(self, tag, attrs):
        attrs = {k: v if v is not None else "" for k, v in attrs}
        for frame in self.open + self.capture:
            if frame[0] == tag:
                frame[1] += 1
        entry = self.record(tag, attrs, self.open[-1][2] if self.open else None)
        if entry is not None:
            self.open.append([tag, 1, entry])
        if self.open and (key := self.slot(tag, attrs, self.open[-1][2])):
            self.capture.append([tag, 1, self.open[-1][2], key])

    def handle_endtag(self, tag):
        for stack in (self.capture, self.open):
            for frame in stack:
                if frame[0] == tag:
                    frame[1] -= 1
            while stack and stack[-1][1] <= 0:
                stack.pop()

    def handle_data(self, data):
        if self.capture:
            _, _, entry, key = self.capture[-1]
            entry.setdefault(key, []).append(data)


def parse_listing(html, include_gone=False):
    """Return feed items (without product-specific fields) from a feed or search page.

    With ``include_gone`` a removed or deleted post is returned as a marker
    ``{"id", "gone": True, "posted"}``; the author is never output.
    """
    posts = []

    def record(tag, attrs, parent):
        if tag == "shreddit-post" or attrs.get("data-testid") == "search-post-unit":
            post = dict(attrs=attrs)
            posts.append(post)
            return post
        if parent is not None and "attrs" in parent:
            if attrs.get("data-testid") in ("post-title", "post-title-text") and attrs.get("href"):
                parent.setdefault("href", attrs["href"])
            if tag == "faceplate-timeago" and attrs.get("ts"):
                parent.setdefault("ts", attrs["ts"])
            if tag == "a" and re.fullmatch(r"/r/\w{1,32}/?", attrs.get("href", "")):
                parent.setdefault("sub", "r/" + attrs["href"].strip("/").split("/")[1])
        return None

    def slot(tag, attrs, post):
        if attrs.get("slot") == "text-body":
            return "body"
        if attrs.get("data-testid") in ("post-title", "post-title-text"):
            return "title"
        return None

    parser = _Collector(record, slot)
    parser.feed(html)
    parser.close()
    items = {}
    for post in posts:
        attrs = post["attrs"]
        key = _key(attrs.get("id") or attrs.get("data-thingid") or attrs.get("thingid"), "t3_")
        title = " ".join((attrs.get("post-title") or " ".join(post.get("title", []))).split())
        body = _clean(post.get("body", []))
        permalink = (attrs.get("permalink") or post.get("href") or "").split("?")[0]
        community = attrs.get("subreddit-prefixed-name") or post.get("sub") or ""
        posted = _utc(attrs.get("created-timestamp") or post.get("ts"))
        if not key or key in items:
            continue
        if title in GONE or body in GONE \
                or attrs.get("author") == "[deleted]" or any(f in attrs for f in GONE_FLAGS):
            if include_gone:
                items[key] = dict(id="reddit:" + key, gone=True, posted=posted)
            continue
        if not title:
            continue
        if not re.fullmatch(r"r/\w{1,32}", community) or not permalink.startswith("/r/") or not posted:
            continue
        items[key] = dict(id="reddit:" + key, title=title, platform="reddit", community=community,
                          url="https://www.reddit.com" + permalink, posted=posted, excerpt=excerpt(body))
    return list(items.values())


def parse_thread(html_chunks):
    """Return comments in tree order: id, parent, depth, text (None if gone), posted."""
    found = {}
    order = []

    def record(tag, attrs, parent):
        if tag != "shreddit-comment":
            if tag == "faceplate-timeago" and parent is not None and attrs.get("ts"):
                parent["attrs"].setdefault("created", attrs["ts"])
            return None
        comment = dict(attrs=attrs)
        key = _key(attrs.get("thingid"), "t1_")
        if key:
            if key not in found:
                order.append(key)
            found[key] = comment  # a later copy is the latest edit or deletion
        return comment

    def slot(tag, attrs, comment):
        return "text" if attrs.get("slot") == "comment" and "attrs" in comment else None

    for chunk in html_chunks:
        parser = _Collector(record, slot)
        parser.feed(chunk)
        parser.close()

    comments = {}
    for key in order:
        raw = found[key]
        attrs = raw["attrs"]
        text = _clean(raw.get("text", []))
        gone = text in GONE or not text or attrs.get("author") == "[deleted]" \
            or any(f in attrs for f in GONE_FLAGS)
        comments[key] = dict(id="reddit:" + key, parent=_key(attrs.get("parentid"), "t1_"),
                             depth=0, text=None if gone else text,
                             posted=_utc(attrs.get("created") or attrs.get("created-timestamp")))
    children = {}
    for key in order:
        parent = comments[key]["parent"]
        if parent not in comments or parent == key:
            parent = comments[key]["parent"] = None
        children.setdefault(parent, []).append(key)
    for keys in children.values():
        keys.sort(key=lambda k: comments[k]["posted"] or "")
    result, stack, seen = [], [(key, 0) for key in reversed(children.get(None, []))], set()
    while stack:
        key, depth = stack.pop()
        if key in seen:
            continue
        seen.add(key)
        comment = comments[key]
        comment["depth"] = depth
        if comment["parent"]:
            comment["parent"] = "reddit:" + comment["parent"]
        result.append(comment)
        stack.extend((child, depth + 1) for child in reversed(children.get(key, [])))
    return result
