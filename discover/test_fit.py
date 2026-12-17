"""Offline tests for the fit check. No test contacts the model API."""
import http.client
import json
import os
import tempfile
import unittest
from http.server import ThreadingHTTPServer
from threading import Thread
from types import SimpleNamespace

from discover import fit, fit_eval
from discover.__main__ import handler
from discover.facts import FactStore
from discover.feed import Store

POST = dict(id="hn:1", intent="request", title="Looking for a scheduler for LinkedIn",
            excerpt="Must post to LinkedIn on the free plan.")
TEXT = fit.post_text(POST)
ANSWER = {"requirements": [{"name": "LinkedIn on the free plan", "kind": "price", "must": True,
                            "quote": "LinkedIn on the free plan"}]}
FACTS = [
    {"kind": "capability", "name": "LinkedIn", "value": "supported", "source": "https://e.com", "dated": "2026-12-01"},
    {"kind": "limit", "name": "LinkedIn", "value": "Paid plans only", "source": "https://e.com/p", "dated": "2026-12-01"},
]


class Scripted:
    """Fake model: returns or raises the scripted outcomes in order."""

    def __init__(self, *outcomes):
        self.outcomes, self.texts = list(outcomes), []

    def __call__(self, text):
        self.texts.append(text)
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome, dict(input_tokens=120, output_tokens=40)


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = os.path.join(tmp.name, "d.sqlite3")
        self.sleeps, self.logs = [], []

    def extractor(self, model, **options):
        options.setdefault("sleep", self.sleeps.append)
        options.setdefault("jitter", lambda: 0.5)
        return fit.Extractor(self.db, model, log=self.logs.append, **options)

    def row(self, item=POST):
        return fit.lookup(self.db, [(item["id"], fit.digest(fit.post_text(item)))]).get(
            (item["id"], fit.digest(fit.post_text(item))))


class CleanTests(unittest.TestCase):
    def test_keeps_quoted_requirements_and_drops_the_rest(self):
        raw = {"requirements": [
            {"name": "  LinkedIn  on the free plan ", "kind": "price", "must": True, "quote": "linkedin ON the free plan"},
            {"name": "invented", "kind": "capability", "must": True, "quote": "never said this"},
            {"name": "bad kind", "kind": "mood", "must": True, "quote": "Must post"},
            {"name": "no must", "kind": "other", "must": "yes", "quote": "Must post"},
            {"name": "LinkedIn on the free plan", "kind": "price", "must": True, "quote": "Must post"},
        ]}
        self.assertEqual(fit.clean(raw, TEXT), [dict(name="LinkedIn on the free plan", kind="price", must=True,
                                                     quote="linkedin ON the free plan")])

    def test_caps_the_number_of_requirements(self):
        raw = {"requirements": [dict(name=f"r{i}", kind="other", must=False, quote="Must post") for i in range(20)]}
        self.assertEqual(len(fit.clean(raw, TEXT)), fit.MAX_REQUIREMENTS)

    def test_rejects_output_of_the_wrong_shape(self):
        for raw in (None, [], {"requirements": "x"}):
            with self.assertRaises(fit.Fatal):
                fit.clean(raw, TEXT)

    def test_sends_only_title_and_excerpt(self):
        item = dict(POST, url="https://news.ycombinator.com/item?id=1", author="someone", community="Ask HN")
        self.assertEqual(fit.post_text(item), POST["title"] + "\n\n" + POST["excerpt"])
        self.assertNotIn("someone", fit.post_text(item))


