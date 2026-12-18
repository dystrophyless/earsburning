"""Collector reading behavior over stub transports: paging, gaps, lag guard, deletions (#187)."""
from contextlib import closing, redirect_stdout
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest import mock

from discover import feed, reddit_collect as rc
from discover.profile import ProfileStore
from discover.reddit_sources import Failover, Health, SourceFailure

NOW = 1_800_000_000
H = 3600


def raw(key, created, community="smallbusiness", title="A post", body="", removed=None):
    return dict(id=key, title=title, selftext=body, subreddit=community, permalink=f"/r/{community}/comments/{key}/x/",
                created_utc=float(created), removed_by_category=removed)


def profile_data(communities=("smallbusiness",), phrases=("zzzz",), competitors=()):
    def items(names):
        return [{"text": n, "source": "founder"} for n in names]
    return {"product": "Planner", "url": "https://example.com", "description": "A scheduler", "confirmed": True,
            "capabilities": items(["Books clients"]), "limits": [], "plans": [], "audience": [],
            "competitors": items(competitors), "phrases": items(phrases), "communities": items(communities)}


class Source:
    """A newest-first archive that serves `before:` pages. Records every call."""

    def __init__(self, name, posts=(), size=100, tokens=True):
        self.name, self.size, self.tokens = name, size, tokens
        self.posts, self.calls, self.fail, self.supports_search = list(posts), [], None, True
        self.last_source, self.lagging, self.last_lagging = None, name == "archive", False
        self.continues = name != "pages"  # like the real page source, the stub pages cannot continue a token

    def _serve(self, kind, argument, token):
        self.calls.append((kind, argument, token))
        if self.fail:
            raise SourceFailure(self.name, self.fail)
        before = int(token.split(":")[1]) if token else None
        word = argument.split()[-1].lower()
        pool = sorted((p for p in self.posts if (before is None or p["created_utc"] < before)
                       and (kind == "community" or word in (p["title"] + " " + p["selftext"]).lower())),
                      key=lambda p: -p["created_utc"])
        page = pool[:self.size]
        self.last_source, self.last_lagging = self.name, self.lagging
        more = f"before:{int(page[-1]['created_utc'])}" if self.tokens and len(page) == self.size and page else None
        return page, more

    def community(self, name, token=None):
        return self._serve("community", name, token)

    def search(self, query, token=None):
        return self._serve("search", query, token)


class Scripted:
    name = "scripted"
    supports_search = True

    def __init__(self, *pages):
        self.pages, self.calls = list(pages), []

    def community(self, name, token=None):
        self.calls.append(token)
        return self.pages[min(len(self.calls), len(self.pages)) - 1]

    def search(self, query, token=None):
        return [], None


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.dir / "d.sqlite"
        self.db = self.enterContext(closing(sqlite3.connect(self.path)))
        rc.setup(self.db)
        self.now = NOW
        self.profile = ProfileStore(self.path, "ann").confirm(profile_data())

    def use(self, **data):
        self.profile = ProfileStore(self.path, "ann").confirm(profile_data(**data))

    def run_at(self, transport, moment=None):
        self.now = moment if moment is not None else self.now
        return rc.collect(self.db, "ann", self.profile, transport, lambda: self.now)

    def ids(self):
        return {p["id"] for p in rc.posts(self.db, "ann", "Planner")}

    def state(self, channel="community:smallbusiness"):
        mark, opened = self.db.execute("SELECT watermark, open FROM collected_channels WHERE channel=?",
                                       (channel,)).fetchone()
        return mark, json.loads(opened)

    def failover(self, *sources):
        return Failover(sources, Health(self.db, lambda: self.now), lambda: self.now)


