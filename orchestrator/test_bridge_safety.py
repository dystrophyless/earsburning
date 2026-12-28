"""Offline tests for the bridge text rules and fixed replies."""
import base64
import random
import string
import time
import unittest

from orchestrator.bridge import textsafety

# Fake credentials are assembled at run time so secret scanners ignore this file.
SECRETS = {
    "github token": "ghp_" + "a1B2" * 8,
    "github fine token": "github_pat_" + "a1B2" * 6,
    "sk key": "sk-" + "proj-" + "a1B2" * 4,
    "aws key": "AKIA" + "ABCD1234" * 2,
    "telegram token": "123456789:" + "AAbb" * 8,
    "jwt": "eyJ" + "hbGciOi" + "." + "eyJzdWIi" + "." + "c2lnbmF0",
    "token assignment": "token=" + "value",
    "key assignment": "API_KEY: " + "hunter2",
    "password assignment": "password = " + "hunter2",
    "quoted assignment": '"client_secret": "' + 'abc"',
    "authorization": "Authorization: " + "Basic abc",
    "bearer": "Bearer " + "abc.def-123",
    "private key": "-----BEGIN RSA " + "PRIVATE KEY-----",
    "url credentials": "https://user:" + "pass@example.com/x",
    "email": "someone" + "@example.com",
    "long random": "a1b2c3d4" * 4,
    "stripe live": "sk_" + "live_" + "a1B2" * 6,
    "stripe test": "sk_" + "test_" + "a1B2" * 6,
    "stripe restricted": "rk_" + "live_" + "a1B2" * 6,
    "slack": "xox" + "b-1234567890-" + "abcdefgh",
    "gitlab": "glpat-" + "a1B2" * 5,
    "google": "AIza" + "Sy" + "a1B2" * 8,
    "base64 secret": "wJalrXUtnFEMI/K7MDENG/" + "bPxRfiCYEXAMPLEKEY",
    "letters only": "qZkTnBwXjRmVpLcHsGdF" + "yNaQeUoIzKtMbWxJ",
    "pwd": "pwd=" + "hunter2",
    "pass": "pass: " + "hunter2",
    "db pass": "DB_PASS=" + "hunter2",
    "passphrase": "passphrase: " + "x1y2",
    "credentials": "credentials: " + "bob/hunter2",
    "qualified": "password (prod): " + "hunter2",
    "bold": "**password**: " + "hunter2",
    "bold colon": "**Password:** " + "hunter2",
    "backticks": "`pwd` = " + "`hunter2`",
    "emphasis qualifier": "_token_ (old, staging) = " + "abc",
    "suffixed": "PASSWORD_PROD=" + "hunter2",
    "arrow": "password -> " + "hunter2",
    "russian instrumental": "паролем: " + "hunter2",
    "russian genitive": "пароля (прод): " + "hunter2",
    "russian bold": "**Пароль**: " + "hunter2",
    "lower letters": "qzktnbwxjrmvplchsgdfynaqeuoizktmbw",
    "upper letters": "QZKTNBWXJRMVPLCHSGDFYNAQEUOIZKTMBW",
    "slack webhook": "https://hooks.slack.com/" + "services/T000/B000/abcDEF",
    "discord webhook": "https://discord.com/api/" + "webhooks/123/abc",
    "pass-phrase": "my pass-phrase: " + "abc1",
    "bracketed": "пароль [прод]: " + "x1",
    "long suffix": "secret_key_base: " + "x1",
    "words for db": "password for db: " + "hunter2",
    "words for prod": "The database password for prod: " + "hunter2",
    "words equals": "db password for staging = " + "hunter2",
    "words bot": "token for the bot: " + "abc123",
    "words linking": "The password is: " + "hunter2",
    "words stripe": "API key for Stripe: " + "abc123",
    "words plain equals": "secret key for stripe = " + "abc",
    "words mixed case": "token for the bot: " + "qwErtY",
    "words markdown": "**password** for `db`: " + "hunter2",
    "russian from": "пароль от базы: " + "hunter2",
    "russian for": "пароль для прода: " + "hunter2",
    "russian of": "пароль базы: " + "hunter2",
    "russian bot": "токен бота: " + "abc123",
    "russian api": "ключ от API: " + "abc123",
    "russian password": "пароль: " + "hunter2",
    "russian token": "Токен=" + "hunter2",
    "russian key": "мой ключ: " + "hunter2",
    "russian secret": "секрет : " + "hunter2",
}