class ScoreTests(unittest.TestCase):
    def req(self, name, must=True):
        return dict(name=name, kind="other", must=must, quote=name)

    def test_percent_is_the_share_of_confirmed_requirements(self):
        facts = [dict(f, value="supported", kind="capability", name=n, source="s", dated="2026-12-01")
                 for n, f in (("Instagram", {}), ("LinkedIn", {}))]
        result = fit.score([self.req("Instagram"), self.req("LinkedIn"), self.req("Bluesky")], facts)
        self.assertEqual((result["percent"], result["band"], result["label"]), (66, "moderate", "Moderate match"))
        self.assertEqual((result["confirmed"], result["total"], result["overall"]), (2, 3, "unknown"))
        self.assertEqual(result["requirements"][0]["facts"][0]["source"], "s")

    def test_known_mismatch_caps_below_fifty(self):
        facts = [dict(kind="capability", name=n, value=v, source="s", dated="2026-12-01")
                 for n, v in (("A", "supported"), ("B", "supported"), ("C", "supported"), ("D", "unsupported"))]
        result = fit.score([self.req(n) for n in "ABCD"], facts)
        self.assertEqual((result["percent"], result["band"], result["overall"]), (49, "weak", "no_fit"))
        self.assertEqual(result["reason"], "Asks for D, but D is not supported")

    def test_bands_follow_the_design_system_thresholds(self):
        self.assertEqual([fit.band(p) for p in (100, 81, 80, 70, 69, 50, 49, 0)],
                         ["strong", "strong", "good", "good", "moderate", "moderate", "weak", "weak"])

    def test_must_have_mismatch_is_the_main_reason(self):
        facts = [dict(kind="capability", name=n, value="unsupported", source="s", dated="2026-12-01") for n in "XY"]
        result = fit.score([self.req("X", must=False), self.req("Y")], facts)
        self.assertEqual(result["reason"], "Asks for Y, but Y is not supported")

    def test_missing_evidence_is_unknown_never_fits(self):
        generic = [dict(kind="task", name="LinkedIn", value="Posts to LinkedIn", source="s", dated="2026-12-01")]
        self.assertEqual(fit.compare(self.req("LinkedIn"), generic)["verdict"], "unknown")
        self.assertEqual(fit.compare(self.req("the"), FACTS)["verdict"], "unknown")

    def test_quantities_compare_counts_and_prices(self):
        limits = [dict(kind="limit", name="plans", value="Up to 10 accounts, $29 per month", source="s",
                       dated="2026-12-01")]
        self.assertEqual(fit.compare(self.req("8 accounts"), limits)["verdict"], "fits")
        self.assertEqual(fit.compare(self.req("12 accounts"), limits)["verdict"], "no_fit")
        self.assertEqual(fit.compare(self.req("under $30 per month"), limits)["verdict"], "fits")
        self.assertEqual(fit.compare(self.req("under $20 per month"), limits)["verdict"], "no_fit")
        self.assertEqual(fit.compare(self.req("5 seats"), limits)["verdict"], "unknown")

    def test_changing_a_fact_changes_the_verdict_without_the_model(self):
        before = fit.score(ANSWER["requirements"], FACTS)
        after = fit.score(ANSWER["requirements"], [FACTS[0], dict(FACTS[1], value="All plans")])
        self.assertEqual((before["overall"], after["overall"]), ("no_fit", "unknown"))


