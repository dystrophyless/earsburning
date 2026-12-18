import io
import json
import unittest

from discover import fit, fit_eval, scoring
from discover.fit_contract import FitCheckError, HardRuleFinding, Requirement, validate_response
from discover.fit_openrouter import OpenRouterClient


def requirement(name="scheduling", **fields):
    return {
        "name": name, "kind": "capability", "must": True, "post_quote": name,
        "verdict": "supported", "fact_quote": name, **fields,
    }


def evaluate(item, entries, facts=(), finding=None):
    def check(title, excerpt, snapshot):
        return validate_response({"requirements": entries})

    return fit.evaluate(item, facts, check, finding)


class FitContractTests(unittest.TestCase):
    def test_schema_allows_blank_quotes_and_evaluation_drops_them_individually(self):
        entries = [
            requirement(),
            requirement("blank", post_quote=""),
            requirement("whitespace", post_quote=" \n\t"),
        ]
        result = evaluate({"title": "Need scheduling"}, entries, ("Capability: scheduling",))
        self.assertEqual(result, {
            "state": "checked", "percentage": 100, "band": "strong", "confirmed": 1, "total": 1,
            "reason": "All requirements are confirmed by your product facts.",
        })

    def test_bad_structure_invalidates_the_entire_response(self):
        good = requirement()
        invalid = [None, [], {}, {"requirements": {}}, {"requirements": [], "extra": True}, {"requirements": [None]}]
        invalid.extend({"requirements": [good, {k: v for k, v in good.items() if k != key}]} for key in good)
        invalid.extend({"requirements": [good, {**good, key: value}]} for key, value in {
            "name": "", "kind": "appearance", "must": 1, "post_quote": None, "verdict": "maybe",
            "fact_quote": False, "extra": "sensitive provider text",
        }.items())
        for payload in invalid:
            with self.subTest(payload=payload):
                with self.assertRaisesRegex(FitCheckError, "^invalid_schema$"):
                    validate_response(payload)

    def test_wire_contract_supports_all_kinds_and_nullable_fact(self):
        kinds = ["capability", "price", "platform", "limit", "other"]
        entries = [requirement(kind=kind, verdict="unknown", fact_quote=None) for kind in kinds]
        result = validate_response({"requirements": entries})
        self.assertEqual(result, [Requirement(**entry) for entry in entries])
        self.assertEqual(validate_response({"requirements": []}), [])