UNSAFE = [
    "secret\tdocs", "secret\ndocs", "secret\r\ndocs",
    "api\tkey docs", "api\nkey docs", "api key\tdocs", "api key\ndocs",
    "secret do#cs", "se#cret value", "v#1.2.3.4",
    "1.2.3.4", "1.2.3.4?x", "1.2.3.4+build", "1.2.3.4=abc", "1.2.3.4%2Fadmin",
    "v1.2026.3.4", "1.2.3456.4",
    "secret docs token=value", "secret rotation and secret here",
    "secret", "my api_key is here", "api-key", "apikey", "ｓｅｃｒｅｔ here",
    "sec\u200bret",
]

SPLITTERS = ["\u2028", "\u2029", "\v", "\f", "\x85"]

ORDINARY = [
    "Fix secret rotation docs",
    "Fix Issue #42 and #317",
    'Rename the "Save" button to \'Store\' in `app.py`',
    "Update README.md and discover/__main__.py",
    "See https://github.com/dystrophyless/earsburning/pull/1?tab=files",
    "Show how many token are left and why the token expires",
    "Add API key management and a secret scanning section",
    "Bump to version 1.2.3",
    "Добавь фильтр в поиск",
    "Use merge sort for the list",
    "Explain the merge sort in the docs",
    "Edit app/src/screens/HomeScreen/DiscoverFeedScreen.tsx",
    "Rename src/components/ui/PrimaryButton/PrimaryButton.module.css",
    "Fix getUserAuthenticationTokenFromRequestHeader",
    "Push branch issue-317/AddTelegramPhoneBridgeSupport for #317",
    "Attach Screenshot_2026-12-23-at-10-15-30-AM-HomeScreen.png",
    "Read docs/adr/0001-ADR-Use-SQLite-For-State.md and infra/cicd/README.md",
    "Open https://www.figma.com/design/AbC123xyZ/Phone-Bridge-Screens?node-id=1-2",
    "Ключевые слова: поиск и фильтр",
    "Fix the compass: it points south",
    "The tests pass and the form is valid",
    "Ключевые слова: поиск",
    "The key question is: which screen comes first?",
    "The key question is: do we need this",
    "The key point is: make search faster",
    "The key change is: users see results first",
    "The key metric is: 30% of visits",
    "Acceptance criteria: the token is refreshed",
    "Fix the token refresh: it fails",
    "Fix the password reset form: Add validation",
    "The keyboard shortcut for search: Ctrl",
    "The token page for users: https://example.com/a1",
    "x" * 900,
    "See https://docs.python.org/3/library/re.html#regular-expression-syntax",
]


