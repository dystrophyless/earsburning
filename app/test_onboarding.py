"""Exercise the built app's #234 3-step onboarding (S1, S2, S3) with controlled API responses.

From the worktree root, run npm --prefix app run build, then
python -B -m unittest discover -s app -p test_onboarding.py.
Requires Playwright for Python and Chrome or Playwright Chromium.
"""

from contextlib import closing
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread
from unittest import TestCase

from playwright.sync_api import Error, expect, sync_playwright

DIST = Path(__file__).with_name("dist")

READY_DRAFT = {
    "capabilities": [{"text": "Tracks buyer intent on Reddit", "source": "product page"}],
    "limits": [],
    "plans": [],
    "audience": [{"text": "B2B founders", "source": "product page"}],
    "competitors": [],
    "phrases": [{"text": "find buyers on reddit", "source": "product page"}],
    "communities": [{"text": "SaaS", "source": "product page"}],
}

COMPETITORS = [
    {"name": "GummySearch", "url": "https://gummysearch.com"},
    {"name": "F5Bot", "url": "https://f5bot.com"},
]


def draft_payload(
    *,
    draft_status="ready",
    page=True,
    page_failed=False,
    model=True,
    model_failed=False,
    details=None,
    draft=None,
    competitor_status="found",
    competitor_items=None,
):
    return {
        "page": page,
        "page_failed": page_failed,
        "model": model,
        "model_failed": model_failed,
        "draft_status": draft_status,
        "competitor_search": {
            "status": competitor_status,
            "items": list(competitor_items or []),
        },
        "draft": draft,
        "details": details,
    }


class StaticApp(SimpleHTTPRequestHandler):
    def __init__(self, *args):
        super().__init__(*args, directory=str(DIST))

    def do_GET(self):
        if self.path in ("/onboarding", "/feed"):
            self.path = "/index.html"
        super().do_GET()

    def log_message(self, *args):
        pass


