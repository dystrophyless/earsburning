import http.client
import os
import re
import tempfile
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from discover.__main__ import handler
from discover.feed import Store

WEB = Path(__file__).resolve().parent / "web"


def hit(key):
    return dict(objectID=key, title="Looking for a CRM tool", story_text="", created_at_i=1700000000)


class WebTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.store = Store(os.path.join(self.dir.name, "d.sqlite"))
        self.store.configure("p", ["CRM"])
        self.store.refresh("p", lambda term: [hit("123")])
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler(self.store, "p"))
        self.port = self.server.server_port
        Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def get(self, path, host=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port)
        try:
            conn.putrequest("GET", path, skip_host=True)
            conn.putheader("Host", host or f"127.0.0.1:{self.port}")
            conn.endheaders()
            res = conn.getresponse()
            return res.status, dict(res.getheaders()), res.read()
        finally:
            conn.close()

    def assert_static(self, path, kind, name):
        status, headers, body = self.get(path)
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], kind)
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertTrue(headers["Content-Security-Policy"].startswith("default-src 'self'"))
        self.assertNotIn("unsafe-inline", headers["Content-Security-Policy"])
        self.assertEqual(body, (WEB / name).read_bytes())

    def test_root_serves_page_with_csp(self):
        self.assert_static("/", "text/html; charset=utf-8", "index.html")
        _, _, body = self.get("/")
        self.assertIn(b'<script src="/web/app.js"', body)
        self.assertNotIn(b"<script>", body)
        self.assertNotIn(b"http://", body)
        self.assertNotIn(b"https://", body)

    def test_static_files_have_types(self):
        self.assert_static("/web/app.js", "text/javascript; charset=utf-8", "app.js")
        self.assert_static("/web/app.css", "text/css; charset=utf-8", "app.css")
        self.assert_static("/web/index.html", "text/html; charset=utf-8", "index.html")

    def test_unknown_static_is_404(self):
        for path in ("/web/", "/web/missing.js", "/web/APP.JS", "/web/app.js?x=1", "/index.html"):
            self.assertEqual(self.get(path)[0], 404, path)

    def test_path_traversal_rejected(self):
        for path in ("/web/../__main__.py", "/web/..%2f__main__.py", "/web/%2e%2e/feed.py",
                     "/web//etc/passwd", "/web/..\\__main__.py", "/../discover/__main__.py"):
            status, _, body = self.get(path)
            self.assertEqual(status, 404, path)
            self.assertNotIn(b"import", body)

    def test_wrong_host_rejected(self):
        self.assertEqual(self.get("/", host="evil.example")[0], 403)
        self.assertEqual(self.get("/web/app.js", host="evil.example")[0], 403)

    def test_api_route_unchanged(self):
        status, headers, _ = self.get("/api/discover")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "application/json")


class StaticSourceTests(unittest.TestCase):
    def test_app_js_never_parses_html(self):
        source = (WEB / "app.js").read_text(encoding="utf-8")
        for pattern in (r"\binnerHTML\b", r"\bouterHTML\b", r"insertAdjacentHTML", r"document\.write",
                        r"\beval\s*\(", r"new\s+Function"):
            self.assertIsNone(re.search(pattern, source), pattern)
        self.assertIn("textContent", source)

    def test_links_open_safely_and_no_external_assets(self):
        source = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertIn('rel = "noopener noreferrer"', source)
        self.assertIn('target = "_blank"', source)
        for name in ("index.html", "app.css", "app.js"):
            text = (WEB / name).read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"(src|href)\s*=\s*[\"']?(https?:)?//", text), name)
            self.assertNotIn("@import", text)

    def test_page_calls_existing_api_paths(self):
        source = (WEB / "app.js").read_text(encoding="utf-8")
        for path in ("/api/auth/me", "/api/auth/login", "/api/auth/signup", "/api/auth/logout",
                     '"/api/discover"', "/api/discover/decisions"):
            self.assertIn(path, source)
        for state in ("pending", "empty", "stale", "unavailable"):
            self.assertIn(f'case "{state}"', source)


if __name__ == "__main__":
    unittest.main()
