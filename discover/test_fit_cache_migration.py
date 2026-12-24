"""Exercise the fit cache upgrade in an isolated schema on a test PostgreSQL server."""
import json
import os
import unittest
from contextlib import closing
from unittest.mock import Mock, patch
from urllib.parse import parse_qsl, urlencode, urlsplit
from uuid import uuid4

from discover import db, migrate
from discover.__main__ import make_fit_check
from discover.test_fit_openrouter import ENTRY, KEY, completion
from discover.test_fit_refresh import RequestProvider, setup_store
from discover.test_queue_fit import run_worker
from discover.test_scoring import post
from discover.test_support import close_idle_connections


URL = os.environ.get("EB_TEST_DATABASE_URL", "")


@unittest.skipUnless(db.is_postgres(URL), "set EB_TEST_DATABASE_URL to a test PostgreSQL database")
class FitCacheMigrationTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(close_idle_connections)
        schema = f"queue_fit_{uuid4().hex}"
        admin = db.psycopg.connect(URL, autocommit=True)
        self.addCleanup(admin.close)
        admin.execute(f"CREATE SCHEMA {schema}")
        self.addCleanup(admin.execute, f"DROP SCHEMA {schema} CASCADE")
        url = urlsplit(URL)
        query = dict(parse_qsl(url.query, keep_blank_values=True))
        query["options"] = f"{query.get('options', '')} -csearch_path={schema}".strip()
        self.path = url._replace(query=urlencode(query)).geturl()
        self.enterContext(patch.dict(os.environ, EB_MANAGED_SCHEMA="1"))

    def test_upgrade_from_0002_and_reuse_cache_in_fresh_worker(self):
        steps = migrate.migrations()
        self.assertEqual([version for version, _ in steps[:3]], [1, 2, 3])
        with patch.object(migrate, "migrations", return_value=steps[:2]):
            migrate.run(self.path)
        with closing(db.connect(self.path)) as conn:
            self.assertIsNone(conn.execute("SELECT to_regclass('fit_matches')").fetchone()[0])
            self.assertEqual(conn.execute("SELECT max(version) FROM discover_schema_migrations").fetchone()[0], 2)
        with self.assertRaisesRegex(RuntimeError, "Run the release migration task"):
            migrate.require_current(self.path)

        migrate.run(self.path)
        migrate.require_current(self.path)
        store = setup_store(self.path, "ann")
        item = post("one", "Need Calendar")
        gateway = Mock(side_effect=lambda *_args, **_options: completion([
            dict(ENTRY, name="Calendar", post_quote="Calendar", fact_quote="Capability: Calendar"),
        ]))
        jobs = [("ann", "Planner")]
        self.assertEqual([len(batch) for batch in run_worker(self.path, jobs, lambda *_: [item], gateway)], [1])

        with closing(db.connect(self.path)) as conn, conn:
            row, = conn.execute("""SELECT account, product, post, post_digest, facts_digest, model, evaluator, summary
                                   FROM fit_matches""").fetchall()
        self.assertEqual(row[:3], ("ann", "Planner", "hn:one"))
        summary = json.loads(row[-1])
        self.assertEqual((summary["state"], summary["percentage"]), ("checked", 100))

        insert = """INSERT INTO fit_matches
                    (account, product, post, post_digest, facts_digest, model, evaluator, summary)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)"""
        with self.assertRaises(db.IntegrityError), closing(db.connect(self.path)) as conn, conn:
            conn.execute(insert, row)
        with closing(db.connect(self.path)) as conn, conn:
            for index in range(len(row) - 1):
                other_key = (*row[:index], row[index] + "-changed", *row[index + 1:])
                conn.execute(insert, other_key)

        self.assertEqual(run_worker(self.path, jobs, lambda *_: [item], gateway), [[]])
        gateway.assert_called_once()
        reader = make_fit_check(True, RequestProvider(), {"OPENROUTER_API_KEY": KEY})
        found, = reader.annotate(store, store.feed("Planner"))["items"]
        self.assertEqual(found["match"], summary)


if __name__ == "__main__":
    unittest.main()
