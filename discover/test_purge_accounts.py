"""Exercise live-check cleanup on the SQLite and PostgreSQL schemas."""
import io
import os
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from contextlib import closing, redirect_stderr, redirect_stdout
from pathlib import Path
from threading import Event
from unittest.mock import patch

from discover import db as database, migrate, purge_accounts, reddit_collect
from discover.account_guard import AUTH_BY_ACCOUNT, AUTH_BY_EMAIL, DATA_BY_ACCOUNT, AccountGone
from discover.auth import Auth
from discover.feed import Store
from discover.guardtest import paused_writer
from discover.test_signup_slots import postgres_path

RUN = "0123456789ab"
DOMAIN = "example.test"
EMAIL, OTHER, MISSING = [f"rt2-{RUN}-{i}@{DOMAIN}" for i in (1, 2, 3)]
ACCOUNT, OTHER_ACCOUNT = "u0000000000000001", "u0000000000000002"
PASSWORD = "test-password"

# Required non-account columns for one row in each guarded data table.
DATA_ROWS = {
    "feeds": "(account, product, terms) VALUES (?, 'product', '[]')",
    "setups": "(account, product) VALUES (?, 'product')",
    "decisions": "(account, product, item, decision, saved) VALUES (?, 'product', 'item', 'watch', 'now')",
    "profiles": "(account, product, url, description, version, confirmed) VALUES (?, 'p', 'url', 'd', 1, 'now')",
    "post_scores": "(account, product, id, basis, provider) VALUES (?, 'p', 'id', 'basis', 'provider')",
    "fit_matches": "(account, product, post, post_digest, facts_digest, model, evaluator, summary) "
                   "VALUES (?, 'p', 'id', 'post', 'facts', 'model', 'evaluator', 'summary')",
    "brand_competitors": "(account, names) VALUES (?, '[]')",
    "collected_posts": "(account, product, id) VALUES (?, 'p', 'id')",
    "collected_channels": "(account, product, channel) VALUES (?, 'p', 'channel')",
    "collected_status": "(account, product) VALUES (?, 'p')",
    "collected_gone": "(account, product, id) VALUES (?, 'p', 'id')",
    "billing_access": "(account) VALUES (?)",
    "free_checks": "(account, seq, product, digest, state, started) VALUES (?, 1, 'p', 'd', 'new', 'now')",
    "free_check_drafts": "(account, check_id, item, post, text, kind, updated) "
                         "VALUES (?, 1, 'item', 'id', 'draft', 'k', 'now')",
    "trial_reminders": "(account, subscription_id, trial_end, state) VALUES (?, 's', 'later', 'new')",
}


