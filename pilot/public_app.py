"""Single-process pilot service behind the local HTTPS reverse proxy."""
from collections import deque
from contextlib import closing
import base64
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
from threading import Lock
import time

import pilot


class Throttle:
    """Bound both per-client and aggregate work. Addresses stay in memory."""
    def __init__(self):
        self.requests = deque()
        self.lock = Lock()

    def accept(self, address, now):
        with self.lock:
            while self.requests and self.requests[0][0] <= now - 60:
                self.requests.popleft()
            if len(self.requests) >= 1200 or sum(ip == address for _, ip in self.requests) >= 120:
                return False
            self.requests.append((now, address))
            return True


def make_app(db_path, origin, storage=None, throttle=None):
    if not re.fullmatch(r"https://[a-z0-9-]+(?:\.[a-z0-9-]+)+", origin):
        raise ValueError("Use an HTTPS origin without a path or a port")
    if storage is None:
        pilot.initialize(db_path)
    markup = (pilot.ROOT / "index.html").read_bytes().replace(
        b"<head>", b'<head><meta name="pilot-endpoint" content="/events/suite-v2">', 1)
    compressed = gzip.compress(markup, mtime=0)
    scripts = re.findall(b"<script>(.*?)</script>", markup.replace(b"\r\n", b"\n"), re.S)
    if len(scripts) != 1:
        raise ValueError("Expected one embedded script")
    script_hash = base64.b64encode(hashlib.sha256(scripts[0]).digest()).decode("ascii")
    csp = (f"default-src 'none'; script-src 'sha256-{script_hash}'; style-src 'unsafe-inline'; "
           "connect-src 'self'; img-src 'self' data:; font-src data:; object-src 'none'; "
           "base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
    throttle = throttle or Throttle()

    def application(env, start_response):
        method, path = env["REQUEST_METHOD"], env["PATH_INFO"]

        def reply(status, body=b"", media="text/plain"):
            headers = [
                ("Strict-Transport-Security","max-age=31536000"), ("X-Frame-Options","DENY"),
                ("Cache-Control", "no-store"), ("Referrer-Policy", "no-referrer"),
                ("X-Content-Type-Options", "nosniff"), ("Content-Security-Policy", csp),
                ("Content-Type", media + "; charset=utf-8"),
            ]
            if media == "text/html":
                headers.append(("Vary","Accept-Encoding"))
                if "gzip" in {token.strip().lower() for token in env.get("HTTP_ACCEPT_ENCODING", "").split(",")}:
                    headers.append(("Content-Encoding","gzip"))
                    body = compressed
            if status.startswith("429"):
                headers.append(("Retry-After", "60"))
            if not status.startswith("204"):
                headers.append(("Content-Length", str(len(body))))
            start_response(status, headers)
            return [b"" if method == "HEAD" else body]

        if path == "/healthz" and method in {"GET","HEAD"}:
            try:
                if storage:
                    storage.check()
                else:
                    with closing(pilot.connect(db_path)) as db:
                        db.execute("SELECT 1 FROM invitations LIMIT 1")
            except (sqlite3.Error, OSError):
                return reply("503 Service Unavailable")
            return reply("200 OK", b"ok")
        if path not in {"/","/index.html","/events/suite-v2"}:
            return reply("404 Not Found")
        if not throttle.accept(env["REMOTE_ADDR"], time.monotonic()):
            return reply("429 Too Many Requests")
        if path != "/events/suite-v2":
            if method not in {"GET","HEAD"}:
                return reply("405 Method Not Allowed")
            return reply("200 OK", markup, "text/html")
        if method != "POST":
            return reply("405 Method Not Allowed")
        if env.get("HTTP_ORIGIN") != origin or env.get("HTTP_SEC_FETCH_SITE","same-origin") != "same-origin":
            return reply("403 Forbidden")
        if env.get("CONTENT_TYPE","").split(";")[0].strip().lower() != "application/json":
            return reply("415 Unsupported Media Type")
        try:
            size = int(env.get("CONTENT_LENGTH") or 0)
            if not 0 < size <= 1024:
                return reply("413 Payload Too Large")
            data = json.loads(env["wsgi.input"].read(size))
            if storage:
                storage.record(data)
            else:
                pilot.record(db_path, data, invited_only=True)
        except (TypeError, ValueError, KeyError, RecursionError):
            return reply("400 Bad Request")
        except (sqlite3.Error, OSError):
            return reply("503 Service Unavailable")
        return reply("204 No Content")
    return application


if __name__ == "__main__":
    from waitress import serve

    path = Path(os.environ["PILOT_DB"])
    if not path.is_absolute():
        raise ValueError("PILOT_DB must be an absolute path on persistent storage")
    serve(make_app(path, os.environ["PILOT_ORIGIN"]), host="127.0.0.1", port=8766,
          threads=4, trusted_proxy="127.0.0.1", trusted_proxy_count=1,
          trusted_proxy_headers={"x-forwarded-for"}, max_request_body_size=2048,
          max_request_header_size=8192, expose_tracebacks=False)
