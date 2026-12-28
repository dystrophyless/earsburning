"""Polling eligibility and frozen feed saves for #298. All sources are local fakes."""
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from discover import reddit_collect, social_schedule, worker
from discover.access import Access
from discover.feed import Store
from discover.profile import ProfileStore
from discover.test_access_state import FakeBilling
from discover.test_reddit_chain import Source, profile_data


class PollingGateTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"EB_PAYMENTS": "1"}))
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "discover.db"
        self.now = datetime.now(timezone.utc)
        self.billing = FakeBilling()
        self.access = Access(self.path, self.billing, os.environ, clock=lambda: self.now)
        for account in ("active", "restricted"):
            store = Store(self.path, account)
            store.setup("Planner", [f"{account} planner", "shared planner"])
            store.configure("Extra", [f"{account} extra"])
            ProfileStore(self.path, account).confirm(profile_data(
                communities=[f"{account}_tools"], phrases=[f"{account} planner"],
                competitors=[f"{account} rival"],
            ))
        self.extra = [(account, "Extra") for account in ("active", "restricted")]
        self.reddit = Source("stub")
        self.scheduler = reddit_collect.Scheduler(
            self.path, transport_factory=lambda db, clock: self.reddit, clock=lambda: self.now.timestamp(),
        )

    def grant(self, account, days=1):
        self.billing.rows[account] = [{
            "id": f"sub_{account}", "product_id": "starter-id", "status": "active",
            "current_period_end": (self.now + timedelta(days=days)).isoformat(),
        }]
        return self.access.sync(account, force=True)

    def social_queries(self, platform):
        queries = []

        def search(platform, term):
            queries.append((platform, term))
            return []

        social_schedule.Scheduler(self.path, platform, extra=self.extra, search=search,
                                  clock=lambda: self.now).tick()
        return queries

    def worker_queries(self, *accounts):
        queries = []

        def source(product, terms, account):
            queries.append((account, product, terms))
            return []

        source.per_account = True
        for account in accounts:
            worker.collect(self.path, {"sources": [source]}, account, "Planner")
        return queries

    def reddit_queries(self, steps):
        self.reddit.calls.clear()
        for _ in range(steps):
            self.scheduler.step()
        return [(kind, argument) for kind, argument, _ in self.reddit.calls]

    def test_switch_off_collects_every_account(self):
        os.environ["EB_PAYMENTS"] = "0"
        self.assertEqual(self.social_queries("x"), [("x", phrase) for phrase in (
            "active planner", "shared planner", "restricted planner", "active extra", "restricted extra",
        )])
        self.assertEqual(self.social_queries("g2"), [("g2", "active rival"), ("g2", "restricted rival")])
        self.assertIn(("search", "alternative to restricted rival"), self.reddit_queries(2))
        self.assertEqual([a for a, _, _ in self.worker_queries("active", "restricted")], ["active", "restricted"])
        self.assertEqual(self.billing.reads, [])

    def test_restricted_account_is_excluded_from_every_polling_path(self):
        self.assertTrue(self.grant("active"))
        self.assertEqual([account for account, _ in self.scheduler._profiles()], ["active"])
        self.assertEqual(self.reddit_queries(2), [
            ("community", "active_tools"), ("search", "active planner"), ("search", "alternative to active rival"),
        ])
        for platform in ("x", "threads", "linkedin"):
            with self.subTest(platform=platform):
                self.assertEqual(self.social_queries(platform), [(platform, phrase) for phrase in (
                    "active planner", "shared planner", "active extra",
                )])
        self.assertEqual(self.social_queries("g2"), [("g2", "active rival")])
        self.assertEqual(self.worker_queries("restricted", "active"), [
            ("active", "Planner", ["active planner", "shared planner"]),
        ])
        self.assertEqual(self.billing.reads, ["active"])

    def test_empty_allowlist_and_reactivation_without_resaving_product(self):
        self.assertFalse(self.grant("restricted", days=-1))
        self.assertEqual(self.reddit_queries(1), [])
        self.assertEqual(self.social_queries("x"), [])
        self.assertEqual(self.social_queries("g2"), [])
        self.assertEqual(self.worker_queries("restricted"), [])

        self.assertTrue(self.grant("restricted"))
        self.assertIn(("search", "alternative to restricted rival"), self.reddit_queries(1))
        self.assertEqual(self.social_queries("g2"), [("g2", "restricted rival")])
        self.assertEqual(self.social_queries("x"), [("x", phrase) for phrase in (
            "restricted planner", "shared planner", "restricted extra",
        )])
        self.assertEqual(self.worker_queries("restricted"), [
            ("restricted", "Planner", ["restricted planner", "shared planner"]),
        ])

    def test_reddit_once_obeys_the_account_gate(self):
        with patch("sys.argv", ["reddit_collect", "once", "--db", str(self.path), "--account", "restricted"]):
            with patch.object(reddit_collect, "default_transport") as transport:
                with self.assertRaisesRegex(SystemExit, "excluded from collection"):
                    reddit_collect.main()
        transport.assert_not_called()


class FrozenSaveTests(unittest.TestCase):
    def setUp(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "discover.db"
        self.store = Store(path)
        self.store.setup("Planner", ["appointment reminders"])
        item = {"id": "hn:1", "productId": "Planner", "posted": "2026-12-19T10:00:00+00:00"}
        self.store.refresh("Planner", sources=[lambda product, terms: [item]])
        self.store.decide("Planner", "hn:1", "pass", "not_request")
        self.store.decide("Planner", "hn:1", "watch")
        self.before = self.store.feed("Planner")
        self.history = self.store.history("Planner", "hn:1")

    def test_frozen_phrase_edit_keeps_snapshot_and_decisions(self):
        self.store.setup("Planner", ["shared calendar"], reset=False)
        self.assertEqual(self.store.feed("Planner"), dict(self.before, terms=["shared calendar"]))
        self.assertEqual(self.store.history("Planner", "hn:1"), self.history)

    def test_new_product_name_keeps_the_saved_feed_visible(self):
        self.store.setup("Calendar", ["shared calendar"], reset=False)
        self.assertEqual(self.store.current(), "Calendar")
        self.assertEqual(self.store.feed("Calendar"), dict(self.before, productId="Calendar", terms=["shared calendar"]))
        self.assertEqual(self.store.history("Calendar", "hn:1"), self.history)
        self.assertEqual(self.store.feed("Planner"), self.before)

    def test_default_setup_still_resets_after_a_phrase_change(self):
        self.store.setup("Planner", ["shared calendar"])
        self.assertEqual(self.store.feed("Planner"), {
            "productId": "Planner", "terms": ["shared calendar"], "state": "pending", "checked": None,
            "last_success": None, "items": [],
        })
        self.assertEqual(self.store.history("Planner", "hn:1"), self.history)


if __name__ == "__main__":
    unittest.main()
