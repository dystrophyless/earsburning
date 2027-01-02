import http.client
from io import BytesIO
import json
import os
from pathlib import Path
import tempfile
from threading import Event
import time
import unittest
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from discover import signals
from discover.__main__ import handler
from discover.auth import Auth
from discover.feed import Store
from discover.test_product_setup import FakeSource
from discover.test_profile import confirmed
from discover.test_support import cheap_hashing, serve

NOW = 1_800_000_000
FIXTURE = Path(__file__).resolve().parent.parent / "docs/specs/features/issue-54/fixtures/hn-search-window.json"


def setUpModule():
    cheap_hashing()


def hit(key, title=None, text="", story=None, age=3600):
    h = {"objectID": str(key), "created_at_i": NOW - age, "author": "pg"}
    if title:
        h.update(title=title, story_text=text, points=12, num_comments=3)
    else:
        h.update(title=None, story_title=story, comment_text=text)
    return h


HITS = {
    "Acme": [hit(1, "Acme is great"), hit(2, "Acmeville news")],
    "Buffer": [hit(3, "Ask HN: Buffer alternatives?"), hit(4, text="I moved off <b>buffer</b> last year", story="Tools"),
               hit(5, "Buffering video")],
    "Hootsuite": [hit(3, "Ask HN: Buffer alternatives?", "Hootsuite too"), hit(6, "Hootsuite pricing", age=60)],
}
PREV_HITS = {
    "Acme": [],
    "Buffer": [hit(20, "Buffer last month", age=40 * 86400)],
    "Hootsuite": [hit(21, "Hootsuite last month", age=40 * 86400)],
}


def fake(name, since, until=None):
    if name == "Broken":
        raise OSError("down")
    if name == "PrevBroken" and until is not None:
        raise http.client.IncompleteRead(b"cut")
    if until is not None:
        found = PREV_HITS.get(name, [])
        return found, len(found)
    found = HITS.get(name, [])
    return found, len(found) + (5 if name == "Hootsuite" else 0)


class RecordingModel:
    def __init__(self, handler_fn=None):
        self.handler_fn = handler_fn
        self.calls = []

    def complete(self, system, user, max_tokens):
        items = json.loads(user)
        self.calls.append((system, items, max_tokens))
        if self.handler_fn is not None:
            return self.handler_fn(items)
        return json.dumps({i["id"]: "positive" for i in items})


