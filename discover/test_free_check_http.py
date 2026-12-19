"""Free-check and draft routes for #298, over local fakes."""
import time
import unittest

from discover.feed import Store
from discover.profile import ProfileStore
from discover.test_free_check_run import post
from discover.test_paid_access_http import FROZEN, PaidCase

REPLY = "/api/discover/reply/draft"


class FreeCheckHttpTests(PaidCase):
    def checked(self, name="alice"):
        token, account = self.user(name)
        self.assertEqual(self.call("POST", "/api/free-check", token=token)[0], 202)
        return token, account, self.call("GET", "/api/free-check", token=token)[1]["result"]

    def rerun(self, account):
        """A phrase change plus a second check, finished while a draft is being written."""
        scoped = Store(self.path, account=account)
        scoped.setup("Planner", ["replacement"], reset=False)
        self.posts = [post("one", time.time() - 1)]
        self.checks.start(account, scoped, ProfileStore(self.path, account).get())

    def test_fourth_draft_is_refused_without_a_model_call(self):
        token, account, result = self.checked()
        for index, name in enumerate(("one", "two", "three"), 1):
            status, body = self.call("POST", REPLY, {"item": "hn:" + name}, token)
            self.assertEqual((status, body["drafts_used"], body["current"]), (200, index, True))
            self.assertEqual(body["check_id"], result["check_id"])
        calls = self.model.calls
        status, body = self.call("POST", REPLY, {"item": "hn:four"}, token)
        self.assertEqual((status, body["code"], body["error"]), (403, "draft_limit",
                                                                 "You've used your 3 free AI drafts."))
        self.assertEqual(self.model.calls, calls)
        self.assertEqual(self.checks.draft_count(account, result["check_id"]), (3, True))

    def test_rerun_during_completion_keeps_the_charge_on_the_old_check(self):
        token, account, old = self.checked()
        self.model.before = lambda: self.rerun(account)
        status, body = self.call("POST", REPLY, {"item": "hn:one"}, token)
        self.assertEqual((status, body["check_id"], body["current"], body["drafts_used"]),
                         (200, old["check_id"], False, 1))
        new = self.call("GET", "/api/free-check", token=token)[1]["result"]["check_id"]
        self.assertNotEqual(new, old["check_id"])
        self.assertEqual(self.checks.draft_count(account, new), (0, True))
        drafts = self.call("GET", "/api/free-check/drafts", token=token)[1]
        self.assertEqual([(d["check_id"], d["item"], d["kind"]) for d in drafts],
                         [(old["check_id"], "hn:one", "ai")])

    def test_model_failure_refunds_the_old_check_and_leaves_the_new_one_at_zero(self):
        token, account, old = self.checked()
        self.model.fail = True
        self.model.before = lambda: self.rerun(account)
        status, body = self.call("POST", REPLY, {"item": "hn:one"}, token)
        self.assertEqual(status, 502)
        new = self.call("GET", "/api/free-check", token=token)[1]["result"]["check_id"]
        self.assertEqual(self.checks.draft_count(account, old["check_id"]), (0, False))
        self.assertEqual(self.checks.draft_count(account, new), (0, True))
        self.assertEqual(self.call("GET", "/api/free-check/drafts", token=token)[1], [])

    def test_own_drafts_are_saved_for_the_account_that_owns_the_check(self):
        token, account, result = self.checked()
        body = {"check_id": result["check_id"], "item": "hn:two", "text": "My own words"}
        self.assertEqual(self.call("PUT", "/api/free-check/drafts", body, token)[0], 204)
        saved = self.call("GET", "/api/free-check/drafts", token=token)[1]
        self.assertEqual([(d["item"], d["text"], d["kind"]) for d in saved], [("hn:two", "My own words", "own")])
        self.assertEqual(self.call("PUT", "/api/free-check/drafts", dict(body, item="hn:missing"), token)[0], 404)
        self.assertEqual(self.call("PUT", "/api/free-check/drafts", dict(body, text="x" * 10_001), token)[0], 400)
        self.assertEqual(self.call("PUT", "/api/free-check/drafts", dict(body, check_id="1"), token)[0], 400)

    def test_frozen_decisions_and_drafts_change_nothing(self):
        token, account, result = self.checked()
        status, body = self.call("POST", "/api/discover/decisions", {"item": "hn:123", "decision": "watch"}, token)
        self.assertEqual((status, body["code"], body["error"]), (403, "frozen", FROZEN))
        self.assertEqual(Store(self.path, account=account).history("Planner", "hn:123"), [])
        status, body = self.call("POST", REPLY, {"item": "hn:123"}, token)
        self.assertEqual((status, body["code"]), (403, "frozen"))
        self.assertEqual((self.model.calls, self.checks.draft_count(account, result["check_id"])), (0, (0, True)))
        self.grant(account)
        self.call("GET", "/api/access", token=token)
        body = {"check_id": result["check_id"], "item": "hn:one", "text": "late"}
        status, error = self.call("PUT", "/api/free-check/drafts", body, token)
        self.assertEqual((status, error["code"]), (403, "frozen"))
        self.assertEqual(self.checks.drafts(account), [])


if __name__ == "__main__":
    unittest.main()
