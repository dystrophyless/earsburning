"""Local server and measurement for the earsburning suite-v2 price test."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timezone
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import secrets
import sqlite3
import time
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
DB = ROOT / "suite-v2.sqlite3"
VERSION = "suite-v2"
# Participants counted per report, in order of first open within the 14-day window.
COHORT = 100
PRICES = {"Starter": 19, "Pro": 39}
BASIC = {"opened", "pricing_seen", "pricing_click"}
CHOICES = {"plan_chosen", "options_changed", "review_closed", "intent_confirmed"}


def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    return db


def initialize(path):
    with closing(connect(path)) as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS invitations (code_hash TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS events (
                version TEXT, received REAL, participant TEXT, visit TEXT, seq INTEGER,
                event TEXT, plan TEXT, x INTEGER, extra INTEGER, price INTEGER,
                PRIMARY KEY(version,visit,seq)
            );
        """)


def digest(code):
    return hashlib.sha256(code.encode("ascii")).hexdigest()


def issue(path, count):
    codes = [secrets.token_urlsafe(12) for _ in range(count)]
    with closing(connect(path)) as db, db:
        db.executemany("INSERT INTO invitations VALUES (?)", [(digest(c),) for c in codes])
    return codes


def validate(data):
    if not isinstance(data, dict) or data.get("version") != VERSION:
        raise ValueError
    visit, seq, name, code = (data[k] for k in ("visit", "seq", "event", "invite"))
    if not re.fullmatch("[a-f0-9]{24}", visit) or type(seq) is not int or not 1 <= seq <= 10000:
        raise ValueError
    if not isinstance(code, str) or (code and not re.fullmatch("[A-Za-z0-9_-]{16}", code)):
        raise ValueError
    if name not in BASIC | CHOICES | {"network_preferred"} or (seq == 1) != (name == "opened"):
        raise ValueError
    fields = {"version","invite","seq","visit","event"}
    plan = x = extra = price = None
    if name == "network_preferred":
        fields.add("network")
        if data["network"] not in {"Reddit","Threads","Bluesky","HN","X"}:
            raise ValueError
        name += "/" + data["network"]
    if name in CHOICES:
        fields |= {"plan","x","extra","price"}
        plan, x, extra, price = (data[k] for k in ("plan","x","extra","price"))
        if plan not in PRICES or type(x) is not bool or type(extra) is not int or not 0 <= extra <= 10000:
            raise ValueError
        if type(price) is not int or price != PRICES[plan] + 29*x + 15*extra:
            raise ValueError
    if set(data) != fields:
        raise ValueError
    return code, visit, seq, name, plan, x, extra, price


def record(path, data, *, invited_only=False):
    code, visit, seq, name, plan, x, extra, price = validate(data)
    with closing(connect(path)) as db, db:
        participant = digest(code) if code else None
        if participant and not db.execute("SELECT 1 FROM invitations WHERE code_hash=?", (participant,)).fetchone():
            participant = None
        if invited_only and not participant:
            return
        db.execute("INSERT OR IGNORE INTO events VALUES (?,?,?,?,?,?,?,?,?,?)",
                   (VERSION,time.time(),participant,visit,seq,name,plan,x,extra,price))


def report(path):
    with closing(connect(path)) as db:
        rows = db.execute("SELECT * FROM events WHERE version=? ORDER BY received,rowid", (VERSION,)).fetchall()
    return summarize(rows)


def summarize(rows):
    # Only individually issued links count. A refresh can create a new visit but not a new participant.
    starts = {}
    visits = defaultdict(list)
    unknown = 0
    for r in rows:
        if not r["participant"]:
            unknown += int(r["event"] == "opened")
            continue
        if r["event"] == "opened":
            starts.setdefault(r["participant"],r["received"])
        visits[r["participant"],r["visit"]].append(r)
    end = next(iter(starts.values()),0) + 14*86400
    cohort = [pid for pid,ts in starts.items() if ts < end][:COHORT]
    seen = defaultdict(set)
    first = {}
    for (pid,visit), events in visits.items():
        if pid not in cohort:
            continue
        ordered = sorted((r for r in events if r["received"] < end),key=lambda r:r["seq"])
        if not ordered or ordered[0]["event"] != "opened":
            continue
        review = None
        preference = None
        for r in ordered:
            event = r["event"]
            if event == "plan_chosen":
                review = r["plan"]
                preference = None
            if event.startswith("network_preferred/") and review:
                preference = event.split("/")[1]
            if event in CHOICES and r["plan"] != review:
                continue
            seen[event].add(pid)
            if event == "intent_confirmed":
                # Order events by their page's start and sequence, even if requests arrive out of order.
                stamp = (ordered[0]["received"],r["seq"])
                if pid not in first or stamp < first[pid][0]:
                    first[pid] = stamp, r, preference
            if event in {"intent_confirmed","review_closed"}:
                review = None
    picks = [item[1] for item in first.values()]
    return {
        "experiment":VERSION,
        "window_end_utc":datetime.fromtimestamp(end,timezone.utc).isoformat() if starts else None,
        "qualified_visitors":len(cohort),
        "pricing_seen":len(seen["pricing_seen"]),
        "pricing_clicked":len(seen["pricing_click"]),
        "chose_plan":len(seen["plan_chosen"]),
        "changed_options":len(seen["options_changed"]),
        "confirmed_any":len(picks),
        "first_starter_19":sum(r["price"] == 19 for r in picks),
        "first_by_plan":dict(Counter(r["plan"] for r in picks)),
        "first_with_x":sum(r["x"] for r in picks),
        "first_with_extra_products":sum(r["extra"] > 0 for r in picks),
        "first_by_monthly_price_usd":dict(Counter(r["price"] for r in picks)),
        "preferred_network":dict(Counter(network for _, _, network in first.values() if network)),
        "excluded_untagged_or_test_opens":unknown,
    }


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # Never write the visitor address, raw invitation or query string to stdout.

    def reply(self, status, body=b""):
        self.send_response(status)
        self.send_header("Content-Type","text/html; charset=utf-8")
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("X-Frame-Options","DENY")
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_GET(self):
        if urlsplit(self.path).path not in {"/","/index.html"}:
            return self.reply(404)
        markup = (ROOT / "index.html").read_bytes().replace(
            b"<head>", b'<head><meta name="pilot-endpoint" content="/events/suite-v2">', 1)
        self.reply(200,markup)

    def do_POST(self):
        if self.path != "/events/suite-v2":
            return self.reply(404)
        if self.headers.get_content_type() != "application/json" or self.headers.get("Sec-Fetch-Site","same-origin") != "same-origin":
            return self.reply(403)
        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= 1024:
                return self.reply(413)
            record(self.server.path,json.loads(self.rfile.read(size)))
        except (ValueError,KeyError,TypeError,OverflowError):
            return self.reply(400)
        self.reply(204)


def serve(path,port):
    server = ThreadingHTTPServer(("127.0.0.1",port),Handler)
    server.path = path
    print("http://127.0.0.1:%d/#pricing" % server.server_port,flush=True)
    with server:
        server.serve_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["serve","report","invite"],nargs="?",default="serve")
    parser.add_argument("--port",type=int,default=8765)
    parser.add_argument("--count",type=int,default=1,choices=range(1,31))
    parser.add_argument("--db",type=Path,default=DB)
    args = parser.parse_args()
    initialize(args.db)
    if args.action == "serve":
        serve(args.db,args.port)
    elif args.action == "report":
        print(json.dumps(report(args.db),indent=2))
    else:
        for code in issue(args.db,args.count):
            print("/?p="+code)
