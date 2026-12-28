"""Pin the single-server Compose stack and backup timer (stdlib only)."""

from __future__ import annotations

import json
from pathlib import Path
import re
import unittest

SERVER_DIR = Path(__file__).resolve().parent
REPO_DIR = SERVER_DIR.parents[1]


def _parse_services(compose_text: str) -> dict[str, str]:
    """Extract raw YAML text blocks per service under top-level `services:`."""
    services: dict[str, str] = {}
    in_services = False
    current_name: str | None = None
    current_lines: list[str] = []

    for raw in compose_text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            if current_name is not None:
                current_lines.append(raw)
            continue

        indent = len(raw) - len(raw.lstrip(" "))
        if indent == 0:
            if current_name is not None:
                services[current_name] = "\n".join(current_lines)
                current_name = None
                current_lines = []
            in_services = raw.strip() == "services:"
            continue

        if in_services and indent == 2 and raw.strip().endswith(":"):
            if current_name is not None:
                services[current_name] = "\n".join(current_lines)
            current_name = raw.strip()[:-1]
            current_lines = []
            continue

        if current_name is not None:
            current_lines.append(raw)

    if current_name is not None:
        services[current_name] = "\n".join(current_lines)
    return services


class ComposeStackTest(unittest.TestCase):
    def setUp(self) -> None:
        self.compose_text = (SERVER_DIR / "compose.yaml").read_text(encoding="utf-8")
        self.services = _parse_services(self.compose_text)

    def test_project_name_and_service_set(self) -> None:
        self.assertIn("name: earsburning", self.compose_text.splitlines())
        self.assertEqual(
            set(self.services),
            {"postgres", "migrate", "app", "proxy", "certbot", "awscli"},
        )

    def test_all_services_log_to_journald_and_long_running_restart(self) -> None:
        for name, block in self.services.items():
            with self.subTest(service=name):
                self.assertRegex(block, r"(?m)^    logging:\n      driver: journald$")

        for name in ("postgres", "app", "proxy", "certbot"):
            with self.subTest(long_running=name):
                self.assertRegex(self.services[name], r"(?m)^    restart: unless-stopped$")

        for name in ("migrate", "awscli"):
            with self.subTest(tool_service=name):
                self.assertRegex(self.services[name], r"(?m)^    profiles:\n      - tools$")
                self.assertNotRegex(self.services[name], r"(?m)^    restart:")

    def test_postgres_is_digest_pinned_and_loopback_only(self) -> None:
        block = self.services["postgres"]
        ci_workflow = (REPO_DIR / ".github" / "workflows" / "agent-checks.yml").read_text(
            encoding="utf-8"
        )
        ci_match = re.search(r"postgres:17-alpine@sha256:[0-9a-f]{64}", ci_workflow)
        self.assertIsNotNone(ci_match, "expected pinned postgres:17-alpine digest in agent-checks.yml")
        self.assertIn(f"image: {ci_match.group(0)}", block)
        self.assertIn("${EB_CONFIG_DIR:-/etc/earsburning}/db.env", block)
        self.assertIn("POSTGRES_USER: discover", block)
        self.assertIn("POSTGRES_DB: discover", block)
        self.assertIn("max_connections=200", block)
        self.assertIn("pgdata:/var/lib/postgresql/data", block)
        self.assertIn("pg_isready", block)

        ports_match = re.search(r"(?m)^    ports:\n((?:      - .+\n?)+)", block)
        self.assertIsNotNone(ports_match)
        port_lines = [line.strip().lstrip("- ").strip("\"'") for line in ports_match.group(1).splitlines()]
        self.assertEqual(port_lines, ["127.0.0.1:5432:5432"])

    def test_app_sources_verify_email_hardening_and_healthcheck(self) -> None:
        block = self.services["app"]
        self.assertIn("image: ${EB_IMAGE_REPO}-app:${EB_IMAGE_TAG}", block)
        self.assertIn("network_mode: host", block)
        self.assertIn("init: true", block)
        self.assertIn("read_only: true", block)
        self.assertRegex(block, r"(?m)^    tmpfs:\n      - /tmp$")
        self.assertIn("${EB_CONFIG_DIR:-/etc/earsburning}/app.env", block)
        self.assertIn("EB_DATABASE_URL: postgresql://discover@127.0.0.1:5432/discover", block)
        self.assertIn('EB_MANAGED_SCHEMA: "1"', block)

        cmd_match = re.search(r"(?m)^    command: (.+)$", block)
        self.assertIsNotNone(cmd_match)
        self.assertEqual(
            json.loads(cmd_match.group(1)),
            ["--sources", "hn,stackexchange,lemmy", "--verify-email"],
        )
        self.assertRegex(
            block,
            r"(?m)^    depends_on:\n      postgres:\n        condition: service_healthy$",
        )
        self.assertIn("http://127.0.0.1:8767/healthz", block)

        for forbidden in (
            "QUEUE_URL",
            "FIT_CHECK",
            "POLAR_",
            "STRIPE_",
            "MONID_",
            "REDDIT_",
            "EB_FIT",
            "EB_BILLING",
        ):
            self.assertNotIn(forbidden, self.compose_text)

    def test_migrate_uses_app_image_and_managed_schema(self) -> None:
        block = self.services["migrate"]
        self.assertIn("image: ${EB_IMAGE_REPO}-app:${EB_IMAGE_TAG}", block)
        self.assertIn("network_mode: host", block)
        self.assertIn('entrypoint: ["python", "-B", "-m", "discover.migrate"]', block)
        self.assertIn("${EB_CONFIG_DIR:-/etc/earsburning}/app.env", block)
        self.assertIn("EB_DATABASE_URL: postgresql://discover@127.0.0.1:5432/discover", block)
        self.assertIn('EB_MANAGED_SCHEMA: "1"', block)

    def test_proxy_and_certbot_configuration(self) -> None:
        proxy = self.services["proxy"]
        self.assertIn("image: ${EB_IMAGE_REPO}-proxy:${EB_IMAGE_TAG}", proxy)
        self.assertIn("network_mode: host", proxy)
        self.assertIn("EB_DOMAIN: ${EB_DOMAIN}", proxy)
        self.assertIn("letsencrypt:/etc/letsencrypt:ro", proxy)
        self.assertIn("acme:/var/www/acme:ro", proxy)

        certbot = self.services["certbot"]
        self.assertRegex(certbot, r"image: certbot/certbot@sha256:[0-9a-f]{64}")
        self.assertIn("network_mode: host", certbot)
        self.assertIn("letsencrypt:/etc/letsencrypt", certbot)
        self.assertIn("acme:/var/www/acme", certbot)
        self.assertNotIn(":ro", certbot)
        self.assertIn("certbot renew --webroot -w /var/www/acme --quiet", certbot)
        self.assertIn("sleep 12h", certbot)
        self.assertIn("$$!", certbot)

    def test_backup_env_isolated_to_digest_pinned_awscli(self) -> None:
        awscli = self.services["awscli"]
        self.assertRegex(awscli, r"image: amazon/aws-cli@sha256:[0-9a-f]{64}")
        self.assertIn("${EB_CONFIG_DIR:-/etc/earsburning}/backup.env", awscli)
        self.assertIn("${EB_STATE_DIR:-/var/lib/earsburning}/backups:/backups:ro", awscli)

        for name, block in self.services.items():
            if name != "awscli":
                self.assertNotIn("backup.env", block, f"backup.env leaked into {name}")

    def test_backup_timer_is_persistent_daily_utc(self) -> None:
        timer = (SERVER_DIR / "eb-backup.timer").read_text(encoding="utf-8")
        self.assertIn("OnCalendar=*-*-* 20:00:00 UTC", timer)
        self.assertIn("Persistent=true", timer)
        self.assertIn("Unit=eb-backup.service", timer)
        self.assertIn("WantedBy=timers.target", timer)

        service = (SERVER_DIR / "eb-backup.service").read_text(encoding="utf-8")
        self.assertIn("Type=oneshot", service)
        self.assertIn("After=docker.service", service)
        self.assertIn("ExecStart=/usr/bin/python3 /opt/earsburning/infra/server/backup.py", service)
        self.assertIn("TimeoutStartSec=2h", service)


if __name__ == "__main__":
    unittest.main()
