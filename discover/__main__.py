"""Local JSON endpoint for one configured product."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import re
from pathlib import Path
from threading import Event, Thread

from . import feed, lemmy, reddit, stackexchange
from .feed import ACCOUNT_RE, Store

SOURCES = {"hn": lambda p, t: feed.collect(p, t, feed.search), "reddit": reddit.collect,
           "stackexchange": stackexchange.source(), "lemmy": lemmy.source()}


def poll(store, product, stop, interval, **options):
    while not stop.wait(interval):
        store.refresh(product, **options)


def handler(store, product):
    class Feed(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                return self.send_error(403)
            if self.path != "/api/discover":
                return self.send_error(404)
            try:
                body = json.dumps(store.feed(product)).encode()
            except KeyError:
                return self.send_error(404)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                return self.send_error(403)
            if self.path != "/api/discover/decisions":
                return self.send_error(404)
            kind = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if kind != "application/json":
                return self.send_error(400)
            length = (self.headers.get("Content-Length") or "").strip()
            if not (length.isascii() and length.isdigit()) or int(length) > 4096:
                return self.send_error(400)
            raw = self.rfile.read(int(length))
            if len(raw) != int(length):
                return self.send_error(400)
            try:
                data = json.loads(raw)
            except (ValueError, RecursionError):
                return self.send_error(400)
            if not isinstance(data, dict):
                return self.send_error(400)
            item, decision = data.get("item"), data.get("decision")
            if not isinstance(item, str) or not isinstance(decision, str):
                return self.send_error(400)
            try:
                result = store.decide(product, item, decision)
            except ValueError:
                return self.send_error(400)
            except KeyError:
                return self.send_error(404)
            body = json.dumps(result).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    return Feed


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("product")
    parser.add_argument("terms", nargs="*")
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--port", type=int, default=8767)
    parser.add_argument("--db", type=Path, default=Path(".runs/discover.sqlite3"))
    parser.add_argument("--account", default=os.environ.get("DISCOVER_ACCOUNT") or "owner")
    parser.add_argument("--sources", default="hn", help="comma-separated: " + ",".join(SOURCES))
    parser.add_argument("--se-sites", default=",".join(stackexchange.SITES),
                        help="comma-separated Stack Exchange sites")
    parser.add_argument("--lemmy-instance", default=lemmy.INSTANCE, help="Lemmy instance host")
    args = parser.parse_args()
    if not ACCOUNT_RE.fullmatch(args.account):
        parser.error("Invalid account")
    sites = tuple(s.strip() for s in args.se_sites.split(",") if s.strip())
    if not sites or any(not re.fullmatch(r"[a-z0-9.-]{1,64}", s) for s in sites):
        parser.error("--se-sites takes comma-separated site names such as softwarerecs")
    if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", args.lemmy_instance):
        parser.error("--lemmy-instance takes a host name such as lemmy.world")
    SOURCES.update(stackexchange=stackexchange.source(sites), lemmy=lemmy.source(args.lemmy_instance))
    names = list(dict.fromkeys(n.strip() for n in args.sources.split(",") if n.strip()))
    if not names or any(n not in SOURCES for n in names):
        parser.error("--sources takes a comma-separated subset of " + ",".join(SOURCES))
    options = {} if names == ["hn"] else dict(sources=[SOURCES[n] for n in names])
    args.db.parent.mkdir(parents=True, exist_ok=True)
    try:
        store = Store(args.db, account=args.account)
    except ValueError as e:
        parser.error(str(e))
    if args.terms:
        store.configure(args.product, args.terms)
    try:
        store.refresh(args.product, **options)
    except KeyError:
        parser.error("Supply search terms on the first run for this product")
    if args.once:
        print(json.dumps(store.feed(args.product)))
        return
    stop = Event()
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler(store, args.product)) as server:
        worker = Thread(target=poll, args=(store, args.product, stop, 900), kwargs=options, daemon=True)
        worker.start()
        print(f"http://127.0.0.1:{server.server_port}/api/discover", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            stop.set()


if __name__ == "__main__":
    main()