class UnitTests(unittest.TestCase):
    def assert_invariants(self, result):
        self.assertFalse({"counts", "items", "partial"} & set(result))
        for product in result["products"]:
            matched_count = sum(1 for p in result["posts"] if product["name"] in p["matched"])
            self.assertEqual(product["count"], matched_count, product["name"])
            self.assertEqual(sum(product["moods"].values()), product["count"], product["name"])
        rivals = {p["name"] for p in result["products"] if not p["own"]}
        rival_count = sum(1 for p in result["posts"] if rivals & set(p["matched"]))
        self.assertEqual(result["all_competitors"]["count"], rival_count)
        self.assertEqual(sum(result["all_competitors"]["moods"].values()), rival_count)
        for post in result["posts"]:
            self.assertFalse({"text", "body"} & set(post))
            self.assertEqual(set(post["matched"]), set(post["about"]))

    def test_whole_word_ignoring_case(self):
        self.assertTrue(signals.mentions("Buffer", "moved off buffer."))
        self.assertTrue(signals.mentions("C++ Kit", "try c++ kit now"))
        self.assertFalse(signals.mentions("Buffer", "Buffering video"))
        self.assertFalse(signals.mentions("Acme", "Acmeville"))

    def test_search_contract_against_fixture(self):
        payload = FIXTURE.read_bytes()
        seen = []

        class Response(BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *_):
                self.close()

        def fake_urlopen(url, timeout=10):
            seen.append((url, timeout))
            return Response(payload)

        with patch.object(signals, "urlopen", fake_urlopen):
            hits, total = signals.search("Notion", 1796000000, 1796300000)
        self.assertEqual((len(hits), total), (2, 539))
        self.assertEqual([h["objectID"] for h in hits], ["90000001", "90000002"])
        parsed = urlparse(seen[0][0])
        params = parse_qs(parsed.query)
        self.assertEqual(parsed.netloc + parsed.path, "hn.algolia.com/api/v1/search_by_date")
        self.assertEqual(params["query"], ["Notion"])
        self.assertEqual(params["tags"], ["(story,comment)"])
        self.assertEqual(params["hitsPerPage"], ["100"])
        self.assertEqual(params["typoTolerance"], ["false"])
        self.assertEqual(params["numericFilters"], ["created_at_i>1796000000,created_at_i<=1796300000"])

    def test_counts_share_and_feed(self):
        result = signals.collect("Acme", ["Buffer", "Hootsuite"], fake, now=NOW)
        self.assert_invariants(result)
        products = {p["name"]: p for p in result["products"]}
        self.assertEqual([p["name"] for p in result["products"]], ["Acme", "Buffer", "Hootsuite"])
        self.assertEqual({n: p["count"] for n, p in products.items()}, {"Acme": 1, "Buffer": 2, "Hootsuite": 2})
        self.assertEqual(products["Buffer"]["share"], 40.0)
        self.assertTrue(products["Acme"]["own"])
        self.assertEqual(products["Acme"]["change"], 1)
        self.assertEqual(products["Buffer"]["change"], 1)
        self.assertTrue(products["Hootsuite"]["capped"])
        self.assertNotIn("change", products["Hootsuite"])
        self.assertFalse(products["Buffer"]["capped"])
        self.assertTrue(result["all_competitors"]["capped"])
        self.assertNotIn("change", result["all_competitors"])
        ids = [p["id"] for p in result["posts"]]
        self.assertEqual(ids, ["hn:6", "hn:1", "hn:3", "hn:4"])
        both = next(p for p in result["posts"] if p["id"] == "hn:3")
        self.assertEqual(both["matched"], ["Buffer", "Hootsuite"])
        self.assertIn("Hootsuite too", both["about"]["Hootsuite"]["excerpt"])
        comment = next(p for p in result["posts"] if p["id"] == "hn:4")
        self.assertEqual((comment["title"], comment["community"], comment["author"]), ("Tools", "Comment", "pg"))
        self.assertNotIn("reactions", comment)
        self.assertEqual((both["reactions"], both["responses"]), (12, 3))

    def test_shared_posts_volume_duplicates_and_previous_failures(self):
        bulk = [hit(100 + i, f"Beta bulk {i}", age=100 + i) for i in range(110)]
        data_cur = {
            "Acme": [hit(1, "Acme alone"), hit(2, "Acme and Alpha", age=500), hit(2, "Acme and Alpha", age=500)],
            "Alpha": [hit(2, "Acme and Alpha", age=500), hit(3, "Alpha and Beta", age=400)],
            "Beta": [hit(3, "Alpha and Beta", age=400), *bulk],
            "PrevBroken": [hit(4, "PrevBroken mention", age=300)],
            "Capped": [hit(5, "Capped mention", age=200)],
        }
        data_prev = {
            "Acme": [hit(50, "Acme old", age=40 * 86400)],
            "Alpha": [hit(51, "Alpha Beta old", age=40 * 86400)],
            "Beta": [hit(51, "Alpha Beta old", age=40 * 86400), hit(52, "Beta old", age=41 * 86400)],
        }

        def fetch(name, since, until=None):
            if until is not None:
                if name == "PrevBroken":
                    raise http.client.HTTPException("prev failed")
                found = data_prev.get(name, [])
                return found, len(found) + (10 if name == "Capped" else 0)
            found = data_cur.get(name, [])
            return found, len(found)

        # Clean uncapped subset: verify all_competitors.change counts distinct posts in both windows.
        clean = signals.collect("Acme", ["Alpha", "  alpha  ", "Beta"], fetch, now=NOW)
        self.assert_invariants(clean)
        self.assertEqual([p["name"] for p in clean["products"]], ["Acme", "Alpha", "Beta"])
        self.assertGreater(len(clean["posts"]), 100)  # no FEED_MAX truncation
        by_name = {p["name"]: p for p in clean["products"]}
        self.assertAlmostEqual(by_name["Acme"]["share"], 100 * 2 / 115)
        self.assertEqual(by_name["Acme"]["change"], 1)  # 2 - 1
        self.assertEqual(by_name["Alpha"]["change"], 1)  # 2 - 1
        self.assertEqual(by_name["Beta"]["change"], 109)  # 111 - 2
        self.assertEqual(clean["all_competitors"]["count"], 112)  # hn:2, hn:3, plus 110 bulk
        self.assertEqual(clean["all_competitors"]["change"], 110)  # 112 - 2 distinct (hn:51, hn:52)

        # Previous-window HTTPException and previous-window cap omit change without hiding current results.
        partial_fail = signals.collect("Acme", ["Alpha", "PrevBroken", "Capped"], fetch, now=NOW)
        self.assert_invariants(partial_fail)
        pf_by_name = {p["name"]: p for p in partial_fail["products"]}
        self.assertEqual(pf_by_name["Alpha"]["change"], 1)
        self.assertNotIn("change", pf_by_name["PrevBroken"])
        self.assertNotIn("change", pf_by_name["Capped"])
        self.assertFalse(pf_by_name["Capped"]["capped"])
        self.assertFalse(partial_fail["all_competitors"]["capped"])
        self.assertNotIn("change", partial_fail["all_competitors"])

    def test_all_competitors_mood_uses_first_matched_competitor(self):
        result = signals.collect("Acme", ["Buffer", "Hootsuite"], fake, now=NOW)
        model = RecordingModel(lambda items: json.dumps({
            i["id"]: ("negative" if i["product"] == "Buffer" else "positive") for i in items
        }))
        signals.label_moods(result, model=model, now=NOW)
        self.assert_invariants(result)
        both = next(p for p in result["posts"] if p["id"] == "hn:3")
        self.assertEqual(both["about"]["Buffer"]["mood"], "negative")
        self.assertEqual(both["about"]["Hootsuite"]["mood"], "positive")
        # hn:3 uses Buffer (first competitor) -> negative; hn:4 Buffer -> negative; hn:6 Hootsuite -> positive
        self.assertEqual(result["all_competitors"]["moods"], {"positive": 1, "neutral": 0, "negative": 2})

    def test_passage_starts_near_the_mention(self):
        body = " ".join(["word"] * 100) + " we switched to Buffer last year " + " ".join(["tail"] * 400)
        text = signals.passage(body, "Buffer")
        self.assertTrue(text.startswith("\u2026"))
        self.assertLess(text.index("Buffer"), 50)
        self.assertLessEqual(len(text), signals.EXCERPT_MAX + 1)
        self.assertEqual(signals.passage("Buffer is fine", "Buffer"), "Buffer is fine")

    def test_no_mentions_share_zero(self):
        result = signals.collect("Nobody", [], fake, now=NOW)
        self.assert_invariants(result)
        self.assertEqual(result["products"], [{
            "name": "Nobody", "own": True, "count": 0, "capped": False, "share": 0.0, "change": 0,
            "moods": {"positive": 0, "neutral": 0, "negative": 0},
        }])
        self.assertEqual(result["all_competitors"], {
            "count": 0, "capped": False, "moods": {"positive": 0, "neutral": 0, "negative": 0},
        })
        self.assertNotIn("change", result["all_competitors"])

    def test_clean_names(self):
        self.assertEqual(signals.clean_names(["  Buffer  App ", "Later"]), ["Buffer App", "Later"])
        for bad in (["a", "A"], [""], ["x" * 81], [str(i) for i in range(16)], "Buffer", [1]):
            with self.assertRaises(ValueError):
                signals.clean_names(bad)

    def test_tone_by_rules(self):
        cases = {"I love Obsidian, it is great": "positive", "We moved away from Obsidian": "negative",
                 "Obsidian is not good for teams": "negative", "I wouldn't recommend Obsidian": "negative",
                 "Has anyone tried Obsidian?": "neutral", "Notion is slow. Obsidian is here.": "neutral"}
        for text, tone in cases.items():
            self.assertEqual(signals.tone_by_rules(text, "Obsidian"), tone, text)

    def test_tones_from_model_with_rule_fallback(self):
        def make_result():
            return dict(
                products=[dict(name="Buffer", own=False, count=2, capped=False, share=100.0,
                               moods=dict(positive=0, neutral=0, negative=0))],
                all_competitors=dict(count=2, capped=False, moods=dict(positive=0, neutral=0, negative=0)),
                posts=[
                    dict(id="hn:1", title="Buffer is great", posted="2027-01-01T00:00:00+00:00",
                         matched=["Buffer"], about={"Buffer": dict(mood="neutral", by="rules", excerpt="")}),
                    dict(id="hn:2", title="Buffer is great", posted="2027-01-01T00:00:00+00:00",
                         matched=["Buffer"], about={"Buffer": dict(mood="neutral", by="rules", excerpt="")}),
                ],
            )

        judged = {}
        model = RecordingModel(lambda _: 'Labels: {"0": "negative", "1": "furious", "99": "positive"}')
        res = make_result()
        signals.label_moods(res, model, judged=judged, now=NOW)
        self.assertEqual([(p["about"]["Buffer"]["mood"], p["about"]["Buffer"]["by"]) for p in res["posts"]],
                         [("negative", "ai"), ("positive", "rules")])
        self.assertEqual(model.calls[0][1][0], {"id": "0", "product": "Buffer", "text": "Buffer is great. "})
        self.assertEqual(list(judged), [("hn:1", "buffer")])

        def fail_model(_):
            raise signals.ModelError("down")

        res_err = make_result()
        signals.label_moods(res_err, RecordingModel(fail_model), now=NOW)
        self.assertEqual([p["about"]["Buffer"]["by"] for p in res_err["posts"]], ["rules", "rules"])

        res_bad = make_result()
        signals.label_moods(res_bad, RecordingModel(lambda _: "no json"), now=NOW)
        self.assertEqual([p["about"]["Buffer"]["mood"] for p in res_bad["posts"]], ["positive", "positive"])

    def test_judging_budget_reuse_competitor_edit_prune_and_forget(self):
        # 120 brand/rival hits -> 120 pairs, capped at 100 in first refresh, remaining 20 in second.
        recent_age = 60
        many_brand = [hit(1000 + i, f"Acme item {i}", age=recent_age + i) for i in range(60)]
        many_buf = [hit(2000 + i, f"Buffer item {i}", age=recent_age + i) for i in range(60)]
        data = {"Acme": many_brand, "Buffer": many_buf, "Hootsuite": [hit(3000, "Hootsuite item", age=30)]}

        def fetch(name, since, until=None):
            if until is not None:
                return [], 0
            found = data.get(name, [])
            return found, len(found)

        model = RecordingModel()
        store = signals.Signals(fetch, ttl=0, background=False, model=model)
        first = store.get("a", "Acme", ["Buffer"])
        self.assert_invariants(first)
        self.assertEqual(len(model.calls), 1)
        self.assertEqual(len(model.calls[0][1]), 100)
        # Founder and competitor pairs compete equally (newest first).
        first_batch = model.calls[0][1]
        self.assertEqual({i["product"] for i in first_batch}, {"Acme", "Buffer"})

        second = store.get("a", "Acme", ["Buffer"])
        self.assert_invariants(second)
        self.assertEqual(len(model.calls), 2)
        second_batch = model.calls[1][1]
        self.assertEqual(len(second_batch), 20)
        self.assertFalse({(i["product"], i["text"]) for i in first_batch} & {(i["product"], i["text"]) for i in second_batch})

        # Third refresh sends nothing.
        store.get("a", "Acme", ["Buffer"])
        self.assertEqual(len(model.calls), 2)

        # Competitor edit keeps stored judgments; only the new Hootsuite pair is sent.
        edited = store.get("a", "Acme", ["Buffer", "Hootsuite"])
        self.assert_invariants(edited)
        self.assertEqual(len(model.calls), 3)
        self.assertEqual([i["product"] for i in model.calls[2][1]], ["Hootsuite"])

        # Prune removes only entries older than 30 days.
        old_posted = "2020-01-01T00:00:00+00:00"
        store.judged["a"][("hn:old", "acme")] = ("positive", old_posted)
        store.get("a", "Acme", ["Buffer", "Hootsuite"])
        self.assertNotIn(("hn:old", "acme"), store.judged["a"])
        self.assertIn(("hn:3000", "hootsuite"), store.judged["a"])

        # Model calling forget(account) while answering must leave no cache or judged entry.
        def forget_while_answering(items):
            store.forget("b")
            return json.dumps({i["id"]: "positive" for i in items})

        store.model = RecordingModel(forget_while_answering)
        store.get("b", "Acme", ["Buffer"])
        self.assertNotIn("b", store.cache)
        self.assertNotIn("b", store.judged)

    def test_cache_and_failure(self):
        calls = []
        fail_current = [False]

        def fetch(name, since, until=None):
            calls.append((name, until is not None))
            if fail_current[0]:
                raise http.client.IncompleteRead(b"truncated")
            return fake(name, since, until)

        store = signals.Signals(fetch, background=False)
        first = store.get("a", "Acme", ["Buffer"])
        self.assertEqual(first["state"], "ready")
        self.assert_invariants(first)
        self.assertTrue(all(a["mood"] in signals.TONES and a["by"] == "rules"
                            for p in first["posts"] for a in p["about"].values()))
        store.get("a", "Acme", ["Buffer"])
        self.assertEqual(calls, [("Acme", False), ("Buffer", False), ("Acme", True), ("Buffer", True)])

        # A later current-window failure keeps products and posts unchanged with stale.
        store.ttl = 0
        fail_current[0] = True
        stale = store.get("a", "Acme", ["Buffer"])
        self.assertEqual(stale["state"], "stale")
        self.assertEqual(stale["products"], first["products"])
        self.assertEqual(stale["posts"], first["posts"])

        failed = store.get("b", "Acme", ["Broken"])
        self.assertEqual((failed["state"], failed["products"], failed["posts"]), ("unavailable", [], []))
        self.assertEqual(failed["all_competitors"], {"count": 0, "capped": False,
                                                     "moods": {"positive": 0, "neutral": 0, "negative": 0}})

    def test_malformed_responses_never_pass_as_results(self):
        good = json.loads(FIXTURE.read_bytes())
        good["nbHits"] = len(good["hits"])

        def broken_hit(**changes):
            return dict(good, hits=[good["hits"][0], dict(good["hits"][1], **changes)])

        bad_responses = {
            "no nbHits": {k: v for k, v in good.items() if k != "nbHits"},
            "null nbHits": dict(good, nbHits=None),
            "text nbHits": dict(good, nbHits="2"),
            "hit is not an object": dict(good, hits=[good["hits"][0], "x"]),
            "no objectID": broken_hit(objectID=None),
            "number objectID": broken_hit(objectID=90000002),
            "no created_at_i": broken_hit(created_at_i=None),
            "boolean created_at_i": broken_hit(created_at_i=True),
        }
        for label, bad in bad_responses.items():
            for window in ("previous", "current"):
                with self.subTest(label, window=window):
                    broken = [window == "previous"]

                    def fake_urlopen(url, timeout=10):
                        previous = "<=" in parse_qs(urlparse(url).query)["numericFilters"][0]
                        hurt = broken[0] and previous == (window == "previous")
                        return BytesIO(json.dumps(bad if hurt else good).encode())

                    with patch.object(signals, "urlopen", fake_urlopen):
                        store = signals.Signals(ttl=0, background=False)
                        first = store.get("a", "Notion", [])
                        if window == "previous":
                            self.assertEqual((first["state"], first["products"][0]["count"]), ("ready", 2))
                            self.assertNotIn("change", first["products"][0])
                            continue
                        self.assertEqual((first["state"], first["products"][0]["change"]), ("ready", 0))
                        broken[0] = True
                        stale = store.get("a", "Notion", [])
                        self.assertEqual(stale["state"], "stale")
                        self.assertEqual((stale["products"], stale["posts"]), (first["products"], first["posts"]))
                        failed = store.get("b", "Notion", [])
                        self.assertEqual((failed["state"], failed["products"]), ("unavailable", []))

    def test_out_of_range_timestamp_ends_the_refresh(self):
        def fetch(name, since, until=None):
            return [dict(hit(1, "Acme"), created_at_i=10 ** 20)], 1

        failed = signals.Signals(fetch, background=False).get("a", "Acme", [])
        self.assertEqual((failed["state"], failed["refreshing"]), ("unavailable", False))

    def test_pending_in_background(self):
        store = signals.Signals(lambda n, s, u=None: (time.sleep(0.2), fake(n, s, u))[1])
        self.assertEqual(store.get("a", "Acme", [])["state"], "pending")

    def test_unavailable_check_again_retries_and_recovers_with_guards(self):
        clock = [1000.0]
        fail = [True]
        calls = []

        def fetch(name, since, until=None):
            calls.append((name, until is not None))
            if fail[0]:
                raise OSError("source down")
            return fake(name, since, until)

        model = RecordingModel()
        store = signals.Signals(fetch, background=False, model=model)
        with patch.object(signals.time, "monotonic", side_effect=lambda: clock[0]):
            first = store.get("a", "Acme", ["Buffer"])
            self.assertEqual((first["state"], first["refreshing"], first["products"]), ("unavailable", False, []))
            self.assertEqual(len(model.calls), 0)
            first_calls = len(calls)

            # Sources recover; Check again retries immediately without waiting 15 minutes.
            clock[0] += 3.2
            fail[0] = False
            recovered = store.get("a", "Acme", ["Buffer"])
            self.assertEqual(recovered["state"], "ready")
            self.assert_invariants(recovered)
            self.assertGreater(len(calls), first_calls)
            self.assertEqual(len(model.calls), 1)

            # Once ready, the full 15-minute TTL applies again.
            ready_calls = len(calls)
            clock[0] += signals.TTL - 1
            cached = store.get("a", "Acme", ["Buffer"])
            self.assertEqual(cached["state"], "ready")
            self.assertEqual(len(calls), ready_calls)
            self.assertEqual(len(model.calls), 1)

            # Sustained outage: retry once after seeing unavailable, then enforce retry cooldown.
            fail[0] = True
            outage = store.get("b", "Acme", ["Buffer"])
            self.assertEqual(outage["state"], "unavailable")
            after_initial = len(calls)
            clock[0] += 3.2
            retry_failed = store.get("b", "Acme", ["Buffer"])
            self.assertEqual(retry_failed["state"], "unavailable")
            after_retry = len(calls)
            self.assertGreater(after_retry, after_initial)
            self.assertEqual(len(model.calls), 1)

            # Rapid repeat hits while still failing do not hammer the source.
            clock[0] += 1.0
            throttled = store.get("b", "Acme", ["Buffer"])
            self.assertEqual((throttled["state"], throttled["refreshing"]), ("unavailable", False))
            self.assertEqual(len(calls), after_retry)

            # After retry cooldown elapses, sources have recovered and retry succeeds.
            fail[0] = False
            clock[0] += signals.RETRY_TTL
            later = store.get("b", "Acme", ["Buffer"])
            self.assertEqual(later["state"], "ready")
            self.assert_invariants(later)

            # Stale results (existing snapshot) still wait the full 15-minute TTL.
            fail[0] = True
            clock[0] += signals.TTL
            stale = store.get("a", "Acme", ["Buffer"])
            self.assertEqual(stale["state"], "stale")
            stale_calls = len(calls)
            clock[0] += signals.RETRY_TTL
            still_stale = store.get("a", "Acme", ["Buffer"])
            self.assertEqual(still_stale["state"], "stale")
            self.assertEqual(len(calls), stale_calls)

    def test_unavailable_background_poll_does_not_loop_and_check_again_is_single_flight(self):
        fail = [True]
        calls = []
        fail_release = Event()
        entered = Event()
        release = Event()

        def fetch(name, since, until=None):
            calls.append((name, until is not None))
            if fail[0]:
                fail_release.wait(timeout=5)
                raise OSError("source down")
            if name == "Acme" and until is None:
                entered.set()
                release.wait(timeout=5)
            return fake(name, since, until)

        store = signals.Signals(fetch, background=True)
        initial = store.get("a", "Acme", ["Buffer"])
        self.assertEqual((initial["state"], initial["refreshing"]), ("pending", True))
        fail_release.set()

        # Wait for the initial failing run to complete.
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            with store.lock:
                entry = store.cache["a"]
                if not entry["running"] and entry["state"] == "unavailable":
                    break
            time.sleep(0.01)
        self.assertEqual(store.cache["a"]["state"], "unavailable")
        after_first_failure = len(calls)

        # First poll after failure reports unavailable without starting a retry loop.
        poll = store.get("a", "Acme", ["Buffer"])
        self.assertEqual((poll["state"], poll["refreshing"]), ("unavailable", False))
        self.assertEqual(len(calls), after_first_failure)

        # Sources recover; Check again starts one background retry even with concurrent clicks.
        fail[0] = False
        click1 = store.get("a", "Acme", ["Buffer"])
        self.assertEqual((click1["state"], click1["refreshing"]), ("unavailable", True))
        self.assertTrue(entered.wait(timeout=5))
        click2 = store.get("a", "Acme", ["Buffer"])
        self.assertEqual((click2["state"], click2["refreshing"]), ("unavailable", True))
        self.assertEqual(len(calls) - after_first_failure, 1)
        release.set()

        deadline = time.monotonic() + 5
        recovered = None
        while time.monotonic() < deadline:
            recovered = store.get("a", "Acme", ["Buffer"])
            if recovered["state"] == "ready":
                break
            time.sleep(0.01)
        self.assertEqual(recovered["state"], "ready")
        self.assert_invariants(recovered)


class HttpTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        path = os.path.join(d.name, "d.sqlite")
        self.model = RecordingModel(lambda items: json.dumps({
            i["id"]: ("positive" if i["product"] == "Acme" else "negative") for i in items
        }))
        app = handler(Store(path), None, auth=Auth(path), options={"sources": [FakeSource()]},
                      source_names=["fake"], brand_signals=signals.Signals(fake, background=False, model=self.model))
        server = ThreadingHTTPServer(("127.0.0.1", 0), app)
        self.port = serve(self, server)
        self.token = self.signup("a@example.com")

    def request(self, method, path, payload=None, token=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port)
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Cookie"] = "eb_session=" + token
        try:
            conn.request(method, path, body=None if payload is None else json.dumps(payload), headers=headers)
            res = conn.getresponse()
            data = res.read()
            return res.status, json.loads(data) if data else None
        finally:
            conn.close()

    def signup(self, email):
        conn = http.client.HTTPConnection("127.0.0.1", self.port)
        try:
            conn.request("POST", "/api/auth/signup", body=json.dumps({"email": email, "password": "password1"}),
                         headers={"Content-Type": "application/json"})
            res = conn.getresponse()
            res.read()
            return res.getheader("Set-Cookie").split(";")[0].split("=", 1)[1]
        finally:
            conn.close()

    def test_requires_session_and_product(self):
        self.assertEqual(self.request("GET", "/api/discover/signals")[0], 401)
        self.assertEqual(self.request("GET", "/api/discover/signals", token=self.token)[0], 404)
        self.assertEqual(self.request("PUT", "/api/discover/competitors", {"competitors": []}, self.token)[0], 400)

    def test_profile_competitors_then_manual_edit_then_reset(self):
        profile = confirmed()
        profile["product"] = "Acme"
        profile["competitors"] = [{"text": "Buffer", "source": "product page"}]
        self.assertEqual(self.request("PUT", "/api/discover/profile", profile, self.token)[0], 200)
        status, body = self.request("GET", "/api/discover/signals", token=self.token)
        self.assertEqual((status, body["brand"], body["competitors"], body["state"]), (200, "Acme", ["Buffer"], "ready"))
        self.assertEqual([p["name"] for p in body["products"]], ["Acme", "Buffer"])
        self.assertFalse({"counts", "items", "partial"} & set(body))

        status, body = self.request("PUT", "/api/discover/competitors", {"competitors": ["Buffer", "Hootsuite"]}, self.token)
        self.assertEqual((status, body), (200, {"competitors": ["Buffer", "Hootsuite"]}))
        body = self.request("GET", "/api/discover/signals", token=self.token)[1]
        self.assertEqual(body["competitors"], ["Buffer", "Hootsuite"])
        self.assertEqual([p["id"] for p in body["posts"]], ["hn:6", "hn:1", "hn:3", "hn:4"])
        self.assertEqual(self.request("PUT", "/api/discover/competitors", {"competitors": ["a", "A"]}, self.token)[0], 400)

        self.assertEqual(self.request("PUT", "/api/discover/profile", profile, self.token)[0], 200)
        self.assertEqual(self.request("GET", "/api/discover/signals", token=self.token)[1]["competitors"], ["Buffer"])

    def test_accounts_have_isolated_posts_and_judgments(self):
        token_b = self.signup("b@example.com")
        profile_a = confirmed(product="Acme", competitors=[{"text": "Buffer", "source": "founder"}])
        profile_b = confirmed(product="Nobody", competitors=[{"text": "Hootsuite", "source": "founder"}])
        self.assertEqual(self.request("PUT", "/api/discover/profile", profile_a, self.token)[0], 200)
        self.assertEqual(self.request("PUT", "/api/discover/profile", profile_b, token_b)[0], 200)

        body_a = self.request("GET", "/api/discover/signals", token=self.token)[1]
        body_b = self.request("GET", "/api/discover/signals", token=token_b)[1]
        self.assertEqual([p["id"] for p in body_a["posts"]], ["hn:1", "hn:3", "hn:4"])
        self.assertEqual([p["id"] for p in body_b["posts"]], ["hn:6", "hn:3"])
        self.assertEqual(len(self.model.calls), 2)
        self.assertEqual({i["product"] for i in self.model.calls[0][1]}, {"Acme", "Buffer"})
        self.assertEqual({i["product"] for i in self.model.calls[1][1]}, {"Hootsuite"})
        self.assertEqual(body_a["posts"][1]["about"]["Buffer"]["mood"], "negative")
        self.assertEqual(body_b["posts"][0]["about"]["Hootsuite"]["mood"], "negative")
        self.assertNotIn("Hootsuite", body_a["posts"][1]["matched"])
        self.assertNotIn("Buffer", body_b["posts"][1]["matched"])

        # The same posts and products in another account are judged again, not reused.
        token_c = self.signup("c@example.com")
        self.assertEqual(self.request("PUT", "/api/discover/profile", profile_a, token_c)[0], 200)
        self.model.handler_fn = lambda items: json.dumps({i["id"]: "neutral" for i in items})
        body_c = self.request("GET", "/api/discover/signals", token=token_c)[1]
        self.assertEqual([p["id"] for p in body_c["posts"]], ["hn:1", "hn:3", "hn:4"])
        self.assertEqual(len(self.model.calls), 3)
        shared = body_c["posts"][1]["about"]["Buffer"]
        self.assertEqual((shared["mood"], shared["by"]), ("neutral", "ai"))
        again_a = self.request("GET", "/api/discover/signals", token=self.token)[1]
        self.assertEqual(again_a["posts"][1]["about"]["Buffer"]["mood"], "negative")


if __name__ == "__main__":
    unittest.main()
