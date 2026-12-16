#!/usr/bin/env python3
"""EarsBurning smoke-test landing server (#31).

Zero-dependency Python 3 server for the React landing page and its two-step
fake checkout (landing-plan.md D14.1, D14.6-D14.8, DR42, DR44, DR45). It serves
the prerendered build in landing/dist (run `npm run build` first) and accepts
the two measured POST actions.

Run locally:   python landing/server.py            -> http://127.0.0.1:4173/
Production:    bind to localhost behind an HTTPS reverse proxy (see #35).

Measurement: every page or action request appends one JSON line to the event
log (schema in landing/README.md). Intentional actions are native POSTs that
are written durably before the 303 redirect. No cookies, no IP addresses,
no third-party requests.
"""

from __future__ import annotations

import json
import os
import re
import sys
import threading
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

ROOT = Path(__file__).resolve().parent
DIST = Path(os.environ.get("EB_DIST", ROOT / "dist")).resolve()
MEASUREMENT_VERSION = "1"
EXPERIMENT_ID = os.environ.get("EB_EXPERIMENT", "d14-discover-smoke")
HOST = os.environ.get("EB_HOST", "127.0.0.1")
PORT = int(os.environ.get("EB_PORT", "4173"))
LOG_PATH = Path(os.environ.get("EB_LOG", ROOT.parent / ".landing-data" / "events.jsonl"))
MAX_BODY = 2048

# One authoritative tier table, shared with the React build (eng-review 2.2).
TIERS = json.loads((ROOT / "src" / "tiers.json").read_text(encoding="utf-8"))

P_PATTERN = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
PREVIEW_UA = re.compile(
    r"bot|crawl|spider|slurp|preview|facebookexternalhit|whatsapp|telegram|slack|discord|"
    r"linkedin|skype|embedly|vkshare|pinterest|headless|curl|wget|python-requests|go-http-client",
    re.IGNORECASE,
)

STATIC_TYPES = {
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".woff2": "font/woff2",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".txt": "text/plain; charset=utf-8",
}

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
        "font-src 'self'; connect-src 'self'; form-action 'self'; base-uri 'none'; "
        "frame-ancestors 'none'"
    ),
    "Referrer-Policy": "same-origin",
    "X-Content-Type-Options": "nosniff",
    "X-Robots-Tag": "noindex, nofollow",
    "X-Frame-Options": "DENY",
}

_log_lock = threading.Lock()
_seq = 0


def _init_seq() -> None:
    """Continue the sequence after a restart so ordering stays deterministic."""
    global _seq
    try:
        with LOG_PATH.open("rb") as fh:
            _seq = sum(1 for _ in fh)
    except FileNotFoundError:
        _seq = 0


def record(event: dict) -> bool:
    """Append one event durably. Returns False if it could not be written."""
    global _seq
    with _log_lock:
        try:
            LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
            _seq += 1
            line = {
                "experiment_id": EXPERIMENT_ID,
                "measurement_version": MEASUREMENT_VERSION,
                "seq": _seq,
                "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                **event,
            }
            with LOG_PATH.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(line, ensure_ascii=False, separators=(",", ":")) + "\n")
                fh.flush()
                os.fsync(fh.fileno())
            return True
        except OSError as exc:  # disk full, permissions, ...
            _seq -= 1
            print(f"event log write failed: {exc}", file=sys.stderr)
            return False


def with_p(path: str, p: str | None, fragment: str = "") -> str:
    url = path + (f"?p={quote(p, safe='')}" if p else "")
    return url + (f"#{fragment}" if fragment else "")


_INTERNAL_URL = re.compile(r'\b(href|action)="(/(?!/)[^"?#]*)(#[^"]*)?"')


def rewrite_internal_links(markup: str, p: str | None) -> str:
    """Carry the personal id on every internal absolute link and form action."""
    if not p:
        return markup

    def repl(m: re.Match) -> str:
        attr, path, frag = m.group(1), m.group(2), m.group(3) or ""
        if path.startswith(("/assets/", "/fonts/", "/brand/", "/js-flag.js")):
            return m.group(0)
        return f'{attr}="{path}?p={quote(p, safe="")}{frag}"'

    return _INTERNAL_URL.sub(repl, markup)


ROUTE = re.compile(r"^/(reserve|reserved|continue)/([a-z]+)/?$")


def dist_file(rel: str) -> Path | None:
    """Resolve a path inside dist/, refusing anything that escapes it."""
    candidate = (DIST / rel.lstrip("/")).resolve()
    if DIST not in candidate.parents or not candidate.is_file():
        return None
    return candidate


def dist_page(rel: str, p: str | None) -> str:
    return rewrite_internal_links((DIST / rel).read_text(encoding="utf-8"), p)


