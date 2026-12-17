import unittest
from pathlib import Path

from discover import reddit, reddit_html

FIXTURES = Path(__file__).parent / "fixtures"


def page(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


THREAD = [page(f"reddit_thread_{n}.html") for n in (1, 2, 3)]


class ListingTests(unittest.TestCase):
    def test_feed_skips_removed_and_duplicates(self):
        items = reddit_html.parse_listing(page("reddit_listing.html"))
        self.assertEqual([i["id"] for i in items],
                         ["reddit:1aa001", "reddit:1aa002", "reddit:1aa004", "reddit:1aa005"])
        first = items[0]
        self.assertEqual(first, dict(
            id="reddit:1aa001", title="Looking for a scheduling tool for my salon", platform="reddit",
            community="r/smallbusiness",
            url="https://www.reddit.com/r/smallbusiness/comments/1aa001/looking_for_a_scheduling_tool/",
            posted="2026-12-15T10:00:00+00:00",
            excerpt="Calendly is too pricey, asked [user] already. Any & all ideas welcome."))
        self.assertEqual(items[2]["url"],
                         "https://www.reddit.com/r/Entrepreneur/comments/1aa004/booking_software/")
        self.assertNotIn("alice", repr(items))

    def test_search_page(self):
        items = reddit_html.parse_listing(page("reddit_search.html"))
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["title"], "Need a scheduling tool for two staff")
        self.assertEqual(items[0]["community"], "r/smallbusiness")
        self.assertEqual(items[0]["posted"], "2026-12-16T12:00:00+00:00")

    def test_invalid_markup_is_skipped(self):
        html = ('<shreddit-post id="t3_BAD!" permalink="/r/a/comments/x/" post-title="x" '
                'subreddit-prefixed-name="r/a" created-timestamp="2026-01-01T00:00:00Z"></shreddit-post>'
                '<shreddit-post id="t3_ok1" permalink="https://evil.example/" post-title="x" '
                'subreddit-prefixed-name="r/a" created-timestamp="2026-01-01T00:00:00Z"></shreddit-post>')
        self.assertEqual(reddit_html.parse_listing(html), [])


class ThreadTests(unittest.TestCase):
    def test_tree_across_chunks_with_children_first(self):
        comments = reddit_html.parse_thread(THREAD)
        self.assertEqual([(c["id"], c["parent"], c["depth"]) for c in comments], [
            ("reddit:c00001", None, 0),
            ("reddit:c00002", "reddit:c00001", 1),
            ("reddit:c00003", "reddit:c00002", 2),
            ("reddit:c00004", "reddit:c00001", 1),
            ("reddit:c00005", None, 0),
        ])
        self.assertEqual(comments[0]["posted"], "2026-12-15T11:00:00+00:00")

    def test_order_of_chunks_does_not_change_tree(self):
        shape = [(c["id"], c["parent"], c["depth"]) for c in reddit_html.parse_thread(THREAD)]
        reversed_shape = [(c["id"], c["parent"], c["depth"])
                          for c in reddit_html.parse_thread(list(reversed(THREAD)))]
        self.assertEqual(shape, reversed_shape)

    def test_edited_and_deleted_text(self):
        comments = {c["id"]: c for c in reddit_html.parse_thread(THREAD)}
        self.assertEqual(comments["reddit:c00004"]["text"], "Edited: use a shared calendar.")
        self.assertIsNone(comments["reddit:c00002"]["text"])
        self.assertEqual(comments["reddit:c00003"]["text"], "Grandchild reply, thanks [user].")
        self.assertNotIn("frank", repr(comments))


class HtmlSourceTests(unittest.TestCase):
    def test_provider_pages_become_feed_items(self):
        calls = []

        def provider(phrases):
            calls.append(phrases)
            return [page("reddit_listing.html"), page("reddit_search.html")]

        items = reddit.html_source(provider)("demo", ["scheduling tool", "Calendly"])
        self.assertEqual(calls, [["scheduling tool", "Calendly"]])
        self.assertEqual([i["id"] for i in items], ["reddit:1bb001", "reddit:1aa002", "reddit:1aa001",
                                                    "reddit:1aa004"])
        first = {i["id"]: i for i in items}["reddit:1aa001"]
        self.assertEqual(first["productId"], "demo")
        self.assertEqual(first["matched_terms"], ["scheduling tool", "Calendly"])
        self.assertEqual(first["posted"], "2026-12-15T10:00:00+00:00")


if __name__ == "__main__":
    unittest.main()
