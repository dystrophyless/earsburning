"""Pin the production proxy's address, request-limit and header directives."""

import re
import unittest
from pathlib import Path


class ProxyConfigTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        config = Path(__file__).with_name("nginx.conf").read_text(encoding="utf-8")
        cls.config = re.sub(r"#[^\n]*", "", config)

    @staticmethod
    def directives(config, name):
        matches = re.findall(rf"(?m)^\s*{name}\s+([^;]+);", config)
        return [" ".join(value.split()) for value in matches]

    def test_client_ip_comes_from_the_load_balancer(self):
        self.assertEqual(self.directives(self.config, "real_ip_header"), ["X-Forwarded-For"])
        self.assertEqual(self.directives(self.config, "set_real_ip_from"), ["172.16.0.0/12"])
        self.assertEqual(self.directives(self.config, "real_ip_recursive"), ["off"])

        before_locations, locations = re.split(r"\blocation\s+", self.config, maxsplit=1)
        _, server = re.split(r"\bserver\s*\{", before_locations, maxsplit=1)
        expected = ["Host 127.0.0.1:8767", "X-Real-IP $remote_addr"]
        self.assertEqual(self.directives(server, "proxy_set_header"), expected)
        self.assertEqual(self.directives(self.config, "proxy_set_header"), expected)
        self.assertEqual(self.directives(locations, "proxy_set_header"), [])

    def test_rate_limits(self):
        self.assertEqual(self.directives(self.config, "limit_req_zone"), [
            "$binary_remote_addr zone=app:2m rate=10r/s",
            "$binary_remote_addr zone=auth:2m rate=10r/m",
        ])
        locations = dict(re.findall(r"\blocation\s+([^\n{]+?)\s*\{([^{}]*)\}", self.config))
        auth = locations["~ ^/api/auth/(signup|login|verify|resend|password)$"]
        general = locations["/"]
        self.assertEqual(self.directives(auth, "limit_req"), ["zone=auth burst=10 nodelay"])
        self.assertEqual(self.directives(general, "limit_req"), ["zone=app burst=60 nodelay"])
        self.assertEqual(self.directives(auth, "limit_req_status"), ["429"])
        self.assertEqual(self.directives(general, "limit_req_status"), ["429"])

    def test_security_headers(self):
        self.assertEqual(self.directives(self.config, "add_header"), [
            'Strict-Transport-Security "max-age=31536000" always',
            'X-Frame-Options "DENY" always',
        ])