class PagingTests(Base):
    def test_a_sixty_page_backfill_completes_in_one_cycle(self):
        posts = [raw(f"p{i:04x}", NOW - 60 - i * 400) for i in range(6000)]
        source = Source("archive", posts)
        self.assertEqual(self.run_at(source), "ready")
        self.assertEqual(len(self.ids()), 6000)
        self.assertGreaterEqual(len(source.calls), 60)
        mark, opened = self.state()
        self.assertEqual(mark, NOW - 60)
        # Only the 12 hour lag guard remains open; no gap for the backfill itself.
        self.assertTrue(all(r["until"] > 0 for r in opened))

    def test_a_repeated_token_stops_the_read_and_opens_a_gap(self):
        page1 = [raw("a1", NOW - 3000), raw("a2", NOW - 4000)]
        page2 = [raw("a3", NOW - 5000)]
        source = Scripted((page1, f"before:{NOW - 4000}"), (page2, f"before:{NOW - 4000}"))
        self.assertEqual(self.run_at(source), "ready")
        self.assertEqual(len(source.calls), 2)
        self.assertEqual(self.ids(), {"reddit:a1", "reddit:a2", "reddit:a3"})
        mark, opened = self.state()
        self.assertEqual(mark, NOW - 3000)
        self.assertEqual([(r["low"], r["high"], r["until"]) for r in opened],
                         [(NOW - 30 * 86400, NOW - 5000, 0)])

    def test_a_token_that_is_not_older_stops_the_read(self):
        page1 = [raw("a1", NOW - 3000), raw("a2", NOW - 4000)]
        source = Scripted((page1, f"before:{NOW - 4000}"), ([raw("a3", NOW - 5000)], f"before:{NOW - 3500}"))
        self.run_at(source)
        self.assertEqual(len(source.calls), 2)
        self.assertEqual(self.state()[1][0]["high"], NOW - 5000)

    def test_a_gone_post_with_an_unchanged_timestamp_at_the_watermark_is_deleted(self):
        source = Source("pages", [raw("a1", NOW - 5000), raw("a2", NOW - 4000)])
        self.run_at(source)
        self.assertEqual(self.ids(), {"reddit:a1", "reddit:a2"})
        source.posts[0] = raw("a1", NOW - 5000, removed="moderator")
        self.run_at(source, NOW + 900)
        self.assertEqual(self.ids(), {"reddit:a2"})

    def test_a_post_gone_on_one_source_is_not_reinserted_from_the_other(self):
        pages = Source("pages", [raw("a1", NOW - 5000)])
        self.run_at(pages)
        pages.posts = [raw("a1", NOW - 5000, removed="deleted")]
        self.run_at(pages, NOW + 900)
        self.assertEqual(self.ids(), set())
        archive = Source("archive", [raw("a1", NOW - 4000), raw("a2", NOW - 3000)])
        self.run_at(archive, NOW + 1800)
        self.assertEqual(self.ids(), {"reddit:a2"})


class GapTests(Base):
    def test_a_failed_continuation_keeps_the_page_posts_and_is_filled_first_next_cycle(self):
        pages = Source("pages", [raw("a1", NOW - 5 * H), raw("a2", NOW - 6 * H)], size=2)
        archive = Source("archive", [raw("a3", NOW - 7 * H), raw("a4", NOW - 8 * H)])
        archive.fail = "connection"
        self.assertEqual(self.run_at(self.failover(pages, archive)), "ready")
        self.assertEqual(self.ids(), {"reddit:a1", "reddit:a2"})
        _, opened = self.state()
        self.assertEqual([(r["high"], r["until"]) for r in opened], [(NOW - 6 * H, 0)])
        archive.fail = None
        archive.calls.clear()
        self.run_at(self.failover(pages, archive), NOW + 900)
        self.assertEqual(archive.calls[0][2], f"before:{NOW - 6 * H}")
        self.assertEqual(self.ids(), {"reddit:a1", "reddit:a2", "reddit:a3", "reddit:a4"})
        self.assertEqual([r for r in self.state()[1] if r["until"] == 0], [])  # only the lag guard remains

    def mixed(self, older):
        pages = Source("pages", [raw("h1", NOW - 1 * H), raw("h2", NOW - 2 * H)], size=2)
        archive = Source("archive", older)
        self.run_at(self.failover(pages, archive))
        return pages, archive

    def test_mixed_lag_keeps_a_guarded_range_and_collects_a_late_post(self):
        for older in ([raw("o1", NOW - 14 * H)], []):
            with self.subTest(older=len(older)):
                self.tearDown_state()
                pages, archive = self.mixed(older)
                _, opened = self.state()
                self.assertEqual([(r["high"], r["until"]) for r in opened],
                                 [(NOW - 2 * H, NOW - 2 * H + 12 * H)])
                archive.posts.append(raw("late", NOW - 5 * H))
                self.run_at(self.failover(pages, archive), NOW + 900)
                self.assertIn("reddit:late", self.ids())

    def tearDown_state(self):
        with self.db:
            for table in ("collected_posts", "collected_channels", "collected_status", "collected_gone"):
                self.db.execute(f"DELETE FROM {table}")

    def test_a_guarded_range_keeps_its_bounds_and_finds_a_late_arrival_after_a_clean_recheck(self):
        pages, archive = self.mixed([raw("o1", NOW - 14 * H)])
        bounds = [(r["low"], r["high"]) for r in self.state()[1]]
        self.run_at(self.failover(pages, archive), NOW + 900)
        self.assertEqual([(r["low"], r["high"]) for r in self.state()[1]], bounds)
        self.assertNotIn("reddit:late", self.ids())
        archive.posts.append(raw("late", NOW - 2 * H - 60))
        self.run_at(self.failover(pages, archive), NOW + 1800)
        self.assertIn("reddit:late", self.ids())
        self.assertEqual([(r["low"], r["high"]) for r in self.state()[1]], bounds)
        self.run_at(self.failover(pages, archive), NOW + 11 * H)
        self.assertEqual(self.state()[1], [])

    def test_an_archive_only_head_with_eight_hours_of_lag_collects_a_late_post(self):
        archive = Source("archive", [raw("a1", NOW - 8 * H), raw("a2", NOW - 9 * H)])
        self.run_at(self.failover(archive))
        archive.posts.append(raw("late", NOW - 7 * H))
        self.run_at(self.failover(archive), NOW + 900)
        self.assertIn("reddit:late", self.ids())