class FitEvidenceTests(unittest.TestCase):
    def test_preparation_sends_only_public_fields_and_confirmed_fact_content(self):
        profile = {
            "account": "account-sentinel", "product": "product-key-sentinel", "url": "https://provenance.test",
            "description": "Schedule posts", "confirmed": "timestamp-sentinel", "draft": "draft-sentinel",
            "plans": [{"text": "Plus", "price": "$25/month", "source": "origin-secret", "dated": "date-secret"}],
            "limits": [{"text": "No video", "source": "founder", "dated": "date-secret"}],
        }
        item = {
            "title": "Need a tool like https://tools.test/path?title_secret=1#plans",
            "excerpt": "Looked at https://sample.test/info?private=123 and www.second.test/?other=4.",
            "author": "author-sentinel", "url": "https://post.test/details?key=excluded",
        }
        seen = []

        def check(title, excerpt, facts):
            seen.append((title, excerpt, facts))
            return []

        facts = fit.confirmed_facts(profile)
        self.assertEqual(fit.evaluate(item, facts, check), fit.unscored("no_requirements"))
        self.assertEqual(seen, [(
            "Need a tool like https://tools.test/path",
            "Looked at https://sample.test/info and www.second.test/",
            ("Product description: Schedule posts", "Limit: No video", "Plan: Plus: $25/month"),
        )])
        self.assertEqual(fit.confirmed_facts(None), ())

    def test_queries_are_absent_from_serialized_openrouter_input(self):
        item = {
            "title": "Need scheduling like example.org/path?token=PRIVATE",
            "excerpt": "See https://example.org/p?q=O'Reilly&token=PRIVATE#plans under $10",
        }
        profile = {
            "description": "See example.org/help?token=PRIVATE and https://example.org/p?q=O'Reilly&token=PRIVATE",
            "capabilities": [{"text": "scheduling"}],
            "plans": [{"text": "Starter", "price": "$25/month"}],
        }
        model = {"requirements": [
            requirement(),
            requirement("budget", kind="price", post_quote="under $10", fact_quote="$25/month"),
        ]}
        captured = []

        def transport(request, *, timeout):
            body = json.loads(request.data)
            captured.append(json.loads(body["messages"][1]["content"]))
            response = {"choices": [{"message": {"content": json.dumps(model)}}]}
            return io.BytesIO(json.dumps(response).encode())

        client = OpenRouterClient("test-key", opener=transport, log=lambda event: None)
        quote = "under $10"
        start = scoring.post_text(item).index(quote)
        reason = "The post's budget is below the cheapest plan ($25/month)."
        finding = HardRuleFinding("price", start, start + len(quote), quote, "$25/month", reason)
        result = fit.evaluate(item, fit.confirmed_facts(profile), client, finding)

        self.assertEqual(captured, [{
            "title": "Need scheduling like example.org/path",
            "excerpt": "See https://example.org/p under $10",
            "facts": [
                "Product description: See example.org/help and https://example.org/p",
                "Capability: scheduling",
                "Plan: Starter: $25/month",
            ],
        }])
        self.assertEqual((result["percentage"], result["confirmed"], result["total"], result["reason"]),
                         (49, 1, 2, reason))

    def test_serialized_queries_across_url_and_markup_forms(self):
        cases = [
            ("empty brackets in query key", "https://example.org/?filters[]=x&token=PRIVATE",
             "https://example.org/"),
            ("apostrophe in query-only destination", "[demo](?q=O'Reilly&token=PRIVATE)", "[demo]("),
            ("closing parenthesis in query value", "https://example.org/?q=ok)&token=PRIVATE",
             "https://example.org/"),
            ("indexed brackets in query key", "https://example.org/?tag[0]=PRIVATE", "https://example.org/"),
            ("Markdown label containing whitespace and a hash",
             "[issue #42](https://example.org/?token=PRIVATE)", "[issue #42](https://example.org/"),
            ("query-only Markdown destination", "[demo](?token=PRIVATE)", "[demo]("),
            ("nested Markdown", "[a [b] #3](https://x.org/?t=1)", "[a [b] #3](https://x.org/"),
            ("ordinary question followed by whitespace", "Why? Because", "Why? Because"),
            ("question at end", "really?", "really?"),
            ("question after URL", "https://x.org/? Why?", "https://x.org/? Why?"),
            ("inside a word", "a?b=c", "a"),
            ("URL in prose parentheses", "(see https://x.org/p?q=1)", "(see https://x.org/p"),
            ("URL in angle brackets", "<https://x.org/?a=1>", "<https://x.org/"),
            ("URL in double quotes", '"https://x.org/?a=1"', '"https://x.org/'),
            ("URL in single quotes", "'https://x.org/?a=1'", "'https://x.org/"),
            ("right bracket", "[see https://x.org/?a=1]", "[see https://x.org/"),
            ("code span", "\x60https://x.org/?a=1\x60", "\x60https://x.org/"),
            ("bare domain", "example.org/path?token=PRIVATE", "example.org/path"),
            ("apostrophe in a URL query", "https://example.org/p?q=O'Reilly&token=PRIVATE", "https://example.org/p"),
            ("scheme-relative IP", "//192.0.2.1/path?token=PRIVATE", "//192.0.2.1/path"),
            ("punycode TLD", "example.xn--p1ai/path?token=PRIVATE", "example.xn--p1ai/path"),
            ("adjacent Markdown links",
             "[docs](https://example.org/#plans)[demo](https://example.net/?token=PRIVATE)",
             "[docs](https://example.org/#plans)[demo](https://example.net/"),
            ("adjacent Markdown links inside prose parentheses",
             "([docs](https://example.org/#plans)[demo](https://example.net/?token=PRIVATE))",
             "([docs](https://example.org/#plans)[demo](https://example.net/"),
            ("query before another Markdown link",
             "[one](https://example.org/?token=PRIVATE#plans)[two](https://example.net/?key=PRIVATE)",
             "[one](https://example.org/"),
            ("question in Markdown label", "[What?](https://example.org/?token=PRIVATE)",
             "[What"),
            ("uppercase scheme", "HTTPS://example.org/path?token=PRIVATE", "HTTPS://example.org/path"),
            ("port", "example.org:8443/path?token=PRIVATE", "example.org:8443/path"),
            ("userinfo", "https://sample-user@example.org/path?token=PRIVATE", "https://sample-user@example.org/path"),
            ("IPv6 literal", "//[2001:db8::1]:8443/path?token=PRIVATE", "//[2001:db8::1]:8443/path"),
            ("bare IPv6 literal", "[2001:db8::1]?token=PRIVATE", "[2001:db8::1]"),
            ("www", "www.example.org/path?token=PRIVATE", "www.example.org/path"),
            ("parentheses", "(https://example.org/path?q=(one)&token=PRIVATE).", "(https://example.org/path"),
            ("angle brackets", "<https://example.org/path?token=PRIVATE>", "<https://example.org/path"),
            ("trailing punctuation", "https://example.org/path?token=PRIVATE,", "https://example.org/path"),
            ("multiple tokens", "https://example.org/?token=PRIVATE //192.0.2.1/?token=PRIVATE",
             "https://example.org/ //192.0.2.1/"),
            ("flag without assignment", "https://example.org/?PRIVATE#plans", "https://example.org/"),
            ("relative assignment", "preview?flag&token=PRIVATE", "preview"),
            ("fragment and prose", "Can it work? See https://example.org/#plans?view=all",
             "Can it work? See https://example.org/#plans"),
        ]
        for whitespace in (" ", "\t", "\n", "\r\n", "\u00a0", "\u2003"):
            suffix = ")][<>\x22'\x60!?&token=PRIVATE"
            cases.append((f"punctuation before {whitespace!r}", f"a?{suffix}{whitespace}b?{whitespace}c?",
                          f"a{whitespace}b?{whitespace}c?"))
        model = {"requirements": [
            requirement(),
            requirement("budget", kind="price", post_quote="under $10", fact_quote="$25/month"),
        ]}
        response = json.dumps({"choices": [{"message": {"content": json.dumps(model)}}]}).encode()
        captured = []

        def transport(request, *, timeout):
            body = json.loads(request.data)
            captured.append(json.loads(body["messages"][1]["content"]))
            return io.BytesIO(response)

        client = OpenRouterClient("test-key", opener=transport, log=lambda event: None)
        reason = "The post's budget is below the cheapest plan ($25/month)."
        for label, raw, cleaned in cases:
            with self.subTest(form=label):
                item = {"title": f"Need scheduling {raw}", "excerpt": f"See {raw} under $10. Also see {raw}"}
                profile = {"description": raw, "capabilities": [{"text": "scheduling"}],
                           "plans": [{"text": "Starter", "price": "$25/month"}]}
                start = scoring.post_text(item).rindex("under $10")
                finding = HardRuleFinding("price", start, start + len("under $10"), "under $10", "$25/month", reason)
                result = fit.evaluate(item, fit.confirmed_facts(profile), client, finding)

                sent = captured.pop()
                for field in (sent["title"], sent["excerpt"], *sent["facts"]):
                    self.assertFalse(any(left == "?" and not right.isspace() for left, right in zip(field, field[1:])))
                self.assertEqual(sent, {
                    "title": f"Need scheduling {cleaned}", "excerpt": f"See {cleaned} under $10. Also see {cleaned}",
                    "facts": [f"Product description: {cleaned}", "Capability: scheduling", "Plan: Starter: $25/month"],
                })
                self.assertEqual((result["percentage"], result["confirmed"], result["total"], result["reason"]),
                                 (49, 1, 2, reason))

    def test_requires_literal_post_span_in_one_prepared_field(self):
        result = evaluate({"title": "Need scheduling", "excerpt": "for LinkedIn"}, [
            requirement("scheduling"),
            requirement("cross-field", post_quote="scheduling\n\nfor LinkedIn"),
            requirement("case-folded", post_quote="linkedin"),
            requirement("paraphrase", post_quote="LinkedIn scheduling"),
        ], ("Capability: scheduling",))
        self.assertEqual((result["state"], result["confirmed"], result["total"]), ("checked", 1, 1))
        self.assertEqual(evaluate({"title": "Read https://test.example/?private=scheduling"},
                                  [requirement()]), fit.unscored("no_requirements"))

    def test_decisive_verdict_requires_a_nonblank_span_in_one_current_fact(self):
        item = {"title": "Need scheduling"}
        facts = ("Capability: scheduling", "Limit: LinkedIn on paid plans")
        for verdict in ("supported", "unsupported"):
            for evidence in (None, "", " \n", "Scheduling", "Free LinkedIn", "scheduling Limit: LinkedIn"):
                with self.subTest(verdict=verdict, evidence=evidence):
                    result = evaluate(item, [requirement(verdict=verdict, fact_quote=evidence)], facts)
                    self.assertEqual((result["confirmed"], result["total"]), (0, 1))
                    self.assertEqual(result["reason"], "No saved fact confirms scheduling.")

    def test_valid_empty_or_dropped_quotes_distinguish_failure(self):
        item = {"title": "Need scheduling"}
        no_requirements = fit.unscored("no_requirements")
        self.assertEqual(evaluate(item, []), no_requirements)
        self.assertEqual(evaluate(item, [requirement("LinkedIn")]), no_requirements)
        result = evaluate(item, [requirement(post_quote=42)])
        self.assertEqual(result, {
            "state": "not_checked", "percentage": None, "band": None, "confirmed": None,
            "total": None, "reason": "Not checked against your product facts yet.",
        })


