import io
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from unittest import mock

from discover import pages, profile
from discover.facts import FactStore
from discover.aws_secrets import SecretError
from discover.model import DEFAULT_MODEL, DEFAULT_URL, Model, ModelError

DRAFT = {
    "capabilities": ["Schedules posts", "Exports reports"],
    "limits": ["Not a CRM"],
    "plans": [{"name": "Pro", "price": "$20/mo"}],
    "audience": ["Solo founders"],
    "competitors": ["Buffer"],
    "phrases": ["post scheduler", "social media tool", "schedule tweets"],
    "communities": ["r/SaaS", "startups", "smallbusiness", "marketing", "Entrepreneur"],
}


class FakeModel:
    def __init__(self, reply):
        self.reply, self.prompts = reply, []

    def complete(self, system, user, max_tokens=1500):
        self.prompts.append(user)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply if isinstance(self.reply, str) else json.dumps(self.reply)


def confirmed(**changes):
    data = {"product": "Planner", "url": "https://example.com", "description": "A scheduler", "confirmed": True,
            "capabilities": [{"text": "Schedules posts", "source": "product page"}],
            "limits": [], "plans": [{"text": "Pro", "price": "$20/mo", "source": "founder"}],
            "audience": [], "competitors": [],
            "phrases": [{"text": "post scheduler", "source": "founder"}],
            "communities": [{"text": "SaaS", "source": "founder"}]}
    data.update(changes)
    return data


def chat(text, finish="stop"):
    return {"choices": [{"message": {"role": "assistant", "content": text}, "finish_reason": finish}]}


class FakeSecrets:
    def __init__(self, value=None, error=None):
        self.value, self.error, self.ids = value, error, []

    def __call__(self, environ=None):
        return self

    def get(self, secret_id):
        self.ids.append(secret_id)
        if self.error:
            raise self.error
        return self.value


class ModelAdapterTests(unittest.TestCase):
    def test_from_env_needs_a_key_and_defaults_the_model(self):
        self.assertIsNone(Model.from_env({}))
        self.assertIsNone(Model.from_env({"EB_MODEL_ID": "m"}))
        self.assertIsNone(Model.from_env({"EB_MODEL_KEY": "k"}))
        model = Model.from_env({"OPENROUTER_API_KEY": "k"})
        self.assertEqual((model.model_id, model.url), (DEFAULT_MODEL, DEFAULT_URL))
        self.assertEqual(DEFAULT_URL, "https://openrouter.ai/api/v1/chat/completions")
        model = Model.from_env({"OPENROUTER_API_KEY": "k", "EB_MODEL_ID": "m", "EB_MODEL_URL": "https://x.example"})
        self.assertEqual((model.model_id, model.url), ("m", "https://x.example"))

    def test_from_env_reads_the_key_from_secrets_manager_once(self):
        fake = FakeSecrets(" sm-key\n")
        with mock.patch("discover.aws_secrets.Client", fake):
            model = Model.from_env({"OPENROUTER_SECRET_ID": "eb/openrouter", "EB_MODEL_ID": "m"})
        self.assertEqual((model.model_id, model._key, fake.ids), ("m", "sm-key", ["eb/openrouter"]))
        with mock.patch("discover.aws_secrets.Client", fake):
            Model.from_env({"OPENROUTER_API_KEY": "k", "OPENROUTER_SECRET_ID": "eb/openrouter"})
        self.assertEqual(fake.ids, ["eb/openrouter"])  # an explicit key skips Secrets Manager

    def test_secret_failure_means_no_model_and_no_value_printed(self):
        fake = FakeSecrets(error=SecretError("Secrets Manager GetSecretValue failed: HTTPError 403"))
        out = io.StringIO()
        with mock.patch("discover.aws_secrets.Client", fake), redirect_stdout(out):
            self.assertIsNone(Model.from_env({"OPENROUTER_SECRET_ID": "eb/openrouter"}))
        self.assertEqual(out.getvalue().count("\n"), 1)
        self.assertNotIn("eb/openrouter", out.getvalue())

    def test_complete_sends_openrouter_chat_request_and_hides_key(self):
        seen = {}

        def post(url, headers, body, timeout):
            seen.update(url=url, headers=headers, body=body)
            return chat("hello")

        model = Model("m1", "secret-key", post=post)
        self.assertEqual(model.complete("sys", "page text"), "hello")
        self.assertEqual(seen["url"], DEFAULT_URL)
        self.assertEqual(seen["headers"]["Authorization"], "Bearer secret-key")
        self.assertEqual(seen["headers"]["X-Title"], "earsburning")
        self.assertEqual(seen["body"], {"model": "m1", "max_tokens": 16000, "messages": [
            {"role": "system", "content": "sys"}, {"role": "user", "content": "page text"}]})
        self.assertNotIn("secret-key", json.dumps(seen["body"]))
        self.assertNotIn("secret-key", repr(model))

    def test_failures_use_fixed_messages(self):
        def post(*args):
            raise OSError("secret-key page text leaked")

        with self.assertRaises(ModelError) as caught:
            Model("m1", "secret-key", post=post).complete("s", "page text")
        self.assertNotIn("secret", str(caught.exception))
        for reply in ({"choices": []}, {"error": {"message": "bad model"}}, chat(None), chat("  "),
                      {"choices": [{"message": {"content": [1]}}]}):
            with self.assertRaises(ModelError, msg=str(reply)):
                Model("m1", "k", post=lambda *a, r=reply: r).complete("s", "u")

    def test_cut_off_replies_are_not_parsed(self):
        with self.assertRaises(ModelError) as caught:
            Model("m1", "k", post=lambda *a: chat('{"capabilities": ["a"', "length")).complete("s", "u")
        self.assertIn("output budget", str(caught.exception))
        self.assertEqual(Model("m1", "k", post=lambda *a: chat("ok", "stop")).complete("s", "u"), "ok")


