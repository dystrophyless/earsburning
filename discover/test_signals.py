import http.client
import json
import os
import tempfile
import time
import unittest
from http.server import ThreadingHTTPServer
from threading import Thread

from discover import signals
from discover.__main__ import handler
from discover.auth import Auth
from discover.feed import Store
from discover.test_product_setup import FakeSource
from discover.test_profile import confirmed

NOW = 1_800_000_000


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


def fake(name, since):
    if name == "Broken":
        raise OSError("down")
    found = HITS.get(name, [])
    return found, len(found) + (5 if name == "Hootsuite" else 0)


class UnitTests(unittest.TestCase):
    def test_whole_word_ignoring_case(self):
        self.assertTrue(signals.mentions("Buffer", "moved off buffer."))
        self.assertTrue(signals.mentions("C++ Kit", "try c++ kit now"))
        self.assertFalse(signals.mentions("Buffer", "Buffering video"))
        self.assertFalse(signals.mentions("Acme", "Acmeville"))

    def test_counts_share_and_feed(self):
        result = signals.collect("Acme", ["Buffer", "Hootsuite"], fake, now=NOW)
        counts = {c["name"]: c for c in result["counts"]}
        self.assertEqual({n: c["count"] for n, c in counts.items()}, {"Acme": 1, "Buffer": 2, "Hootsuite": 2})
        self.assertEqual(counts["Buffer"]["share"], 40.0)
        self.assertTrue(counts["Acme"]["brand"])
        self.assertTrue(counts["Hootsuite"]["capped"])
        self.assertFalse(counts["Buffer"]["capped"])
        ids = [i["id"] for i in result["items"]]
        self.assertEqual(ids, ["hn:6", "hn:3", "hn:4"])  # brand-only posts stay out, newest first
        both = next(i for i in result["items"] if i["id"] == "hn:3")
        self.assertEqual(both["matched"], ["Buffer", "Hootsuite"])
        comment = next(i for i in result["items"] if i["id"] == "hn:4")
        self.assertEqual((comment["title"], comment["community"], comment["author"]), ("Tools", "Comment", "pg"))
        self.assertNotIn("reactions", comment)
        self.assertEqual((both["reactions"], both["responses"]), (12, 3))
        self.assertFalse({"text", "body"} & set(comment))
        self.assertTrue(result["partial"])  # Hootsuite has more results than were checked

    def test_passage_starts_near_the_mention(self):
        body = " ".join(["word"] * 100) + " we switched to Buffer last year " + " ".join(["tail"] * 400)
        text = signals.passage(body, "Buffer")
        self.assertTrue(text.startswith("\u2026"))
        self.assertLess(text.index("Buffer"), 50)
        self.assertLessEqual(len(text), signals.EXCERPT_MAX + 1)
        self.assertEqual(signals.passage("Buffer is fine", "Buffer"), "Buffer is fine")

    def test_no_mentions_share_zero(self):
        result = signals.collect("Nobody", [], fake, now=NOW)
        self.assertEqual(result["counts"], [{"name": "Nobody", "brand": True, "count": 0, "capped": False, "share": 0.0}])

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
        items = [dict(id="hn:1", title="Buffer is great", excerpt="", matched=["Buffer"]),
                 dict(id="hn:2", title="Buffer is great", excerpt="", matched=["Buffer"])]

        class Model:
            def __init__(self, reply):
                self.reply, self.seen = reply, None

            def complete(self, system, user, max_tokens):
                self.seen = json.loads(user)
                if isinstance(self.reply, Exception):
                    raise self.reply
                return self.reply

        model = Model('Labels: {"hn:1": "negative", "hn:2": "furious"}')
        signals.label_tones(items, model)
        self.assertEqual([(i["tone"], i["tone_by"]) for i in items], [("negative", "ai"), ("positive", "rules")])
        self.assertEqual(model.seen[0]["product"], "Buffer")
        signals.label_tones(items, Model(signals.ModelError("down")))
        self.assertEqual([i["tone_by"] for i in items], ["rules", "rules"])
        signals.label_tones(items, Model("no json"))
        self.assertEqual([i["tone"] for i in items], ["positive", "positive"])

    def test_cache_and_failure(self):
        calls = []
        store = signals.Signals(lambda n, s: (calls.append(n), fake(n, s))[1], background=False)
        first = store.get("a", "Acme", ["Buffer"])
        self.assertEqual(first["state"], "ready")
        self.assertTrue(all(i["tone"] in signals.TONES and i["tone_by"] == "rules" for i in first["items"]))
        store.get("a", "Acme", ["Buffer"])
        self.assertEqual(calls, ["Acme", "Buffer"])  # cached within the TTL
        failed = store.get("a", "Acme", ["Broken"])
        self.assertEqual((failed["state"], failed["counts"]), ("unavailable", []))

    def test_pending_in_background(self):
        store = signals.Signals(lambda n, s: (time.sleep(0.2), fake(n, s))[1])
        self.assertEqual(store.get("a", "Acme", [])["state"], "pending")


class HttpTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        path = os.path.join(d.name, "d.sqlite")
        app = handler(Store(path), None, auth=Auth(path), options={"sources": [FakeSource()]},
                      source_names=["fake"], brand_signals=signals.Signals(fake, background=False))
        server = ThreadingHTTPServer(("127.0.0.1", 0), app)
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_port
        self.token = self.signup()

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

    def signup(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port)
        try:
            conn.request("POST", "/api/auth/signup", body=json.dumps({"email": "a@example.com", "password": "password1"}),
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
        self.assertEqual([c["name"] for c in body["counts"]], ["Acme", "Buffer"])

        status, body = self.request("PUT", "/api/discover/competitors", {"competitors": ["Buffer", "Hootsuite"]}, self.token)
        self.assertEqual((status, body), (200, {"competitors": ["Buffer", "Hootsuite"]}))
        body = self.request("GET", "/api/discover/signals", token=self.token)[1]
        self.assertEqual(body["competitors"], ["Buffer", "Hootsuite"])
        self.assertEqual([i["id"] for i in body["items"]], ["hn:6", "hn:3", "hn:4"])
        self.assertEqual(self.request("PUT", "/api/discover/competitors", {"competitors": ["a", "A"]}, self.token)[0], 400)

        self.assertEqual(self.request("PUT", "/api/discover/profile", profile, self.token)[0], 200)
        self.assertEqual(self.request("GET", "/api/discover/signals", token=self.token)[1]["competitors"], ["Buffer"])


if __name__ == "__main__":
    unittest.main()
