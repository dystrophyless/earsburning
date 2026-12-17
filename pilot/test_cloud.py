"""Storage checks without AWS credentials."""

import json
import time
import unittest
from types import SimpleNamespace

import cloud
import ops
import pilot


class Duplicate(Exception):
    pass


class FakeTable:
    meta = SimpleNamespace(
        client=SimpleNamespace(
            exceptions=SimpleNamespace(ConditionalCheckFailedException=Duplicate)
        )
    )

    def __init__(self):
        self.items = {}

    def get_item(self, Key, **kwargs):
        return {"Item": self.items.get((Key["pk"], Key["sk"]))}

    def put_item(self, Item, ConditionExpression):
        assert ConditionExpression == "attribute_not_exists(pk)"
        key = Item["pk"], Item["sk"]
        if key in self.items:
            raise Duplicate
        self.items[key] = Item


class StorageTest(unittest.TestCase):
    def setUp(self):
        self.db = FakeTable()
        self.store = cloud.Events(self.db)
        self.start = dict(event="opened", seq=1, visit="1" * 24, version=pilot.VERSION)

    def test_unknown_anonymous_and_expired(self):
        self.store.check()
        for code in ["", "x" * 16]:
            self.store.record(dict(self.start, invite=code))
        code = ops.issue(self.db)
        self.db.items["invite", pilot.digest(code)]["expires"] = int(time.time()) - 1
        self.store.record(dict(self.start, invite=code))
        self.assertEqual(len(self.db.items), 1)

    def test_replay_after_restart_and_qa_isolation(self):
        for qa, partition in [(True, "qa"), (False, pilot.VERSION)]:
            code = ops.issue(self.db, qa=qa)
            event = dict(self.start, invite=code)
            self.store.record(event)
            cloud.Events(self.db).record(event)
            rows = [row for (pk, _), row in self.db.items.items() if pk == partition]
            self.assertEqual(len(rows), 1)
            self.assertNotIn(code, repr(self.db.items))
            self.assertEqual(
                json.loads(rows[0]["payload"])["participant"], pilot.digest(code)
            )