class DraftTests(unittest.TestCase):
    def test_parse_draft_normalizes_and_tags_source(self):
        draft = profile.parse_draft("```json\n" + json.dumps(DRAFT) + "\n```", "product page")
        self.assertEqual([i["text"] for i in draft["communities"]],
                         ["SaaS", "startups", "smallbusiness", "marketing", "Entrepreneur"])
        self.assertEqual(draft["plans"], [{"text": "Pro", "price": "$20/mo", "source": "product page"}])
        self.assertTrue(all(i["source"] == "product page" for n in draft for i in draft[n]))

    def test_unusable_output_is_rejected(self):
        for bad in ("not json", "[]", json.dumps({**DRAFT, "communities": ["a_b", "SaaS"]}),
                    json.dumps({**DRAFT, "capabilities": []}), json.dumps({**DRAFT, "phrases": "x"})):
            with self.assertRaises(ModelError, msg=bad[:40]):
                profile.parse_draft(bad, "founder")

    def test_start_uses_page_text_and_falls_back_to_description(self):
        model = FakeModel(DRAFT)
        result = profile.start(None, {"product": "P", "url": "https://x.example", "description": "desc"},
                               model, lambda url: "PAGE TEXT")
        self.assertTrue(result["page"])
        self.assertIn("PAGE TEXT", model.prompts[0])
        self.assertEqual(result["draft"]["capabilities"][0]["source"], "product page")

        def broken(url):
            raise pages.PageError("Could not fetch the page")

        model = FakeModel(DRAFT)
        result = profile.start(None, {"product": "P", "url": "https://x.example", "description": "desc"},
                               model, broken)
        self.assertEqual((result["page"], result["page_failed"]), (False, True))
        self.assertNotIn("Public page text", model.prompts[0])
        self.assertEqual(result["draft"]["capabilities"][0]["source"], "founder")

    def test_failed_page_without_description_is_an_error(self):
        def broken(url):
            raise pages.PageError("x")

        with self.assertRaises(ValueError):
            profile.start(None, {"product": "P", "url": "https://x.example"}, FakeModel(DRAFT), broken)

    def test_without_model_there_is_no_draft(self):
        result = profile.start(None, {"product": "P", "description": "d"}, None, lambda url: "")
        self.assertEqual((result["model"], result["draft"]), (False, None))

    def test_model_failure_leaves_manual_path(self):
        result = profile.start(None, {"product": "P", "description": "d"}, FakeModel(ModelError("x")), None)
        self.assertIsNone(result["draft"])
        self.assertTrue(result["model_failed"])

    def test_input_validation(self):
        for bad in ({}, {"product": "P"}, {"product": "P", "url": "ftp://x.example"},
                    {"product": "P", "description": "x" * 1001}, {"product": 5, "description": "d"},
                    {"product": "x" * 81, "description": "d"}, {"url": "  "}):
            with self.assertRaises(ValueError, msg=str(bad)):
                profile.parse_input(bad)
        self.assertEqual(profile.parse_input({"url": "https://x.example"}), ("", "https://x.example", ""))
        self.assertEqual(profile.parse_input({"product": " ", "description": "d"}), ("", "", "d"))

    def test_url_only_draft_returns_model_name_description_and_competitors(self):
        model = FakeModel({**DRAFT, "product": "  Planner\nApp ", "description": "Schedules posts for founders. " * 20})
        result = profile.start(None, {"url": "https://x.example"}, model, lambda url: "Planner App page")
        self.assertIn("Product name: (not given)", model.prompts[0])
        self.assertEqual(result["details"]["product"], "Planner App")
        self.assertLessEqual(len(result["details"]["description"]), 300)
        self.assertTrue(result["details"]["description"].startswith("Schedules posts"))
        self.assertEqual([c["text"] for c in result["draft"]["competitors"]], ["Buffer"])
        self.assertIn("product", profile.SYSTEM)
        self.assertIn("never invent a name", profile.SYSTEM)

    def test_founder_name_and_description_win_and_unknown_name_is_empty(self):
        model = FakeModel({**DRAFT, "product": "Model Name", "description": "Model text"})
        result = profile.start(None, {"product": "Mine", "url": "https://x.example", "description": "My text"},
                               model, lambda url: "page")
        self.assertEqual(result["details"], {"product": "Mine", "description": "My text"})
        result = profile.start(None, {"url": "https://x.example"}, FakeModel(DRAFT), lambda url: "page")
        self.assertEqual(result["details"], {"product": "", "description": ""})
        result = profile.start(None, {"url": "https://x.example"}, FakeModel({**DRAFT, "product": 7}),
                               lambda url: "page")
        self.assertEqual(result["details"]["product"], "")

    def test_no_draft_means_no_details(self):
        self.assertIsNone(profile.start(None, {"description": "d"}, None, None)["details"])
        self.assertIsNone(profile.start(None, {"description": "d"}, FakeModel("junk"), None)["details"])

    def test_saving_still_requires_a_product_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = profile.ProfileStore(os.path.join(tmp, "d.sqlite"), "ann")
            for name in ("", None):
                with self.assertRaises(ValueError):
                    store.confirm(confirmed(product=name))