class OnboardingTest(TestCase):
    def setUp(self):
        self.assertTrue((DIST / "index.html").is_file(), "Build the app first: npm --prefix app run build")
        server = ThreadingHTTPServer(("127.0.0.1", 0), StaticApp)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.origin = f"http://127.0.0.1:{server.server_port}"

    def _launch(self, playwright):
        try:
            return playwright.chromium.launch(channel="chrome")
        except Error:
            return playwright.chromium.launch()

    def _setup_routes(self, page, *, on_draft, on_save):
        saved_state = {"has_product": False}

        def respond(route):
            path = route.request.url.removeprefix(self.origin)
            if path == "/api/auth/me":
                route.fulfill(json={"email": "founder@example.com"})
            elif path == "/api/discover/product":
                if saved_state["has_product"]:
                    route.fulfill(json={"product": "PulseDesk", "phrases": ["find buyers on reddit"], "sources": ["reddit"]})
                else:
                    route.fulfill(status=404, json={"error": "no product"})
            elif path == "/api/discover":
                route.fulfill(json={"productId": "pulsedesk", "state": "pending", "terms": [], "checked": None, "last_success": None, "items": []})
            elif path == "/api/discover/profile/draft":
                on_draft(route)
            elif path == "/api/discover/profile":
                on_save(route, saved_state)
            elif path.startswith("/") and not path.startswith("/api/"):
                route.continue_()
            else:
                route.abort()

        page.route("**/*", respond)

    def test_s1_url_needs_details_exclude_host_and_s2_competitors_put(self):
        draft_calls = []
        save_calls = []

        def on_draft(route):
            body = route.request.post_data_json
            draft_calls.append(body)
            idx = len(draft_calls)
            if idx == 1:
                # 1st attempt: page_failed -> needs_details, stay on S1
                route.fulfill(json=draft_payload(
                    draft_status="needs_details",
                    page=False,
                    page_failed=True,
                    competitor_status="not_run",
                ))
            elif idx == 2:
                # 2nd attempt (corrected URL with path & query): sparse page -> needs_details, stay on S1
                route.fulfill(json=draft_payload(
                    draft_status="needs_details",
                    page=True,
                    page_failed=False,
                    details={"product": "", "description": ""},
                    competitor_status="not_run",
                ))
            elif idx == 3:
                # 3rd attempt (manual fallback after URL): model_unavailable, stay on S1 & preserve fields
                route.fulfill(json=draft_payload(
                    draft_status="model_unavailable",
                    page=False,
                    model=False,
                    model_failed=True,
                    competitor_status="not_run",
                ))
            else:
                # 4th attempt: ready with competitors
                route.fulfill(json=draft_payload(
                    draft_status="ready",
                    page=False,
                    details={"product": "PulseDesk", "description": "Finds Reddit buyer threads."},
                    draft=READY_DRAFT,
                    competitor_status="found",
                    competitor_items=COMPETITORS,
                ))

        def on_save(route, saved_state):
            body = route.request.post_data_json
            save_calls.append(body)
            if len(save_calls) == 1:
                # First PUT fails: edits & selection must be preserved on S2
                route.fulfill(status=500, json={"error": "Temporary save failure"})
            else:
                saved_state["has_product"] = True
                route.fulfill(json={"profile": None, "model": True, "sources": ["reddit"]})

        with sync_playwright() as playwright:
            with closing(self._launch(playwright)) as browser:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                self._setup_routes(page, on_draft=on_draft, on_save=on_save)
                page.goto(self.origin + "/onboarding")

                # S1 layout: centered hero with logo, heading, URL field, Analyze button, no-website link
                expect(page.get_by_role("img", name="earsburning")).to_be_visible()
                expect(page.get_by_role("heading", name="Welcome! Let's find your first buyers")).to_be_visible()
                url_input = page.get_by_label("Product URL")
                expect(url_input).to_be_visible()
                expect(page.get_by_role("button", name="Analyze my product")).to_be_visible()
                expect(page.get_by_role("button", name="No website? Describe your product instead")).to_be_visible()

                # Link icon sits inside the left edge of the URL input and never overlaps the label
                label_box = page.locator("label", has_text="Product URL").bounding_box()
                input_box = url_input.bounding_box()
                icon_box = page.locator(".onboarding-url-icon").bounding_box()
                self.assertIsNotNone(label_box)
                self.assertIsNotNone(input_box)
                self.assertIsNotNone(icon_box)
                self.assertGreaterEqual(icon_box["x"], input_box["x"])
                self.assertGreaterEqual(icon_box["y"], input_box["y"])
                self.assertLessEqual(icon_box["y"] + icon_box["height"], input_box["y"] + input_box["height"])
                self.assertGreaterEqual(icon_box["y"], label_box["y"] + label_box["height"])
                padding_left = float(url_input.evaluate("el => parseFloat(getComputedStyle(el).paddingLeft)"))
                self.assertGreaterEqual(padding_left, (icon_box["x"] - input_box["x"]) + icon_box["width"])

                # 1) Submit initial URL -> page_failed needs_details, stay on S1
                url_input.fill("https://old.example.com")
                page.get_by_role("button", name="Analyze my product").click()
                expect(page.get_by_role("heading", name="Welcome! Let's find your first buyers")).to_be_visible()
                expect(page.get_by_role("alert")).to_contain_text("couldn't read this page")
                expect(url_input).to_have_value("https://old.example.com")

                # 2) Correct URL with path & query -> sparse page needs_details, stay on S1
                corrected_url = "https://App.PulseDesk.io:8443/pricing?ref=launch"
                url_input.fill(corrected_url)
                page.get_by_role("button", name="Analyze my product").click()
                expect(page.get_by_role("heading", name="Welcome! Let's find your first buyers")).to_be_visible()
                expect(page.get_by_role("alert")).to_contain_text("couldn't find enough product details")
                expect(url_input).to_have_value(corrected_url)

                # Switch to 2-field manual form
                page.get_by_role("button", name="Describe my product").click()
                name_input = page.get_by_label("Product name")
                desc_input = page.get_by_label("What does it do, and who is it for?")
                name_input.fill("PulseDesk")
                desc_input.fill("Helps SaaS founders find buyers on Reddit.")

                # 3) Submit 2-field form -> model_unavailable, stay on S1 and keep fields
                page.get_by_role("button", name="Analyze my product").click()
                expect(page.get_by_role("alert")).to_contain_text("temporarily unavailable")
                expect(name_input).to_have_value("PulseDesk")
                expect(desc_input).to_have_value("Helps SaaS founders find buyers on Reddit.")

                # 4) Retry -> ready, opens S2 (Step 2 of 3: product details only)
                page.get_by_role("button", name="Try again").click()
                expect(page.get_by_text("Step 2 of 3")).to_be_visible()
                expect(page.get_by_role("heading", name="Review your product details")).to_be_visible()

                # Verify exact POST payloads
                self.assertEqual(draft_calls[0], {"url": "https://old.example.com"})
                self.assertEqual(draft_calls[1], {"url": corrected_url})
                self.assertEqual(
                    draft_calls[2],
                    {
                        "product": "PulseDesk",
                        "description": "Helps SaaS founders find buyers on Reddit.",
                        "exclude_host": "app.pulsedesk.io",
                    },
                )
                self.assertEqual(draft_calls[3], draft_calls[2])
                # No PUT before explicit confirmation
                self.assertEqual(len(save_calls), 0)

                # S2: editable name/description only, NO competitors, NO Automatic discovery settings, non-sticky action bar
                s2_name = page.get_by_label("Product name")
                s2_desc = page.get_by_label("What it does and who it's for")
                expect(s2_name).to_have_value("PulseDesk")
                expect(s2_desc).to_have_value("Helps SaaS founders find buyers on Reddit.")
                expect(page.get_by_text("Automatic discovery settings")).to_have_count(0)
                expect(page.locator('[data-competitor-group="suggested"]')).to_have_count(0)
                expect(page.locator('[data-competitor-group="selected"]')).to_have_count(0)
                expect(page.locator(".form-actions-sticky")).to_have_count(0)

                s2_card_box = page.locator(".settings-card").bounding_box()
                s2_actions_box = page.locator(".form-actions").bounding_box()
                self.assertIsNotNone(s2_card_box)
                self.assertIsNotNone(s2_actions_box)
                self.assertGreaterEqual(s2_actions_box["y"], s2_card_box["y"] + s2_card_box["height"])

                # S2 validation: empty product name blocks Next
                s2_name.fill("   ")
                page.get_by_role("button", name="Next").click()
                expect(page.get_by_text("Enter your product's name.")).to_be_visible()
                expect(page.get_by_text("Step 2 of 3")).to_be_visible()

                # Fill edited name and advance to S3 (Step 3 of 3)
                s2_name.fill("PulseDesk Pro")
                page.get_by_role("button", name="Next").click()
                expect(page.get_by_text("Step 3 of 3")).to_be_visible()
                expect(page.get_by_role("heading", name="Choose competitors to track")).to_be_visible()
                expect(page.get_by_text("Automatic discovery settings")).to_have_count(0)
                expect(page.locator(".form-actions-sticky")).to_have_count(0)

                s3_card_box = page.locator(".settings-card").bounding_box()
                s3_actions_box = page.locator(".form-actions").bounding_box()
                self.assertIsNotNone(s3_card_box)
                self.assertIsNotNone(s3_actions_box)
                self.assertGreaterEqual(s3_actions_box["y"], s3_card_box["y"] + s3_card_box["height"])

                selected_group = page.locator('[data-competitor-group="selected"]')
                suggested_group = page.locator('[data-competitor-group="suggested"]')
                expect(selected_group).to_have_count(0)
                expect(suggested_group.get_by_role("button", name="GummySearch")).to_be_visible()
                expect(suggested_group.get_by_role("button", name="F5Bot")).to_be_visible()

                # Move GummySearch to selected, verify link + remove button + keyboard accessibility + no duplicates
                suggested_group.get_by_role("button", name="GummySearch").click()
                expect(selected_group.get_by_role("link", name="GummySearch")).to_have_attribute("href", "https://gummysearch.com/")
                expect(suggested_group.get_by_role("button", name="GummySearch")).to_have_count(0)

                # Keyboard focus on link then Tab to × button and press Enter to return to suggestions
                link = selected_group.get_by_role("link", name="GummySearch")
                link.focus()
                expect(link).to_be_focused()
                page.keyboard.press("Tab")
                remove_btn = page.get_by_role("button", name="Remove GummySearch")
                expect(remove_btn).to_be_focused()
                page.keyboard.press("Enter")

                expect(selected_group).to_have_count(0)
                expect(suggested_group.get_by_role("button", name="GummySearch")).to_have_count(1)

                # Select F5Bot, test Back to S2 and Next back to S3 preserving edits & selection
                suggested_group.get_by_role("button", name="F5Bot").click()
                page.get_by_role("button", name="Back").click()
                expect(page.get_by_text("Step 2 of 3")).to_be_visible()
                expect(page.get_by_label("Product name")).to_have_value("PulseDesk Pro")
                page.get_by_role("button", name="Next").click()
                expect(page.get_by_text("Step 3 of 3")).to_be_visible()
                expect(selected_group.get_by_role("link", name="F5Bot")).to_be_visible()

                # Submit -> first PUT fails, edits & selection stay on S3
                page.get_by_role("button", name="Save and start my feed").click()
                expect(page.get_by_role("alert")).to_contain_text("Temporary save failure")
                expect(page.get_by_role("heading", name="Choose competitors to track")).to_be_visible()
                expect(selected_group.get_by_role("link", name="F5Bot")).to_be_visible()

                # Retry PUT -> succeeds and opens /feed
                page.get_by_role("button", name="Save and start my feed").click()
                expect(page).to_have_url(self.origin + "/feed")

                self.assertEqual(len(save_calls), 2)
                self.assertEqual(save_calls[1]["url"], corrected_url)
                self.assertEqual(save_calls[1]["product"], "PulseDesk Pro")
                self.assertEqual(save_calls[1]["competitors"], [{"text": "F5Bot", "source": "founder"}])
                self.assertEqual(save_calls[1]["capabilities"], READY_DRAFT["capabilities"])
                self.assertEqual(save_calls[1]["phrases"], READY_DRAFT["phrases"])
                self.assertEqual(save_calls[1]["communities"], READY_DRAFT["communities"])
                self.assertEqual(save_calls[1]["audience"], READY_DRAFT["audience"])

    def test_manual_without_prior_url_omits_exclude_host_and_allows_empty_competitors(self):
        draft_calls = []
        save_calls = []

        def on_draft(route):
            draft_calls.append(route.request.post_data_json)
            route.fulfill(json=draft_payload(
                draft_status="ready",
                page=False,
                details={"product": "SoloKit", "description": "Bookkeeping for freelancers."},
                draft=READY_DRAFT,
                competitor_status="empty",
                competitor_items=[],
            ))

        def on_save(route, saved_state):
            save_calls.append(route.request.post_data_json)
            saved_state["has_product"] = True
            route.fulfill(json={"profile": None, "model": True, "sources": ["reddit"]})

        with sync_playwright() as playwright:
            with closing(self._launch(playwright)) as browser:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                self._setup_routes(page, on_draft=on_draft, on_save=on_save)
                page.goto(self.origin + "/onboarding")

                page.get_by_role("button", name="No website? Describe your product instead").click()
                page.get_by_label("Product name").fill("SoloKit")
                page.get_by_label("What does it do, and who is it for?").fill("Bookkeeping for freelancers.")
                page.get_by_role("button", name="Analyze my product").click()

                expect(page.get_by_role("heading", name="Review your product details")).to_be_visible()
                page.get_by_role("button", name="Next").click()
                expect(page.get_by_role("heading", name="Choose competitors to track")).to_be_visible()
                expect(page.get_by_text("No competitor suggestions were found")).to_be_visible()

                # Confirm with empty selection []
                page.get_by_role("button", name="Save and start my feed").click()
                expect(page).to_have_url(self.origin + "/feed")

                self.assertEqual(len(draft_calls), 1)
                self.assertNotIn("exclude_host", draft_calls[0])
                self.assertEqual(draft_calls[0], {"product": "SoloKit", "description": "Bookkeeping for freelancers."})
                self.assertEqual(save_calls[0]["url"], "")
                self.assertEqual(save_calls[0]["competitors"], [])

    def test_failed_competitor_search_distinct_from_empty_and_confirmable(self):
        save_calls = []

        def on_draft(route):
            route.fulfill(json=draft_payload(
                draft_status="ready",
                page=True,
                details={"product": "MetricFlow", "description": "Analytics for small teams."},
                draft=READY_DRAFT,
                competitor_status="failed",
                competitor_items=[],
            ))

        def on_save(route, saved_state):
            save_calls.append(route.request.post_data_json)
            saved_state["has_product"] = True
            route.fulfill(json={"profile": None, "model": True, "sources": ["reddit"]})

        with sync_playwright() as playwright:
            with closing(self._launch(playwright)) as browser:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                self._setup_routes(page, on_draft=on_draft, on_save=on_save)
                page.goto(self.origin + "/onboarding")

                page.get_by_label("Product URL").fill("https://metricflow.io")
                page.get_by_role("button", name="Analyze my product").click()

                expect(page.get_by_role("heading", name="Review your product details")).to_be_visible()
                page.get_by_role("button", name="Next").click()
                expect(page.get_by_role("heading", name="Choose competitors to track")).to_be_visible()
                expect(page.get_by_text("Competitor search couldn't finish right now")).to_be_visible()
                page.get_by_role("button", name="Save and start my feed").click()
                expect(page).to_have_url(self.origin + "/feed")
                self.assertEqual(save_calls[0]["competitors"], [])

    def test_late_response_ignored(self):
        first_route_holder = []
        first_seen = Event()

        def on_draft(route):
            first_route_holder.append(route)
            first_seen.set()

        with sync_playwright() as playwright:
            with closing(self._launch(playwright)) as browser:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                page.clock.install()
                self._setup_routes(page, on_draft=on_draft, on_save=lambda r, s: r.fulfill(json={}))
                page.goto(self.origin + "/onboarding")

                page.get_by_label("Product URL").fill("https://first.example.com")
                page.get_by_role("button", name="Analyze my product").click()
                self.assertTrue(first_seen.wait(timeout=5))

                # Fast-forward 60s so the slow escape appears, cancel back to S1 manual form
                page.clock.fast_forward(60_000)
                page.get_by_role("button", name="Describe my product").click()
                expect(page.get_by_label("Product name")).to_be_visible()

                # Late response arrives with "ready", but must be ignored (S2 must NOT open)
                first_route_holder[0].fulfill(json=draft_payload(
                    draft_status="ready",
                    page=True,
                    details={"product": "LateApp", "description": "Late description."},
                    draft=READY_DRAFT,
                    competitor_status="empty",
                    competitor_items=[],
                ))
                page.wait_for_timeout(150)
                expect(page.get_by_role("heading", name="Review your product details")).to_have_count(0)
                expect(page.get_by_label("Product name")).to_be_visible()
