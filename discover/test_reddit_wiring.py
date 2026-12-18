import unittest

from discover import __main__ as app, reddit_collect


class WiringTests(unittest.TestCase):
    def test_tagged_forwards_the_account_to_per_account_sources(self):
        calls = []

        class Source:
            per_account = True

            def __call__(self, product, terms, account):
                calls.append((product, terms, account))
                return []

        wrapped = app.tagged(Source(), "reddit")
        self.assertTrue(wrapped.per_account)
        self.assertEqual(wrapped.prefix, "reddit")
        wrapped("p", ["t"], account="ann")
        self.assertEqual(calls, [("p", ["t"], "ann")])

    def test_plain_sources_keep_the_two_argument_call(self):
        wrapped = app.tagged(lambda product, terms: [product], "hn")
        self.assertFalse(getattr(wrapped, "per_account", False))
        self.assertEqual(wrapped("p", []), ["p"])

    def test_collection_sources_build_reddit_for_the_given_database(self):
        [source] = app.collection_sources(["reddit"], "postgresql://db/discover", {})
        self.assertTrue(source.per_account)
        self.assertEqual(source.prefix, "reddit")
        self.assertIsInstance(reddit_collect.FeedSource("x"), reddit_collect.FeedSource)


if __name__ == "__main__":
    unittest.main()