class PageTests(unittest.TestCase):
    def test_extract_text_skips_scripts_and_truncates(self):
        html = "<head><title>T</title></head><body><script>evil()</script><p>Hello <b>world</b></p>" + "x" * 20000
        text = pages.extract_text(html)
        self.assertTrue(text.startswith("Hello world"))
        self.assertNotIn("evil", text)
        self.assertLessEqual(len(text), pages.MAX_TEXT)

    def test_private_and_odd_addresses_are_refused(self):
        for url in ("http://127.0.0.1/", "http://10.0.0.5/x", "http://[::1]/", "http://169.254.169.254/",
                    "file:///etc/passwd", "ftp://example.com/", "http://user:pw@example.com/", "https:///x"):
            with self.assertRaises(pages.PageError, msg=url):
                pages.check_url(url)

    def serve(self, body, kind):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", kind)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}/"

    def test_fetch_reads_html_and_rejects_other_types_and_size(self):
        with mock.patch.object(pages, "check_url"):
            self.assertEqual(pages.fetch(self.serve(b"<p>Hi there</p>", "text/html")), "Hi there")
            with self.assertRaises(pages.PageError):
                pages.fetch(self.serve(b"\x89PNG", "image/png"))
            with self.assertRaises(pages.PageError):
                pages.fetch(self.serve(b"<script>x</script>", "text/html"))
            big = pages.fetch(self.serve(b"<p>" + b"a" * 1_000_000, "text/html"))
            self.assertEqual(len(big), pages.MAX_TEXT)


class ProfileStoreTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "d.sqlite")

    def test_unconfirmed_or_invalid_profiles_store_nothing(self):
        store = profile.ProfileStore(self.path, "ann")
        for bad in (confirmed(confirmed=False), {k: v for k, v in confirmed().items() if k != "confirmed"},
                    confirmed(capabilities=[]), confirmed(phrases=[]), confirmed(communities=[]),
                    confirmed(communities=[{"text": "not valid!", "source": "founder"}]),
                    confirmed(capabilities=[{"text": "x", "source": "model"}]),
                    confirmed(plans=[{"text": "Pro", "source": "founder"}]),
                    confirmed(phrases=[{"text": "a", "source": "founder"}, {"text": "A", "source": "founder"}]),
                    confirmed(communities=[{"text": f"sub{i}", "source": "founder"} for i in range(16)])):
            with self.assertRaises(ValueError):
                store.confirm(bad)
        self.assertIsNone(store.get())

    def test_confirm_stores_facts_with_source_and_date_and_survives_restart(self):
        saved = profile.ProfileStore(self.path, "ann").confirm(confirmed())
        self.assertEqual(saved["plans"][0]["price"], "$20/mo")
        reopened = profile.ProfileStore(self.path, "ann").get()
        self.assertEqual(reopened, saved)
        capability = reopened["capabilities"][0]
        self.assertEqual((capability["source"], len(capability["dated"])), ("product page", 10))
        facts = FactStore(self.path).facts("profile:ann:1")
        self.assertEqual({f["kind"] for f in facts}, {"capability", "plan", "phrase", "community"})
        self.assertTrue(all(f["source"] in profile.SOURCES and f["dated"] for f in facts))

    def test_edit_removes_items_and_keeps_dates_of_unchanged_ones(self):
        store = profile.ProfileStore(self.path, "ann")
        store.confirm(confirmed(capabilities=[{"text": "A", "source": "founder"}, {"text": "B", "source": "founder"}]))
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE product_facts SET dated='2026-01-02' WHERE name='A'")
        edited = store.confirm(confirmed(capabilities=[{"text": "A", "source": "founder"},
                                                       {"text": "C", "source": "founder"}]))
        self.assertEqual([(c["text"], c["dated"] == "2026-01-02") for c in edited["capabilities"]],
                         [("A", True), ("C", False)])

    def test_accounts_are_isolated(self):
        profile.ProfileStore(self.path, "ann").confirm(confirmed(product="Ann"))
        bob = profile.ProfileStore(self.path, "bob")
        self.assertIsNone(bob.get())
        bob.confirm(confirmed(product="Bob"))
        self.assertEqual(profile.ProfileStore(self.path, "ann").get()["product"], "Ann")
        self.assertEqual(bob.get()["product"], "Bob")

    def test_old_fact_tables_are_widened(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript("""CREATE TABLE product_facts (
                seq INTEGER PRIMARY KEY AUTOINCREMENT, product TEXT NOT NULL,
                kind TEXT NOT NULL CHECK (kind IN ('audience', 'task', 'capability', 'limit')),
                name TEXT NOT NULL, value TEXT NOT NULL, source TEXT NOT NULL, dated TEXT NOT NULL, saved TEXT NOT NULL);
                INSERT INTO product_facts VALUES (1, 'old', 'limit', 'n', 'v', 's', '2026-01-01', 't');""")
        store = FactStore(self.path)
        self.assertEqual(store.facts("old")[0]["name"], "n")
        store.save("old", [{"kind": "community", "name": "SaaS", "value": "SaaS", "source": "founder",
                            "dated": "2026-01-01"}])
        FactStore(self.path)  # a second open must not rebuild again
        self.assertEqual(len(store.facts("old")), 2)


if __name__ == "__main__":
    unittest.main()
