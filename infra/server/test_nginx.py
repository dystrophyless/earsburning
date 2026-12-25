"""Pin the single-server proxy image, nginx configuration and TLS site template."""

import re
import unittest
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parent
BASE_IMAGE = (
    "nginxinc/nginx-unprivileged:alpine"
    "@sha256:b5047b9b76845eac124358373c6852377c52e4b05834a47647e955dd91cb8f1e"
)


def strip_comments(text: str) -> str:
    return re.sub(r"#[^\n]*", "", text)


def directives(text: str, name: str) -> list[str]:
    matches = re.findall(rf"(?m)^\s*{re.escape(name)}\s+([^;]+);", text)
    return [" ".join(value.split()) for value in matches]


def split_blocks(text: str, header_pattern: str) -> list[tuple[str, str]]:
    """Extract top-level blocks whose header matches header_pattern."""
    blocks = []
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


class ProxyImageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proxyfile = strip_comments((SERVER_DIR / "Proxyfile").read_text(encoding="utf-8"))
        cls.reload = (SERVER_DIR / "reload.sh").read_text(encoding="utf-8")

    def test_proxyfile_keeps_pinned_base_and_entrypoint(self):
        self.assertIn(f"FROM {BASE_IMAGE}", self.proxyfile)
        self.assertIn("USER root", self.proxyfile)
        self.assertIn("apk upgrade --no-cache brotli-libs", self.proxyfile)
        self.assertIn("rm -f /etc/nginx/conf.d/default.conf", self.proxyfile)
        self.assertIn("COPY infra/server/nginx.conf /etc/nginx/nginx.conf", self.proxyfile)
        self.assertIn(
            "COPY infra/server/site.conf.template /etc/nginx/templates/site.conf.template",
            self.proxyfile,
        )
        self.assertIn(
            "COPY infra/server/reload.sh /docker-entrypoint.d/40-reload.sh",
            self.proxyfile,
        )
        self.assertIn(
            "COPY pilot/index.html /usr/share/nginx/landing/index.html",
            self.proxyfile,
        )
        self.assertIn("chmod 755 /docker-entrypoint.d/40-reload.sh", self.proxyfile)
        # Base /docker-entrypoint.sh must remain so ${EB_DOMAIN} is substituted at start.
        self.assertNotRegex(self.proxyfile, r"(?m)^\s*ENTRYPOINT\b")
        self.assertNotRegex(self.proxyfile, r"(?m)^\s*CMD\b")

    def test_reload_script_reloads_every_six_hours_in_background(self):
        self.assertTrue(self.reload.startswith("#!/bin/sh\n"))
        self.assertNotIn("\r", self.reload)
        self.assertRegex(self.reload, r"\bsleep\s+(21600|6h)\b")
        self.assertIn("nginx -s reload", self.reload)
        self.assertIn("&", self.reload)


class NginxConfigTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.nginx = strip_comments((SERVER_DIR / "nginx.conf").read_text(encoding="utf-8"))
        cls.site = strip_comments((SERVER_DIR / "site.conf.template").read_text(encoding="utf-8"))
        cls.servers = [body for _, body in split_blocks(cls.site, r"(?m)^\s*(server)\s*\{")]

    def server_matching(self, predicate) -> str:
        matches = [body for body in self.servers if predicate(body)]
        self.assertEqual(len(matches), 1, f"Expected 1 matching server block, found {len(matches)}")
        return matches[0]

    def test_global_settings_and_zones(self):
        self.assertEqual(directives(self.nginx, "user"), ["nginx"])
        self.assertEqual(directives(self.nginx, "pid"), ["/tmp/nginx.pid"])
        self.assertEqual(directives(self.nginx, "access_log"), ["off"])
        self.assertEqual(directives(self.nginx, "server_tokens"), ["off"])
        for directive in (
            "client_body_temp_path",
            "proxy_temp_path",
            "fastcgi_temp_path",
            "uwsgi_temp_path",
            "scgi_temp_path",
        ):
            values = directives(self.nginx, directive)
            self.assertEqual(len(values), 1, directive)
            self.assertTrue(values[0].startswith("/tmp/"), f"{directive}: {values[0]}")
        self.assertEqual(
            directives(self.nginx, "gzip_types"),
            ["application/json text/css text/javascript image/svg+xml"],
        )
        self.assertEqual(
            directives(self.nginx, "limit_req_zone"),
            [
                "$binary_remote_addr zone=app:2m rate=10r/s",
                "$binary_remote_addr zone=auth:2m rate=10r/m",
            ],
        )
        conn_zones = directives(self.nginx, "limit_conn_zone")
        self.assertEqual(conn_zones, ["$server_name zone=total:1m"])
        self.assertEqual(directives(self.nginx, "include"), [
            "/etc/nginx/mime.types",
            "/etc/nginx/conf.d/*.conf",
        ])

    def test_no_real_ip_trust_directives(self):
        combined = self.nginx + "\n" + self.site
        for forbidden in ("real_ip_header", "set_real_ip_from", "real_ip_recursive"):
            self.assertEqual(directives(combined, forbidden), [], forbidden)
        self.assertNotIn("$proxy_add_x_forwarded_for", combined)

    def test_http_servers_and_acme_webroot(self):
        default_80 = self.server_matching(
            lambda body: "80 default_server" in directives(body, "listen")
        )
        self.assertEqual(directives(default_80, "return"), ["444"])

        redirect_80 = self.server_matching(
            lambda body: directives(body, "listen") == ["80"]
        )
        self.assertEqual(
            directives(redirect_80, "server_name"),
            ["${EB_DOMAIN} www.${EB_DOMAIN}"],
        )
        locations = dict(split_blocks(redirect_80, r"(?m)^\s*location\s+([^\n{]+?)\s*\{"))
        self.assertEqual(
            directives(locations["/.well-known/acme-challenge/"], "root"),
            ["/var/www/acme"],
        )
        self.assertEqual(
            directives(locations["/"], "return"),
            ["301 https://${EB_DOMAIN}$request_uri"],
        )

    def test_tls_servers_and_redirects(self):
        default_443 = self.server_matching(
            lambda body: "443 ssl default_server" in directives(body, "listen")
        )
        self.assertEqual(directives(default_443, "ssl_reject_handshake"), ["on"])

        www_443 = self.server_matching(
            lambda body: directives(body, "server_name") == ["www.${EB_DOMAIN}"]
        )
        self.assertEqual(directives(www_443, "ssl_protocols"), ["TLSv1.2 TLSv1.3"])
        self.assertEqual(
            directives(www_443, "ssl_certificate"),
            ["/etc/letsencrypt/live/${EB_DOMAIN}/fullchain.pem"],
        )
        self.assertEqual(
            directives(www_443, "ssl_certificate_key"),
            ["/etc/letsencrypt/live/${EB_DOMAIN}/privkey.pem"],
        )
        self.assertEqual(
            directives(www_443, "add_header"),
            ['Strict-Transport-Security "max-age=31536000" always'],
        )
        self.assertEqual(
            directives(www_443, "return"),
            ["301 https://${EB_DOMAIN}$request_uri"],
        )

    def test_apex_headers_limits_and_header_overwrite(self):
        apex = self.server_matching(
            lambda body: directives(body, "server_name") == ["${EB_DOMAIN}"]
        )
        self.assertEqual(directives(apex, "ssl_protocols"), ["TLSv1.2 TLSv1.3"])
        self.assertEqual(
            directives(apex, "ssl_certificate"),
            ["/etc/letsencrypt/live/${EB_DOMAIN}/fullchain.pem"],
        )
        self.assertEqual(
            directives(apex, "ssl_certificate_key"),
            ["/etc/letsencrypt/live/${EB_DOMAIN}/privkey.pem"],
        )
        self.assertEqual(directives(apex, "limit_conn"), ["total 60"])
        self.assertEqual(directives(apex, "client_max_body_size"), ["64k"])
        self.assertEqual(directives(apex, "proxy_read_timeout"), ["180s"])

        before_locations, locations_text = re.split(r"\blocation\s+", apex, maxsplit=1)
        expected_proxy_headers = [
            "Host 127.0.0.1:8767",
            "X-Real-IP $remote_addr",
            "X-Forwarded-For $remote_addr",
        ]
        self.assertEqual(directives(before_locations, "proxy_set_header"), expected_proxy_headers)
        self.assertEqual(directives(apex, "proxy_set_header"), expected_proxy_headers)
        self.assertEqual(directives(locations_text, "proxy_set_header"), [])
        self.assertEqual(
            directives(before_locations, "add_header"),
            [
                'Strict-Transport-Security "max-age=31536000" always',
                'X-Frame-Options "DENY" always',
            ],
        )

    def test_apex_routes_events_404_and_rate_limits(self):
        apex = self.server_matching(
            lambda body: directives(body, "server_name") == ["${EB_DOMAIN}"]
        )
        locations = dict(split_blocks(apex, r"(?m)^\s*location\s+([^\n{]+?)\s*\{"))

        self.assertEqual(directives(locations["/events/"], "return"), ["404"])
        self.assertEqual(directives(locations["= /healthz"], "proxy_pass"), ["http://127.0.0.1:8767"])

        auth = locations["~ ^/api/auth/(signup|login|verify|resend|password)$"]
        status = locations["= /api/auth/signup/status"]
        status_read = locations["@signup_status_read"]
        signup_sub = locations["~ ^/api/auth/signup/"]
        general = locations["/"]

        for block in (auth, status, signup_sub):
            self.assertEqual(directives(block, "limit_req"), ["zone=auth burst=10 nodelay"])
            self.assertEqual(directives(block, "limit_req_status"), ["429"])
            self.assertEqual(directives(block, "proxy_pass"), ["http://127.0.0.1:8767"])
        self.assertIn("if ($request_method = GET)", status)
        self.assertIn("error_page 418 = @signup_status_read;", status)
        for block in (status_read, general):
            self.assertEqual(directives(block, "limit_req"), ["zone=app burst=60 nodelay"])
            self.assertEqual(directives(block, "limit_req_status"), ["429"])
            self.assertEqual(directives(block, "proxy_pass"), ["http://127.0.0.1:8767"])

        for key in ("= /", "= /index.html"):
            block = locations[key]
            self.assertEqual(directives(block, "root"), ["/usr/share/nginx/landing"])
            headers = directives(block, "add_header")
            self.assertIn('Strict-Transport-Security "max-age=31536000" always', headers)
            self.assertIn('X-Frame-Options "DENY" always', headers)
            self.assertIn('X-Content-Type-Options "nosniff" always', headers)
            self.assertIn('Referrer-Policy "no-referrer" always', headers)
            self.assertIn('Cache-Control "no-store" always', headers)
            csp_headers = [h for h in headers if h.startswith('Content-Security-Policy "')]
            self.assertEqual(len(csp_headers), 1, key)
        self.assertEqual(
            directives(locations["= /"], "add_header"),
            directives(locations["= /index.html"], "add_header"),
        )


if __name__ == "__main__":
    unittest.main()
