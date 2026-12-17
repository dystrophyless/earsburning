import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError

from discover.fit_contract import REQUIREMENTS_SCHEMA, FitCheckError, Requirement
from discover.fit_openrouter import ROUTE_PATH, URL, OpenRouterClient


KEY = "secret-sentinel"
TITLE = "private-title-sentinel"
EXCERPT = "private-excerpt-sentinel"
FACT = "private-fact-sentinel"
ENTRY = {
    "name": "scheduling",
    "kind": "capability",
    "must": True,
    "post_quote": TITLE,
    "verdict": "supported",
    "fact_quote": FACT,
}


def completion(requirements=(), *, content=None, provider="StepFun", usage=None):
    if content is None:
        content = json.dumps({"requirements": list(requirements)})
    return wire({
        "provider": provider,
        "usage": usage,
        "choices": [{"finish_reason": "stop", "message": {"content": content}}],
    })


def wire(value):
    return io.BytesIO(json.dumps(value).encode())


def http_error(status, **fields):
    return HTTPError(URL, status, KEY, {}, wire({"error": {"code": status, **fields}}))


class OpenRouterTests(unittest.TestCase):
    def setUp(self):
        self.open = Mock()
        self.sleep = Mock()
        self.jitter = Mock(side_effect=lambda low, high: high / 2)
        self.log = Mock()
        self.client = self.make_client()

    def make_client(self, **options):
        return OpenRouterClient.from_env(
            {"OPENROUTER_API_KEY": KEY}, opener=self.open, timeout=12,
            sleep=self.sleep, jitter=self.jitter, log=self.log, **options,
        )

    def check(self):
        return self.client(TITLE, EXCERPT, (FACT,))

    def request_body(self):
        return json.loads(self.open.call_args.args[0].data)

    def events(self):
        return [call.args[0] for call in self.log.call_args_list]

    def test_request_and_valid_empty_result(self):
        self.open.return_value = completion(usage={"prompt_tokens": 100, "completion_tokens": 7, "cost": 0.00002})
        self.assertEqual(self.check(), [])
        request = self.open.call_args.args[0]
        self.assertEqual(request.full_url, URL)
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.get_header("Authorization"), f"Bearer {KEY}")
        self.assertEqual(self.open.call_args.kwargs, {"timeout": 12})
        body = self.request_body()
        self.assertEqual(body["model"], "deepseek/deepseek-v4.1-flash-1214")
        self.assertEqual(body["reasoning"], {"enabled": False})
        self.assertIs(body["stream"], False)
        self.assertEqual(body["response_format"], {
            "type": "json_schema",
            "json_schema": {"name": "fit_requirements", "strict": True, "schema": REQUIREMENTS_SCHEMA},
        })
        endpoints = ["stepfun/fp8", "deepinfra/fp8", "morph/fp8"]
        self.assertEqual(body["provider"], {
            "order": endpoints, "only": endpoints, "quantizations": ["fp8"],
            "max_price": {"prompt": 0.10, "completion": 0.50},
            "require_parameters": True, "allow_fallbacks": True,
        })
        self.assertEqual(json.loads(body["messages"][1]["content"]), {
            "title": TITLE, "excerpt": EXCERPT, "facts": [FACT],
        })
        self.assertEqual(self.events(), [{
            "event": "fit_openrouter_attempt", "attempt": 1, "outcome": "ok", "provider": "stepfun",
            "input_tokens": 100, "output_tokens": 7, "cost_usd": 0.00002,
        }])

    def test_blank_and_whitespace_quotes_pass_structural_validation(self):
        entries = [ENTRY, dict(ENTRY, post_quote=""), dict(ENTRY, post_quote="  ")]
        self.open.return_value = completion(entries)
        self.assertEqual(self.client.check(TITLE, EXCERPT, (FACT,)), [Requirement(**entry) for entry in entries])

    def test_invalid_responses_fail_without_retry(self):
        cases = [
            (lambda: completion([ENTRY, dict(ENTRY, post_quote=3)]), "invalid_schema"),
            (lambda: completion([ENTRY, {k: v for k, v in ENTRY.items() if k != "post_quote"}]), "invalid_schema"),
            (lambda: completion(content="[]"), "invalid_schema"),
            (lambda: completion(content=KEY + " malformed"), "invalid_json"),
            (lambda: io.BytesIO(KEY.encode()), "invalid_json"),
            (lambda: wire({"choices": []}), "invalid_response"),
        ]
        for response, outcome in cases:
            with self.subTest(outcome=outcome):
                self.open.reset_mock()
                self.log.reset_mock()
                self.open.return_value = response()
                with self.assertRaisesRegex(FitCheckError, f"^{outcome}$"):
                    self.check()
                self.open.assert_called_once()
                self.assertEqual(self.events()[0]["outcome"], outcome)
                self.sleep.assert_not_called()

    def test_route_config_controls_the_request(self):
        route = {
            "model": "example/another-model",
            "providers": ["morph/fp16", "deepinfra/fp16"],
            "quantizations": ["fp16", "bf16"],
            "max_price": {"prompt": 0.08, "completion": 0.35},
        }
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as directory:
            path = Path(directory) / "fit-route.json"
            path.write_text(json.dumps(route), encoding="utf-8")
            self.client = self.make_client(route_path=path)
            self.open.return_value = completion()
            self.assertEqual(self.check(), [])
        body = self.request_body()
        self.assertEqual(self.client.model_id, route["model"])
        self.assertEqual(body["model"], route["model"])
        for key in ("order", "only"):
            self.assertEqual(body["provider"][key], route["providers"])
        self.assertEqual(body["provider"]["quantizations"], route["quantizations"])
        self.assertEqual(body["provider"]["max_price"], route["max_price"])

    def test_invalid_configuration_and_missing_key_do_not_send_requests(self):
        config = json.loads(ROUTE_PATH.read_text(encoding="utf-8"))
        invalid = [
            "{", "[]", json.dumps(dict(config, model=KEY)),
            json.dumps(dict(config, providers=[])),
            json.dumps(dict(config, providers=["stepfun/fp8", "stepfun/fp8"])),
            json.dumps(dict(config, quantizations=["typo"])),
            json.dumps(dict(config, max_price={"prompt": True, "completion": 0.5})),
            json.dumps(dict(config, max_price={"prompt": 0.1, "completion": float("inf")})),
            json.dumps(dict(config, max_price={"prompt": 0.1})),
        ]
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as directory:
            path = Path(directory) / "route.json"
            with patch.dict(os.environ, {}, clear=True):
                self.assertIsNone(OpenRouterClient.from_env(route_path=path))
                os.environ["OPENROUTER_API_KEY"] = KEY
                with self.assertRaisesRegex(FitCheckError, "^invalid_route_config$"):
                    OpenRouterClient.from_env(route_path=path)
            for contents in invalid:
                path.write_text(contents, encoding="utf-8")
                with self.assertRaisesRegex(FitCheckError, "^invalid_route_config$"):
                    self.make_client(route_path=path)
        self.open.assert_not_called()
        self.log.assert_not_called()
        self.sleep.assert_not_called()

    def test_gateway_price_fallback_and_allowlist_exhaustion(self):
        catalog = {
            "stepfun/fp8": (0.30, 1.20),
            "deepinfra/fp8": (0.098, 0.294),
            "morph/fp8": (0.10, 0.40),
            "unapproved/fp8": (0.001, 0.001),
        }

        def gateway(request, timeout):
            route = json.loads(request.data)["provider"]
            caps = route["max_price"]
            for slug in route["order"]:
                if slug not in route["only"] or slug.split("/")[1] not in route["quantizations"]:
                    continue
                prompt, output = catalog[slug]
                if prompt <= caps["prompt"] and output <= caps["completion"]:
                    return completion(provider=slug)
            raise http_error(503, message=f"No endpoints found that match your provider routing. {KEY}")

        self.open.side_effect = gateway
        self.assertEqual(self.check(), [])
        self.assertEqual(self.events()[0]["provider"], "deepinfra/fp8")
        catalog["deepinfra/fp8"] = (0.11, 0.294)
        self.assertEqual(self.check(), [])
        self.assertEqual(self.events()[1]["provider"], "morph/fp8")
        catalog["morph/fp8"] = (0.10, 0.51)
        with self.assertRaisesRegex(FitCheckError, "^route_unavailable$"):
            self.check()
        self.assertEqual(self.open.call_count, 3)
        self.assertEqual(self.events()[2]["outcome"], "route_unavailable")
        self.assertIsNone(self.events()[2]["provider"])
        self.sleep.assert_not_called()

    def test_transient_recovery_uses_exponential_backoff_and_jitter(self):
        self.open.side_effect = [
            URLError(TimeoutError(KEY)),
            http_error(429, message=FACT, metadata={"provider_name": "DeepInfra", "raw": EXCERPT}),
            completion([ENTRY], provider="Morph", usage={"prompt_tokens": 42, "completion_tokens": 0, "cost": 0}),
        ]
        self.assertEqual(self.check(), [Requirement(**ENTRY)])
        self.assertEqual([call.args for call in self.jitter.call_args_list], [(0, 0.5), (0, 1.0)])
        self.assertEqual([call.args[0] for call in self.sleep.call_args_list], [1.25, 2.5])
        self.assertEqual([event["outcome"] for event in self.events()], ["timeout", "rate_limited", "ok"])
        self.assertEqual([event["provider"] for event in self.events()], [None, "deepinfra", "morph"])
        self.assertEqual([event["attempt"] for event in self.events()], [1, 2, 3])
        for event in self.events()[:2]:
            for key in ("input_tokens", "output_tokens", "cost_usd"):
                self.assertIsNone(event[key])
        self.assertEqual(self.events()[2]["cost_usd"], 0)
        self.assertEqual(self.events()[2]["output_tokens"], 0)
        self.assertTrue(all(call.kwargs == {"timeout": 12} for call in self.open.call_args_list))

    def test_transport_exhaustion_and_permanent_failures_redact_details(self):
        self.open.side_effect = [
            TimeoutError(KEY), http_error(503, message=EXCERPT), http_error(502, message=FACT),
            http_error(401, message=TITLE, metadata={"provider_name": KEY}),
        ]
        with self.assertRaisesRegex(FitCheckError, "^transport_exhausted$"):
            self.check()
        self.assertEqual(self.open.call_count, 3)
        with self.assertRaisesRegex(FitCheckError, "^request_error$"):
            self.check()
        self.assertEqual(self.open.call_count, 4)
        self.assertEqual(self.sleep.call_count, 2)
        self.assertEqual([event["outcome"] for event in self.events()], [
            "timeout", "server_error", "server_error", "request_error",
        ])
        for secret in (KEY, TITLE, EXCERPT, FACT):
            self.assertNotIn(secret, json.dumps(self.events()))
        self.assertIsNone(self.events()[-1]["provider"])

    def test_error_in_success_envelope_keeps_reported_usage(self):
        self.open.return_value = wire({
            "provider": "Morph",
            "usage": {"prompt_tokens": 12, "completion_tokens": 2, "cost": 0.00002},
            "choices": [{"error": {"code": 403, "message": KEY}, "message": {"content": '{"requirements":[]}'}}],
        })
        with self.assertRaisesRegex(FitCheckError, "^request_error$"):
            self.check()
        self.open.assert_called_once()
        self.assertEqual(self.events()[0]["provider"], "morph")
        self.assertEqual(self.events()[0]["input_tokens"], 12)
        self.assertEqual(self.events()[0]["cost_usd"], 0.00002)
        self.assertNotIn(KEY, json.dumps(self.events()))

    def test_untrusted_telemetry_values_are_omitted(self):
        self.open.return_value = completion(
            provider=TITLE, usage={"prompt_tokens": FACT, "completion_tokens": True, "cost": float("nan")},
        )
        self.assertEqual(self.check(), [])
        for key in ("provider", "input_tokens", "output_tokens", "cost_usd"):
            self.assertIsNone(self.events()[0][key])


if __name__ == "__main__":
    unittest.main()
