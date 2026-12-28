"""Pin automatic release systemd units, bootstrap setup, and env templates (stdlib only)."""

from __future__ import annotations

from pathlib import Path
import re
import unittest

SERVER_DIR = Path(__file__).resolve().parent


def _parse_unit_sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith(";"):
            continue
        if line.startswith("[") and line.endswith("]"):
            current = line[1:-1]
            sections.setdefault(current, [])
        elif current is not None:
            sections[current].append(line)
    return sections


def _parse_env_template(text: str) -> list[tuple[str, str]]:
    entries: list[tuple[str, str]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise AssertionError(f"Expected KEY=VALUE line, got: {raw!r}")
        key, value = line.split("=", 1)
        entries.append((key, value))
    return entries


class ReleaseServiceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.raw = (SERVER_DIR / "eb-release.service").read_bytes()
        self.text = self.raw.decode("utf-8")
        self.sections = _parse_unit_sections(self.text)

    def test_lf_line_endings(self) -> None:
        self.assertNotIn(b"\r", self.raw)

    def test_unit_dependencies_never_require_docker(self) -> None:
        unit_lines = self.sections["Unit"]
        self.assertIn("After=docker.service network-online.target", unit_lines)
        self.assertIn("Wants=docker.service network-online.target", unit_lines)
        for line in self.text.splitlines():
            self.assertFalse(
                line.lstrip().startswith("Requires="),
                f"eb-release.service must not use Requires=: {line!r}",
            )

    def test_service_settings_and_exec_lines(self) -> None:
        service_lines = self.sections["Service"]
        for expected in (
            "Type=oneshot",
            "TimeoutStartSec=1h",
            "UMask=0077",
            "StandardOutput=journal",
            "StandardError=journal",
        ):
            self.assertIn(expected, service_lines)

        pinned_exec = [
            "WorkingDirectory=/opt/earsburning-releaser",
            "ExecStartPre=-/bin/rm -f /opt/earsburning-releaser/.git/index.lock",
            "ExecStartPre=-/usr/bin/git fetch --quiet origin main",
            "ExecStartPre=-/usr/bin/git reset --quiet --hard origin/main",
            "ExecStart=/usr/bin/python3 /opt/earsburning-releaser/infra/server/autorelease.py",
        ]
        exec_and_workdir = [
            line
            for line in service_lines
            if line.startswith(("WorkingDirectory=", "ExecStartPre=", "ExecStart="))
        ]
        self.assertEqual(exec_and_workdir, pinned_exec)


class ReleaseTimerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.raw = (SERVER_DIR / "eb-release.timer").read_bytes()
        self.text = self.raw.decode("utf-8")
        self.sections = _parse_unit_sections(self.text)

    def test_lf_line_endings(self) -> None:
        self.assertNotIn(b"\r", self.raw)

    def test_timer_schedule_and_install(self) -> None:
        timer_lines = self.sections["Timer"]
        self.assertIn("OnBootSec=5min", timer_lines)
        self.assertIn("OnUnitInactiveSec=5min", timer_lines)
        self.assertIn("Unit=eb-release.service", timer_lines)
        self.assertIn("WantedBy=timers.target", self.sections["Install"])


class BootstrapReleaseTest(unittest.TestCase):
    def setUp(self) -> None:
        self.raw = (SERVER_DIR / "bootstrap.sh").read_bytes()
        self.script = self.raw.decode("utf-8")

    def test_lf_line_endings(self) -> None:
        self.assertNotIn(b"\r", self.raw)

    def test_creates_public_dir_with_0755(self) -> None:
        self.assertIn('STATE_DIR="/var/lib/earsburning"', self.script)
        self.assertIn('PUBLIC_DIR="${STATE_DIR}/public"', self.script)
        self.assertIn('install -d -m 0755 "${PUBLIC_DIR}"', self.script)

    def test_clones_releaser_only_when_git_missing(self) -> None:
        self.assertIn('REPO_DIR="/opt/earsburning"', self.script)
        self.assertIn('RELEASER_DIR="/opt/earsburning-releaser"', self.script)
        block_match = re.search(
            r'if \[ ! -d "\$\{RELEASER_DIR\}/\.git" \]; then\n(.*?)\nfi',
            self.script,
            re.DOTALL,
        )
        self.assertIsNotNone(block_match)
        assert block_match is not None
        block = block_match.group(1)
        self.assertIn('git -C "${REPO_DIR}" config --get remote.origin.url', block)
        self.assertIn('git clone --branch main --single-branch "${origin_url}" "${RELEASER_DIR}"', block)

    def test_installs_and_enables_release_timer_without_controlling_service(self) -> None:
        install_svc = self.script.index(
            'install -m 0644 "${SERVER_DIR}/eb-release.service" /etc/systemd/system/eb-release.service'
        )
        install_timer = self.script.index(
            'install -m 0644 "${SERVER_DIR}/eb-release.timer" /etc/systemd/system/eb-release.timer'
        )
        reload_pos = self.script.index("systemctl daemon-reload")
        enable_timer = self.script.index("systemctl enable --now eb-release.timer")

        self.assertLess(install_svc, reload_pos)
        self.assertLess(install_timer, reload_pos)
        self.assertLess(reload_pos, enable_timer)

        for line in self.script.splitlines():
            stripped = line.strip()
            if stripped.startswith("systemctl "):
                self.assertNotIn(
                    "eb-release.service",
                    stripped,
                    f"bootstrap.sh must not control eb-release.service: {stripped!r}",
                )
                self.assertNotRegex(
                    stripped,
                    r"\b(start|stop|restart|reload)\b.*\beb-release\b",
                )

    def test_preserves_existing_env_files(self) -> None:
        self.assertIn('if [ ! -f "${dst}" ]; then', self.script)
        self.assertIn('install -m 0600 "${src}" "${dst}"', self.script)


class EnvTemplatesPinnedTest(unittest.TestCase):
    EXPECTED: dict[str, list[tuple[str, str]]] = {
        "app.env.example": [
            ("RESEND_API_KEY", ""),
            ("EB_MAIL_FROM", "earsburning <noreply@earsburning.app>"),
            ("OPENROUTER_API_KEY", ""),
            ("PGPASSWORD", ""),
            ("EB_LOG_KEY", ""),
        ],
        "backup.env.example": [
            ("AWS_ACCESS_KEY_ID", ""),
            ("AWS_SECRET_ACCESS_KEY", ""),
            ("AWS_DEFAULT_REGION", "ap-south-1"),
            ("EB_BACKUP_BUCKET", ""),
            ("EB_BACKUP_PING_URL", ""),
        ],
        "db.env.example": [
            ("POSTGRES_PASSWORD", ""),
        ],
        "server.env.example": [
            ("EB_DOMAIN", "earsburning.app"),
            ("EB_ACME_EMAIL", ""),
            ("EB_IMAGE_REPO", ""),
            ("EB_ACME_SERVER", ""),
        ],
    }

    def test_template_files_match_pinned_set(self) -> None:
        actual = {p.name for p in SERVER_DIR.glob("*.env.example")}
        self.assertEqual(actual, set(self.EXPECTED))

    def test_template_keys_and_defaults_match_pinned_values(self) -> None:
        for name, expected_entries in self.EXPECTED.items():
            with self.subTest(template=name):
                raw = (SERVER_DIR / name).read_bytes()
                self.assertNotIn(b"\r", raw)
                actual_entries = _parse_env_template(raw.decode("utf-8"))
                self.assertEqual(actual_entries, expected_entries)