class ExtractorTests(Base):
    def test_caches_by_post_and_text(self):
        model = Scripted(ANSWER)
        extractor = self.extractor(model)
        extractor.run([POST])
        extractor.run([POST])
        self.assertEqual(model.texts, [TEXT])
        self.assertEqual(self.row()["requirements"], ANSWER["requirements"])
        changed = dict(POST, excerpt="Must post to LinkedIn on the free plan. Edited.")
        extractor.run([changed])
        self.assertEqual(len(model.texts), 2)

    def test_skips_cards_that_are_not_requests(self):
        model = Scripted(ANSWER)
        self.extractor(model).run([dict(POST, intent="promotion"), dict(POST, intent="uncertain")])
        self.assertEqual(model.texts, [])

    def test_retries_transient_failures_with_backoff_and_jitter(self):
        model = Scripted(fit.Transient("RateLimitError"), fit.Transient("APITimeoutError"), ANSWER)
        self.extractor(model, attempts=3, base_delay=1.0).run([POST])
        self.assertEqual(self.sleeps, [0.5, 1.0])
        self.assertEqual(self.row()["status"], "ok")

    def test_backoff_never_exceeds_the_ceiling(self):
        model = Scripted(*([fit.Transient("x")] * 5), ANSWER)
        self.extractor(model, attempts=6, base_delay=1.0, max_delay=4.0, jitter=lambda: 1.0).run([POST])
        self.assertEqual(self.sleeps, [1.0, 2.0, 4.0, 4.0, 4.0])

    def test_exhausted_retries_mark_the_card_unavailable_and_stop_the_run(self):
        model = Scripted(fit.Transient("InternalServerError status=529"))
        other = dict(POST, id="hn:2", title="Need a CRM")
        self.extractor(model, attempts=3).run([POST, other])
        self.assertEqual(len(model.texts), 3)
        self.assertEqual(self.row()["status"], "failed")
        self.assertIsNone(self.row(other))
        self.assertIn("stopping until the next refresh", self.logs[-1])

    def test_fatal_failures_are_not_retried(self):
        model = Scripted(fit.Fatal("AuthenticationError status=401"))
        self.extractor(model, attempts=3).run([POST])
        self.assertEqual((len(model.texts), self.sleeps), (1, []))

    def test_failed_post_is_retried_once_on_the_next_refresh(self):
        extractor = self.extractor(Scripted(fit.Fatal("x")))
        extractor.run([POST])
        extractor.model = Scripted(ANSWER)
        extractor.run([POST])
        self.assertEqual(self.row()["status"], "ok")

    def test_call_budget_limits_one_refresh(self):
        items = [dict(POST, id=f"hn:{i}", title=f"Need tool {i}") for i in range(5)]
        model = Scripted({"requirements": []})
        self.extractor(model, max_calls=2).run(items)
        self.assertEqual(len(model.texts), 2)


class FakeError(Exception):
    def __init__(self, status=None):
        super().__init__("secret details sk-ant-should-not-leak")
        self.status_code = status


def fake_sdk():
    names = ("APIConnectionError", "APIStatusError", "RateLimitError", "InternalServerError")
    classes = {name: type(name, (FakeError,), {}) for name in names}
    classes["RateLimitError"] = type("RateLimitError", (classes["APIStatusError"],), {})
    classes["InternalServerError"] = type("InternalServerError", (classes["APIStatusError"],), {})
    classes["AuthenticationError"] = type("AuthenticationError", (classes["APIStatusError"],), {})
    return SimpleNamespace(**classes)


class FakeClient:
    def __init__(self, outcome):
        self.outcome, self.requests = outcome, []
        self.messages = self

    def create(self, **request):
        self.requests.append(request)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


def response(text, stop="end_turn"):
    return SimpleNamespace(stop_reason=stop, content=[SimpleNamespace(type="text", text=text)],
                           usage=SimpleNamespace(input_tokens=300, output_tokens=60))


class AnthropicModelTests(unittest.TestCase):
    def model(self, outcome):
        sdk = fake_sdk()
        outcome = outcome(sdk) if callable(outcome) else outcome
        client = FakeClient(outcome)
        return fit.AnthropicModel("claude-opus-5-5", sdk=sdk, client=client), client

    def test_sends_structured_request_and_reads_usage(self):
        model, client = self.model(response(json.dumps(ANSWER)))
        self.assertEqual(model(TEXT), (ANSWER, dict(input_tokens=300, output_tokens=60)))
        request = client.requests[0]
        self.assertEqual(request["model"], "claude-opus-5-5")
        self.assertEqual(request["output_config"]["format"]["schema"], fit.SCHEMA)
        self.assertEqual(request["messages"][0]["content"], "<post>\n" + TEXT + "\n</post>")

    def test_maps_errors_without_leaking_messages(self):
        cases = ((lambda s: s.RateLimitError(429), fit.Transient), (lambda s: s.InternalServerError(529), fit.Transient),
                 (lambda s: s.APIConnectionError(), fit.Transient), (lambda s: s.AuthenticationError(401), fit.Fatal))
        for outcome, kind in cases:
            model, _ = self.model(outcome)
            with self.assertRaises(kind) as caught:
                model(TEXT)
            self.assertNotIn("sk-ant", str(caught.exception))
            self.assertIsNone(caught.exception.__cause__)

    def test_refusal_or_bad_json_is_fatal(self):
        for outcome in (response("{}", stop="refusal"), response("not json")):
            model, _ = self.model(outcome)
            with self.assertRaises(fit.Fatal):
                model(TEXT)


