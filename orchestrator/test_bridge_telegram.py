"""Offline tests for the phone bridge's Telegram client."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import traceback
import unittest
from unittest import mock

from orchestrator.bridge import telegram
from orchestrator.bridge.telegram import Telegram, TelegramError, split_text

TOKEN = "123456:test-token-value"


def ok(result: object) -> tuple[int, bytes]:
    return 200, json.dumps({"ok": True, "result": result}).encode()


def limited(retry_after: int) -> tuple[int, bytes]:
    body = {"ok": False, "description": "body-marker", "parameters": {"retry_after": retry_after}}
    return 429, json.dumps(body).encode()


class Fake:
    """Answers each call with the next scripted response or exception."""

    def __init__(self, *responses: object):
        self.responses = list(responses)
        self.calls: list[tuple] = []

    def __call__(self, url, body, headers, timeout):
        self.calls.append((url, body, headers, timeout))
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def utf16(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


class SplitTests(unittest.TestCase):
    def check(self, text: str, limit: int) -> list[str]:
        parts = split_text(text, limit)
        self.assertEqual("".join(parts), text)
        self.assertTrue(all(part and utf16(part) <= limit for part in parts))
        return parts

    def test_order_and_content_are_kept_including_emoji(self):
        text = "".join(f"line {n} \U0001f600 текст\n" for n in range(900)) + "\U0001f680" * 5000
        self.assertGreater(len(self.check(text, 4096)), 2)

    def test_emoji_counts_two_units_and_is_not_split(self):
        self.assertEqual(self.check("a\U0001f600b", 2), ["a", "\U0001f600", "b"])
        self.assertEqual(len(split_text("\U0001f600" * 2048)), 1)
        self.assertEqual(len(split_text("\U0001f600" * 2049)), 2)

    def test_prefers_line_boundaries(self):
        self.assertEqual(self.check("aaa\nbbb\ncc", 8), ["aaa\nbbb\n", "cc"])

    def test_no_blank_part_before_a_long_line(self):
        parts = self.check("\n" + "x" * 20, 8)
        self.assertTrue(all(part.strip() for part in parts))

    def test_empty_and_too_small_limit(self):
        self.assertEqual(split_text(""), [])
        with self.assertRaises(ValueError):
            split_text("a", 1)


class CallTests(unittest.TestCase):
    def test_send_text_has_no_parse_mode(self):
        fake = Fake(ok({"message_id": 7}))
        self.assertEqual(Telegram(TOKEN, fake).send_text(5, "hi"), 7)
        url, body, _, _ = fake.calls[0]
        self.assertTrue(url.endswith("/sendMessage"))
        self.assertEqual(json.loads(body), {"chat_id": 5, "text": "hi"})

    def test_me_and_updates(self):
        fake = Fake(ok({"id": 1}), ok([{"update_id": 3}]), ok([]))
        client = Telegram(TOKEN, fake)
        self.assertEqual(client.me(), {"id": 1})
        self.assertEqual(client.updates(None, 20), [{"update_id": 3}])
        client.updates(4, 20)
        first, second = (json.loads(call[1]) for call in fake.calls[1:])
        self.assertEqual(first, {"timeout": 20, "allowed_updates": ["message", "callback_query"]})
        self.assertEqual(second["offset"], 4)
        self.assertGreater(fake.calls[1][3], 20)

    def test_send_file_is_a_multipart_document(self):
        fake = Fake(ok({"message_id": 9}))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "screen.png"
            path.write_bytes(b"\x89PNG-data")
            self.assertEqual(Telegram(TOKEN, fake).send_file(5, path, "1 of 1"), 9)
        url, body, headers, _ = fake.calls[0]
        self.assertTrue(url.endswith("/sendDocument"))
        boundary = headers["Content-Type"].split("boundary=")[1]
        self.assertTrue(body.endswith(f"--{boundary}--\r\n".encode()))
        for part in (b'name="chat_id"\r\n\r\n5', b'name="caption"\r\n\r\n1 of 1',
                     b'name="document"; filename="screen.png"', b"\x89PNG-data"):
            self.assertIn(part, body)

    def test_unreadable_file_sends_nothing(self):
        fake = Fake()
        with self.assertRaises(TelegramError) as caught:
            Telegram(TOKEN, fake).send_file(5, Path("no-such-file.png"), "x")
        self.assertTrue(caught.exception.definite)
        self.assertEqual(fake.calls, [])


class FailureTests(unittest.TestCase):
    def fail_with(self, *responses: object) -> tuple[TelegramError, Fake]:
        fake = Fake(*responses)
        with mock.patch.object(telegram.time, "sleep"):
            with self.assertRaises(TelegramError) as caught:
                Telegram(TOKEN, fake).send_text(5, "hi")
        return caught.exception, fake

    def assert_clean(self, error: TelegramError):
        shown = "".join(traceback.format_exception(type(error), error, error.__traceback__))
        for secret in (TOKEN, "body-marker", "api.telegram.org"):
            self.assertNotIn(secret, shown + repr(error))

    def test_failures_hide_the_token_and_body_and_are_not_repeated(self):
        cases = {
            "network": (OSError(f"cannot reach /bot{TOKEN}/sendMessage"), False),
            "bad url": (ValueError(TOKEN), False),
            "refused": ((400, b'{"ok":false,"description":"body-marker"}'), True),
            "server": ((502, b"body-marker"), False),
            "not json": ((200, b"body-marker"), False),
            "no message id": (ok({"note": "body-marker"}), False),
        }
        for name, (response, definite) in cases.items():
            with self.subTest(name):
                error, fake = self.fail_with(response)
                self.assertEqual(error.definite, definite)
                self.assertEqual(len(fake.calls), 1)
                self.assert_clean(error)

    def test_one_429_is_waited_out(self):
        fake = Fake(limited(3), ok({"message_id": 1}))
        with mock.patch.object(telegram.time, "sleep") as sleep:
            self.assertEqual(Telegram(TOKEN, fake).send_text(5, "hi"), 1)
        sleep.assert_called_once_with(3)
        self.assertEqual(len(fake.calls), 2)

    def test_second_429_is_raised(self):
        error, fake = self.fail_with(limited(1), limited(1))
        self.assertEqual((error.definite, error.retry_after, len(fake.calls)), (True, 1, 2))
        self.assert_clean(error)

    def test_long_429_is_not_waited_out(self):
        error, fake = self.fail_with(limited(61))
        self.assertEqual((error.retry_after, len(fake.calls)), (61, 1))


class DownloadTests(unittest.TestCase):
    def download(self, *responses: object, max_bytes: int = 4) -> tuple[Fake, bytes | None]:
        fake = Fake(*responses)
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder) / "voice.ogg"
            try:
                Telegram(TOKEN, fake).download("file-1", dest, max_bytes)
            except TelegramError:
                self.assertFalse(dest.exists())
                return fake, None
            return fake, dest.read_bytes()

    def test_download_writes_the_file(self):
        info = ok({"file_path": "voice/a.oga", "file_size": 4})
        fake, data = self.download(info, (200, b"OggS"))
        self.assertEqual(data, b"OggS")
        self.assertTrue(fake.calls[1][0].endswith(f"/file/bot{TOKEN}/voice/a.oga"))

    def test_declared_size_over_the_limit_is_not_fetched(self):
        fake, data = self.download(ok({"file_path": "voice/a.oga", "file_size": 5}))
        self.assertIsNone(data)
        self.assertEqual(len(fake.calls), 1)

    def test_actual_size_over_the_limit_is_refused(self):
        _, data = self.download(ok({"file_path": "voice/a.oga"}), (200, b"12345"))
        self.assertIsNone(data)


if __name__ == "__main__":
    unittest.main()
