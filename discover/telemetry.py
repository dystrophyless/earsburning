"""Structured request logs correlated with traces, plus best-effort spans and metrics for ADOT.

Each request writes one JSON object per line to stdout. Only the fields in FIELDS
are written: emails, tokens, codes, cookies and query strings never reach the log.
The user is a keyed hash of the account id, so logs can be grouped per user without
identifying anyone. Spans go to the ADOT collector over OTLP/HTTP when
OTEL_EXPORTER_OTLP_ENDPOINT is set; a latency metric goes to its StatsD port when
EB_STATSD is set. Both are best effort and never block or fail a request.
"""
from contextlib import contextmanager
from contextvars import ContextVar
import hashlib
import hmac
import json
import os
import queue
import re
import secrets
import socket
import sys
import time
import urllib.request
from datetime import datetime, timezone
from threading import Lock, Thread

FIELDS = ("ts", "level", "msg", "trace_id", "span_id", "user_id", "method", "path", "status", "duration_ms")
TRACEPARENT_RE = re.compile(r"[0-9a-f]{2}-([0-9a-f]{32})-([0-9a-f]{16})-[0-9a-f]{2}")
XRAY_ROOT_RE = re.compile(r"(?:^|;)\s*root=1-([0-9a-f]{8})-([0-9a-f]{24})\s*(?:;|$)")
XRAY_PARENT_RE = re.compile(r"(?:^|;)\s*parent=([0-9a-f]{16})\s*(?:;|$)")
# Paths are logged without the query string and reduced to safe characters.
PATH_RE = re.compile(r"[^A-Za-z0-9/._-]")
_write_lock = Lock()


def new_trace_id():
    """A W3C trace id whose first 8 hex digits are the epoch second, as X-Ray requires."""
    return f"{int(time.time()):08x}{secrets.token_hex(12)}"


def new_span_id():
    return secrets.token_hex(8)


def trace_context(headers):
    """Return (trace_id, parent_span_id) from traceparent or X-Amzn-Trace-Id, else a new trace."""
    parent = (headers.get("traceparent") or "").strip().lower()
    match = TRACEPARENT_RE.fullmatch(parent)
    if match and set(match.group(1)) != {"0"} and set(match.group(2)) != {"0"}:
        return match.group(1), match.group(2)
    amzn = (headers.get("X-Amzn-Trace-Id") or "").strip().lower()
    root = XRAY_ROOT_RE.search(amzn)
    if root:
        span = XRAY_PARENT_RE.search(amzn)
        return root.group(1) + root.group(2), span.group(1) if span else None
    return new_trace_id(), None


current = ContextVar("discover_trace", default=None)


@contextmanager
def operation(name, kind=3, *, incoming=None, exporter=None):
    context = current.get()
    if incoming is not None:
        trace, parent = trace_context(incoming)
    elif context:
        trace, parent, exporter = context
    else:
        yield None
        return
    child = new_span_id()
    token = current.set((trace, child, exporter))
    start = time.time_ns()
    failed = True
    try:
        yield f"00-{trace}-{child}-01"
        failed = False
    finally:
        current.reset(token)
        if exporter:
            data = {"traceId": trace, "spanId": child, "name": name, "kind": kind,
                    "startTimeUnixNano": str(start), "endTimeUnixNano": str(time.time_ns()),
                    "status": {"code": 2 if failed else 0}}
            if parent:
                data["parentSpanId"] = parent
            exporter.add(data)


@contextmanager
def traced_open(opener, request, *, timeout):
    with operation("HTTP " + request.get_method()) as header:
        if header:
            request.add_header("traceparent", header)
        with opener(request, timeout=timeout) as response:
            yield response


def pseudonym(account, key=None):
    """Keyed, truncated hash of an account id; None stays None."""
    if account is None:
        return None
    key = key if key is not None else os.environ.get("EB_LOG_KEY", "earsburning-logs")
    return hmac.new(key.encode(), str(account).encode(), hashlib.sha256).hexdigest()[:16]


def safe_path(raw):
    path = (raw or "").split("?", 1)[0].split("#", 1)[0]
    return PATH_RE.sub("_", path)[:200]


