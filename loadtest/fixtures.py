"""Disposable load target using the Discover handler and offline search fixtures."""
import argparse
import json
import os
from pathlib import Path
import secrets
import time
from http.server import ThreadingHTTPServer

from discover.__main__ import APP, handler
from discover.auth import Auth
from discover.feed import Store, collect
from discover.pages import PageError
from discover.profile import ProfileStore
from discover.scoring import RuleProvider, scorer

LANDING = Path(__file__).resolve().parents[1] / "pilot" / "index.html"


def fixture_source(product, terms):
    def hits(term):
        return [
            dict(objectID=str(1000 + index), title=f"Looking for {term} for team {index + 1}",
                 story_text="We need a tool for a small team.",
                 created_at_i=int(time.time()) - index * 21600)
            for index in range(12)
        ]

    return collect(product, terms, hits)


def disabled_fetch(_url):
    raise PageError("External page fetches are disabled on this fixture target")


def seed(auth, manifest_path, session_count, browser_count, refresh):
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive creation and restrictive POSIX permissions keep live tokens out of stdout.
    fd = os.open(manifest_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    sessions, users = [], []
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        batch = secrets.token_hex(6)
        for index in range(session_count + browser_count):
            email = f"load-{batch}-{index}@example.test"
            password = secrets.token_urlsafe(24)
            _, token = auth.signup(email, password)
            _, account = auth.lookup(token)
            store = Store(auth.path, account=account)
            terms = ["post scheduler", "content calendar"]
            product, _ = store.setup("Fixture Planner", terms)
            ProfileStore(auth.path, account).confirm({
                "product": product,
                "description": "Schedules content for small teams",
                "confirmed": True,
                "capabilities": [{"text": "Schedules posts", "source": "founder"}],
                "communities": [{"text": "smallbusiness", "source": "founder"}],
                "phrases": [{"text": term, "source": "founder"} for term in terms],
            })
            store.refresh(product, **refresh)
            if index < session_count:
                sessions.append(token)
            else:
                users.append({"email": email, "password": password})
        json.dump({"sessions": sessions, "browser": users}, file)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-dir", type=Path, required=True)
    parser.add_argument("--sessions", type=int, default=126)
    parser.add_argument("--browser-accounts", type=int, default=4)
    parser.add_argument("--port", type=int, default=8767)
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--serve-only", action="store_true", help="Reuse a seeded disposable database")
    args = parser.parse_args()
    if args.sessions < 1 or args.browser_accounts < 1:
        parser.error("Account counts must be positive")
    if not (APP / "index.html").is_file():
        parser.error("Build the React app with npm ci and npm run build in app/")
    args.private_dir.mkdir(parents=True, exist_ok=True)
    db = os.environ.get("LOADTEST_DATABASE_URL") or args.private_dir / "discover.sqlite3"
    base_store = Store(db)
    auth = Auth(db)
    provider = RuleProvider()
    refresh = {"sources": [fixture_source], "scorer": scorer(provider)}
    if not args.serve_only:
        seed(auth, args.private_dir / "tokens.json", args.sessions, args.browser_accounts, refresh)
    app = handler(base_store, None, auth=auth, options=refresh, source_names=("hn",),
                  fetch_page=disabled_fetch, provider=provider)
    landing = LANDING.read_bytes()

    class FixtureApp(app):
        def parse_request(self):
            if not super().parse_request():
                return False
            # The deployment proxy normally supplies this local-only upstream Host.
            host = f"127.0.0.1:{self.server.server_port}"
            if "Host" in self.headers:
                self.headers.replace_header("Host", host)
            return True

        def do_GET(self):
            if self.path != "/":
                return super().do_GET()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(landing)))
            self.send_header("X-Earsburning-Loadtest", "fixtures")
            self.end_headers()
            self.wfile.write(landing)

    with ThreadingHTTPServer((args.bind, args.port), FixtureApp) as server:
        print(f"Fixture deployment listening on port {server.server_port}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
