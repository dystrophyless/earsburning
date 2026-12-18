"""The Monid key from Secrets Manager and the Reddit scheduler in the SQS worker (#230)."""
from threading import Event
import unittest
from unittest import mock

from discover import reddit_sources as rs, worker


class Secrets:
    def __init__(self, value="monid-secret-value", error=None):
        self.value, self.error, self.calls = value, error, []

    def get(self, secret_id):
        self.calls.append(secret_id)
        if self.error:
            raise self.error
        return self.value + "\n"


class MonidKeyTests(unittest.TestCase):
    def setUp(self):
        rs._KEYS.clear()
        self.addCleanup(rs._KEYS.clear)

    def test_an_explicit_key_wins_and_reads_no_secret(self):
        secrets = Secrets()
        self.assertEqual(rs.monid_key({"MONID_API_KEY": " k ", "MONID_SECRET_ID": "s"}, secrets=secrets), "k")
        self.assertEqual(secrets.calls, [])

    def test_no_key_and_no_secret_id_is_empty(self):
        self.assertEqual(rs.monid_key({}, secrets=Secrets()), "")

    def test_the_secret_is_read_once_an_hour(self):
        secrets, now = Secrets(), [0]
        env = {"MONID_SECRET_ID": "earsburning/dev/monid-key"}
        self.assertEqual(rs.monid_key(env, lambda: now[0], secrets), "monid-secret-value")
        now[0] = rs.KEY_TTL - 1
        rs.monid_key(env, lambda: now[0], secrets)
        self.assertEqual(len(secrets.calls), 1)
        now[0] = rs.KEY_TTL + 1
        rs.monid_key(env, lambda: now[0], secrets)
        self.assertEqual(secrets.calls, ["earsburning/dev/monid-key"] * 2)

    def test_a_failed_read_is_logged_without_the_value_and_gives_no_key(self):
        secrets = Secrets(error=RuntimeError("monid-secret-value"))
        with self.assertLogs("discover.reddit", "WARNING") as logs:
            self.assertEqual(rs.monid_key({"MONID_SECRET_ID": "s"}, secrets=secrets), "")
        self.assertNotIn("monid-secret-value", "\n".join(logs.output))
        self.assertIn("RuntimeError", "\n".join(logs.output))

    def test_a_client_without_a_key_resolves_it_on_first_use(self):
        with mock.patch.object(rs, "monid_key", return_value="") as resolve:
            client = rs.MonidClient(opener=lambda *a, **k: self.fail("no request without a key"))
            with self.assertRaises(rs.SourceFailure) as caught:
                client.run("anyapi", "/x", {"body": {}}, 0.001)
        self.assertEqual(caught.exception.reason, "key")
        resolve.assert_called_once_with()


class ServerRedditTests(unittest.TestCase):
    def test_only_a_server_without_a_queue_collects_reddit(self):
        from discover.__main__ import server_collects_reddit
        self.assertTrue(server_collects_reddit(["hn", "reddit"], None))
        self.assertFalse(server_collects_reddit(["hn", "reddit"], object()))
        self.assertFalse(server_collects_reddit(["hn"], None))


class WorkerRedditTests(unittest.TestCase):
    def test_no_reddit_starts_nothing(self):
        self.assertIsNone(worker.start_reddit(["hn"], "db", lambda a, p: None, Event(),
                                              scheduler=lambda *a, **k: self.fail("started"),
                                              thread=lambda **k: self.fail("started")))

    def test_reddit_starts_one_daemon_scheduler_that_refreshes_changed_products(self):
        made, started = {}, []

        class Scheduler:
            def __init__(self, path, on_update):
                made.update(path=path, on_update=on_update)

            def run(self, stop):
                pass

        class Thread:
            def __init__(self, target, args, daemon):
                made.update(target=target, args=args, daemon=daemon)

            def start(self):
                started.append(1)

        refreshed, stop = [], Event()
        worker.start_reddit(["hn", "reddit"], "postgresql://db", lambda a, p: refreshed.append((a, p)), stop,
                            scheduler=Scheduler, thread=Thread)
        self.assertEqual((made["path"], made["args"], made["daemon"], started), ("postgresql://db", (stop,), True, [1]))
        made["on_update"]("ann", "Planner")
        self.assertEqual(refreshed, [("ann", "Planner")])

    def test_a_failed_refresh_is_logged_and_does_not_raise(self):
        captured = {}

        class Scheduler:
            def __init__(self, path, on_update):
                captured["on_update"] = on_update

            def run(self, stop):
                pass

        def refresh(account, product):
            raise OSError("down")
        worker.start_reddit(["reddit"], "db", refresh, Event(), scheduler=Scheduler,
                            thread=lambda **k: mock.Mock())
        with self.assertLogs("discover.worker", "WARNING") as logs:
            captured["on_update"]("ann", "Planner")
        self.assertIn("OSError", logs.output[0])


if __name__ == "__main__":
    unittest.main()