def record(level, msg, **fields):
    """Build one log object with only the allowed fields."""
    out = {"ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
           "level": level, "msg": str(msg)[:300]}
    for name in FIELDS[3:]:
        if fields.get(name) is not None:
            out[name] = fields[name]
    return out


def emit(obj, stream=None):
    line = json.dumps(obj, separators=(",", ":"), ensure_ascii=True)
    stream = stream or sys.stdout
    with _write_lock:
        stream.write(line + "\n")
        stream.flush()


class Exporter:
    """Sends finished spans to an OTLP/HTTP endpoint from a background thread."""

    def __init__(self, endpoint, service="earsburning-app", interval=5.0, limit=2048):
        self.url = endpoint.rstrip("/") + "/v1/traces"
        self.service = service
        self.interval = interval
        self.spans = queue.Queue(maxsize=limit)
        Thread(target=self._run, daemon=True).start()

    def add(self, span):
        try:
            self.spans.put_nowait(span)
        except queue.Full:
            pass

    def payload(self, spans):
        return {"resourceSpans": [{
            "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": self.service}}]},
            "scopeSpans": [{"scope": {"name": "discover"}, "spans": spans}]}]}

    def _run(self):
        while True:
            time.sleep(self.interval)
            batch = []
            while len(batch) < 512:
                try:
                    batch.append(self.spans.get_nowait())
                except queue.Empty:
                    break
            if not batch:
                continue
            body = json.dumps(self.payload(batch)).encode()
            req = urllib.request.Request(self.url, data=body, headers={"Content-Type": "application/json"})
            try:
                urllib.request.urlopen(req, timeout=3).close()
            except (OSError, ValueError):
                pass


def span(trace_id, span_id, parent, name, start_ns, end_ns, status, method, path):
    attrs = [{"key": "http.request.method", "value": {"stringValue": method}},
             {"key": "url.path", "value": {"stringValue": path}},
             {"key": "http.response.status_code", "value": {"intValue": status}}]
    out = {"traceId": trace_id, "spanId": span_id, "name": name, "kind": 2,
           "startTimeUnixNano": str(start_ns), "endTimeUnixNano": str(end_ns), "attributes": attrs,
           "status": {"code": 2 if status >= 500 else 0}}
    if parent:
        out["parentSpanId"] = parent
    return out


class Telemetry:
    """Request logging, optional spans and an optional StatsD latency metric."""

    def __init__(self, environ=None, stream=None):
        environ = os.environ if environ is None else environ
        self.stream = stream
        self.key = environ.get("EB_LOG_KEY", "earsburning-logs")
        endpoint = environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", "")
        self.exporter = Exporter(endpoint) if endpoint.startswith(("http://", "https://")) else None
        self.statsd = None
        target = environ.get("EB_STATSD", "")
        if ":" in target:
            host, port = target.rsplit(":", 1)
            if port.isdigit():
                self.statsd = (host, int(port))
                self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def log(self, level, msg, **fields):
        emit(record(level, msg, **fields), self.stream)

    def request(self, method, raw_path, status, start, trace_id, span_id, parent=None, account=None):
        """Log one finished request; start is a (monotonic_ns, wall_ns) pair."""
        end_mono = time.monotonic_ns()
        duration_ms = round((end_mono - start[0]) / 1e6, 2)
        path = safe_path(raw_path)
        status = int(status or 0)
        level = "error" if status >= 500 else "warn" if status >= 400 else "info"
        self.log(level, "request", trace_id=trace_id, span_id=span_id, user_id=pseudonym(account, self.key),
                 method=method, path=path, status=status, duration_ms=duration_ms)
        if self.exporter is not None:
            name = f"{method} {path if path.startswith('/api/') or path == '/healthz' else '/'}"
            self.exporter.add(span(trace_id, span_id, parent, name, start[1],
                                   start[1] + (end_mono - start[0]), status, method, path))
        if self.statsd is not None:
            try:
                self.sock.sendto(f"app_latency:{duration_ms}|ms|#status:{status // 100}xx".encode(), self.statsd)
            except OSError:
                pass
