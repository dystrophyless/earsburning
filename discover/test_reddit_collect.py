from contextlib import closing
import copy
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from urllib.error import HTTPError

from discover import reddit, reddit_collect as rc
from discover.profile import ProfileStore

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "reddit_collect.json").read_text())
NOW = FIXTURE["now"]


def listing(key, after, fixture):
    pages = fixture.get(key, [{"data": {"children": [], "after": None}}])
    index = int(after or 0)
    data = pages[index]["data"]
    nxt = str(index + 1) if index + 1 < len(pages) else None
    return [c["data"] for c in data["children"]], nxt


class Recorded:
    """Serves the recorded fixture; no network."""

    def __init__(self, fixture=FIXTURE):
        self.fixture, self.calls, self.fail = copy.deepcopy(fixture), [], False

    def _get(self, key, after):
        self.calls.append((key, after))
        if self.fail:
            raise reddit.Unavailable("Reddit unavailable after 4 attempts")
        return listing(key, after, self.fixture)

    def community(self, name, after=None):
        return self._get("community:" + name.lower(), after)

    def search(self, query, after=None):
        return self._get("search:" + query, after)


def profile_data(**changes):
    data = {"product": "Planner", "url": "https://example.com", "description": "A scheduler", "confirmed": True,
            "capabilities": [{"text": "Books clients", "source": "founder"}], "limits": [], "plans": [],
            "audience": [],
            "competitors": [{"text": "Calendly", "source": "founder"}],
            "phrases": [{"text": "scheduling tool", "source": "founder"}],
            "communities": [{"text": n, "source": "founder"} for n in ("smallbusiness", "SaaS", "quietplace")]}
    data.update(changes)
    return data


class CollectTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "discover.sqlite"
        self.profile = ProfileStore(self.path, "ann").confirm(profile_data())
        self.db = self.enterContext(closing(sqlite3.connect(self.path)))
        rc.setup(self.db)
        self.transport = Recorded()

    def run_at(self, moment=NOW, transport=None):
        return rc.collect(self.db, "ann", self.profile, transport or self.transport, lambda: moment)

    def posts(self):
        return {p["id"]: p for p in rc.posts(self.db, "ann", "Planner")}

    def test_channels_come_from_the_confirmed_profile(self):
        self.assertEqual([c for c, _, _ in rc.channels(self.profile)], [
            "community:smallbusiness", "community:saas", "community:quietplace",
            "phrase:scheduling tool", "competitor:Calendly"])
        self.assertEqual(rc.channels(self.profile)[-1][2], "alternative to Calendly")

    def test_first_run_backfills_thirty_days_without_a_phrase_filter(self):
        self.assertEqual(self.run_at(), "ready")
        posts = self.posts()
        # a2 matches no phrase and no competitor, yet it is kept: collection is wide.
        self.assertEqual(set(posts), {"reddit:a1", "reddit:a2", "reddit:a4", "reddit:b1", "reddit:c1", "reddit:d1"})
        self.assertNotIn("reddit:a5", posts)  # 40 days old, outside the backfill window
        self.assertIn(("community:smallbusiness", "1"), self.transport.calls)  # paged into the backfill

    def test_removed_and_deleted_posts_are_dropped_and_duplicates_merged(self):
        self.run_at()
        posts = self.posts()
        self.assertNotIn("reddit:a3", posts)
        self.assertNotIn("reddit:b2", posts)
        self.assertEqual(posts["reddit:a1"]["channels"], ["community:smallbusiness", "phrase:scheduling tool"])
        self.assertEqual(posts["reddit:b1"]["channels"], ["community:saas", "competitor:Calendly"])
        self.assertEqual(posts["reddit:c1"]["channels"], ["phrase:scheduling tool"])
        self.assertEqual(posts["reddit:d1"]["channels"], ["competitor:Calendly"])
        self.assertEqual(len(posts), len({p["url"] for p in posts.values()}))

    def test_no_author_is_stored_and_mentions_are_masked(self):
        self.run_at()
        stored = json.dumps(self.db.execute("SELECT * FROM collected_posts").fetchall())
        self.assertNotIn("someone", stored)
        self.assertNotIn("u/bob", stored)
        self.assertIn("[user]", self.posts()["reddit:a1"]["excerpt"])
        self.assertFalse(any("author" in p for p in self.posts().values()))

    def test_later_runs_read_only_new_posts(self):
        self.run_at()
        before = len(self.transport.calls)
        newest = {"kind": "t3", "data": dict(
            id="a9", title="New booking question", selftext="", subreddit="smallbusiness",
            permalink="/r/smallbusiness/comments/a9/x/", created_utc=NOW + 600, removed_by_category=None)}
        self.transport.fixture["community:smallbusiness"][0]["data"]["children"].insert(0, newest)
        self.assertEqual(self.run_at(NOW + 900), "ready")
        later = self.transport.calls[before:]
        self.assertNotIn(("community:smallbusiness", "1"), later)  # stopped at the watermark on page one
        self.assertEqual(len(later), 5)  # one page per channel, none paged
        self.assertEqual(self.posts()["reddit:a9"]["channels"], ["community:smallbusiness"])
        self.assertEqual(len(self.posts()), 7)

    def test_new_profile_channel_backfills_while_known_channels_stay_incremental(self):
        self.run_at()
        self.profile = ProfileStore(self.path, "ann").confirm(profile_data(
            communities=[{"text": "SaaS", "source": "founder"}, {"text": "smallbusiness", "source": "founder"},
                         {"text": "newplace", "source": "founder"}]))
        self.transport.fixture["community:newplace"] = [
            {"data": {"after": None, "children": [{"kind": "t3", "data": dict(
                id="n1", title="Fresh place", selftext="", subreddit="newplace",
                permalink="/r/newplace/comments/n1/x/", created_utc=NOW - 86400, removed_by_category=None)}]}}]
        self.assertEqual(self.run_at(NOW + 900), "ready")
        self.assertIn("reddit:n1", self.posts())
        marks = dict(self.db.execute("SELECT channel, watermark FROM collected_channels"))
        self.assertNotIn("community:quietplace", marks)

    def test_failure_keeps_the_last_good_snapshot_and_watermarks(self):
        self.run_at()
        snapshot = (self.posts(), self.db.execute("SELECT * FROM collected_channels ORDER BY channel").fetchall())
        self.transport.fail = True
        self.assertEqual(self.run_at(NOW + 900), "unavailable")
        self.assertEqual(snapshot, (self.posts(), self.db.execute(
            "SELECT * FROM collected_channels ORDER BY channel").fetchall()))
        state, success = self.db.execute("SELECT state, success FROM collected_status").fetchone()
        self.assertEqual((state, success), ("unavailable", NOW))
        self.transport.fail = False
        self.assertEqual(self.run_at(NOW + 1800), "ready")

    def test_a_malformed_post_fails_the_run_without_partial_writes(self):
        self.transport.fixture["search:scheduling tool"][0]["data"]["children"][0]["data"]["id"] = "BAD ID"
        self.assertEqual(self.run_at(), "unavailable")
        self.assertEqual(self.posts(), {})
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM collected_channels").fetchone()[0], 0)

    def test_failure_before_any_success_leaves_nothing(self):
        self.transport.fail = True
        self.assertEqual(self.run_at(), "unavailable")
        self.assertEqual(self.posts(), {})
        self.assertIsNone(self.db.execute("SELECT success FROM collected_status").fetchone()[0])

    def test_cycle_runs_every_fifteen_minutes(self):
        self.assertEqual(rc.cycle(self.db, "ann", self.profile, self.transport, lambda: NOW), "ready")
        calls = len(self.transport.calls)
        self.assertEqual(rc.cycle(self.db, "ann", self.profile, self.transport, lambda: NOW + 899), "ready")
        self.assertEqual(len(self.transport.calls), calls)
        rc.cycle(self.db, "ann", self.profile, self.transport, lambda: NOW + 900)
        self.assertGreater(len(self.transport.calls), calls)

    def test_per_community_counts_include_communities_that_never_yield(self):
        self.run_at()
        self.assertEqual(rc.community_counts(self.db, "ann", self.profile),
                         {"r/smallbusiness": 3, "r/SaaS": 1, "r/quietplace": 0})

    def test_accounts_are_separate(self):
        self.run_at()
        self.assertEqual(rc.posts(self.db, "bob", "Planner"), [])


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class ListingTransportTests(unittest.TestCase):
    """The default transport inherits the shared client limits; every request is faked."""

    def make(self, *outcomes):
        calls, sleeps = [], []

        def opener(request, timeout):
            calls.append((request, timeout))
            outcome = outcomes[min(len(calls), len(outcomes)) - 1]
            if isinstance(outcome, Exception):
                raise outcome
            return Response(json.dumps(outcome).encode())
        client = reddit.Client(opener=opener, sleep=sleeps.append, clock=lambda: 0, jitter=lambda a, b: 0)
        return rc.ListingTransport(client), calls, sleeps

    def test_requests_name_the_community_or_query_and_send_the_user_agent(self):
        empty = {"data": {"children": [], "after": None}}
        transport, calls, _ = self.make(empty)
        transport.community("SaaS", "t3_x")
        transport.search("alternative to Calendly")
        first, second = (c[0].full_url for c in calls)
        self.assertTrue(first.startswith("https://www.reddit.com/r/SaaS/new.json?"))
        self.assertIn("after=t3_x", first)
        self.assertIn("q=alternative+to+Calendly", second)
        self.assertIn("sort=new", second)
        self.assertTrue(all(c[0].get_header("User-agent") == reddit.USER_AGENT and c[1] == 10 for c in calls))

    def test_backs_off_on_429_and_5xx_then_gives_up(self):
        def error(code):
            return HTTPError("https://www.reddit.com/r/x/new.json", code, "e", {}, None)
        ok = {"data": {"children": FIXTURE["community:saas"][0]["data"]["children"], "after": None}}
        transport, calls, sleeps = self.make(error(429), error(503), ok)
        posts, after = transport.community("SaaS")
        self.assertEqual((len(calls), len(posts), after), (3, 2, None))
        self.assertGreaterEqual(len(sleeps), 2)  # backoff between attempts, plus pacing
        transport, calls, _ = self.make(error(429))
        with self.assertRaises(reddit.Unavailable):
            transport.search("x")
        self.assertEqual(len(calls), 4)

    def test_collects_end_to_end_through_the_default_transport(self):
        path = Path(tempfile.mkdtemp()) / "d.sqlite"
        self.addCleanup(lambda: [f.unlink() for f in path.parent.iterdir()] and path.parent.rmdir())
        profile = ProfileStore(path, "ann").confirm(profile_data(
            communities=[{"text": "SaaS", "source": "founder"}], phrases=[{"text": "none", "source": "founder"}],
            competitors=[]))
        pages = {"/r/SaaS/new.json": FIXTURE["community:saas"][0], "/search.json": {"data": {"children": [], "after": None}}}

        def opener(request, timeout):
            return Response(json.dumps(pages[request.selector.split("?")[0]]).encode())
        transport = rc.ListingTransport(reddit.Client(opener=opener, sleep=lambda s: None))
        with closing(sqlite3.connect(path)) as db:
            rc.setup(db)
            self.assertEqual(rc.collect(db, "ann", profile, transport, lambda: NOW), "ready")
            self.assertEqual([p["id"] for p in rc.posts(db, "ann", "Planner")], ["reddit:b1"])


if __name__ == "__main__":
    unittest.main()
