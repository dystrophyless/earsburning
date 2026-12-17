#!/usr/bin/env python3
"""earsburning smoke-test landing server (#31).

Zero-dependency Python 3 server for the React landing page and its two-step
fake checkout (landing-plan.md D14.1, D14.6-D14.8, DR42, DR44, DR45). It serves
the prerendered build in landing/dist (run `npm run build` first) and accepts
the two measured POST actions.

Run locally:   python landing/server.py            -> http://127.0.0.1:4173/
Production:    bind to localhost behind an HTTPS reverse proxy (see #35) and
               set EB_PUBLIC_ORIGIN, for example https://earsburning.app.

Two append-only logs, schema in landing/README.md:
- the event log (EB_LOG): one line per page or action request. A measured
  action is on disk before its 303 redirect; a failed write is rolled back.
- the operations log (EB_OPS_LOG): technical failures, so the report can tell
  a quiet experiment from a broken one.
No cookies, no IP addresses, no third-party requests.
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
OPS_PATH = Path(os.environ.get("EB_OPS_LOG", LOG_PATH.with_name(LOG_PATH.stem + "-ops.jsonl")))
PUBLIC_ORIGIN = os.environ.get("EB_PUBLIC_ORIGIN", "")  # empty: same host as the request, over http
MAX_BODY = 2048

# One authoritative tier table, shared with the React build (eng-review 2.2).
TIERS = json.loads((ROOT / "src" / "tiers.json").read_text(encoding="utf-8"))

# Syntax only. Production ids are 22-character base64url (128-bit, make_ids.py);
# shorter preview ids are accepted so QA links stay readable. Qualification
# comes from the recruitment register, never from this pattern.
P_PATTERN = re.compile(r"[A-Za-z0-9_-]{8,64}")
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
    ".webp": "image/webp",
    ".webm": "video/webm",
    ".ico": "image/x-icon",
    ".txt": "text/plain; charset=utf-8",
}

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; media-src 'self'; "
        "font-src 'self'; connect-src 'self'; form-action 'self'; base-uri 'none'; "
        "frame-ancestors 'none'"
    ),
    "Referrer-Policy": "same-origin",
    "X-Content-Type-Options": "nosniff",
    "X-Robots-Tag": "noindex, nofollow",
    "X-Frame-Options": "DENY",
}

FALLBACK_ERROR = (
    b"<!doctype html><html lang=\"en\"><meta charset=\"utf-8\"><title>Page couldn't open</title>"
    b"<h1>This page couldn't open. No order was placed.</h1><p><a href=\"/#pricing\">Back to plans</a></p></html>"
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


# ---------------------------------------------------------------- logs

_log_lock = threading.Lock()
_ops_lock = threading.Lock()
_seq = 0
_compromised = False  # measured actions are refused while this is set


def halt_path() -> Path:
    """Marker that keeps measurement halted across restarts until `--repair`."""
    return LOG_PATH.with_name(LOG_PATH.name + ".halted")


def ops(kind: str, **fields) -> bool:
    """Record a technical failure. Never raises and never includes addresses.

    Returns whether the line reached the operations log on disk.
    """
    line = json.dumps({"experiment_id": EXPERIMENT_ID, "ts": _now(), "kind": kind, **fields},
                      ensure_ascii=False, separators=(",", ":"))
    stored = False
    with _ops_lock:
        try:
            OPS_PATH.parent.mkdir(parents=True, exist_ok=True)
            with OPS_PATH.open("a+b") as fh:
                # Start on a fresh line, so a torn earlier write never swallows this one.
                size = fh.seek(0, os.SEEK_END)
                fh.seek(max(size - 1, 0))
                lead = b"\n" if size and fh.read(1) != b"\n" else b""
                fh.write(lead + (line + "\n").encode("utf-8"))
                fh.flush()
                os.fsync(fh.fileno())
            stored = True
        except OSError:
            pass
    try:
        print(line, file=sys.stderr)
    except OSError:
        pass
    return stored


def _halt(reason: str, seq: int, offset: int | None, record_line: str) -> None:
    """Stop measurement durably: the log may hold a row whose visitor saw an error.

    The halt is kept in two places, the marker file and the operations log, so
    losing either one still keeps measurement stopped after a restart.
    """
    global _compromised
    _compromised = True
    info = {"reason": reason, "seq": seq, "offset": offset, "record": record_line}
    marker_ok = True
    try:
        with halt_path().open("w", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": _now(), **info}, ensure_ascii=False) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
    except OSError as exc:
        marker_ok = False
        ops("halt_marker_failed", error=type(exc).__name__, seq=seq, offset=offset)
    if not ops("measurement_halted", **info) and not marker_ok:
        print("CRITICAL: measurement halted but neither the halt marker nor the operations log could be "
              "written. Do not restart the server before checking the event log by hand.", file=sys.stderr)


def unresolved_halt() -> dict | None:
    """The halt still waiting for repair: from the marker, else from the operations log."""
    marker = halt_path()
    if marker.exists():
        try:
            return json.loads(marker.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"reason": "halt_marker_unreadable"}
    try:
        lines = OPS_PATH.read_bytes().splitlines() if OPS_PATH.exists() else []
    except OSError:
        return {"reason": "ops_log_unreadable"}
    pending = None
    for number, raw in enumerate(lines, 1):
        try:
            row = json.loads(raw.decode("utf-8"))
            kind = row.get("kind")
            if not isinstance(kind, str) or not kind:
                raise ValueError("no kind")
        except (ValueError, AttributeError):  # includes UnicodeDecodeError
            # A damaged line may have been a halt: stop until someone checks by hand.
            pending = {"reason": "ops_log_malformed", "line": number}
            continue
        if kind == "measurement_halted":
            pending = row if "offset" in row else {"reason": "ops_log_malformed", "line": number}
        elif kind == "log_repaired":
            pending = None
    return pending


def _close_halt(**fields) -> bool:
    if not ops("log_repaired", **fields):
        print("The operations log could not record the repair; measurement stays halted.")
        return False
    halt_path().unlink(missing_ok=True)
    return True


def repair_log(checked: bool = False) -> bool:
    """Operator repair after a halt: remove the unconfirmed row and resume.

    Truncates the event log to the recorded offset only if every byte after it
    belongs to the attempted row (the whole row or a torn start of it). The
    marker is removed and `log_repaired` closes the halt in the operations log.
    With `checked`, the operator states that the event log was inspected and
    fixed by hand; the halt is closed without touching the event log.
    """
    info = unresolved_halt()
    if info is None:
        print("Nothing to repair: measurement is not halted.")
        return True
    if checked:
        if not _close_halt(manual=True, reason=info.get("reason"), seq=info.get("seq"), offset=info.get("offset")):
            return False
        print("Halt closed after a manual check. Measurement can resume.")
        return True
    offset, record_line = info.get("offset"), info.get("record")
    data = LOG_PATH.read_bytes() if LOG_PATH.exists() else b""
    if not isinstance(offset, int) or not isinstance(record_line, str) or offset > len(data):
        print("Cannot repair automatically: the halt record does not match the log. Check the event log by hand, "
              "then run `server.py --repair --checked`.")
        return False
    tail = data[offset:]
    if not (record_line + "\n").encode("utf-8").startswith(tail):
        print("Cannot repair automatically: the bytes after the recorded offset are not the unconfirmed row. "
              "Check the event log by hand, then run `server.py --repair --checked`.")
        return False
    with LOG_PATH.open("r+b") as fh:
        fh.truncate(offset)
        fh.flush()
        os.fsync(fh.fileno())
    if not _close_halt(seq=info.get("seq"), offset=offset, removed_bytes=len(tail)):
        return False
    print(f"Repaired: removed {len(tail)} bytes (seq {info.get('seq')}). Measurement can resume.")
    return True


def init_log() -> None:
    """Repair a torn last line, validate the log and continue its sequence."""
    global _seq, _compromised
    _seq, _compromised = 0, False
    halt = unresolved_halt()
    if halt is not None:
        _compromised = True
        ops("measurement_still_halted", reason=halt.get("reason"), seq=halt.get("seq"), offset=halt.get("offset"))
        return  # leave the event log untouched until an explicit repair checks it
    if not LOG_PATH.exists():
        return
    data = LOG_PATH.read_bytes()
    end = data.rfind(b"\n") + 1
    if end < len(data):
        with LOG_PATH.open("r+b") as fh:
            fh.truncate(end)
            fh.flush()
            os.fsync(fh.fileno())
        ops("log_tail_repaired", removed_bytes=len(data) - end)
    last = 0
    for number, raw in enumerate(data[:end].splitlines(), 1):
        try:
            seq = int(json.loads(raw)["seq"])
        except (ValueError, KeyError, TypeError):
            _compromised = True
            ops("log_invalid_line", line=number)
            continue
        if seq <= last:
            _compromised = True
            ops("log_sequence_error", line=number)
        last = max(last, seq)
    _seq = last


def record(event: dict) -> bool:
    """Append one event durably. On any failure the file is rolled back and False returned."""
    global _seq, _compromised
    with _log_lock:
        if _compromised:
            ops("event_not_recorded", reason="log_compromised", event=event.get("event"),
                tier=event.get("tier"), p=event.get("p"))
            return False
        seq = _seq + 1
        line = {"experiment_id": EXPERIMENT_ID, "measurement_version": MEASUREMENT_VERSION,
                "seq": seq, "ts": _now(), **event}
        data = (json.dumps(line, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
        offset = None
        try:
            LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
            with LOG_PATH.open("ab") as fh:
                offset = fh.seek(0, os.SEEK_END)
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
        except OSError as exc:
            recovered, synced = True, True
            if offset is not None:
                try:
                    with LOG_PATH.open("r+b") as fh:
                        fh.truncate(offset)
                        fh.flush()
                        try:
                            os.fsync(fh.fileno())
                        except OSError:
                            synced = False
                except OSError:
                    recovered = False
            ops("event_not_recorded", reason=type(exc).__name__, rolled_back=recovered, rollback_synced=synced,
                seq=seq, offset=offset, event=event.get("event"), tier=event.get("tier"), p=event.get("p"))
            if not (recovered and synced):
                # The row may still be on disk (now or after a crash): stop until repaired.
                _halt("rollback_failed" if not recovered else "rollback_not_synced", seq, offset,
                      data.decode("utf-8").rstrip("\n"))
            return False
        _seq = seq
        return True


# ---------------------------------------------------------------- pages

def with_p(path: str, p: str | None, fragment: str = "") -> str:
    url = path + (f"?p={quote(p, safe='')}" if p else "")
    return url + (f"#{fragment}" if fragment else "")


_INTERNAL_URL = re.compile(r'\b(href|action)="(/(?!/)[^"?#]*)(#[^"]*)?"')


def rewrite_internal_links(markup: str, p: str | None) -> str:
    """Carry the personal id on internal links and forms, and hand it to React.

    The React client builds the same action URLs from `data-p`, so a client
    re-render keeps the id (no attribution loss after hydration recovery).
    """
    if not p:
        return markup
    q = quote(p, safe="")

    def repl(m: re.Match) -> str:
        attr, path, frag = m.group(1), m.group(2), m.group(3) or ""
        if path.startswith(("/assets/", "/fonts/", "/brand/", "/js-flag.js")):
            return m.group(0)
        return f'{attr}="{path}?p={q}{frag}"'

    markup = _INTERNAL_URL.sub(repl, markup)
    return markup.replace('<div id="root" ', f'<div id="root" data-p="{q}" ', 1)


ROUTE = re.compile(r"/(reserve|reserved|continue)/([a-z]+)/?")


def dist_file(rel: str) -> Path | None:
    """Resolve a path inside dist/, refusing anything that escapes it."""
    candidate = (DIST / rel.lstrip("/")).resolve()
    if DIST not in candidate.parents or not candidate.is_file():
        return None
    return candidate


def dist_page(rel: str, p: str | None) -> str:
    return rewrite_internal_links((DIST / rel).read_text(encoding="utf-8"), p)


# A serialized origin: scheme://host[:port], nothing else (no path, query,
# fragment or credentials). Port 0 and leading zeros are malformed, not default.
_ORIGIN = re.compile(r"(https?)://([A-Za-z0-9.-]+|\[[0-9A-Fa-f:.]+\])(?::([1-9][0-9]{0,4}))?")


def _origin_key(value: str) -> tuple[str, str, int] | None:
    m = _ORIGIN.fullmatch(value)
    if not m:
        return None
    scheme, host, port = m.group(1), m.group(2).lower(), m.group(3)
    number = int(port) if port else {"http": 80, "https": 443}[scheme]
    if number > 65535:
        return None
    return scheme, host, number


# ---------------------------------------------------------------- handler

class Handler(BaseHTTPRequestHandler):
    server_version = "earsburning"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    # Python's default access log prints client addresses; it stays off.
    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        """Malformed requests and unknown methods get the site headers too."""
        self.close_connection = True
        if code == HTTPStatus.NOT_IMPLEMENTED:  # an unknown method on an existing site
            code = HTTPStatus.METHOD_NOT_ALLOWED
        try:
            allow = {"Allow": self._allowed()} if code == HTTPStatus.METHOD_NOT_ALLOWED else None
        except Exception:  # noqa: BLE001  (request line not parsed)
            allow = None
        try:
            self._send(code, f"{int(code)} {HTTPStatus(code).phrase}".encode(), "text/plain; charset=utf-8", extra=allow)
        except Exception:  # noqa: BLE001
            pass

    # ---------- helpers ----------
    def _path(self) -> str:
        return urlsplit(self.path).path

    def _allowed(self) -> str:
        path = self._path()
        m = ROUTE.fullmatch(path)
        if path == "/event/pricing-visible" or (m and m.group(1) == "continue"):
            return "POST"
        if m and m.group(1) == "reserve":
            return "GET, HEAD, POST"
        return "GET, HEAD"

    def _parse_p(self) -> tuple[str | None, str]:
        values = parse_qs(urlsplit(self.path).query, keep_blank_values=True).get("p", [])
        if not values:
            return None, "missing"
        if len(values) > 1:
            return None, "duplicate"
        if not P_PATTERN.fullmatch(values[0]):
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

    def _origin_status(self) -> str:
        """same / absent / null / cross. Only same and absent may act (measurement freeze)."""
        origin = self.headers.get("Origin")
        if origin is None:
            return "absent"
        if origin == "null":
            return "null"
        expected = PUBLIC_ORIGIN or f"http://{self.headers.get('Host', '')}"
        mine, theirs = _origin_key(expected), _origin_key(origin)
        return "same" if mine is not None and mine == theirs else "cross"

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

    def _video(self, body: bytes) -> None:
        """Serve one byte range for a seek. Fall back to a full response for other requests."""
        size = len(body)
        headers = {"Accept-Ranges": "bytes"}
        status = HTTPStatus.OK
        requested = self.headers.get("Range", "")
        match = re.fullmatch(r"bytes=([0-9]{0,18})-([0-9]{0,18})", requested, re.IGNORECASE)
        if self.command == "GET" and "If-Range" not in self.headers and match and any(match.groups()):
            first, last = match.groups()
            start = int(first) if first else max(0, size - int(last))
            end = min(int(last), size - 1) if first and last else size - 1
            if start > end:
                status = HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE
                headers["Content-Range"] = f"bytes */{size}"
                body = b""
            else:
                status = HTTPStatus.PARTIAL_CONTENT
                headers["Content-Range"] = f"bytes {start}-{end}/{size}"
                body = body[start:end + 1]
        self._send(status, body, STATIC_TYPES[".webm"], cache="no-cache", extra=headers)

    def _html(self, status: int, markup: str) -> None:
        self._send(status, markup.encode("utf-8"), "text/html; charset=utf-8")

    def _error_page(self, status: int, p: str | None) -> None:
        try:
            body = dist_page("error.html", p).encode("utf-8")
        except Exception:  # noqa: BLE001  (the error page must not fail)
            body = rewrite_internal_links(FALLBACK_ERROR.decode("utf-8"), p).encode("utf-8")
        self._send(status, body, "text/html; charset=utf-8")

    def _redirect(self, location: str) -> None:
        self._send(HTTPStatus.SEE_OTHER, b"", "text/plain; charset=utf-8", extra={"Location": location})

    def _event(self, event: str, status: int, tier: str | None = None, **extra) -> bool:
        if self.command == "HEAD":
            return True
        p, p_status = self._parse_p()
        return record({
            "event": event,
            "method": self.command,
            "path": self._path()[:200],
            "tier": tier,
            "p": p,
            "p_status": p_status,
            "status": int(status),
            **self._client_facts(),
            **extra,
        })

    def _guarded(self, handler) -> None:
        """Request boundary: any unexpected failure becomes a sanitized 500."""
        try:
            handler()
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except Exception as exc:  # noqa: BLE001
            ops("server_error", method=self.command, path=self._path()[:200], error=type(exc).__name__)
            self.close_connection = True
            try:
                p = self._parse_p()[0]
            except Exception:  # noqa: BLE001  (an unparsable request keeps no id)
                p = None
            try:
                self._error_page(HTTPStatus.INTERNAL_SERVER_ERROR, p)
            except Exception:  # noqa: BLE001
                pass

    # ---------- GET / HEAD ----------
    def do_HEAD(self) -> None:
        self._guarded(self._get)

    def do_GET(self) -> None:
        self._guarded(self._get)

    def _get(self) -> None:
        path = self._path()
        p, _ = self._parse_p()

        page, event, tier = None, None, None
        if path in ("/", "/index.html"):
            page, event = "index.html", "landing_requested"
        else:
            m = ROUTE.fullmatch(path)
            if m and m.group(1) in ("reserve", "reserved") and m.group(2) in TIERS:
                tier = m.group(2)
                page = f"{m.group(1)}/{tier}.html"
                event = "summary_requested" if m.group(1) == "reserve" else "reveal_requested"

        if page:
            # Prepare the response first, so a broken page is never logged as a visit.
            try:
                markup = dist_page(page, p)
            except OSError as exc:
                ops("page_unavailable", path=path, error=type(exc).__name__, p=p)
                self._error_page(HTTPStatus.SERVICE_UNAVAILABLE, p)
                return
            # A visit that is not on disk is not served either, so the
            # denominator never silently loses a visitor who then acts.
            if not self._event(event, HTTPStatus.OK, tier):
                self._error_page(HTTPStatus.SERVICE_UNAVAILABLE, p)
                return
            self._html(HTTPStatus.OK, markup)
            return

        suffix = Path(path).suffix
        static = dist_file(path) if suffix in STATIC_TYPES else None
        if static is not None:
            if suffix == ".webm":
                self._video(static.read_bytes())
            else:
                self._send(HTTPStatus.OK, static.read_bytes(), STATIC_TYPES[suffix], cache="no-cache")
            return

        self._event("not_found", HTTPStatus.NOT_FOUND)
        self._error_page(HTTPStatus.NOT_FOUND, p)

    # ---------- POST ----------
    def do_POST(self) -> None:
        self._guarded(self._post)

    def _post(self) -> None:
        path = self._path()
        p, _ = self._parse_p()
        origin_status = self._origin_status()

        try:
            length = int(self.headers.get("Content-Length", "0") or 0)
        except ValueError:
            length = -1
        if length < 0 or length > MAX_BODY:
            self.close_connection = True
            self._event("rejected", HTTPStatus.REQUEST_ENTITY_TOO_LARGE, reason="body_size", origin_status=origin_status)
            self._error_page(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, p)
            return
        if length:
            self.rfile.read(length)

        if origin_status in ("cross", "null"):
            self._event("rejected", HTTPStatus.FORBIDDEN, reason=f"origin_{origin_status}", origin_status=origin_status)
            self._error_page(HTTPStatus.FORBIDDEN, p)
            return

        if path == "/event/pricing-visible":
            if not self._event("pricing_visible", HTTPStatus.NO_CONTENT, origin_status=origin_status):
                self._send(HTTPStatus.SERVICE_UNAVAILABLE, b"", "text/plain; charset=utf-8")
                return
            self._send(HTTPStatus.NO_CONTENT, b"", "text/plain; charset=utf-8")
            return

        m = ROUTE.fullmatch(path)
        if m and m.group(1) in ("reserve", "continue") and m.group(2) in TIERS:
            tier = m.group(2)
            event = "reserve_activated" if m.group(1) == "reserve" else "continue_activated"
            target = "/reserve/" if m.group(1) == "reserve" else "/reserved/"
            # Accepted only once it is on disk; a failed write is rolled back
            # and reported in the operations log (measurement freeze).
            if not self._event(event, HTTPStatus.SEE_OTHER, tier, origin_status=origin_status):
                self._error_page(HTTPStatus.SERVICE_UNAVAILABLE, p)
                return
            self._redirect(with_p(target + tier, p))
            return

        if m and m.group(1) == "reserved":
            self.send_error(HTTPStatus.METHOD_NOT_ALLOWED)
            return
        self._event("rejected", HTTPStatus.NOT_FOUND, reason="unknown_action", origin_status=origin_status)
        self._error_page(HTTPStatus.NOT_FOUND, p)


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address) -> None:  # noqa: ARG002
        """Replace the default handler, which prints the client address."""
        ops("server_error_unhandled", error=type(sys.exc_info()[1]).__name__)


def main() -> None:
    if sys.argv[1:2] == ["--repair"] and sys.argv[2:] in ([], ["--checked"]):
        sys.exit(0 if repair_log(checked=sys.argv[2:] == ["--checked"]) else 1)
    if not (DIST / "index.html").is_file():
        sys.exit(f"Build missing: run `npm run build` in {ROOT} first.")
    init_log()
    httpd = Server((HOST, PORT), Handler)
    print(f"earsburning landing on http://{HOST}:{PORT}/  (event log: {LOG_PATH}, operations log: {OPS_PATH})")
    if _compromised:
        print("WARNING: measurement is halted; measured actions are refused. See the operations log, "
              "then run `python landing/server.py --repair` after checking the log.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
