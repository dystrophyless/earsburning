"""Verify the read-only release status mount and nginx location (stdlib only)."""

from __future__ import annotations

from pathlib import Path
import re
import unittest

SERVER_DIR = Path(__file__).resolve().parent
STATUS_MOUNT = "${EB_STATE_DIR:-/var/lib/earsburning}/public:/usr/share/nginx/status:ro"
STATUS_ROOT = "/usr/share/nginx/status"


def _strip_comments(text: str) -> str:
    return re.sub(r"#[^\n]*", "", text)


def _directives(text: str, name: str) -> list[str]:
    matches = re.findall(rf"(?m)^\s*{re.escape(name)}\s+([^;]+);", text)
    return [" ".join(value.split()) for value in matches]


def _split_blocks(text: str, header_pattern: str) -> list[tuple[str, str]]:
    blocks: list[tuple[str, str]] = []
    pos = 0
    pattern = re.compile(header_pattern)
    while match := pattern.search(text, pos):
        brace_start = text.find("{", match.end() - 1)
        depth = 0
        for index in range(brace_start, len(text)):
            if text[index] == "{":
                depth += 1
            elif text[index] == "}":
                depth -= 1
                if depth == 0:
                    blocks.append((match.group(1).strip(), text[brace_start + 1 : index]))
                    pos = index + 1
                    break
        else:
            raise AssertionError(f"Unclosed block for {match.group(0)!r}")
    return blocks


def _parse_services(compose_text: str) -> dict[str, str]:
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


class ReleaseStatusTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.compose_text = (SERVER_DIR / "compose.yaml").read_text(encoding="utf-8")
        cls.services = _parse_services(cls.compose_text)
        cls.nginx = _strip_comments((SERVER_DIR / "nginx.conf").read_text(encoding="utf-8"))
        cls.site = _strip_comments(
            (SERVER_DIR / "site.conf.template").read_text(encoding="utf-8")
        )
        cls.servers = [body for _, body in _split_blocks(cls.site, r"(?m)^\s*(server)\s*\{")]

    def test_status_mount_is_read_only_and_proxy_only(self) -> None:
        self.assertIn("proxy", self.services)
        proxy_block = self.services["proxy"]
        volumes_match = re.search(r"(?m)^    volumes:\n((?:      - .+\n?)+)", proxy_block)
        self.assertIsNotNone(volumes_match)
        proxy_volumes = [
            line.strip().lstrip("- ").strip("\"'") for line in volumes_match.group(1).splitlines()
        ]
        self.assertIn(STATUS_MOUNT, proxy_volumes)

        for name, block in self.services.items():
            if name != "proxy":
                self.assertNotIn(STATUS_ROOT, block, f"status mount leaked into {name}")
                self.assertNotIn("/public:", block, f"public dir mounted in {name}")

    def test_release_json_location_only_in_apex_https_server(self) -> None:
        apex_servers = [
            body
            for body in self.servers
            if _directives(body, "listen") == ["443 ssl"]
            and _directives(body, "server_name") == ["${EB_DOMAIN}"]
        ]
        self.assertEqual(len(apex_servers), 1)

        for body in self.servers:
            locations = dict(_split_blocks(body, r"(?m)^\s*location\s+([^\n{]+?)\s*\{"))
            if body is apex_servers[0]:
                self.assertIn("= /release.json", locations)
                other_locations = {k: v for k, v in locations.items() if k != "= /release.json"}
            else:
                self.assertNotIn("= /release.json", locations)
                other_locations = locations

            for loc_name, loc_body in other_locations.items():
                self.assertNotIn(STATUS_ROOT, loc_body, loc_name)
                self.assertNotIn("release.json", loc_body, loc_name)

    def test_release_json_serves_static_file_with_required_headers(self) -> None:
        apex = next(
            body
            for body in self.servers
            if _directives(body, "listen") == ["443 ssl"]
            and _directives(body, "server_name") == ["${EB_DOMAIN}"]
        )
        locations = dict(_split_blocks(apex, r"(?m)^\s*location\s+([^\n{]+?)\s*\{"))
        block = locations["= /release.json"]

        self.assertEqual(_directives(block, "root"), [STATUS_ROOT])
        self.assertEqual(
            set(_directives(block, "add_header")),
            {
                'Cache-Control "no-store" always',
                'Strict-Transport-Security "max-age=31536000" always',
                'X-Frame-Options "DENY" always',
                'X-Content-Type-Options "nosniff" always',
            },
        )
        for forbidden in ("proxy_pass", "proxy_set_header", "autoindex", "alias", "return", "rewrite"):
            self.assertEqual(_directives(block, forbidden), [], forbidden)
        self.assertEqual(_directives(self.nginx, "autoindex"), [])
        self.assertEqual(_directives(self.site, "autoindex"), [])


if __name__ == "__main__":
    unittest.main()