class FitSummaryTests(unittest.TestCase):
    def test_rounding_and_band_boundaries(self):
        for confirmed, total, percentage, band in [
            (0, 1, 0, "weak"), (1, 8, 13, "weak"), (2, 3, 67, "moderate"),
            (49, 100, 49, "weak"), (1, 2, 50, "moderate"), (69, 100, 69, "moderate"),
            (7, 10, 70, "good"), (4, 5, 80, "good"), (81, 100, 81, "strong"), (1, 1, 100, "strong"),
        ]:
            with self.subTest(confirmed=confirmed, total=total):
                entries = [requirement()] * confirmed + [requirement(verdict="unknown")] * (total - confirmed)
                result = evaluate({"title": "Need scheduling"}, entries, ("Capability: scheduling",))
                self.assertEqual((result["percentage"], result["band"]), (percentage, band))
                self.assertEqual((result["confirmed"], result["total"]), (confirmed, total))

    def test_cap_and_main_reason_priority(self):
        item = {"title": "need one, two, three, four, five"}
        facts = ("paid one", "paid two", "paid three")
        unknown = requirement("one", verdict="unknown", fact_quote=None)
        optional = requirement("two", verdict="unsupported", must=False, fact_quote="paid two")
        mandatory = requirement("three", verdict="unsupported", fact_quote="paid three")
        later = requirement("four", verdict="unsupported", fact_quote="paid one")
        for entries, reason in [
            ([unknown], "No saved fact confirms one."),
            ([unknown, optional], "Asks for two, but your product facts contradict it (paid two)."),
            ([unknown, optional, mandatory, later],
             "Asks for three, but your product facts contradict it (paid three)."),
        ]:
            with self.subTest(entries=entries):
                self.assertEqual(evaluate(item, entries, facts)["reason"], reason)

        supported = [requirement(n) for n in ("one", "two", "three", "four")]
        mismatch = requirement("five", verdict="unsupported", fact_quote="paid one")
        supported_facts = (*facts, "one", "two", "three", "four")
        for must, percentage, band in [(False, 80, "good"), (True, 49, "weak")]:
            with self.subTest(must=must):
                result = evaluate(item, [*supported, {**mismatch, "must": must}], supported_facts)
                self.assertEqual((result["percentage"], result["band"], result["confirmed"], result["total"]),
                                 (percentage, band, 4, 5))
        result = evaluate(item, [*supported, *supported, mismatch], supported_facts)
        self.assertEqual(result["percentage"], 49)