class ChannelTests(Base):
    def test_a_community_post_naming_a_competitor_is_matched_without_search(self):
        self.use(competitors=["Calendly"], phrases=["scheduling tool"])
        source = Source("pages", [raw("a1", NOW - 5000, title="Calendly is too pricey"),
                                  raw("a2", NOW - 6000, body="Any good scheduling tool out there?")])
        source.supports_search = False
        self.assertEqual(self.run_at(source), "ready")
        posts = {p["id"]: p["channels"] for p in rc.posts(self.db, "ann", "Planner")}
        self.assertEqual(posts["reddit:a1"], ["community:smallbusiness", "competitor:Calendly"])
        self.assertEqual(posts["reddit:a2"], ["community:smallbusiness", "phrase:scheduling tool"])
        self.assertEqual({c[0] for c in source.calls}, {"community"})

    def test_a_search_timeout_still_gives_ready(self):
        self.use(phrases=["scheduling tool"])

        class Timeout(Source):
            def search(self, query, token=None):
                raise SourceFailure(self.name, "timeout")
        self.assertEqual(self.run_at(Timeout("archive", [raw("a1", NOW - 5000)])), "ready")
        self.assertEqual(self.ids(), {"reddit:a1"})

    def test_the_same_id_from_both_sources_and_two_channels_is_stored_once(self):
        self.use(phrases=["scheduling tool"])
        post = raw("a1", NOW - 5000, title="A scheduling tool?")
        pages = Source("pages", [post])

        def challenge(query, token=None):
            raise SourceFailure("pages", "challenge")
        pages.search = challenge
        archive = Source("archive", [post])
        self.assertEqual(self.run_at(self.failover(pages, archive)), "ready")
        rows = rc.posts(self.db, "ann", "Planner")
        self.assertEqual([(p["id"], p["channels"]) for p in rows],
                         [("reddit:a1", ["community:smallbusiness", "phrase:scheduling tool"])])

    def test_attribution_names_every_source_that_answered_in_one_cycle(self):
        self.use(communities=["smallbusiness", "saas"])
        pages = Source("pages", [raw("a1", NOW - 5000)])
        original = pages.community

        def once(name, token=None):
            if pages.calls:
                raise SourceFailure("pages", "challenge")
            return original(name, token)
        pages.community = once
        archive = Source("archive", [raw("b1", NOW - 6000, community="saas")])
        self.assertEqual(self.run_at(self.failover(pages, archive)), "ready")
        self.assertEqual(self.db.execute("SELECT source FROM collected_status").fetchone()[0], "pages,archive")