class FitCheckTests(Base):
    def test_off_without_key_or_sdk(self):
        check = fit.FitCheck.from_environment(self.db, {}, log=self.logs.append)
        self.assertFalse(check.enabled)
        self.assertIsNone(check.refresh_hook())
        result = check.annotate({"items": [dict(POST)]}, "p")
        self.assertEqual(result["items"][0]["fit"]["status"], "off")
        self.assertIsNone(result["items"][0]["fit"]["percent"])
        self.assertIn("no model key", result["items"][0]["fit"]["reason"])

    def test_states_without_a_percentage_are_honest(self):
        check = fit.FitCheck(self.db, self.extractor(Scripted(fit.Fatal("x"))))
        items = [dict(POST), dict(POST, id="hn:9", intent="promotion")]
        statuses = [i["fit"]["status"] for i in check.annotate({"items": [dict(i) for i in items]}, "p")["items"]]
        self.assertEqual(statuses, ["pending", "not_request"])
        check.extractor.run(items)
        fitted = check.annotate({"items": [dict(POST)]}, "p")["items"][0]["fit"]
        self.assertEqual((fitted["status"], fitted["percent"]), ("unavailable", None))
        self.assertTrue(fitted["reason"])


class HttpTests(Base):
    def test_feed_cards_carry_the_fit(self):
        store = Store(self.db)
        store.configure("p", ["LinkedIn"])
        hit = dict(objectID="1", title="Looking for a scheduler for LinkedIn on the free plan",
                   story_text="", created_at_i=1700000000)
        answer = {"requirements": [{"name": "LinkedIn on the free plan", "kind": "price", "must": True,
                                    "quote": "LinkedIn on the free plan"}]}
        check = fit.FitCheck(self.db, self.extractor(Scripted(answer)))
        FactStore(self.db).save("p", FACTS)
        store.refresh("p", lambda term: [hit], after=check.refresh_hook())
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler(store, "p", fit_check=check))
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        conn = http.client.HTTPConnection("127.0.0.1", server.server_port)
        conn.request("GET", "/api/discover", headers={"Host": f"127.0.0.1:{server.server_port}"})
        card = json.loads(conn.getresponse().read())["items"][0]
        conn.close()
        self.assertEqual(card["intent"], "request")
        self.assertEqual({k: card["fit"][k] for k in ("status", "percent", "band", "overall")},
                         dict(status="scored", percent=0, band="weak", overall="no_fit"))
        self.assertEqual(card["fit"]["reason"], "Asks for LinkedIn on the free plan, but LinkedIn: Paid plans only")
        self.assertEqual(card["fit"]["requirements"][0]["facts"][0]["source"], "https://e.com/p")


class EvalTests(unittest.TestCase):
    def test_labeled_cases_pass_with_the_recorded_model(self):
        data = fit_eval.load()
        model = fit_eval.Recorded(data["cases"])
        results = fit_eval.run(model, data)
        self.assertEqual(model.calls, len(data["cases"]))
        for case, result, _ in results:
            with self.subTest(case=case["id"]):
                self.assertEqual(fit_eval.mismatches(case, result), [])

    def test_prd_linkedin_case_is_unknown_or_no_fit(self):
        results = {c["id"]: r for c, r, _ in fit_eval.run(fit_eval.Recorded(fit_eval.load()["cases"]))}
        self.assertEqual(results["linkedin-free-generic"]["overall"], "unknown")
        self.assertEqual(results["linkedin-free-paid-only"]["overall"], "no_fit")
        self.assertEqual(results["linkedin-free-paid-only"]["band"], "weak")


if __name__ == "__main__":
    unittest.main()