class CheckInputTests(unittest.TestCase):
    def test_secrets_fail_both_checks(self):
        for name, value in SECRETS.items():
            with self.subTest(name):
                self.assertEqual(textsafety.check_input(f"please use {value} now"), "unsafe")
                self.assertTrue(textsafety.has_secret(f"please use {value} now"))

    def test_random_samples_fail(self):
        source = random.Random(317)
        url_safe = string.ascii_letters + string.digits + "-_"
        samples = []
        for _ in range(200):
            samples.append(base64.b64encode(source.randbytes(30)).decode())
            samples.append("".join(source.choices(url_safe, k=43)))
            samples.append("".join(source.choices(string.ascii_letters, k=36)))
            samples.append("".join(source.choices(string.ascii_lowercase, k=32)))
            samples.append("".join(source.choices(string.ascii_uppercase, k=40)))
        missed = [s for s in samples if not textsafety.has_secret(f"use {s} here")]
        passed = [s for s in samples if textsafety.check_input(f"use {s} here") is None]
        self.assertEqual((missed, passed), ([], []))

    def test_random_paths_and_branches_pass(self):
        source = random.Random(317)
        words = ("app src screens Home Discover Feed Card Button docs specs features telegram "
                 "bridge Phone Request Store config Test").split()
        for _ in range(500):
            raw = source.choice("/-_").join(source.choices(words, k=8)) + ".tsx"
            with self.subTest(raw=raw):
                self.assertIsNone(textsafety.check_input(raw))
                self.assertFalse(textsafety.has_secret(raw))

    def test_unsafe_strings(self):
        for raw in UNSAFE:
            with self.subTest(raw=raw):
                self.assertEqual(textsafety.check_input(raw), "unsafe")

    def test_wide_gap_is_rejected(self):
        self.assertIsNotNone(textsafety.check_input("secret" + " " * 1500 + "docs"))

    def test_splitting_does_not_hide_content(self):
        for char in SPLITTERS:
            for raw in (f"secret{char}docs", f"api{char}key docs", f"api key{char}docs",
                        f"token={char}value", f"see{char}1.2.3.4",
                        f"hello{char}secret{char}here"):
                with self.subTest(raw=raw):
                    self.assertEqual(textsafety.check_input(raw), "unsafe")

    def test_ordinary_requests_pass(self):
        for raw in ORDINARY:
            with self.subTest(raw=raw):
                self.assertIsNone(textsafety.check_input(raw))
                self.assertFalse(textsafety.has_secret(raw))

    def test_value_after_extra_words(self):
        for value in ("sword#fish", "sword*fish", "sword~fish", "sword**fish", "sword-fish!",
                      "swordfish!", "Swordfish", "Swordfish.", "**Swordfish**", "Рыбамеч"):
            raw = "password for db: " + value
            for text in (raw, raw + "\nthanks"):
                with self.subTest(text=text):
                    self.assertEqual(textsafety.check_input(text), "unsafe")
                    self.assertTrue(textsafety.has_secret(text))

    def test_punctuation_and_capitals_in_prose_pass(self):
        values = ("sword-fish", "sword.fish", "sword_fish", "sword/fish", "(swordfish)",
                  "swordfish?", "swordfish;", "Make search faster", "see #the list")
        for value in values:
            with self.subTest(value=value):
                raw = "password for db: " + value
                self.assertIsNone(textsafety.check_input(raw))
                self.assertFalse(textsafety.has_secret(raw))
        self.assertIsNone(textsafety.check_input("The key point for the team: Make search faster"))

    def test_drawn_out_filler_hides_nothing(self):
        for filler in (" ", "*", "_"):
            raw = "password" + filler * 1000 + ": " + "hunter2"
            self.assertTrue(textsafety.has_secret(raw), filler)

    def test_length_limit(self):
        self.assertIsNone(textsafety.check_input("a " * 750))
        self.assertEqual(textsafety.check_input("a " * 750 + "a"), "too_long")
        self.assertEqual(textsafety.check_input("a" * 1500 + "\n"), "too_long")
        self.assertEqual(textsafety.check_input("a" * 1499 + "\n\n"), "too_long")

    def test_adversarial_input_is_checked_within_a_second(self):
        # CPU time of this process, so a loaded machine does not fail the limit.
        units = ("key_a", "key-a_", "key a ", "key: a", "key a:", "password ", "пароли", "secret ",
                 "eyJ", "eyJ-", "merge", "мерж", "пуш", "ship ", "a@", '"', "//", "A", "a-", "AB_",
                 "1.", "sk-", "bearer ", "-----BEGIN ", "deploy ", "без ", "key *")
        inputs = [(unit * 50_000)[:50_000] for unit in units]
        inputs += [head + filler * 50_000 for head in ("key", "password", "merge", "secret", "go")
                   for filler in (" ", "_", "*", "-", "a", "!")]
        checks = (textsafety.has_secret, textsafety.check_input)
        for raw in inputs:
            for check in checks:
                start = time.process_time()
                check(raw)
                taken = time.process_time() - start
                self.assertLess(taken, 1.0, f"{check.__name__} on {raw[:20]!r}")
        for raw in ((unit * 1500)[:1500] for unit in units):
            start = time.process_time()
            textsafety.check_input(raw)
            self.assertLess(time.process_time() - start, 1.0, raw[:20])

    def test_has_secret_skips_prose_rules(self):
        self.assertFalse(textsafety.has_secret("The secret is safe on 1.2.3.4"))
        self.assertTrue(textsafety.has_secret("tok\u200ben=" + "value"))


if __name__ == "__main__":
    unittest.main()