class FeedTests(Base):
    def test_a_recent_post_reaches_the_feed_after_one_cycle(self):
        store = feed.Store(self.path, account="ann")
        store.setup("Planner", ["scheduling tool"])
        self.run_at(Source("archive", [raw("a1", NOW - 11 * H, title="Looking for a scheduling tool")]))
        items = rc.FeedSource(self.path)("Planner", [], account="ann")
        self.assertEqual([(i["id"], i["platform"]) for i in items], [("reddit:a1", "Reddit")])
        self.assertTrue(items[0]["url"].startswith("https://www.reddit.com/r/"))
        self.assertEqual(rc.FeedSource(self.path)("Other", [], account="ann"), [])
        self.assertEqual(rc.FeedSource(self.path)("Planner", [], account="nobody"), [])

    def test_when_both_sources_fail_stored_posts_stay_and_an_hn_refresh_stays_ready(self):
        store = feed.Store(self.path, account="ann")
        store.setup("Planner", ["scheduling tool"])
        source = Source("archive", [raw("a1", NOW - 5000)])
        self.run_at(source)
        down_pages, down_archive = Source("pages"), Source("archive")
        down_pages.fail = down_archive.fail = "connection"
        with self.assertLogs("discover.reddit", "WARNING") as logs:
            self.assertEqual(self.run_at(self.failover(down_pages, down_archive), NOW + 900), "unavailable")
        text = "\n".join(logs.output)
        self.assertIn("reason=connection", text)
        self.assertIn("at=", text)
        self.assertNotIn("A post", text)
        self.assertEqual([i["id"] for i in rc.FeedSource(self.path)("Planner", [], account="ann")], ["reddit:a1"])

        def hn(product, terms):
            return [{"id": "hn:1", "posted": "2026-01-01T00:00:00Z", "title": "x"}]
        store.refresh("Planner", sources=[hn, rc.FeedSource(self.path)])
        snapshot = store.feed("Planner")
        self.assertEqual(snapshot["state"], "ready")
        self.assertEqual({i["id"] for i in snapshot["items"]}, {"hn:1", "reddit:a1"})


class StatusTests(Base):
    def test_ranking_counts_with_zeros_and_status_prints_every_field(self):
        self.use(communities=["smallbusiness", "saas"], phrases=["scheduling tool"])
        self.run_at(Source("archive", [raw("a1", NOW - 5000, title="A scheduling tool"),
                                            raw("a2", NOW - 6000)]))
        self.assertEqual(rc.ranking(self.db, "ann", self.profile, lambda: NOW),
                         [{"community": "r/smallbusiness", "matches": 1}, {"community": "r/saas", "matches": 0}])
        out = io.StringIO()
        with mock.patch("sys.argv", ["reddit_collect", "status", "--db", str(self.path)]), redirect_stdout(out):
            rc.main()
        status = json.loads(out.getvalue())
        product = status["products"][0]
        self.assertEqual(set(product), {"account", "product", "state", "started", "duration", "checked", "success",
                                        "due", "source", "watermarks", "open", "ranking"})
        self.assertEqual(product["started"], NOW)
        self.assertEqual({r["source"] for r in status["sources"]}, set())

    def test_live_check_prints_four_lines_and_creates_no_database(self):
        pages, archive = Source("pages", [raw("a1", NOW - 3 * H)]), Source("archive", [])

        def challenge(argument, token=None):
            raise SourceFailure("pages", "challenge")
        pages.community = challenge
        lines = rc.live_check("saas", "post", [pages, archive], lambda: NOW)
        self.assertEqual([(line["source"], line["page"], line["reason"]) for line in lines], [
            ("pages", "community", "challenge"), ("pages", "search", None),
            ("archive", "community", None), ("archive", "search", None)])
        self.assertEqual((lines[1]["real_posts"], lines[1]["posts"], lines[1]["newest_lag_hours"]), (1, 1, 3.0))
        self.assertEqual([p.name for p in self.dir.iterdir()], ["d.sqlite"])

    def test_the_monitor_tables_survive_setup_untouched(self):
        self.db.execute("CREATE TABLE reddit_products(account TEXT, product TEXT)")
        self.db.execute("INSERT INTO reddit_products VALUES('ann','Planner')")
        self.db.commit()
        rc.setup(self.db)
        rc.setup(self.db)
        self.assertEqual(self.db.execute("SELECT * FROM reddit_products").fetchall(), [("ann", "Planner")])

    def test_a_malformed_post_fails_the_cycle_with_a_status_and_no_writes(self):
        with self.assertLogs("discover.reddit", "WARNING") as logs:
            self.assertEqual(self.run_at(Scripted(([raw("BAD ID", NOW - 100, title="secret words")], None))),
                             "unavailable")
        self.assertNotIn("secret words", "\n".join(logs.output))
        self.assertEqual(self.ids(), set())
        self.assertEqual(self.db.execute("SELECT state, due FROM collected_status").fetchone(),
                         ("unavailable", NOW + rc.INTERVAL))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM collected_channels").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
