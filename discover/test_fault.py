import os
import unittest
from unittest import mock
from urllib.error import HTTPError

from discover import fault
from discover.live import Client, Unavailable


class FaultTests(unittest.TestCase):
    def test_off_by_default(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("EB_FAULT_UPSTREAM", None)
            self.assertFalse(fault.active())
            self.assertEqual(fault.guarded(lambda r, **k: "ok")("http://x"), "ok")

    def test_only_exact_value_enables(self):
        with mock.patch.dict(os.environ, {"EB_FAULT_UPSTREAM": "1"}):
            self.assertFalse(fault.active())

    def test_on_returns_503_and_client_degrades(self):
        calls = []
        with mock.patch.dict(os.environ, {"EB_FAULT_UPSTREAM": "503"}):
            with self.assertRaises(HTTPError) as caught:
                fault.guarded(lambda r, **k: calls.append(r))("http://x")
            self.assertEqual(caught.exception.code, 503)
            client = Client("Test", retries=1, min_delay=0, sleep=lambda s: None)
            with self.assertRaises(Unavailable):
                client.get("https://example.invalid/")
        self.assertEqual(calls, [])

    def test_removing_switch_restores_normal_calls(self):
        with mock.patch.dict(os.environ, {"EB_FAULT_UPSTREAM": "503"}):
            wrapped = fault.guarded(lambda r, **k: "ok")
            with self.assertRaises(HTTPError):
                wrapped("http://x")
        os.environ.pop("EB_FAULT_UPSTREAM", None)
        self.assertEqual(wrapped("http://x"), "ok")
