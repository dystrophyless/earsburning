"""Pin the single-server app image entrypoint, dependencies, and build context."""

from __future__ import annotations

import json
from pathlib import Path
import re
import unittest

SERVER_DIR = Path(__file__).resolve().parent


class ServerAppImageTest(unittest.TestCase):
    def setUp(self) -> None:
        self.dockerfile = (SERVER_DIR / "Dockerfile").read_text(encoding="utf-8")
        self.lines = [
            line.strip()
            for line in self.dockerfile.splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]

    def test_base_images_are_digest_pinned(self) -> None:
        from_lines = [line for line in self.lines if line.startswith("FROM ")]
        self.assertEqual(len(from_lines), 3)
        for line in from_lines:
            image = line.split()[1]
            self.assertRegex(image, r"@sha256:[0-9a-f]{64}$", f"unpinned base image: {line}")

    def test_entrypoint_and_default_command(self) -> None:
        entrypoints = [
            line.split(maxsplit=1)[1]
            for line in self.lines
            if line.startswith("ENTRYPOINT ")
        ]
        self.assertEqual(len(entrypoints), 1)
        self.assertEqual(
            json.loads(entrypoints[0]),
            [
                "python",
                "-B",
                "-m",
                "discover",
                "--auth",
                "--secure-cookies",
                "--port",
                "8767",
                "--trust-proxy-client-ip",
            ],
        )
        cmds = [line.split(maxsplit=1)[1] for line in self.lines if line.startswith("CMD ")]
        self.assertEqual(len(cmds), 1)
        self.assertEqual(json.loads(cmds[0]), ["--sources", "hn,stackexchange,lemmy"])

    def test_dependencies_exclude_sqs_and_rds_certificate(self) -> None:
        self.assertIn("discover/requirements-postgres.txt", self.dockerfile)
        self.assertIn("--require-hashes", self.dockerfile)
        self.assertNotIn("requirements-sqs", self.dockerfile)
        self.assertNotIn("rds-ca", self.dockerfile)
        self.assertNotIn("truststore.pki.rds.amazonaws.com", self.dockerfile)
        self.assertNotIn("ADD ", self.dockerfile)

    def test_runs_unprivileged_without_pip(self) -> None:
        self.assertIn("USER 65534:65534", self.lines)
        self.assertIn("RUN python -m pip uninstall -y pip", self.lines)
        self.assertIsNotNone(re.search(r"ENV\s+.*PYTHONDONTWRITEBYTECODE=1", self.dockerfile))

    def test_dockerignore_limits_build_context(self) -> None:
        ignore = (SERVER_DIR / "Dockerfile.dockerignore").read_text(encoding="utf-8").splitlines()
        self.assertEqual(ignore[0], "*")
        for required in (
            "!discover/",
            "!app/",
            "!design-system/",
            "**/node_modules",
            "**/dist",
            "**/__pycache__",
            "discover/test_*",
            "discover/fixtures",
            "app/e2e.py",
        ):
            self.assertIn(required, ignore)


if __name__ == "__main__":
    unittest.main()
