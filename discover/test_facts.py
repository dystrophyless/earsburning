"""Offline tests using synthetic product facts and disposable SQLite files."""

import sqlite3
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from discover.facts import FactStore
from discover.feed import Store


class FactStoreTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.path = Path(directory) / "synthetic.sqlite3"
        self.store = FactStore(self.path)
        self.product = "synthetic product"
        self.batch = [
            self.make_fact("limit", "file size", "  Synthetic limit: 10 MiB  "),
            self.make_fact("capability", "export", "supported"),
            self.make_fact("audience", "primary", "Synthetic test audience"),
            self.make_fact("task", "record", "Synthétic notes"),
        ]

    @staticmethod
    def make_fact(kind, name, value):
        return {
            "kind": kind,
            "name": name,
            "value": value,
            "source": "  synthetic fixture reference  ",
            "dated": "2025-05-06",
        }

    def assert_rejected(self, product, facts):
        with self.assertRaises(ValueError):
            self.store.save(product, facts)
        self.assertEqual(self.store.facts(self.product), self.batch)
        with closing(sqlite3.connect(self.path)) as connection:
            (count,) = connection.execute("SELECT COUNT(*) FROM product_facts").fetchone()
        self.assertEqual(count, len(self.batch))

    def test_shuffled_batch_survives_reopening_in_submitted_order(self):
        self.assertEqual(self.store.save(self.product, self.batch), self.batch)
        reopened = FactStore(self.path)
        self.assertEqual(reopened.facts(self.product), self.batch)
        self.assertEqual(reopened.capability(self.product, "export"), self.batch[1])

    def test_missing_capability_is_unknown(self):
        self.store.save(self.product, self.batch)
        for product, name in ((self.product, "missing"), ("empty product", "export")):
            with self.subTest(product=product, name=name):
                self.assertEqual(
                    self.store.capability(product, name),
                    {"kind": "capability", "name": name, "value": "unknown", "source": None, "dated": None},
                )

    def test_invalid_capability_values_leave_existing_facts_unchanged(self):
        self.store.save(self.product, self.batch)
        for value in ("unknown", "maybe"):
            with self.subTest(value=value):
                self.assert_rejected(self.product, [self.make_fact("capability", "export", value)])

    def test_invalid_source_or_date_rejects_entire_mixed_batch(self):
        self.store.save(self.product, self.batch)
        valid = self.make_fact("task", "search", "Synthetic task")
        candidate = self.make_fact("capability", "share", "unsupported")
        tomorrow = (datetime.now(timezone.utc).date() + timedelta(days=1)).isoformat()
        cases = {
            "source": ("", " \t ", None, 3, "x" * 501),
            "dated": ("", " \t ", None, 3, "2025-5-06", "20250506", "2025-05-06\n", "2026-02-30", tomorrow),
        }
        for field, values in cases.items():
            with self.subTest(field=field, missing=True):
                missing = {key: value for key, value in candidate.items() if key != field}
                self.assert_rejected(self.product, [valid, missing])
            for value in values:
                with self.subTest(field=field, value=value):
                    self.assert_rejected(self.product, [valid, {**candidate, field: value}])

    def test_invalid_batch_shapes_and_identities_are_rejected(self):
        self.store.save(self.product, self.batch)
        valid = self.make_fact("task", "search", "Synthetic task")
        cases = (
            (self.product, None),
            (self.product, []),
            (self.product, (valid,)),
            (self.product, [valid, 3]),
            (self.product, [{**valid, "kind": "unknown"}]),
            (self.product, [valid, {**valid, "value": "Duplicate task"}]),
            (self.product, [{**valid, "name": ""}]),
            (self.product, [{**valid, "name": "  "}]),
            (self.product, [{**valid, "name": "n" * 81}]),
            (self.product, [{**valid, "value": ""}]),
            (self.product, [{**valid, "value": "v" * 501}]),
            ("", [valid]),
            ("  ", [valid]),
            ("p" * 81, [valid]),
            (42, [valid]),
        )
        for product, facts in cases:
            with self.subTest(product=product, facts=facts):
                self.assert_rejected(product, facts)

    def test_save_rolls_back_if_an_insert_fails(self):
        self.store.save(self.product, self.batch)
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute(
                """
                CREATE TRIGGER reject_synthetic_insert BEFORE INSERT ON product_facts
                WHEN NEW.name = 'rejected'
                BEGIN
                    SELECT RAISE(ABORT, 'synthetic insert failure');
                END
                """
            )
        self.assert_rejected(self.product, [
            self.make_fact("task", "search", "Synthetic task"),
            self.make_fact("task", "rejected", "Synthetic task"),
        ])

    def test_resave_moves_current_fact_to_end_and_keeps_history(self):
        self.store.save(self.product, self.batch)
        replacement = {**self.batch[1], "value": "unsupported", "dated": "2025-05-07"}
        expected = [self.batch[0], *self.batch[2:], replacement]
        self.assertEqual(self.store.save(self.product, [replacement]), expected)
        reopened = FactStore(self.path)
        self.assertEqual(reopened.facts(self.product), expected)
        self.assertEqual(reopened.capability(self.product, "export"), replacement)
        history = reopened.history(self.product, "capability", "export")
        self.assertEqual(len(history), 2)
        for row, fact in zip(history, (self.batch[1], replacement), strict=True):
            self.assertEqual(datetime.fromisoformat(row.pop("saved")).utcoffset(), timedelta(0))
            self.assertEqual(row, fact)

    def test_products_are_isolated_even_when_fact_names_match(self):
        self.store.save(self.product, self.batch)
        other = "another synthetic product"
        self.assertEqual(self.store.facts(other), [])
        self.assertEqual(self.store.history(other, "capability", "export"), [])
        other_fact = {**self.batch[1], "value": "unsupported"}
        self.store.save(other, [other_fact])
        self.assertEqual(self.store.facts(other), [other_fact])
        self.assertEqual(self.store.facts(self.product), self.batch)

    def test_existing_store_and_fact_store_share_one_file(self):
        path = self.path.with_name("shared.sqlite3")

        def table_names():
            with closing(sqlite3.connect(path)) as connection:
                return {
                    name for (name,) in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type = 'table'"
                    ) if not name.startswith("sqlite_")
                }

        Store(path)
        existing_tables = table_names()
        self.assertGreaterEqual(len(existing_tables), 2)
        FactStore(path).save(self.product, self.batch)
        Store(path)
        self.assertEqual(table_names(), existing_tables | {"product_facts"})
        self.assertEqual(FactStore(path).facts(self.product), self.batch)


if __name__ == "__main__":
    unittest.main()
