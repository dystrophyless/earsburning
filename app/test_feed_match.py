"""Exercise the built app's feed with controlled API responses.

From the worktree root, run npm --prefix app run build, then
python -B -m unittest discover -s app -p test_feed_match.py.
Requires Playwright for Python and Chrome or Playwright Chromium.
"""

import re
from contextlib import closing
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from unittest import TestCase

from playwright.sync_api import Error, expect, sync_playwright

DIST = Path(__file__).with_name("dist")
ALL_CONFIRMED = "All requirements are confirmed by your product facts."
CAPPED_REASON = "Asks for LinkedIn on the free plan, but your product offers it only on paid plans."
UNKNOWN_REASON = "Audit exports are unconfirmed."
NEUTRAL = "Not checked against your product facts yet."
NO_REQUIREMENTS = "The post names no requirement to check against your product facts."
OFF = "The fit check is off."


def checked(percentage, band, confirmed, total, reason):
    return dict(state="checked", percentage=percentage, band=band, confirmed=confirmed, total=total, reason=reason)


def unnumbered(state, count, reason):
    return dict(state=state, percentage=None, band=None, confirmed=count, total=count, reason=reason)


CASES = [
    ("off", unnumbered("off", None, OFF), "unknown", "Unknown"),
    ("capped", checked(49, "weak", 4, 5, CAPPED_REASON), "no_fit", "No fit"),
    ("tie-first", checked(70, "good", 7, 10, UNKNOWN_REASON), "partial", "Partial"),
    ("no-requirements", unnumbered("no_requirements", 0, NO_REQUIREMENTS), "fits", "Fits"),
    ("perfect", checked(100, "strong", 2, 2, ALL_CONFIRMED), "fits", "Fits"),
    ("legacy", None, "fits", "Fits"),
    ("tie-second", checked(70, "good", 7, 10, UNKNOWN_REASON), "partial", "Partial"),
    ("pending", unnumbered("not_checked", None, NEUTRAL), "unknown", "Unknown"),
]


def feed_items():
    items = []
    for day, (key, match, verdict, label) in enumerate(CASES, start=1):
        item = dict(id=key, productId="planner", title=f"Request {key}", platform="Hacker News",
                    community="Ask HN", url=f"https://example.com/posts/{key}",
                    posted=f"2020-01-{day:02d}T12:00:00Z", matched_terms=[], excerpt="Buyer post excerpt.",
                    decision=None, decided=None, fit=dict(verdict=verdict, label=label, fact="Legacy fact detail"))
        if match is not None:
            item["match"] = match
        items.append(item)
    return items


class StaticApp(SimpleHTTPRequestHandler):
    def __init__(self, *args):
        super().__init__(*args, directory=str(DIST))

    def do_GET(self):
        if self.path == "/feed":
            self.path = "/index.html"
        super().do_GET()

    def log_message(self, *args):
        pass


class FeedMatchTest(TestCase):
    def setUp(self):
        self.assertTrue((DIST / "index.html").is_file(), "Build the app first: npm --prefix app run build")
        server = ThreadingHTTPServer(("127.0.0.1", 0), StaticApp)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.origin = f"http://127.0.0.1:{server.server_port}"

    def test_match_badges_preferences_and_order(self):
        items = feed_items()
        feed = dict(productId="planner", state="ready", terms=[], checked=None, last_success=None, items=items)

        def respond(route):
            path = route.request.url.removeprefix(self.origin)
            if path == "/api/auth/me":
                route.fulfill(json={"email": "founder@example.com"})
            elif path == "/api/discover/product":
                route.fulfill(json={"product": "Planner", "phrases": [], "sources": ["hn"]})
            elif path == "/api/discover":
                route.fulfill(json=feed)
            elif path == "/api/discover/decisions":
                payload = route.request.post_data_json
                item = next(item for item in items if item["id"] == payload["item"])
                item["decision"] = payload["decision"]
                # The decision endpoint returns the saved post without the GET-only summary.
                route.fulfill(json={key: value for key, value in item.items() if key != "match"})
            elif path.startswith("/") and not path.startswith("/api/"):
                route.continue_()
            else:
                route.abort()

        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(channel="chrome")
            except Error:
                browser = playwright.chromium.launch()
            with closing(browser):
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                page.route("**/*", respond)
                page.goto(self.origin + "/feed")

                posts = page.locator(".posts article")

                def card(key):
                    return page.locator(f'.posts article[data-id="{key}"]')

                def order(*keys):
                    expect(posts.locator(".post-title")).to_have_text([f"Request {key}" for key in keys])

                def badge(key, label, hint, band="unchecked", *, keyboard=False):
                    match = card(key).locator(".match")
                    expect(match).to_have_class(re.compile(rf"\bmatch-{band}\b"))
                    expect(match).to_have_text(label + hint)
                    tooltip = match.get_by_role("tooltip", include_hidden=True)
                    expect(tooltip).to_be_hidden()
                    if keyboard:
                        # The preceding source hint is a tab stop in the same card.
                        card(key).locator(".post-source .hint").focus()
                        page.keyboard.press("Tab")
                        expect(match).to_be_focused()
                    else:
                        match.hover()
                    expect(tooltip).to_be_visible()
                    expect(tooltip).to_have_text(hint)
                    page.keyboard.press("Escape")
                    expect(tooltip).to_be_hidden()

                def minimum(value, previous):
                    page.get_by_role("button", name="Feed preferences").click()
                    dialog = page.get_by_role("dialog", name="Feed preferences")
                    score = dialog.get_by_role("textbox", name="Minimum match score")
                    expect(score).to_have_value(str(previous))
                    score.fill(str(value))
                    dialog.get_by_role("button", name="Save changes").click()
                    expect(dialog).to_be_hidden()

                neutral = ("off", "no-requirements", "legacy", "pending")
                order("perfect", "tie-first", "tie-second", *neutral)
                badge("perfect", "100% match", f"Strong match. {ALL_CONFIRMED} 2 of 2 requirements confirmed.",
                      "strong", keyboard=True)
                badge("tie-first", "70% match", f"Good match. {UNKNOWN_REASON} 7 of 10 requirements confirmed.", "good")
                badge("off", "Not checked yet", OFF)
                badge("no-requirements", "No requirements", NO_REQUIREMENTS)
                badge("legacy", "Not checked yet", NEUTRAL)
                badge("pending", "Not checked yet", NEUTRAL)

                minimum(100, 70)
                order("perfect", *neutral)
                minimum(50, 100)
                order("perfect", "tie-first", "tie-second", *neutral)
                minimum(49, 50)
                order("perfect", "tie-first", "tie-second", "capped", *neutral)
                badge("capped", "49% match", f"Weak match. {CAPPED_REASON} 4 of 5 requirements confirmed.", "weak")
                for label in ("Fits", "Partial", "No fit", "Unknown", "Legacy fact detail"):
                    expect(posts.get_by_text(label, exact=True)).to_have_count(0)
                expect(posts.get_by_role("list")).to_have_count(0)

                card("capped").get_by_role("button", name="Skip").click()
                order("perfect", "tie-first", "tie-second", *neutral)
                # Wait for the decision to settle before checking the saved item.
                expect(page.get_by_text("Skipped. It's in Done.", exact=True)).to_be_visible()
                page.get_by_role("button", name="Folder").click()
                page.get_by_role("menuitemradio", name="Done (1)").click()
                order("capped")
                badge("capped", "49% match", f"Weak match. {CAPPED_REASON} 4 of 5 requirements confirmed.", "weak")
