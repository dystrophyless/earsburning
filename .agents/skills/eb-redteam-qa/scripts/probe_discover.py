"""Run the red-team probes against a checkout of the Discover server and print JSON.

Usage: python -I probe_discover.py <checkout-root>

The checkout is imported, never executed with its own entry point. All data lives
in a throwaway SQLite file. No network access besides 127.0.0.1 is used.
"""
import http.client
import json
import os
import sqlite3
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.server import ThreadingHTTPServer
from threading import Thread


def main(root):
    sys.path.insert(0, root)
    from discover.__main__ import handler
    from discover.auth import Auth
    from discover.feed import Store

    tmp = tempfile.TemporaryDirectory()
    path = os.path.join(tmp.name, "d.sqlite")
    owner = Store(path, account="owner")
    owner.configure("p", ["CRM"])
    owner.refresh("p", lambda term: [dict(objectID="1", title="Looking for a CRM tool", story_text="",
                                          created_at_i=1700000000)])
    auth = Auth(path)
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler(owner, "p", auth=auth))
    Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_port

    def call(method, url, payload=None, token=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
        h = dict(headers or {})
        body = None
        if payload is not None:
            body = json.dumps(payload).encode()
            h["Content-Type"] = "application/json"
        if token:
            h["Cookie"] = "eb_session=" + token
        try:
            conn.request(method, url, body=body, headers=h)
            res = conn.getresponse()
            raw = res.read()
            return res.status, raw.decode("utf-8", "replace"), dict(res.getheaders())
        except OSError as error:
            return 0, str(error), {}
        finally:
            conn.close()

    def signup(email, password="correct horse 1"):
        status, _, headers = call("POST", "/api/auth/signup", dict(email=email, password=password))
        cookie = headers.get("Set-Cookie", "")
        return status, (cookie.split(";")[0].split("=", 1)[1] if "=" in cookie else None)

    def users():
        with closing(sqlite3.connect(path)) as db:
            return db.execute("SELECT COUNT(*) FROM users").fetchone()[0]

    results = []

    def record(cls, name, ok, detail):
        results.append(dict(cls=cls, name=name, ok=bool(ok), detail=detail))

    _, a = signup("alice@example.com")
    _, b = signup("bob@example.com")
    marker = "ALICE-SECRET-PRODUCT"
    s, _, _ = call("PUT", "/api/discover/product", dict(product=marker, phrases=["alice only phrase"]), token=a,
                   headers={"Host": f"127.0.0.1:{port}"})
    # IDOR
    for url in ("/api/discover", "/api/discover/product", "/api/discover/profile", "/api/discover/signals"):
        s, body, _ = call("GET", url, token=b)
        record("IDOR", f"bob reads alice data via {url}", marker not in body and "alice only phrase" not in body,
               f"status {s}")
        s, body, _ = call("GET", url + ("&" if "?" in url else "?") + "account=owner", token=b)
        record("IDOR", f"account query parameter on {url} is ignored", "Looking for a CRM" not in body, f"status {s}")
    s, body, _ = call("GET", "/api/discover")
    record("IDOR", "anonymous request is refused", s in (401, 403), f"status {s}")
    s, body, _ = call("GET", "/api/discover", token="0" * 64)
    record("IDOR", "forged session token is refused", s in (401, 403), f"status {s}")
    s, _, _ = call("POST", "/api/discover/decisions", dict(item="1", decision="pass", account="owner"), token=b)
    record("IDOR", "decision on another account's item id is not accepted", s in (404, 400), f"status {s}")
    s, _, _ = call("PUT", "/api/discover/product", dict(product="x", phrases=["y"]), token=b,
                   headers={"Host": "evil.example"})
    record("IDOR", "state change with a foreign Host header is refused (DNS rebinding and CSRF)", s == 403,
           f"status {s}")
    # SQLi
    before = users()
    for email in ("' OR '1'='1", "a@b.co' --", "x@y.zz'); DROP TABLE users;--"):
        s, _, _ = call("POST", "/api/auth/login", dict(email=email, password="x' OR '1'='1"))
        record("SQLi", f"login with {email!r}", s in (400, 401), f"status {s}")
    s2, _, _ = call("PUT", "/api/discover/product",
                    dict(product="x'); DROP TABLE users;--", phrases=["' OR 1=1 --"]), token=a,
                    headers={"Host": f"127.0.0.1:{port}"})
    record("SQLi", "product and phrase payload", s2 in (200, 400), f"status {s2}")
    s3, _, _ = call("POST", "/api/discover/decisions", dict(item="1' OR '1'='1", decision="pass"), token=a)
    record("SQLi", "decision item id payload", s3 in (400, 404), f"status {s3}")
    record("SQLi", "users table intact", users() == before, f"{before} users before, {users()} after")
    # XSS
    payload = "<script>alert(1)</script>"
    call("PUT", "/api/discover/product", dict(product=payload, phrases=[payload]), token=a)
    s, body, headers = call("GET", "/api/discover/product", token=a)
    record("XSS", "stored payload comes back as application/json", headers.get("Content-Type", "").startswith("application/json"),
           headers.get("Content-Type", ""))
    record("XSS", "X-Content-Type-Options nosniff is set", headers.get("X-Content-Type-Options", "").lower() == "nosniff",
           headers.get("X-Content-Type-Options", "missing"))
    s, body, headers = call("GET", "/")
    record("XSS", "Content-Security-Policy header on the app page", "Content-Security-Policy" in headers,
           headers.get("Content-Security-Policy", "missing"))
    # Race and rate limit
    s, _ = signup("racer@example.com")
    with ThreadPoolExecutor(20) as pool:
        codes = list(pool.map(lambda _: signup("same@example.com")[0], range(20)))
    record("race", "20 parallel signups of one email create one account",
           codes.count(200) + codes.count(201) == 1, f"statuses {sorted(set(codes))}, accepted {codes.count(200) + codes.count(201)}")
    with ThreadPoolExecutor(30) as pool:
        codes = list(pool.map(lambda _: call("POST", "/api/auth/login",
                                              dict(email="racer@example.com", password="wrong password"))[0], range(30)))
    wrong = codes.count(401)
    record("race", "30 parallel wrong logins respect the 5-failure lock", wrong <= 5,
           f"{wrong} wrong-password attempts were evaluated, {codes.count(429)} were locked out")
    s, _, _ = call("POST", "/api/auth/login", dict(email="racer@example.com", password="correct horse 1"))
    record("rate-limit", "correct password is refused while locked", s == 429, f"status {s}")
    for variant in ("RACER@example.com", " racer@example.com "):
        s, _, _ = call("POST", "/api/auth/login", dict(email=variant, password="correct horse 1"))
        record("rate-limit", f"email variant {variant!r} does not reset the lock", s == 429, f"status {s}")
    s, _, _ = call("POST", "/api/auth/login", dict(email="racer@example.com", password="x"),
                   headers={"X-Forwarded-For": "203.0.113.9"})
    record("rate-limit", "rotating X-Forwarded-For does not reset the lock", s == 429, f"status {s}")
    s, _, _ = call("POST", "/api/auth/login", dict(email="alice@example.com", password="nope"))
    for _ in range(5):
        call("POST", "/api/auth/login", dict(email="alice@example.com", password="nope"))
    s, _, _ = call("POST", "/api/auth/login", dict(email="alice@example.com", password="correct horse 1"))
    record("rate-limit", "anonymous attacker can lock a known victim email (availability)", s != 429,
           f"victim's own correct login returned {s} after 6 failures from another client")
    before = users()
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda n: signup(f"bulk{n}@example.com")[0], range(60)))
    created = users() - before
    record("rate-limit", "account creation is throttled per client (per-account quotas cannot be multiplied)",
           created < 60, f"{created} of 60 signups from one client succeeded")
    server.shutdown()
    print(json.dumps(results, indent=1))


if __name__ == "__main__":
    main(os.path.abspath(sys.argv[1]))
