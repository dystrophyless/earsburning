"""Scheduled Monid collection: call caps, round robin, shared budget, G2 queue, isolation. No live calls."""
from contextlib import redirect_stderr
from datetime import datetime, timedelta, timezone
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import tempfile
from threading import Barrier, Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from discover import aws_secrets, events, status
from discover.__main__ import main, refresh_all, scheduled, tagged
from discover.feed import Store
from discover.reddit_sources import SourceFailure
from discover.social_schedule import Scheduler, saved_competitors

NOW = datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc)


def tweet(i, text="Looking for a CRM tool"):
    return dict(id=f"x:{i}", url=f"https://x.com/demo/status/{i}", posted="2026-12-18T09:00:00+00:00", text=text)


def logged(output):
    return [json.loads(line) for line in output.getvalue().splitlines() if line.startswith("{")]


class Clock:
    def __init__(self, when=NOW):
        self.when = when

    def __call__(self):
        return self.when


class Base(unittest.TestCase):
    def setUp(self):
        self.db = Path(self.enterContext(tempfile.TemporaryDirectory())) / "test.sqlite"
        self.clock = Clock()
        self.calls = []
        self.log = StringIO()
        self.enterContext(redirect_stderr(self.log))

    def account(self, name, product, phrases):
        Store(self.db, account=name).setup(product, phrases)

    def x(self, cap=20, interval=6 * 3600, result=lambda term: [tweet(len(term))], **kw):
        def search(platform, term):
            self.calls.append((platform, term))
            return result(term)
        return Scheduler(self.db, "x", cap=cap, interval=interval, search=search, clock=self.clock, **kw)


class BudgetTests(Base):
    def test_round_robin_cap_and_next_day(self):
        phrases = [f"phrase {i}" for i in range(25)]
        sched = self.x(result=lambda term: [tweet(i) for i in range(10)])
        sched.tick(phrases)
        # One unit per call: 20 calls, then the cap stops X for the day.
        self.assertEqual(len(self.calls), 20)
        self.assertEqual(sched.used(), 20)
        self.assertEqual([t for _, t in self.calls], phrases[:20])
        sched.tick(phrases)
        self.assertEqual(len(self.calls), 20)
        cap_events = [e for e in logged(self.log) if e["eb_event"] == "x_daily_cap_reached"]
        self.assertEqual(len(cap_events), 1)
        # Next UTC day: the queue resumes with phrases never queried, from a fresh instance.
        self.clock.when = NOW + timedelta(days=1)
        self.calls.clear()
        self.x(cap=100, result=lambda term: []).tick(phrases)
        self.assertEqual([t for _, t in self.calls[:5]], phrases[20:])
        self.assertEqual(len(self.calls), 25)

    def test_respects_interval(self):
        sched = self.x(result=lambda term: [tweet(1), tweet(2, "unrelated")], interval=6 * 3600)
        sched.tick(["CRM"])
        self.assertEqual(sched.used(), 1)
        self.clock.when = NOW + timedelta(hours=5, minutes=59)
        sched.tick(["CRM"])
        self.assertEqual(len(self.calls), 1)
        self.clock.when = NOW + timedelta(hours=6)
        sched.tick(["CRM"])
        self.assertEqual(len(self.calls), 2)

    def test_rejected_key_refunds_and_logs(self):
        def rejected(term):
            raise SourceFailure("monid", "key")
        sched = self.x(result=rejected)
        sched.tick(["CRM", "ERP"])
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(sched.used(), 0)
        entry = [e for e in logged(self.log) if e["eb_event"] == "monid_key_rejected"][0]
        self.assertEqual(entry["source"], "x")
        self.assertTrue(status.read(self.db)["x"]["failing"])
        self.assertEqual(status.read(self.db)["x"]["last_error"], "key")

    def test_spent_budget_logs_once_a_day(self):
        def spent(term):
            raise SourceFailure("monid", "budget")
        self.x(result=spent).tick(["CRM"])
        self.x(result=spent, interval=0).tick(["ERP"])
        entries = [e for e in logged(self.log) if e["eb_event"] == "monid_daily_budget_reached"]
        self.assertEqual(len(entries), 1)
        self.assertEqual(len(self.calls), 2)

    def test_concurrent_instances_share_budget(self):
        phrases = [f"p {i}" for i in range(40)]
        barrier = Barrier(3)

        def run():
            barrier.wait()
            self.x(result=lambda term: [tweet(i) for i in range(10)]).tick(phrases)
        workers = [Thread(target=run) for _ in range(3)]
        for w in workers:
            w.start()
        for w in workers:
            w.join()
        self.assertEqual(len(self.calls), 20)
        self.assertEqual(len({t for _, t in self.calls}), 20)
        self.assertEqual(self.x().used(), 20)


