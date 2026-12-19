"""Offline checks for stand seeding and inventory."""

from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from io import StringIO
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from urllib.parse import urlsplit

from discover.auth import Auth
from discover.feed import Store
from discover.migrate import run as migrate
from discover.profile import ProfileStore
from discover.verify import Verifier
from loadtest.stand import seed


class StandSeedTests(unittest.TestCase):
    def test_shards_upload_disjoint_valid_accounts_without_output(self):
        with TemporaryDirectory() as directory:
            target = str(Path(directory) / "stand.sqlite3")
            fragments, manifests = {}, []

            def capture(filename, bucket, key, *, ExtraArgs):
                manifest = Path(filename)
                self.assertEqual(bucket, "private-bucket")
                self.assertEqual(ExtraArgs, {"ContentType": "application/json"})
                if os.name == "posix":
                    self.assertEqual(stat.S_IMODE(manifest.stat().st_mode), 0o600)
                    self.assertEqual(stat.S_IMODE(manifest.parent.stat().st_mode), 0o700)
                fragments[key] = json.loads(manifest.read_text(encoding="utf-8"))
                manifests.append(manifest)

            s3 = Mock()
            s3.upload_file.side_effect = capture
            boto3 = Mock()
            boto3.client.return_value = s3
            stdout, stderr = StringIO(), StringIO()
            with (
                patch.dict(os.environ, {"LOADTEST_DATABASE_URL": target}),
                patch.dict(sys.modules, {"boto3": boto3}),
                patch.object(os, "open", wraps=os.open) as opened,
                redirect_stdout(stdout),
                redirect_stderr(stderr),
            ):
                for flags in (["--offset", "0", "--count", "2", "--browser", "1"],
                              ["--offset", "2", "--count", "3"]):
                    seed.main([*flags, "--bucket", "private-bucket", "--run", "sample-run"])

            self.assertEqual((stdout.getvalue(), stderr.getvalue()), ("", ""))
            self.assertEqual(s3.close.call_count, 2)
            self.assertEqual(set(fragments), {"sample-run/seed/0.json", "sample-run/seed/2.json"})
            first = fragments["sample-run/seed/0.json"]
            second = fragments["sample-run/seed/2.json"]
            self.assertEqual((len(first["sessions"]), len(second["sessions"])), (2, 3))
            self.assertEqual((len(first["browser"]), len(second["browser"])), (1, 0))
            for manifest in manifests:
                opened.assert_any_call(manifest, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                self.assertFalse(manifest.parent.exists())

            auth = Auth(target)
            verifier = Verifier(target, None)
            tokens = [*first["sessions"], *second["sessions"]]
            browser = first["browser"][0]
            login = auth.login(browser["email"], browser["password"])
            self.assertIsNotNone(login)
            tokens.append(login[1])
            self.assertEqual(len(set(tokens)), 6)
            accounts = set()
            for token in tokens:
                identity = auth.lookup(token)
                self.assertIsNotNone(identity)
                email, account = identity
                accounts.add(account)
                self.assertFalse(verifier.pending(email))
                self.assertTrue(ProfileStore(target, account).get()["confirmed"])
                store = Store(target, account=account)
                self.assertTrue(store.feed(store.current())["items"])
            self.assertEqual(len(accounts), 6)

    def test_connection_url_uses_libpq_password_and_allows_local_override(self):
        with patch.dict(os.environ, {"DB_HOST": "stand.rds.example", "PGPASSWORD": "test-value"}, clear=True):
            target = seed.database_url()
            self.assertEqual(
                target,
                "postgresql://discover@stand.rds.example:5432/discover?sslmode=verify-full"
                "&sslrootcert=/etc/ssl/rds-ca.pem",
            )
            self.assertIsNone(urlsplit(target).password)
            with patch.dict(os.environ, {"LOADTEST_DATABASE_URL": "local.sqlite3"}):
                self.assertEqual(seed.database_url(), "local.sqlite3")

    def test_inventory_upload_filters_and_sorts_public_indexes(self):
        # Execute the real inventory SELECT against a local stand-in for pg_indexes.
        connection = sqlite3.connect(":memory:")
        self.addCleanup(connection.close)
        connection.execute("CREATE TABLE pg_indexes (schemaname, tablename, indexname, indexdef)")
        connection.executemany("INSERT INTO pg_indexes VALUES (?, ?, ?, ?)", [
            ("public", "setups", "idx_z", "definition Z"),
            ("public", "decisions", "idx_b", "definition B"),
            ("private", "decisions", "idx_private", "excluded"),
            ("public", "decisions", "idx_a", "definition A"),
        ])
        boto3 = Mock()
        with (
            patch.dict(sys.modules, {"boto3": boto3}),
            patch.dict(os.environ, {"LOADTEST_DATABASE_URL": "postgresql://local/discover"}),
            patch.object(seed.db, "connect", return_value=connection),
        ):
            seed.main(["--inventory", "--label", "1K-before", "--bucket", "private-bucket", "--run", "sample-run"])

        upload = boto3.client.return_value.put_object.call_args.kwargs
        self.assertEqual(upload["Bucket"], "private-bucket")
        self.assertEqual(upload["Key"], "sample-run/inventory/1K-before.json")
        self.assertEqual(upload["ContentType"], "application/json")
        payload = json.loads(upload["Body"])
        self.assertEqual(set(payload), {"label", "capturedAt", "indexes"})
        self.assertEqual(payload["label"], "1K-before")
        self.assertEqual(datetime.fromisoformat(payload["capturedAt"]).tzinfo, timezone.utc)
        self.assertEqual(payload["indexes"], [
            {"schemaname": "public", "tablename": "decisions", "indexname": "idx_a", "indexdef": "definition A"},
            {"schemaname": "public", "tablename": "decisions", "indexname": "idx_b", "indexdef": "definition B"},
            {"schemaname": "public", "tablename": "setups", "indexname": "idx_z", "indexdef": "definition Z"},
        ])

    def test_cli_does_not_report_private_exception_details(self):
        with (
            patch.object(seed, "database_url", return_value="postgresql://local/discover"),
            patch.object(seed, "apply_indexes", side_effect=RuntimeError("private connection details")),
            self.assertRaises(SystemExit) as failure,
        ):
            seed.main(["--apply-indexes"])
        self.assertEqual(str(failure.exception), "Apply indexes failed (RuntimeError)")
        self.assertTrue(failure.exception.__suppress_context__)

    def test_index_statements_are_idempotent(self):
        ddl = re.sub(r"(?m)^\s*--[^\n]*", "", seed.INDEXES_SQL.read_text(encoding="utf-8"))
        statements = [statement.strip() for statement in ddl.split(";") if statement.strip()]
        self.assertTrue(statements)
        for statement in statements:
            self.assertRegex(statement, r"^CREATE INDEX IF NOT EXISTS \w+\s+ON public\.\w+")

    @unittest.skipUnless(os.environ.get("LOADTEST_TEST_DATABASE_URL"), "requires a disposable local PostgreSQL database")
    def test_applies_indexes_twice_on_postgres(self):
        target = os.environ["LOADTEST_TEST_DATABASE_URL"]
        with redirect_stdout(StringIO()):
            migrate(target)
        with patch.dict(os.environ, {"LOADTEST_DATABASE_URL": target}):
            seed.main(["--apply-indexes"])
            seed.main(["--apply-indexes"])


if __name__ == "__main__":
    unittest.main()
