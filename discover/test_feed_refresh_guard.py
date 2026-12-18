import tempfile
import threading
import unittest
from pathlib import Path

from discover import feed


def item(n):
    return {"id": f"x:{n}", "posted": "2026-01-01T00:00:00Z", "title": n}


class RefreshGuardTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = str(Path(tmp.name) / "d.db")

    def store(self, account="ann", products=("p", "q")):
        store = feed.Store(self.path, account=account)
        for product in products:
            store.configure(product, ["crm"])
        return store

    def test_per_account_hook_and_plain_lambda(self):
        seen = []

        def hooked(product, terms, account=None):
            seen.append(account)
            return []
        hooked.per_account = True
        s = self.store()
        s.refresh("p", sources=[hooked, lambda p, t: []])
        self.assertEqual(seen, ["ann"])

    def test_overlap_ordered(self):
        s = self.store()
        order, release, started = [], threading.Event(), threading.Event()

        def one(p, t):
            order.append("read1")
            started.set()
            release.wait(5)
            return [item("v1")]

        def two(p, t):
            order.append("read2")
            return [item("v2")]
        t1 = threading.Thread(target=s.refresh, args=("p",), kwargs={"sources": [one]})
        t1.start()
        self.assertTrue(started.wait(5))
        t2 = threading.Thread(target=s.refresh, args=("p",), kwargs={"sources": [two]})
        t2.start()
        t2.join(0.3)
        self.assertEqual(order, ["read1"])
        release.set()
        t1.join(5)
        t2.join(5)
        self.assertEqual(order, ["read1", "read2"])
        self.assertEqual([i["title"] for i in s.feed("p")["items"]], ["v2"])

    def test_different_keys_do_not_block(self):
        release, started = threading.Event(), threading.Event()

        def block(p, t):
            started.set()
            release.wait(5)
            return []
        t1 = threading.Thread(target=self.store().refresh, args=("p",), kwargs={"sources": [block]})
        t1.start()
        self.assertTrue(started.wait(5))
        done = []
        for account, product in (("ann", "q"), ("bob", "p")):
            t = threading.Thread(target=lambda a=account, pr=product: (
                self.store(a).refresh(pr, sources=[lambda p, t: []]), done.append(a)))
            t.start()
            t.join(3)
        self.assertEqual(len(done), 2)
        release.set()
        t1.join(5)


if __name__ == "__main__":
    unittest.main()
