import json
import os
import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from discover import fit, worker
from discover.fit_openrouter import OpenRouterClient, ROUTE_PATH
from discover.profile import ProfileStore
from discover.test_fit_openrouter import KEY, completion
from discover.test_fit_refresh import RequestProvider, setup_store
from discover.test_scoring import post
from discover.test_work_queue import FakeSQS
from discover.work_queue import WorkQueue


def run_worker(path, jobs, source, gateway, *, enabled=True, key=KEY):
    """Run the worker entry point through real message handling and stop when drained."""
    client = FakeSQS()
    queue = WorkQueue("fake-url", client)
    for account, product in jobs:
        queue.enqueue(account, product)
    argv = ["discover.worker", *(["--fit-check"] if enabled else [])]
    boundaries = [gateway.call_count]
    receive, delete = queue.receive, queue.delete
    received = 0

    def receive_or_stop():
        nonlocal received
        if received == len(jobs):
            register_signal.call_args.args[1]()
            return None
        received += 1
        return receive()

    def acknowledge(receipt):
        delete(receipt)
        boundaries.append(gateway.call_count)

    with (
        patch.dict(os.environ, EB_DATABASE_URL=str(path), EB_COLLECTION_SOURCES="hn", QUEUE_URL="fake-url"),
        patch("sys.argv", argv),
        patch.object(worker.logging, "basicConfig"),
        redirect_stderr(StringIO()),
        patch.object(worker.signal, "signal") as register_signal,
        patch.object(worker.WorkQueue, "connect", return_value=queue),
        patch.object(worker, "collection_sources", return_value=[source]),
        patch.object(worker.scoring, "provider_from_env", return_value=RequestProvider()),
        patch.object(queue, "receive", side_effect=receive_or_stop),
        patch.object(queue, "delete", side_effect=acknowledge),
        patch("discover.fit_openrouter.build_opener", return_value=Mock(open=gateway)),
    ):
        if key is None:
            os.environ.pop("OPENROUTER_API_KEY", None)
        else:
            os.environ["OPENROUTER_API_KEY"] = key
        worker.main()
    if len(client.deleted) != len(jobs):
        raise AssertionError(f"Worker acknowledged {len(client.deleted)} of {len(jobs)} messages")
    requests = [json.loads(call.args[0].data) for call in gateway.call_args_list]
    return [requests[start:end] for start, end in zip(boundaries, boundaries[1:])]


def public_input(request):
    return json.loads(request["messages"][1]["content"])


class QueueFitTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "feed.sqlite3"
        self.ann = setup_store(self.path, "ann", description="Ann schedules posts.")
        self.job = ("ann", "Planner")

    def test_worker_requires_flag_key_and_valid_route(self):
        item = post("one", "Need a scheduler")
        gateway = Mock(side_effect=AssertionError("Disabled fit check must never call the provider"))
        for enabled, key in ((False, KEY), (True, None)):
            with self.subTest(enabled=enabled):
                self.assertEqual(run_worker(self.path, [self.job], lambda *_: [item], gateway,
                                            enabled=enabled, key=key), [[]])
                self.assertEqual(self.ann.feed("Planner")["state"], "ready")

        invalid_route = self.path.parent / "private-route-sentinel.json"
        invalid_route.write_text('{"model":"private-model-sentinel"}', encoding="utf-8")
        original = OpenRouterClient.from_env
        with (
            patch.object(OpenRouterClient, "from_env",
                         side_effect=lambda env: original(env, route_path=invalid_route)),
            self.assertLogs("discover.fit_cache", "ERROR") as logs,
        ):
            self.assertEqual(run_worker(self.path, [self.job], lambda *_: [item], gateway), [[]])
        self.assertEqual(logs.output, ["ERROR:discover.fit_cache:Fit check configuration error (invalid_route_config)"])
        self.assertEqual(self.ann.feed("Planner")["state"], "ready")
        gateway.assert_not_called()

    def test_budget_redelivery_and_account_product_isolation(self):
        bob = setup_store(self.path, "bob", product="Calendar", description="Bob manages calendars.")
        bob.setup("Calendar", ["calendar"])
        posts = [
            dict(post(str(i), f"Need scheduling {i}", "See https://example.test/post?secret=query-sentinel", hours=i),
                 author="author-sentinel")
            for i in range(24)
        ]
        ineligible = dict(post("noise", "Just sharing an update"), id="below")

        def respond(request, **_):
            data = public_input(json.loads(request.data))
            if data["title"] == posts[0]["title"] and gateway.call_count == 1:
                return completion(content="malformed")
            return completion()

        gateway = Mock(side_effect=respond)
        jobs = [self.job, self.job, self.job, ("bob", "Calendar")]
        first, retry, warm, other = run_worker(
            self.path, jobs, lambda *_: [posts[0], *posts, ineligible], gateway,
        )

        def titles(batch):
            return [public_input(request)["title"] for request in batch]

        self.assertEqual(titles(first), [item["title"] for item in posts[:20]])
        self.assertEqual(titles(retry), [item["title"] for item in posts[20:]] + [posts[0]["title"]])
        self.assertEqual(warm, [])
        self.assertEqual(titles(other), titles(first))

        route = json.loads(ROUTE_PATH.read_text(encoding="utf-8"))
        for request in first + retry + other:
            self.assertEqual(request["model"], route["model"])
            self.assertEqual(request["provider"], {
                "order": route["providers"], "only": route["providers"],
                "quantizations": route["quantizations"], "max_price": route["max_price"],
                "require_parameters": True, "allow_fallbacks": True,
            })
        for store, batch in ((self.ann, first + retry), (bob, other)):
            facts = fit.confirmed_facts(ProfileStore(self.path, store.account).get())
            for request in batch:
                data = public_input(request)
                self.assertEqual(data, {"title": data["title"], "excerpt": "See https://example.test/post",
                                        "facts": list(facts)})
        self.assertEqual(gateway.call_args.args[0].get_header("Authorization"), f"Bearer {KEY}")


if __name__ == "__main__":
    unittest.main()
