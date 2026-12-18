import http.client
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from discover.__main__ import handler, refresh_all
from discover.feed import Store
from discover.test_product_setup import FakeSource
from discover.work_queue import WorkQueue
from discover.worker import collect, consume_one


class FakeSQS:
    def __init__(self):
        self.messages, self.deleted = [], []
        self.fail_send = False

    def send_message(self, *, QueueUrl, MessageBody, MessageAttributes):
        if self.fail_send:
            raise OSError("offline")
        self.messages.append({"MessageAttributes": MessageAttributes, "Body": MessageBody, "ReceiptHandle": str(len(self.messages)), "MessageId": "job"})

    def receive_message(self, *, QueueUrl, WaitTimeSeconds, MaxNumberOfMessages, MessageAttributeNames):
        return {"Messages": self.messages[:1]}

    def delete_message(self, *, QueueUrl, ReceiptHandle):
        self.deleted.append(ReceiptHandle)
        self.messages.pop(0)


class QueueTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "feed.sqlite3"
        self.store = Store(self.path, account="ann")
        self.client = FakeSQS()
        self.queue = WorkQueue("fake-url", self.client)

    def test_http_saves_then_queues_collection(self):
        self.client.fail_send = True
        from discover.telemetry import Telemetry
        app = handler(self.store, None, queue=self.queue, telemetry=Telemetry({}))
        server = ThreadingHTTPServer(("127.0.0.1", 0), app)
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        conn = http.client.HTTPConnection("127.0.0.1", server.server_port)
        self.addCleanup(conn.close)
        payload = json.dumps({"product": "Planner", "phrases": ["scheduling"]})
        for fail_send, status in [(True, 503), (False, 200)]:
            self.client.fail_send = fail_send
            conn.request("PUT", "/api/discover/product", payload, {"Content-Type": "application/json",
                         "X-Amzn-Trace-Id": "Root=1-12345678-" + "a" * 24})
            response = conn.getresponse()
            self.assertEqual(response.status, status)
            response.read()
            self.assertEqual(self.store.feed("Planner")["state"], "pending")
        self.assertEqual(json.loads(self.client.messages[0]["Body"]),
                         {"version": 1, "account": "ann", "product": "Planner"})
        from discover.telemetry import current
        from discover import db
        from discover.live import Client
        from io import BytesIO
        from contextlib import closing
        trace = "12345678" + "a" * 24
        statements, headers = [], []

        def opener(request, timeout):
            headers.append(request.get_header("Traceparent"))
            return BytesIO(b"{}")

        def refresh(account, product):
            with closing(db.connect(self.path)) as conn:
                conn.set_trace_callback(statements.append)
                conn.execute("SELECT 1")
            Client("test", opener=opener).get("https://example.org")
            collect(self.path, {"sources": [FakeSource()]}, account, product)

        consume_one(self.queue, refresh)
        self.assertIsNone(current.get())
        self.assertIn("trace_id=" + trace, statements[0])
        self.assertEqual(headers[0].split("-")[1], trace)
        self.assertEqual(self.store.feed("Planner")["state"], "ready")
        self.assertEqual(self.client.deleted, ["0"])

    def test_failed_source_leaves_message_for_retry(self):
        def failed_source(*_):
            raise OSError("offline")

        self.store.setup("Planner", ["scheduling"])
        refresh_all(self.store, None, queue=self.queue)
        consume_one(self.queue, lambda account, product:
                    collect(self.path, {"sources": [failed_source]}, account, product))
        self.assertEqual(self.store.feed("Planner")["state"], "unavailable")
        self.assertEqual(self.client.deleted, [])
        consume_one(self.queue, lambda account, product:
                    collect(self.path, {"sources": [FakeSource()]}, account, product))
        self.assertEqual(self.store.feed("Planner")["state"], "ready")
        self.assertEqual(self.client.deleted, ["0"])

    def test_superseded_job_leaves_old_feed_alone(self):
        self.store.setup("Old", ["scheduling"])
        self.store.setup("New", ["scheduling"])
        self.queue.enqueue("ann", "Old")
        consume_one(self.queue, lambda account, product:
                    collect(self.path, {"sources": [FakeSource()]}, account, product))
        self.assertEqual(self.store.feed("Old")["state"], "pending")
        self.assertEqual(self.client.deleted, ["0"])