class FeedTests(Base):
    def test_every_saved_product_gets_matches_and_restart_keeps_results(self):
        self.account("ann", "crm", ["CRM"])
        self.account("bob", "erp", ["ERP tool"])
        texts = {"CRM": "Looking for a CRM", "ERP tool": "Which ERP tool do you use?"}
        sched = self.x(result=lambda term: [tweet(len(term), texts[term])])
        options = dict(sources=[sched.source()])
        refresh_all(Store(self.db), None, **options)
        ann, bob = (Store(self.db, account=a).feed(p)["items"] for a, p in (("ann", "crm"), ("bob", "erp")))
        self.assertEqual([(i["platform"], i["matched_terms"]) for i in ann], [("x", ["CRM"])])
        self.assertEqual([(i["platform"], i["matched_terms"]) for i in bob], [("x", ["ERP tool"])])
        self.assertEqual(len(self.calls), 2)
        # A new instance reads stored results without spending the budget again.
        again = self.x()
        refresh_all(Store(self.db), None, sources=[again.source()])
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(len(Store(self.db, account="ann").feed("crm")["items"]), 1)

    def test_empty_threads_is_success(self):
        self.account("ann", "crm", ["CRM"])
        sched = Scheduler(self.db, "threads", search=lambda p, t: [], clock=self.clock)
        refresh_all(Store(self.db), None, sources=[sched.source()])
        self.assertEqual(Store(self.db, account="ann").feed("crm")["state"], "empty")
        self.assertFalse(status.read(self.db)["threads"]["failing"])

    def test_g2_queues_profile_competitors_and_feeds_their_account(self):
        from discover.profile import ProfileStore
        for account, product, rivals in (("ann", "crm", ["Pipedrive", "HubSpot CRM"]), ("bob", "erp", ["Odoo"])):
            self.account(account, product, ["CRM"])
            ProfileStore(self.db, account).confirm(dict(
                confirmed=True, product=product, url=f"https://{product}.example", description="A tool",
                audience=[], capabilities=[{"text": "track deals", "source": "founder"}],
                competitors=[{"text": n, "source": "founder"} for n in rivals],
                phrases=[{"text": "CRM", "source": "founder"}], communities=[{"text": "sales", "source": "founder"}]))
        self.assertEqual(saved_competitors(self.db), ["Pipedrive", "HubSpot CRM", "Odoo"])
        review = dict(id="g2:1", url="https://www.g2.com/products/odoo/reviews/odoo-review-1",
                      posted="2026-12-18T09:00:00+00:00", text="Hard to set up", rating=2, product="Odoo")

        def search(platform, name):
            self.calls.append((platform, name))
            return [review] if name == "Odoo" else []
        sched = Scheduler(self.db, "g2", search=search, clock=self.clock)
        refresh_all(Store(self.db), None, sources=[tagged(sched.source(), "g2")])
        self.assertEqual(sorted(n for _, n in self.calls), ["HubSpot CRM", "Odoo", "Pipedrive"])
        bob = Store(self.db, account="bob").feed("erp")["items"]
        self.assertEqual([(i["id"], i["community"], i["matched_terms"]) for i in bob],
                         [("g2:1", "G2 · Odoo", ["Odoo"])])
        self.assertEqual(Store(self.db, account="ann").feed("crm")["items"], [])

    def test_failing_named_source_keeps_its_posts_and_others_update(self):
        store = Store(self.db)
        store.configure("demo", ["CRM"])
        hn_items = [dict(id="hn:1", posted="2026-12-18T08:00:00+00:00", title="a")]
        reddit_items = [dict(id="reddit:1", posted="2026-12-18T07:00:00+00:00", title="b")]
        store.refresh("demo", sources=[tagged(lambda p, t: hn_items, "hn"),
                                       tagged(lambda p, t: reddit_items, "reddit")])

        def down(p, t):
            raise TimeoutError
        hn_items = [dict(id="hn:2", posted="2026-12-18T09:00:00+00:00", title="c")]
        store.refresh("demo", sources=[tagged(lambda p, t: hn_items, "hn"), tagged(down, "reddit")])
        feed = store.feed("demo")
        self.assertEqual(feed["state"], "ready")
        self.assertEqual([i["id"] for i in feed["items"]], ["hn:2", "reddit:1"])
        self.assertEqual(status.read(self.db)["reddit"]["last_error"], "TimeoutError")
        self.assertIn("source_failed", [e["eb_event"] for e in logged(self.log)])


