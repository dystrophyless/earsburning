"""The server hands out the built app from app/dist with client routes and security headers."""
import http.client
import os
import tempfile
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from discover.__main__ import CLASSIC, ROUTES, WEB, handler
from discover.feed import Store

INDEX = b'<!doctype html><script type="module" src="/assets/index-abc123.js"></script>'


def hit(key):
    return dict(objectID=key, title="Looking for a CRM tool", story_text="", created_at_i=1700000000)


class AppServingTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        root = Path(self.dir.name)
        self.app = root / "dist"
        (self.app / "assets").mkdir(parents=True)
        (self.app / "brand").mkdir()
        (self.app / "index.html").write_bytes(INDEX)
        (self.app / "assets" / "index-abc123.js").write_bytes(b"console.log(1)")
        (self.app / "assets" / "index-abc123.css").write_bytes(b"body{}")
        (self.app / "assets" / "inter-latin.woff2").write_bytes(b"wOF2")
        (self.app / "brand" / "earsburning-favicon.svg").write_bytes(b"<svg/>")
        (self.app / "assets" / "notes.py").write_bytes(b"import os")
        (root / "secret.txt").write_bytes(b"import secret")
        self.store = Store(os.path.join(self.dir.name, "d.sqlite"))
        self.store.configure("p", ["CRM"])
        self.store.refresh("p", lambda term: [hit("123")])
        self.port = self.serve(self.app)

    def serve(self, app_dir):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler(self.store, "p", app_dir=app_dir))
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server.server_port

    def get(self, path, host=None, port=None):
        port = port or self.port
        conn = http.client.HTTPConnection("127.0.0.1", port)
        try:
            conn.putrequest("GET", path, skip_host=True)
            conn.putheader("Host", host or f"127.0.0.1:{port}")
            conn.endheaders()
            res = conn.getresponse()
            return res.status, dict(res.getheaders()), res.read()
        finally:
            conn.close()

    def assert_secure(self, headers):
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(headers["Referrer-Policy"], "no-referrer")
        csp = headers["Content-Security-Policy"]
        self.assertTrue(csp.startswith("default-src 'self'"))
        self.assertNotIn("unsafe-inline", csp)
        self.assertIn("frame-ancestors 'none'", csp)

    def test_every_client_route_returns_the_app_page(self):
        self.assertEqual(ROUTES, {"/", "/login", "/signup", "/verify", "/onboarding", "/feed", "/feed/drafts", "/signals", "/product", "/billing", "/billing/plans", "/settings"})
        for path in sorted(ROUTES) + ["/feed?view=done", "/settings#theme"]:
            status, headers, body = self.get(path)
            self.assertEqual((status, body), (200, INDEX), path)
            self.assertEqual(headers["Content-Type"], "text/html; charset=utf-8")
            self.assertEqual(headers["Cache-Control"], "no-store")
            self.assert_secure(headers)

    def test_assets_have_types_and_long_caching(self):
        for path, kind in (("/assets/index-abc123.js", "text/javascript; charset=utf-8"),
                           ("/assets/index-abc123.css", "text/css; charset=utf-8"),
                           ("/assets/inter-latin.woff2", "font/woff2")):
            status, headers, body = self.get(path)
            self.assertEqual(status, 200, path)
            self.assertEqual(headers["Content-Type"], kind)
            self.assertEqual(headers["Cache-Control"], "public, max-age=31536000, immutable")
            self.assertEqual(body, (self.app / path[1:]).read_bytes())
            self.assert_secure(headers)
        status, headers, _ = self.get("/brand/earsburning-favicon.svg")
        self.assertEqual((status, headers["Content-Type"], headers["Cache-Control"]),
                         (200, "image/svg+xml", "no-cache"))

    def test_unknown_paths_are_404(self):
        for path in ("/index.html", "/assets/", "/assets/missing.js", "/assets/notes.py", "/web/index.html",
                     "/web/missing.js", "/web/APP.JS", "/classic/", "/feeds", "/settings/", "/.env",
                     "/assets/.hidden.js"):
            self.assertEqual(self.get(path)[0], 404, path)

    def test_path_traversal_rejected(self):
        for path in ("/assets/../../secret.txt", "/assets/..%2f..%2fsecret.txt", "/%2e%2e/secret.txt",
                     "//secret.txt", "/assets/..\\..\\secret.txt", "/../secret.txt", "/brand/../../secret.txt"):
            status, _, body = self.get(path)
            self.assertEqual(status, 404, path)
            self.assertNotIn(b"import", body)

    def test_wrong_host_rejected(self):
        self.assertEqual(self.get("/", host="evil.example")[0], 403)
        self.assertEqual(self.get("/assets/index-abc123.js", host="evil.example")[0], 403)

    def test_api_routes_unchanged(self):
        status, headers, _ = self.get("/api/discover")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "application/json")
        self.assertEqual(self.get("/api/unknown")[0], 404)
        self.assertEqual(self.get("/api/feed")[0], 404)

    def test_missing_build_explains_how_to_build(self):
        port = self.serve(Path(self.dir.name) / "nothing")
        status, headers, body = self.get("/feed", port=port)
        self.assertEqual(status, 503)
        self.assertEqual(headers["Content-Type"], "text/plain; charset=utf-8")
        self.assertIn(b"npm run build", body)
        self.assertEqual(self.get("/assets/index-abc123.js", port=port)[0], 404)

    def test_classic_page_is_served_with_its_files(self):
        self.assertEqual(set(CLASSIC), {"/classic", "/web/app.js", "/web/app.css"})
        for path, (name, kind) in CLASSIC.items():
            status, headers, body = self.get(path)
            self.assertEqual((status, headers["Content-Type"]), (200, kind), path)
            self.assertEqual(body, (WEB / name).read_bytes())
            self.assert_secure(headers)
        _, _, page = self.get("/classic")
        self.assertIn(b'<script src="/web/app.js"', page)
        self.assertNotIn(b"<script>", page)
        for path in ("/web/../__main__.py", "/web/..%2f__main__.py", "/web/%2e%2e/feed.py"):
            self.assertEqual(self.get(path)[0], 404, path)


if __name__ == "__main__":
    unittest.main()
