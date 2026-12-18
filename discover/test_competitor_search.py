import json
import unittest

from discover import profile
from discover.model import DEFAULT_URL, Model, normalize_competitors, normalize_domain
from discover.test_profile import DRAFT


def _search_reply(competitors, *, citations=(), finish="stop", tool_calls=None):
    message = {
        "role": "assistant",
        "content": competitors if isinstance(competitors, str) else json.dumps({"competitors": competitors}),
    }
    if citations is not None:
        message["annotations"] = [
            {"type": "url_citation", "url_citation": {"url": url, "title": "Site"}} for url in citations
        ]
    if tool_calls is not None:
        message["tool_calls"] = tool_calls
    return {"choices": [{"message": message, "finish_reason": finish}]}


class CompetitorSearchTests(unittest.TestCase):
    def test_model_uses_single_post_transport_for_complete_and_web_search(self):
        calls = []

        def post(url, headers, body, timeout):
            calls.append((url, headers, body, timeout))
            if "tools" in body:
                return _search_reply(
                    [{"name": "Buffer", "url": "https://buffer.com"}],
                    citations=["https://buffer.com/pricing"],
                )
            return {"choices": [{"message": {"role": "assistant", "content": json.dumps({
                **DRAFT, "product": "Planner", "description": "Schedules posts.",
            })}, "finish_reason": "stop"}]}

        model = Model("m1", "secret-key", post=post, timeout=120)
        result = profile.start(None, {"url": "https://planner.example"}, model, lambda u: "Planner page")

        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0][0], DEFAULT_URL)
        self.assertEqual(calls[1][0], DEFAULT_URL)
        self.assertNotIn("tools", calls[0][2])
        self.assertEqual(calls[1][2]["tools"][0]["type"], "openrouter:web_search")
        self.assertEqual(calls[1][2]["tools"][0]["parameters"]["max_results"], 15)
        self.assertLessEqual(calls[1][3], 30)
        self.assertEqual(calls[1][1]["Authorization"], "Bearer secret-key")
        self.assertEqual(result["draft_status"], "ready")
        self.assertEqual(result["competitor_search"], {
            "status": "found",
            "items": [{"name": "Buffer", "url": "https://buffer.com"}],
        })

    def test_normalize_domain_and_own_domain_exclusion(self):
        self.assertEqual(normalize_domain("https://WWW.Example.COM./pricing?x=1"), "example.com")
        self.assertEqual(normalize_domain("www.Example.com."), "example.com")

        items = [
            {"name": "Self1", "url": "https://WWW.Example.COM/about"},
            {"name": "Self2", "url": "http://example.com./"},
            {"name": "Competitor", "url": "https://competitor.example/home"},
        ]
        cleaned = normalize_competitors(items, exclude_hosts=["WWW.EXAMPLE.COM."])
        self.assertEqual(cleaned, [{"name": "Competitor", "url": "https://competitor.example/home"}])

    def test_name_normalization_dedup_and_15_item_limit(self):
        long_name = "  " + ("A" * 90) + "  "
        raw = [
            {"name": "   ", "url": "https://blank.example"},
            {"name": long_name, "url": "https://long.example"},
            {"name": "  Alpha   Tool ", "url": "https://www.alpha.example/one"},
            {"name": "ALPHA TOOL", "url": "https://alpha-clone.example"},
            {"name": "Alpha Other", "url": "https://alpha.example/two"},
        ] + [{"name": f"Comp {i}", "url": f"https://comp{i}.example"} for i in range(20)]

        cleaned = normalize_competitors(raw)
        self.assertEqual(len(cleaned), 15)
        self.assertEqual(len(cleaned[0]["name"]), 80)
        self.assertEqual(cleaned[0]["name"], "A" * 80)
        self.assertEqual(cleaned[1], {"name": "Alpha Tool", "url": "https://www.alpha.example/one"})
        self.assertEqual(cleaned[2], {"name": "Comp 0", "url": "https://comp0.example"})

    def test_found_empty_and_failed_states(self):
        # Found: cited and public.
        m_found = Model(
            "m1",
            "k",
            post=lambda *a: _search_reply(
                [
                    {"name": "Buffer", "url": "https://buffer.com"},
                    {"name": "Hallucinated", "url": "https://not-cited.example"},
                    {"name": "Local", "url": "http://127.0.0.1/admin"},
                    {"name": "BadScheme", "url": "javascript:alert(1)"},
                    {"name": "Own", "url": "https://www.planner.example/"},
                ],
                citations=["https://buffer.com/features", "https://www.planner.example/"],
            ),
        )
        self.assertEqual(
            m_found.search_competitors("Planner", "Schedules posts", exclude_hosts=["planner.example"]),
            {"status": "found", "items": [{"name": "Buffer", "url": "https://buffer.com"}]},
        )

        # Empty: tool ran (citations present), but no valid competitors left.
        m_empty = Model(
            "m1",
            "k",
            post=lambda *a: _search_reply([], citations=["https://planner.example"]),
        )
        self.assertEqual(
            m_empty.search_competitors("Planner", "Schedules posts", exclude_hosts=["planner.example"]),
            {"status": "empty", "items": []},
        )

        # Empty via tool_calls evidence when 0 citations and empty list.
        m_empty_tc = Model(
            "m1",
            "k",
            post=lambda *a: _search_reply([], citations=None, tool_calls=[{"id": "1"}]),
        )
        self.assertEqual(
            m_empty_tc.search_competitors("Planner", "Schedules posts"),
            {"status": "empty", "items": []},
        )

        # Failed: timeout / transport error.
        m_timeout = Model("m1", "k", post=lambda *a: (_ for _ in ()).throw(TimeoutError("timed out")))
        self.assertEqual(m_timeout.search_competitors("P", "D"), {"status": "failed", "items": []})

        # Failed: no tool call evidence at all (even if model returned JSON competitors).
        m_no_evidence = Model(
            "m1",
            "k",
            post=lambda *a: _search_reply([{"name": "Buffer", "url": "https://buffer.com"}], citations=None),
        )
        self.assertEqual(m_no_evidence.search_competitors("P", "D"), {"status": "failed", "items": []})

        # Failed: invalid JSON or wrong competitors type.
        for bad_content in ("not json", json.dumps({"competitors": "nope"}), "[]"):
            m_bad = Model("m1", "k", post=lambda *a, c=bad_content: _search_reply(c, citations=["https://a.example"]))
            self.assertEqual(m_bad.search_competitors("P", "D"), {"status": "failed", "items": []})

        # Failed: cut off by token limit.
        m_len = Model("m1", "k", post=lambda *a: _search_reply('{"competitors":', citations=["https://a.example"],
                                                              finish="length"))
        self.assertEqual(m_len.search_competitors("P", "D"), {"status": "failed", "items": []})


if __name__ == "__main__":
    unittest.main()