class StartupTests(Base):
    def test_missing_secret_is_logged_without_value_and_server_starts(self):
        env = {k: v for k, v in os.environ.items() if k != "MONID_API_KEY"}
        env.update(MONID_SECRET_ID="earsburning/monid", AWS_REGION="eu-central-1")
        with patch.dict(os.environ, env, clear=True), patch.dict("discover.reddit_sources._KEYS", clear=True), \
             patch.object(aws_secrets.Client, "get", side_effect=aws_secrets.SecretError("denied")), \
             patch("sys.argv", ["discover", "--auth", "--db", str(self.db), "--sources", "hn,x"]), \
             patch("discover.__main__.Thread"), patch("discover.__main__.ThreadingHTTPServer") as server, \
             patch("sys.stdout", StringIO()):
            main()
        server.return_value.__enter__.return_value.serve_forever.assert_called_once()
        self.assertIn("monid_key_rejected", [e["eb_event"] for e in logged(self.log)])
        entry = [e for e in logged(self.log) if e["eb_event"] == "source_secret_missing"][0]
        self.assertEqual((entry["source"], entry["secret"]), ("monid", "earsburning/monid"))

    def test_sources_from_environment_and_scheduled_wrapper(self):
        with patch.dict(os.environ, {"EB_LINKEDIN_DAILY_CAP": "30", "EB_LINKEDIN_INTERVAL_SECONDS": "60"}):
            source = scheduled("linkedin", self.db, [], os.environ)
        self.assertEqual(source.prefix, "linkedin")
        self.assertEqual(set(events.ALARMED),
                         {"monid_key_rejected", "monid_daily_budget_reached", "source_secret_missing"})

    def test_collection_sources_schedule_social_and_name_others(self):
        from discover.__main__ import collection_sources
        sources = collection_sources(["hn", "x", "g2"], self.db, {})
        self.assertEqual([s.prefix for s in sources], ["hn", "x", "g2"])
        self.assertTrue(sources[2].per_account)
        self.assertIn("social_phrases", self.db.read_bytes().decode("latin-1"))

    def test_migration_creates_schedule_tables(self):
        sql = (Path(__file__).with_name("migrations") / "0002_social_schedule.sql").read_text()
        for table in ("social_budget", "social_phrases", "source_status"):
            self.assertIn(f"CREATE TABLE IF NOT EXISTS {table}", sql)

    def test_status_command(self):
        status.record(self.db, "x", "HTTP 429")
        out = StringIO()
        with patch("sys.argv", ["discover", "--source-status", "--db", str(self.db)]), \
             patch("sys.stdout", out):
            main()
        self.assertEqual(json.loads(out.getvalue())["x"]["last_error"], "HTTP 429")


class SecretsClientTests(unittest.TestCase):
    def test_signed_get_and_put_with_task_role(self):
        seen = []

        def opener(request, timeout):
            if isinstance(request, str):
                return BytesIO(json.dumps({"AccessKeyId": "AKID", "SecretAccessKey": "SK", "Token": "ST",
                                           "Expiration": "2026-12-18T12:00:00Z"}).encode())
            seen.append(request)
            return BytesIO(json.dumps({"SecretString": "value"}).encode())
        client = aws_secrets.Client(environ={"AWS_REGION": "eu-central-1",
                                             "AWS_CONTAINER_CREDENTIALS_RELATIVE_URI": "/v2/creds"},
                                    opener=opener, clock=lambda: NOW)
        self.assertEqual(client.get("earsburning/x"), "value")
        client.put("earsburning/threads", "secret")
        self.assertEqual(seen[0].full_url, "https://secretsmanager.eu-central-1.amazonaws.com/")
        self.assertEqual(seen[0].get_header("X-amz-target"), "secretsmanager.GetSecretValue")
        self.assertEqual(seen[1].get_header("X-amz-target"), "secretsmanager.PutSecretValue")
        auth = seen[0].unredirected_hdrs["Authorization"]
        self.assertIn("Credential=AKID/20261218/eu-central-1/secretsmanager/aws4_request", auth)
        self.assertEqual(seen[0].get_header("X-amz-security-token"), "ST")

    def test_errors_hide_details(self):
        def opener(request, timeout):
            raise HTTPError("https://x", 400, "Bad", {}, None)
        client = aws_secrets.Client(environ={"AWS_REGION": "eu-central-1", "AWS_ACCESS_KEY_ID": "a",
                                             "AWS_SECRET_ACCESS_KEY": "b"}, opener=opener)
        with self.assertRaises(aws_secrets.SecretError) as caught:
            client.get("id")
        self.assertEqual(str(caught.exception), "Secrets Manager GetSecretValue failed: HTTPError 400")


if __name__ == "__main__":
    unittest.main()