class FitHardRuleTests(unittest.TestCase):
    def assert_capped(self, result, finding, confirmed=4, total=5):
        self.assertEqual(result, {
            "state": "checked", "percentage": 49, "band": "weak", "confirmed": confirmed,
            "total": total, "reason": finding.reason,
        })

    def finding(self, item, quote, kind):
        text = scoring.post_text(item)
        start = text.index(quote)
        if kind == "price":
            return HardRuleFinding(kind, start, start + len(quote), quote, "$25/month",
                                   "The post's budget is below the cheapest plan ($25/month).")
        return HardRuleFinding(kind, start, start + len(quote), quote, "No video editing",
                               "The post needs video editing, which the product is not or cannot do.")

    def test_rules_replace_conflicts_and_duplicates_without_dropping_distinct_constraints(self):
        item = {"title": "Need video editing and scheduling under $10", "excerpt": "Also needs captions and exports."}
        for kind, trigger, aliases, distinct, other in [
            ("price", "under $10", ("price", "price"), "Also needs captions", "price"),
            ("limit", "video editing", ("capability", "limit"), "Also needs captions", "limit"),
        ]:
            with self.subTest(kind=kind):
                finding = self.finding(item, trigger, kind)
                supported = [
                    requirement("scheduling"), requirement("exports"), requirement("captions"),
                    requirement("separate", kind=other, post_quote=distinct, fact_quote="captions"),
                ]
                facts = ("scheduling", "captions", "exports", finding.fact_quote)
                duplicate = [requirement("conflicting", kind=alias, post_quote=trigger, fact_quote=finding.fact_quote)
                             for alias in aliases]
                self.assert_capped(evaluate(item, supported, facts, finding), finding)
                self.assert_capped(evaluate(item, [*duplicate, *supported], facts, finding), finding)

    def test_replacement_keeps_order_and_requires_containment(self):
        item = {"title": "Need video editing under $10 plus captions"}
        finding = self.finding(item, "under $10", "price")
        unrelated = requirement("captions", verdict="unsupported", fact_quote="No captions")
        narrow = requirement("$10", kind="price", fact_quote="$25/month")
        covering = requirement("editing under $10 plus", kind="price", fact_quote="$25/month")
        partial_overlap = requirement("under", kind="price", post_quote="editing under", verdict="unknown")
        facts = ("No captions", "$25/month")
        resolved = evaluate(item, [narrow, unrelated, covering, partial_overlap], facts, finding)
        self.assertEqual((resolved["total"], resolved["reason"]), (3, finding.reason))
        resolved = evaluate(item, [unrelated, narrow, covering, partial_overlap], facts, finding)
        self.assertEqual((resolved["total"], resolved["reason"]),
                         (3, "Asks for captions, but your product facts contradict it (No captions)."))

    def test_joined_span_deduplication_across_query_removal_and_field_join(self):
        supported = [requirement(name) for name in ("scheduling", "drafts", "exports", "approvals")]
        facts = ("scheduling", "drafts", "exports", "approvals", "$25/month")
        for title, excerpt, trigger, model_quote in [
            ("   Need scheduling and drafts, budget", "$10 for exports and approvals.",
             "budget\n\n$10", "$10"),
            ("Need scheduling and drafts https://test.example/?price=under$10", "Need exports and approvals.",
             "under$10", "under$10"),
            ("Need scheduling and drafts https://test.example/?ref=discard under $10", "Need exports and approvals.",
             "under $10", "under $10"),
        ]:
            with self.subTest(trigger=trigger):
                item = {"title": title, "excerpt": excerpt}
                finding = self.finding(item, trigger, "price")
                model = requirement("budget", kind="price", post_quote=model_quote, fact_quote="$25/month")
                joined = requirement("cross-field", kind="price", post_quote="budget\n\n$10", fact_quote="$25/month")
                self.assert_capped(evaluate(item, [*supported, model, joined], facts, finding), finding)

    def test_mapping_respects_scoring_truncation_and_ignores_unrelated_occurrence(self):
        title = "Need scheduling under $10"
        excerpt = "x" * scoring.POST_CHARS + " $25 extra"
        item = {"title": title, "excerpt": excerpt}
        finding = self.finding(item, "under $10", "price")
        other = requirement("extra budget", kind="price", post_quote="$25 extra", fact_quote="$25/month")
        result = evaluate(item, [other], ("$25/month",), finding)
        self.assert_capped(result, finding, confirmed=1, total=2)

    def test_trusted_finding_survives_valid_empty_but_not_a_failed_check(self):
        item = {"title": "Need scheduling under $10"}
        finding = self.finding(item, "under $10", "price")
        empty = evaluate(item, [], ("$25/month",), finding)
        self.assertEqual((empty["state"], empty["confirmed"], empty["total"], empty["reason"]),
                         ("checked", 0, 1, finding.reason))
        self.assertEqual(evaluate(item, [requirement(post_quote=0)], finding=finding), fit.unscored("not_checked"))


class LabeledEvalTests(unittest.TestCase):
    def test_labeled_model_responses(self):
        data = fit_eval.load()
        check = fit_eval.Recorded(data)
        for case, result in fit_eval.run(check, data):
            with self.subTest(case=case["id"]):
                self.assertEqual(fit_eval.mismatches(case, result), [])
        self.assertEqual(check.calls, len(data["cases"]))


if __name__ == "__main__":
    unittest.main()
