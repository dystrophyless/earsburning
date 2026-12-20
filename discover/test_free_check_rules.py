from unittest.mock import Mock

from discover.free_check import STALE_AFTER, FreeCheckRefused, digest, snapshot
from discover.test_free_check_run import FreeCheckCase, post


class FreeCheckRulesTests(FreeCheckCase):
    def assert_refused(self, code, profile=None, checks=None):
        with self.assertRaises(FreeCheckRefused) as error:
            (checks or self.checks).start("alice", self.store, self.profile if profile is None else profile)
        self.assertEqual(error.exception.code, code)

    def test_rename_and_phrase_normalization_do_not_unlock_rerun(self):
        self.finish()
        before = snapshot(self.store, self.profile)
        self.assertNotIn("product", before)
        self.store.setup("New name", [" meeting notes  ", "CALENDAR", "Calendar"])
        renamed = dict(self.profile, product="New name", description="A  shared calendar")
        self.assertEqual(digest(before), digest(snapshot(self.store, renamed)))
        self.assert_refused("rerun_unavailable", renamed)
        self.assert_refused("profile_required", {})

    def test_phrase_only_edit_allows_one_rerun_then_refuses_third(self):
        self.finish()
        self.store.setup(self.product, ["another phrase"])
        version = digest(snapshot(self.store, self.profile))
        self.assertEqual(self.checks.summary("alice", version)["rerun"], "available")
        self.assertEqual(self.finish()["result"]["seq"], 2)
        self.assertEqual(self.checks.summary("alice", version)["rerun"], "used")
        self.store.setup(self.product, ["third phrase"])
        self.assert_refused("checks_used")

    def test_description_edit_and_failed_rerun_keep_first_result_after_reload(self):
        first = self.finish()["result"]
        self.checks.reserve_draft("alice", "hn:one")
        self.profile["description"] += " for freelancers"
        self.fit.percentages["hn:one"] = None
        started = self.checks.start("alice", self.store, self.profile)
        self.assertEqual((started["attempt"], started["checks_used"], started["drafts_used"]), ("running", 1, 1))
        self.assert_refused("running")
        fresh = self.engine()
        self.assertEqual(fresh.view("alice")["result"], dict(first, drafts_used=1))
        self.jobs.pop()()
        view = fresh.view("alice")
        self.assertEqual((view["attempt"]["seq"], view["attempt"]["state"]), (2, "failed"))
        self.assertEqual(view["result"], dict(first, drafts_used=1))
        self.posts = [post("replacement", self.now)]
        result = self.finish(fresh)["result"]
        self.assertEqual((result["seq"], result["drafts_used"], result["items"][0]["id"]), (2, 0, "hn:replacement"))

    def test_stale_attempt_reads_failed_and_old_job_cannot_publish_retry_result(self):
        self.checks.start("alice", self.store, self.profile)
        old_job = self.jobs.pop()
        first = self.checks.view("alice")["attempt"]
        self.now += STALE_AFTER + 1
        fresh = self.engine()
        view = fresh.view("alice")
        self.assertEqual(view, {"attempt": dict(first, state="failed", error="source"), "result": None})
        self.assertEqual(fresh.summary("alice", None)["checks_used"], 0)
        fresh.start("alice", self.store, self.profile)
        self.assertEqual(fresh.view("alice")["attempt"]["check_id"], first["check_id"])
        old_job()
        self.assertEqual(fresh.view("alice")["attempt"]["state"], "running")
        self.jobs.pop()()
        self.assertEqual(fresh.view("alice")["result"]["seq"], 1)

    def test_result_from_inflight_expired_worker_cannot_change_replacement_attempt(self):
        def source(*_):
            self.now += STALE_AFTER + 1
            fresh = self.engine()
            fresh.start("alice", self.store, self.profile)
            self.jobs.pop()()
            return [post("older-worker", self.now - STALE_AFTER)]

        self.finish(self.engine({"hn": source}))
        self.assertEqual(self.checks.view("alice")["result"]["items"][0]["id"], "hn:one")

    def test_runner_refusal_leaves_retryable_state(self):
        checks = self.engine(runner=Mock(side_effect=RuntimeError))
        self.assert_refused("unavailable", checks=checks)
        self.assertEqual(checks.view("alice")["attempt"]["state"], "failed")
        self.assertEqual(checks.summary("alice", None)["checks_used"], 0)
        checks.runner = self.jobs.append
        self.assertEqual(self.finish(checks)["result"]["seq"], 1)
