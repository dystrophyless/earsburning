import base64
import hmac
from io import BytesIO
import unittest
from unittest.mock import Mock, patch

from discover.billing import Billing, _call
from discover.fit_openrouter import OpenRouterClient, FitCheckError
from discover.live import CircuitBreaker, Client, Unavailable


class ResilienceTests(unittest.TestCase):
    def test_open_probe_close(self):
        now = [0]
        breaker = CircuitBreaker(2, 10, lambda: now[0])
        opener = Mock(side_effect=[TimeoutError(), TimeoutError(), BytesIO(b"{}")])
        client = Client("test", retries=0, min_delay=0, opener=opener, breaker=breaker)
        for _ in range(2):
            with self.assertRaises(Unavailable):
                client.get("https://example.org")
        with self.assertRaisesRegex(Unavailable, "circuit open"):
            client.get("https://example.org")
        self.assertEqual(opener.call_count, 2)
        now[0] = 10
        self.assertEqual(client.get("https://example.org"), {})
        self.assertIsNone(breaker.until)

    def test_fit_exhausted(self):
        opener = Mock(side_effect=TimeoutError())
        client = OpenRouterClient("test", opener=opener, sleep=Mock(), log=Mock(), breaker=CircuitBreaker(1))
        with self.assertRaisesRegex(FitCheckError, "transport_exhausted"):
            client.check("a", "b", ())
        calls = opener.call_count
        with self.assertRaisesRegex(FitCheckError, "circuit_open"):
            client.check("a", "b", ())
        self.assertEqual(opener.call_count, calls)

    @patch("discover.billing.time.time", return_value=1000)
    def test_signature_and_freshness(self, clock):
        billing = Billing.from_env({"POLAR_WEBHOOK_SECRET": "example"})
        raw = b'{"type": "order.paid"}'
        mac = hmac.digest(b"example", b"event.1000." + raw, "sha256")
        headers = {"webhook-id": "event", "webhook-timestamp": "1000",
                   "webhook-signature": "v1,bad v1," + base64.b64encode(mac).decode()}
        self.assertEqual(Billing(None).webhook(headers, raw), 503)
        self.assertEqual(billing.webhook({}, raw), 401)
        self.assertEqual(billing.webhook(headers, raw), 200)
        self.assertEqual(billing.webhook(headers, raw + b" "), 401)
        clock.return_value = 1301
        self.assertEqual(billing.webhook(headers, raw), 401)

    @patch("discover.billing.urlopen")
    def test_write_keys(self, opener):
        opener.return_value.__enter__.return_value.read.return_value = b"{}"
        keys = []
        for account in ["a", "a", "b"]:
            _call("POST", "https://example.org", "test", {"external_customer_id": account})
            keys.append(opener.call_args.args[0].get_header("Idempotency-key"))
        self.assertEqual(keys[0], keys[1])
        self.assertNotEqual(keys[1], keys[2])
