"""Ensure that the production app image enables trusted client addresses."""

import json
import unittest
from pathlib import Path


class AppImageTest(unittest.TestCase):
    def test_entrypoint_enables_proxy_client_ip(self):
        dockerfile = Path(__file__).with_name("Dockerfile").read_text(encoding="utf-8")
        entrypoints = [line.split(maxsplit=1)[1] for line in dockerfile.splitlines()
                       if line.startswith("ENTRYPOINT ")]
        self.assertEqual(len(entrypoints), 1)
        self.assertEqual(json.loads(entrypoints[0]), [
            "python", "-B", "-m", "discover", "--auth", "--secure-cookies", "--port", "8767",
            "--trust-proxy-client-ip",
        ])