class Handler(BaseHTTPRequestHandler):
    server_version = "EarsBurning"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    # Python's default access log prints client IPs; measurement uses the event log only.
    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return

    # ---------- helpers ----------
    def _parse_p(self) -> tuple[str | None, str]:
        values = parse_qs(urlsplit(self.path).query, keep_blank_values=True).get("p", [])
        if not values:
            return None, "missing"
        if len(values) > 1:
            return None, "duplicate"
        if not P_PATTERN.match(values[0]):
            return None, "invalid"
        return values[0], "valid"

    def _client_facts(self) -> dict:
        ua = self.headers.get("User-Agent", "")
        purpose = (self.headers.get("Sec-Purpose", "") + " " + self.headers.get("Purpose", "")).lower()
        referer = self.headers.get("Referer", "")
        return {
            "ua": ua[:300],
            "automated_ua": bool(PREVIEW_UA.search(ua)) or ua == "",
            "prefetch": "prefetch" in purpose or "prerender" in purpose,
            "internal_referrer": bool(referer) and urlsplit(referer).netloc == self.headers.get("Host", ""),
        }

    def _send(self, status: int, body: bytes, content_type: str, cache: str = "no-store", extra: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        for k, v in SECURITY_HEADERS.items():
            self.send_header(k, v)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _html(self, status: int, markup: str) -> None:
        self._send(status, markup.encode("utf-8"), "text/html; charset=utf-8")

    def _redirect(self, location: str) -> None:
        self._send(HTTPStatus.SEE_OTHER, b"", "text/plain; charset=utf-8", extra={"Location": location})

    def _event(self, event: str, status: int, tier: str | None = None, **extra) -> bool:
        p, p_status = self._parse_p()
        if self.command == "HEAD":
            return True
        return record({
            "event": event,
            "method": self.command,
            "path": urlsplit(self.path).path[:200],
            "tier": tier,
            "p": p,
            "p_status": p_status,
            "status": int(status),
            **self._client_facts(),
            **extra,
        })

    # ---------- GET / HEAD ----------
    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        p, _ = self._parse_p()

        if path in ("/", "/index.html"):
            self._event("landing_requested", HTTPStatus.OK)
            self._html(HTTPStatus.OK, dist_page("index.html", p))
            return

        m = ROUTE.match(path)
        if m and m.group(1) in ("reserve", "reserved") and m.group(2) in TIERS:
            slug = m.group(2)
            if m.group(1) == "reserve":
                self._event("summary_requested", HTTPStatus.OK, slug)
            else:
                self._event("reveal_requested", HTTPStatus.OK, slug)
            self._html(HTTPStatus.OK, dist_page(f"{m.group(1)}/{slug}.html", p))
            return

        suffix = Path(path).suffix
        static = dist_file(path) if suffix in STATIC_TYPES else None
        if static is not None:
            self._send(HTTPStatus.OK, static.read_bytes(), STATIC_TYPES[suffix], cache="no-cache")
            return

        self._event("not_found", HTTPStatus.NOT_FOUND)
        self._html(HTTPStatus.NOT_FOUND, dist_page("error.html", p))

    # ---------- other methods ----------
    def _method_not_allowed(self) -> None:
        self.close_connection = True
        self._send(HTTPStatus.METHOD_NOT_ALLOWED, b"Method not allowed", "text/plain; charset=utf-8", extra={"Allow": "GET, HEAD, POST"})

    do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_TRACE = do_CONNECT = _method_not_allowed

    # ---------- POST ----------
    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        p, _ = self._parse_p()

        try:
            length = int(self.headers.get("Content-Length", "0") or 0)
        except ValueError:
            length = -1
        if length < 0 or length > MAX_BODY:
            self.close_connection = True
            self._event("rejected", HTTPStatus.REQUEST_ENTITY_TOO_LARGE, reason="body_size")
            self._html(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, dist_page("error.html", p))
            return
        if length:
            self.rfile.read(length)

        origin = self.headers.get("Origin")
        origin_status = "absent"
        if origin is not None:
            if origin == "null":
                origin_status = "null"
            elif urlsplit(origin).netloc == self.headers.get("Host", ""):
                origin_status = "same"
            else:
                self._event("rejected", HTTPStatus.FORBIDDEN, reason="cross_origin")
                self._html(HTTPStatus.FORBIDDEN, dist_page("error.html", p))
                return

        if path == "/event/pricing-visible":
            self._event("pricing_visible", HTTPStatus.NO_CONTENT, origin_status=origin_status)
            self._send(HTTPStatus.NO_CONTENT, b"", "text/plain; charset=utf-8")
            return

        m = ROUTE.match(path)
        if m and m.group(1) in ("reserve", "continue") and m.group(2) in TIERS:
            slug = m.group(2)
            event = "reserve_activated" if m.group(1) == "reserve" else "continue_activated"
            target = "/reserve/" if m.group(1) == "reserve" else "/reserved/"
            # The action is accepted only once it is on disk (Astra High, item 4).
            if not self._event(event, HTTPStatus.SEE_OTHER, slug, origin_status=origin_status):
                self._html(HTTPStatus.SERVICE_UNAVAILABLE, dist_page("error.html", p))
                return
            self._redirect(with_p(target + slug, p))
            return

        self._event("rejected", HTTPStatus.NOT_FOUND, reason="unknown_action")
        self._html(HTTPStatus.NOT_FOUND, dist_page("error.html", p))


def main() -> None:
    if not (DIST / "index.html").is_file():
        sys.exit(f"Build missing: run `npm run build` in {ROOT} first.")
    _init_seq()
    httpd = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"EarsBurning landing on http://{HOST}:{PORT}/  (event log: {LOG_PATH})")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