class PurgeChecks:
    def setUp(self):
        self.path = self.database_path()
        self.since = time.time() - 60
        self.create_schema()
        with closing(database.connect(self.path)) as db:
            reddit_collect.setup(db)

    def sql(self, query, params=()):
        with closing(database.connect(self.path)) as db, db:
            return db.execute(query, params).fetchall()

    def user(self, email=EMAIL, account=ACCOUNT, created=None):
        self.sql("INSERT INTO users VALUES (?, ?, ?, ?, ?)",
                 (email, account, b"salt", b"hash", self.since if created is None else created))

    def cli(self, *options, status=0, since=None):
        argv = ["--domain", DOMAIN, "--run", RUN, "--since", str(self.since if since is None else since), *options]
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.dict(os.environ, EB_DATABASE_URL=self.path), redirect_stdout(stdout), redirect_stderr(stderr):
            try:
                actual = purge_accounts.main(argv)
            except SystemExit as exc:
                actual = exc.code
        output = stdout.getvalue() + stderr.getvalue()
        self.assertEqual(actual, status, output)
        for private_value in (EMAIL, OTHER, MISSING, self.path, "fake-secret"):
            self.assertNotIn(private_value, output)
        return output

    def users(self):
        return self.sql("SELECT email FROM users ORDER BY email")

    def test_precheck_checks_every_run_address(self):
        self.user("unrelated@" + DOMAIN)
        self.assertEqual(self.cli("--precheck"), "users 0\n")
        sixth = f"rt2-{RUN}-6@{DOMAIN}"
        self.user(sixth, OTHER_ACCOUNT)
        self.assertNotIn(sixth, self.cli("--precheck", status=3))
        self.assertEqual(len(self.users()), 2)

    def test_old_account_refuses_entire_batch(self):
        self.user()
        self.user(OTHER, OTHER_ACCOUNT, self.since - 1)
        self.sql("INSERT INTO sessions VALUES ('fake-secret', ?, 1)", (EMAIL,))
        self.cli("--email", EMAIL, OTHER, "--apply", status=3)
        self.assertEqual(self.users(), [(EMAIL,), (OTHER,)])
        self.assertEqual(self.sql("SELECT email FROM sessions"), [(EMAIL,)])

    def test_missing_account_refuses_entire_batch(self):
        self.user()
        self.cli("--email", EMAIL, MISSING, "--apply", status=3)
        self.assertEqual(self.users(), [(EMAIL,)])

    def test_success_list_preserves_unlisted_conflict_and_deletes_auth_rows(self):
        self.user(OTHER, OTHER_ACCOUNT, self.since - 1)
        auth = Auth(self.path)
        with self.assertRaises(KeyError):
            auth.signup(OTHER, PASSWORD)
        auth.signup(EMAIL, PASSWORD, {"utm_source": "test"})
        account, = self.sql("SELECT account FROM users WHERE email=?", (EMAIL,))[0]
        auth.referral_code(account)
        self.sql("INSERT INTO email_codes VALUES (?, 'fake-secret', 1, 0, 1)", (EMAIL,))
        self.sql("INSERT INTO login_failures VALUES (?, 1)", (EMAIL,))
        self.sql("INSERT INTO sessions VALUES ('preserved', ?, 1)", (OTHER,))
        self.sql("INSERT INTO signup_slots (client, at) VALUES ('client', 1)")
        self.sql("INSERT INTO product_facts (product, kind, name, value, source, dated, saved) "
                 "VALUES (?, 'audience', 'name', 'value', 'source', 'today', 'now')", (f"Profile:{account}:42",))
        output = self.cli("--email", EMAIL)
        self.assertEqual(self.users(), [(EMAIL,), (OTHER,)])
        self.assertEqual(self.cli("--email", EMAIL, "--apply"), output)
        self.assertEqual(self.users(), [(OTHER,)])
        for table in (*AUTH_BY_EMAIL, *AUTH_BY_ACCOUNT, "users"):
            self.assertIn(f"{table} 1\n", output)
        for table in (*AUTH_BY_EMAIL, *AUTH_BY_ACCOUNT):
            self.assertEqual(self.sql(f"SELECT COUNT(*) FROM {table}"), [(int(table == "sessions"),)])
        self.assertEqual(self.sql("SELECT email FROM sessions"), [(OTHER,)])
        self.assertEqual(self.sql("SELECT COUNT(*) FROM signup_slots"), [(1,)])
        self.assertEqual(self.sql("SELECT product FROM product_facts"), [(f"Profile:{account}:42",)])

    def test_every_account_data_table_refuses_cleanup(self):
        self.assertEqual(set(DATA_ROWS), set(DATA_BY_ACCOUNT))
        self.user()
        self.user(OTHER, OTHER_ACCOUNT)
        for table, row in DATA_ROWS.items():
            with self.subTest(table=table):
                self.sql(f"INSERT INTO {table} {row}", (OTHER_ACCOUNT,))
                self.cli("--email", EMAIL, "--email", OTHER, "--apply", status=3)
                self.assertEqual(self.users(), [(EMAIL,), (OTHER,)])
                self.sql(f"DELETE FROM {table}")
        self.cli("--email", EMAIL, OTHER, "--apply")
        self.assertEqual(self.users(), [])

    def test_orphaned_profile_fact_refuses_cleanup(self):
        self.user()
        self.sql("INSERT INTO product_facts (product, kind, name, value, source, dated, saved) "
                 "VALUES (?, 'audience', 'name', 'value', 'source', 'today', 'now')", (f"profile:{ACCOUNT}:42",))
        self.assertEqual(self.sql("SELECT account FROM profiles"), [])
        self.cli("--email", EMAIL, "--apply", status=3)
        self.assertEqual(self.users(), [(EMAIL,)])

    def test_referral_used_by_another_account_refuses_cleanup(self):
        self.user()
        self.user(OTHER, OTHER_ACCOUNT)
        self.sql("INSERT INTO referral_codes VALUES (?, 'fake-secret')", (ACCOUNT,))
        self.sql("INSERT INTO signup_attribution (account, ref) VALUES (?, 'fake-secret')", (OTHER_ACCOUNT,))
        self.cli("--email", EMAIL, "--apply", status=3)
        self.assertEqual(self.users(), [(EMAIL,), (OTHER,)])

    def test_unclassified_table_refuses_cleanup(self):
        self.user()
        self.sql("CREATE TABLE extra_account_data (account TEXT)")
        self.cli("--email", EMAIL, "--apply", status=3)
        self.assertEqual(self.users(), [(EMAIL,)])

    def test_partial_layout_and_database_without_users_refuse_cleanup(self):
        self.user()
        self.sql("DROP TABLE product_facts")
        self.cli("--email", EMAIL, "--apply", status=3)
        self.assertEqual(self.users(), [(EMAIL,)])
        self.sql("DROP TABLE users")
        self.cli("--precheck", status=3)
        self.cli("--email", EMAIL, "--apply", status=3)

    def test_bad_input_is_rejected_without_echoing_it(self):
        for options in ((), ("--precheck", "--apply"), ("--precheck", "--email", EMAIL),
                        ("--email", EMAIL, EMAIL), ("--email", EMAIL.replace(DOMAIN, "other.test")),
                        ("--email", EMAIL.replace(RUN, "fedcba987654")), ("--email", EMAIL.replace("-1@", "-7@")),
                        ("--email", EMAIL, "--run", "fake-secret"), ("--unexpected", "fake-secret")):
            with self.subTest(options=options):
                self.cli(*options, status=2)
        for since in (float("nan"), float("inf"), time.time() + 600, time.time() - 90000):
            with self.subTest(since=since):
                self.cli("--email", EMAIL, "--apply", status=2, since=since)

    def test_delete_failure_rolls_back_the_auth_deletes(self):
        self.user()
        self.sql("INSERT INTO sessions VALUES ('fake-secret', ?, 1)", (EMAIL,))
        delete = purge_accounts._delete

        def fail(db, users):
            delete(db, users)
            db.execute("SELECT * FROM missing_table")

        with patch.object(purge_accounts, "_delete", fail):
            self.cli("--email", EMAIL, "--apply", status=3)
        self.assertEqual(self.users(), [(EMAIL,)])
        self.assertEqual(self.sql("SELECT email FROM sessions"), [(EMAIL,)])

    def submit_blocked(self, pool, operation):
        started = Event()

        def run():
            started.set()
            return operation()

        future = pool.submit(run)
        self.assertTrue(started.wait(5))
        with self.assertRaises(TimeoutError):
            future.result(timeout=0.15)
        return future

    def apply_purge(self):
        return purge_accounts._purge(self.path, [EMAIL], self.since, precheck=False, apply=True)

    def test_setup_commits_first_and_cleanup_refuses(self):
        self.user()
        store = Store(self.path, ACCOUNT)
        with ThreadPoolExecutor(1) as pool:
            with paused_writer(lambda: store.setup("Planner", ["planning"])) as writer:
                purge = self.submit_blocked(pool, self.apply_purge)
            writer.result(timeout=5)
            with self.assertRaises(purge_accounts.Refused):
                purge.result(timeout=5)
        self.assertEqual(self.users(), [(EMAIL,)])
        self.assertEqual(self.sql("SELECT account FROM setups"), [(ACCOUNT,)])

    def test_cleanup_commits_first_and_setup_cannot_write(self):
        self.user()
        store = Store(self.path, ACCOUNT)
        reached, resume = Event(), Event()
        delete = purge_accounts._delete

        def paused_delete(db, users):
            delete(db, users)
            reached.set()
            if not resume.wait(10):
                raise AssertionError("Cleanup was not released")

        with patch.object(purge_accounts, "_delete", paused_delete), ThreadPoolExecutor(2) as pool:
            purge = pool.submit(self.apply_purge)
            try:
                self.assertTrue(reached.wait(5))
                writer = self.submit_blocked(pool, lambda: store.setup("Planner", ["planning"]))
            finally:
                resume.set()
            self.assertEqual(purge.result(timeout=5)["users"], 1)
            with self.assertRaises(AccountGone):
                writer.result(timeout=5)
        self.assertEqual(self.users(), [])
        self.assertEqual(self.sql("SELECT account FROM setups"), [])
        self.assertEqual(self.sql("SELECT account FROM feeds"), [])

    def test_login_commits_first_and_cleanup_deletes_its_session(self):
        auth = Auth(self.path)
        auth.signup(EMAIL, PASSWORD)
        with ThreadPoolExecutor(1) as pool:
            with paused_writer(lambda: auth.login(EMAIL, PASSWORD)) as writer:
                purge = self.submit_blocked(pool, self.apply_purge)
            self.assertEqual(writer.result(timeout=5)[0], EMAIL)
            self.assertEqual(purge.result(timeout=5)["sessions"], 2)
        self.assertEqual(self.users(), [])
        self.assertEqual(self.sql("SELECT email FROM sessions"), [])


class SQLitePurgeTests(PurgeChecks, unittest.TestCase):
    def database_path(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        return str(Path(directory) / "purge.sqlite")

    def create_schema(self):
        with closing(database.connect(self.path)) as db:
            for _, file in migrate.migrations():
                db.executescript(file.read_text(encoding="utf-8"))


class PostgresPurgeTests(PurgeChecks, unittest.TestCase):
    def database_path(self):
        return postgres_path(self)

    def create_schema(self):
        with redirect_stdout(io.StringIO()):
            migrate.run(self.path)


if __name__ == "__main__":
    unittest.main()
