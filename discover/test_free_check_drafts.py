from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from discover.free_check import FreeCheckRefused
from discover.test_free_check_run import FreeCheckCase, post


class FreeCheckDraftTests(FreeCheckCase):
    def rerun(self):
        self.now += 1
        self.store.setup(self.product, ["replacement"])
        self.posts = [post("new", self.now)]
        return self.finish()["result"]["check_id"]

    def test_four_concurrent_reservations_across_instances_yield_three(self):
        check_id = self.finish()["result"]["check_id"]
        gate = Barrier(4)
        engines = [self.engine() for _ in range(4)]

        def reserve(engine):
            gate.wait(timeout=5)
            try:
                return engine.reserve_draft("alice", "hn:one").drafts_used
            except FreeCheckRefused as error:
                self.assertEqual(error.code, "draft_limit")
                return 0

        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(sorted(pool.map(reserve, engines)), [0, 1, 2, 3])
        self.assertEqual(self.checks.draft_count("alice", check_id), (3, True))

    def test_completed_draft_stays_with_original_check_after_rerun(self):
        first = self.finish()["result"]
        reservation = self.checks.reserve_draft("alice", "hn:one")
        self.assertEqual(reservation.check_id, first["check_id"])
        current = self.rerun()
        self.checks.save_draft("alice", reservation.check_id, "hn:one", "Saved on the first check", "ai")
        self.checks.save_draft("alice", current, "hn:new", "A manual reply", "own")
        fresh = self.engine()
        self.assertEqual(fresh.draft_count("alice", reservation.check_id), (1, False))
        self.assertEqual(fresh.draft_count("alice", current), (0, True))
        drafts = fresh.drafts("alice")
        self.assertEqual([(d["check_id"], d["item"], d["kind"]) for d in drafts],
                         [(current, "hn:new", "own"), (first["check_id"], "hn:one", "ai")])
        self.assertEqual(drafts[1]["text"], "Saved on the first check")
        self.assertEqual(drafts[1]["post"]["match"]["percentage"], 70)
        self.assertEqual(fresh.summary("alice", None)["saved_drafts"], 2)
        with self.assertRaises(KeyError):
            fresh.reserve_draft("alice", "hn:one")

    def test_model_failure_refunds_original_check_after_rerun(self):
        self.finish()
        reservation = self.checks.reserve_draft("alice", "hn:one")
        current = self.rerun()
        for _ in range(2):
            self.checks.release_draft("alice", reservation.check_id)
        self.assertEqual(self.checks.draft_count("alice", reservation.check_id), (0, False))
        self.assertEqual(self.checks.draft_count("alice", current), (0, True))
        self.assertEqual(self.checks.drafts("alice"), [])

    def test_account_isolation_and_draft_validation(self):
        check_id = self.finish()["result"]["check_id"]
        self.checks.reserve_draft("alice", "hn:one")
        self.checks.save_draft("alice", check_id, "hn:one", "private", "ai")
        for action, args in [
            (self.checks.reserve_draft, ("hn:one",)),
            (self.checks.release_draft, (check_id,)),
            (self.checks.save_draft, (check_id, "hn:one", "foreign", "own")),
            (self.checks.draft_count, (check_id,)),
        ]:
            with self.subTest(action=action.__name__), self.assertRaises(KeyError):
                action("bob", *args)
        with self.assertRaises(KeyError):
            self.checks.save_draft("alice", check_id, "missing", "new", "own")
        with self.assertRaises(ValueError):
            self.checks.save_draft("alice", check_id, "hn:one", "x" * 10_001, "own")
        self.assertEqual(self.checks.draft_count("alice", check_id), (1, True))
        self.assertEqual(self.checks.drafts("alice")[0]["text"], "private")
        self.assertEqual(self.checks.drafts("bob"), [])
        self.assertIsNone(self.checks.view("bob"))
