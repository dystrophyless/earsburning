from datetime import datetime, timezone

from discover.test_free_check_run import FreeCheckCase


class SavedDraftTests(FreeCheckCase):
    def test_draft_edited_later_reports_the_check_finish_time(self):
        result = self.finish()["result"]
        self.checks.save_draft("alice", result["check_id"], "hn:one", "first", "own")
        self.now += 5 * 86400
        self.checks.save_draft("alice", result["check_id"], "hn:one", "edited", "own")
        [row] = self.checks.drafts("alice")
        self.assertEqual(row["text"], "edited")
        self.assertEqual(row["check_finished"], result["finished"])
        self.assertNotEqual(row["updated"], row["check_finished"])
        self.assertEqual(datetime.fromisoformat(row["updated"]).astimezone(timezone.utc).day,
                         datetime.fromtimestamp(self.now, timezone.utc).day)

    def test_other_accounts_drafts_are_not_returned(self):
        result = self.finish()["result"]
        self.checks.save_draft("alice", result["check_id"], "hn:one", "mine", "own")
        self.assertEqual(self.checks.drafts("bob"), [])
        self.assertEqual(len(self.checks.drafts("alice")), 1)

    def test_author_is_returned_only_when_the_stored_post_has_one(self):
        result = self.finish()["result"]
        self.checks.save_draft("alice", result["check_id"], "hn:one", "x", "own")
        self.assertNotIn("author", self.checks.drafts("alice")[0]["post"])
