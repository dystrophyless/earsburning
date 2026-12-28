"""Exercise adding a competitor by name on onboarding S3 (#294) against the built app.

Supported invocation, from the worktree root: run npm --prefix app run build, then
python -B -m unittest discover -s app -p "test_onboarding*.py".
Requires Playwright for Python and Chrome or Playwright Chromium.
"""

from contextlib import closing, contextmanager
from http.server import ThreadingHTTPServer
from threading import Thread
from unittest import TestCase

from playwright.sync_api import Error, expect, sync_playwright

from test_onboarding import COMPETITORS, READY_DRAFT, StaticApp, draft_payload

PRODUCT = "PulseDesk"
NO_PRODUCT_TEXT = "later in Product"


class AddCompetitorTest(TestCase):
    def setUp(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), StaticApp)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.origin = f"http://127.0.0.1:{server.server_port}"
        self.saves = []

    def _launch(self, playwright):
        try:
            return playwright.chromium.launch(channel="chrome")
        except Error:
            return playwright.chromium.launch()

    @contextmanager
    def _s3(self, *, status="found", items=None, viewport=None, product=PRODUCT, on_save=None):
        with sync_playwright() as playwright, closing(self._launch(playwright)) as browser:
            yield self._open_s3(browser, status, items, viewport, product, on_save)

    def _open_s3(self, browser, status, items, viewport, product=PRODUCT, on_save=None):
        page = browser.new_page(viewport=viewport or {"width": 1280, "height": 900})
        payload = draft_payload(
            details={"product": product, "description": "Finds Reddit buyer threads."},
            draft=READY_DRAFT,
            competitor_status=status,
            competitor_items=COMPETITORS if items is None else items,
        )
        state = {"has_product": False}

        def respond(route):
            path = route.request.url.removeprefix(self.origin)
            if path == "/api/auth/me":
                route.fulfill(json={"email": "founder@example.com"})
            elif path == "/api/discover/product":
                if state["has_product"]:
                    route.fulfill(json={"product": PRODUCT, "phrases": ["x"], "sources": ["reddit"]})
                else:
                    route.fulfill(status=404, json={"error": "no product"})
            elif path == "/api/discover":
                route.fulfill(json={"productId": "p", "state": "pending", "terms": [], "checked": None, "last_success": None, "items": []})
            elif path == "/api/discover/profile/draft":
                route.fulfill(json=payload)
            elif path == "/api/discover/profile":
                self.saves.append(route.request.post_data_json)
                if on_save is not None:
                    on_save(route, state)
                else:
                    state["has_product"] = True
                    route.fulfill(json={"profile": None, "model": True, "sources": ["reddit"]})
            elif path.startswith("/") and not path.startswith("/api/"):
                route.continue_()
            else:
                route.abort()

        page.route("**/*", respond)
        page.goto(self.origin + "/onboarding")
        page.get_by_role("button", name="Describe your product instead").click()
        page.get_by_label("Product name").fill(product)
        page.get_by_label("What does it do, and who is it for?").fill("Finds Reddit buyer threads.")
        page.get_by_role("button", name="Analyze my product").click()
        expect(page.get_by_role("heading", name="Review your product")).to_be_visible()
        page.get_by_role("button", name="Next").click()
        expect(page.get_by_role("heading", name="Choose competitors to track")).to_be_visible()
        return page

    def _add(self, page, text):
        field = page.get_by_label("Add a competitor")
        field.fill(text)
        field.press("Enter")

    def test_field_shows_in_every_status_without_later_in_product(self):
        for status, items in (("found", None), ("empty", []), ("failed", []), ("not_run", [])):
            with self.subTest(status=status), self._s3(status=status, items=items) as page:
                expect(page.get_by_label("Add a competitor")).to_be_visible()
                expect(page.get_by_role("button", name="Add", exact=True)).to_be_visible()
                expect(page.locator(".settings-card")).not_to_contain_text(NO_PRODUCT_TEXT)

    def test_empty_selected_text_without_suggestions(self):
        with self._s3(status="not_run", items=[]) as page:
            expect(page.locator('[data-competitor-empty="selected"]')).to_have_text("Nothing selected yet. Type a name to add it.")

    def test_enter_and_button_add_a_plain_chip_without_saving(self):
        with self._s3() as page:
            selected = page.locator('[data-competitor-group="selected"]')
            field = page.get_by_label("Add a competitor")
            self._add(page, "Syften")
            expect(selected.get_by_text("Syften")).to_be_visible()
            expect(selected.get_by_role("link")).to_have_count(0)
            expect(field).to_have_value("")
            expect(field).to_be_focused()
            expect(page.get_by_text("Step 3 of 3")).to_be_visible()
            field.fill("RedShip")
            page.get_by_role("button", name="Add", exact=True).click()
            expect(selected.get_by_text("RedShip")).to_be_visible()
            expect(field).to_have_value("")
            expect(page.get_by_text("Step 3 of 3")).to_be_visible()
            self.assertEqual(self.saves, [])

    def test_removed_typed_chip_is_not_suggested(self):
        with self._s3() as page:
            self._add(page, "Syften")
            page.get_by_role("button", name="Remove Syften").click()
            expect(page.locator('[data-competitor-group="suggested"]').get_by_text("Syften")).to_have_count(0)
            expect(page.locator('[data-competitor-group="selected"]')).to_have_count(0)

    def test_name_matching_a_suggestion_selects_it_with_its_link(self):
        with self._s3() as page:
            self._add(page, " f5bot ")
            selected = page.locator('[data-competitor-group="selected"]')
            expect(selected.get_by_role("link")).to_have_count(1)
            expect(selected.get_by_role("link", name="F5Bot")).to_have_attribute("href", "https://f5bot.com/")
            expect(page.locator('[data-competitor-group="suggested"]').get_by_role("button", name="F5Bot")).to_have_count(0)

    def test_invalid_names_are_rejected_and_text_is_kept(self):
        cases = {
            "spaces": ("   ", None),
            "too long": ("x" * 81, "80"),
            "product name": ("pulsedesk", None),
            "duplicate": ("SYFTEN", None),
        }
        with self._s3() as page:
            self._add(page, "Syften")
            selected = page.locator('[data-competitor-group="selected"]')
            field = page.get_by_label("Add a competitor")
            for label, (text, expected) in cases.items():
                with self.subTest(case=label):
                    self._add(page, text)
                    expect(field).to_have_value(text)
                    expect(field).to_have_attribute("aria-invalid", "true")
                    error = page.locator(".field-error")
                    expect(error).to_have_count(1)
                    if expected:
                        expect(error).to_contain_text(expected)
                    expect(selected.get_by_text("Syften")).to_have_count(1)
                    expect(page.get_by_text("Selected · 1")).to_be_visible()
                    field.fill("")
                    expect(page.locator(".field-error")).to_have_count(0)

    def test_non_ascii_names_match_like_casefold(self):
        with self._s3(product="Straße") as page:
            field = page.get_by_label("Add a competitor")
            self._add(page, "STRASSE")
            expect(field).to_have_attribute("aria-invalid", "true")
            expect(page.get_by_text("Selected · 0")).to_be_visible()
            self._add(page, "Fußball")
            expect(page.get_by_text("Selected · 1")).to_be_visible()
            self._add(page, "FUSSBALL")
            expect(field).to_have_attribute("aria-invalid", "true")
            expect(page.get_by_text("Selected · 1")).to_be_visible()

    def test_length_counts_code_points(self):
        with self._s3() as page:
            self._add(page, "a" * 79 + "\U0001f600")
            expect(page.get_by_text("Selected · 1")).to_be_visible()
            expect(page.locator(".field-error")).to_have_count(0)

    def test_product_strasse_rejects_strasse_with_sharp_s(self):
        with self._s3(product="STRASSE") as page:
            self._add(page, "Straße")
            expect(page.get_by_label("Add a competitor")).to_have_attribute("aria-invalid", "true")
            expect(page.get_by_text("Selected · 0")).to_be_visible()

    def test_capital_sharp_s_then_ascii_is_a_duplicate(self):
        with self._s3() as page:
            self._add(page, "STRA\u1e9eE")
            expect(page.get_by_text("Selected · 1")).to_be_visible()
            self._add(page, "strasse")
            expect(page.get_by_label("Add a competitor")).to_have_attribute("aria-invalid", "true")
            expect(page.locator(".field-error")).to_contain_text("already selected")
            expect(page.get_by_text("Selected · 1")).to_be_visible()

    def test_renaming_the_product_to_a_selected_name_blocks_saving_until_removed(self):
        with self._s3() as page:
            self._add(page, "Syften")
            page.get_by_role("button", name="Back").click()
            page.get_by_label("Product name").fill("syften")
            page.get_by_role("button", name="Next").click()
            conflict = page.get_by_role("alert").filter(has_text="matches your product's name")
            expect(conflict).to_have_text("Syften matches your product's name. Remove it to save.")
            expect(conflict).to_have_class("field-error")
            page.get_by_role("button", name="Save and start my feed").click()
            remove = page.locator('[data-competitor-group="selected"] button[aria-label="Remove Syften"]')
            expect(remove).to_be_focused()
            self.assertEqual(self.saves, [])
            remove.click()
            expect(conflict).to_have_count(0)
            page.get_by_role("button", name="Save and start my feed").click()
            expect(page).to_have_url(self.origin + "/feed")
            self.assertEqual(len(self.saves), 1)
            self.assertEqual(self.saves[0]["competitors"], [])

    def test_limit_of_fifteen_and_recovery(self):
        with self._s3() as page:
            for index in range(15):
                self._add(page, f"Rival {index}")
            expect(page.get_by_text("Selected · 15")).to_be_visible()
            self._add(page, "Rival 16")
            expect(page.locator(".field-error")).to_contain_text("15")
            expect(page.get_by_text("Selected · 15")).to_be_visible()
            page.get_by_role("button", name="Remove Rival 0").click()
            self._add(page, "Rival 16")
            expect(page.get_by_text("Selected · 15")).to_be_visible()
            expect(page.locator(".field-error")).to_have_count(0)

    def test_saved_payload_holds_typed_and_tapped_names(self):
        with self._s3() as page:
            page.locator('[data-competitor-group="suggested"]').get_by_role("button", name="GummySearch").click()
            self._add(page, "Syften")
            page.get_by_role("button", name="Save and start my feed").click()
            expect(page).to_have_url(self.origin + "/feed")
            self.assertEqual(
                self.saves[0]["competitors"],
                [{"text": "GummySearch", "source": "founder"}, {"text": "Syften", "source": "founder"}],
            )

    def test_saving_from_empty_with_no_competitors_reaches_feed(self):
        with self._s3(status="empty", items=[]) as page:
            page.get_by_role("button", name="Save and start my feed").click()
            expect(page).to_have_url(self.origin + "/feed")
            self.assertEqual(self.saves[0]["competitors"], [])

    def test_keyboard_only_add_and_error_description(self):
        with self._s3(status="empty", items=[]) as page:
            field = page.get_by_label("Add a competitor")
            page.get_by_role("heading", name="Choose competitors to track").focus()
            for _ in range(5):
                if field.evaluate("el => el === document.activeElement"):
                    break
                page.keyboard.press("Tab")
            expect(field).to_be_focused()
            page.keyboard.type("Syften")
            page.keyboard.press("Enter")
            expect(page.locator('[data-competitor-group="selected"]').get_by_text("Syften")).to_be_visible()
            page.keyboard.press("Enter")
            error = page.locator(".field-error")
            expect(error).to_have_count(1)
            error_text = error.inner_text().strip()
            self.assertTrue(error_text)
            expect(field).to_have_attribute("aria-invalid", "true")
            described_ids = (field.get_attribute("aria-describedby") or "").split()
            self.assertTrue(described_ids)
            matches_error = page.evaluate(
                "ids => { const err = document.querySelector('.field-error'); return Boolean(err && ids.some((id) => document.getElementById(id)?.contains(err))); }",
                described_ids,
            )
            self.assertTrue(matches_error, f"aria-describedby={described_ids!r} does not reference .field-error")
            described_text = page.evaluate(
                "ids => ids.map((id) => document.getElementById(id)?.textContent?.trim() ?? '').join(' ')",
                described_ids,
            )
            self.assertIn(error_text, described_text)
            self.assertEqual(self.saves, [])

    def test_long_name_wraps_without_overflow_on_mobile(self):
        long_name = "x" * 80
        with self._s3(viewport={"width": 390, "height": 844}) as page:
            self._add(page, long_name)
            selected = page.locator('[data-competitor-group="selected"]')
            expect(selected.get_by_text(long_name)).to_be_visible()
            overflow = page.evaluate("() => ({ scroll: document.documentElement.scrollWidth, inner: window.innerWidth })")
            self.assertLessEqual(overflow["scroll"], overflow["inner"], overflow)
            field_box = page.get_by_label("Add a competitor").bounding_box()
            self.assertIsNotNone(field_box)
            self.assertGreater(field_box["width"], 180)
            remove = selected.get_by_role("button", name=f"Remove {long_name}")
            remove_box = remove.bounding_box()
            save = page.get_by_role("button", name="Save and start my feed")
            save_box = save.bounding_box()
            self.assertIsNotNone(remove_box)
            self.assertIsNotNone(save_box)
            self.assertGreaterEqual(remove_box["x"], 0)
            self.assertLessEqual(remove_box["x"] + remove_box["width"], 390)
            self.assertGreaterEqual(save_box["x"], 0)
            self.assertLessEqual(save_box["x"] + save_box["width"], 390)
            remove.click()
            expect(page.get_by_text("Selected · 0")).to_be_visible()
            self._add(page, long_name)
            save.click()
            expect(page).to_have_url(self.origin + "/feed")
            self.assertEqual(self.saves[0]["competitors"], [{"text": long_name, "source": "founder"}])

    def test_edits_blocked_during_in_flight_save(self):
        held = []

        def on_save(route, state):
            if len(held) == 0:
                held.append(route)
            else:
                state["has_product"] = True
                route.fulfill(json={"profile": None, "model": True, "sources": ["reddit"]})

        with self._s3(on_save=on_save) as page:
            self._add(page, "Syften")
            field = page.get_by_label("Add a competitor")
            add_btn = page.get_by_role("button", name="Add", exact=True)
            suggestion = page.locator('[data-competitor-group="suggested"]').get_by_role("button", name="GummySearch")
            remove = page.locator('[data-competitor-group="selected"]').get_by_role("button", name="Remove Syften")
            page.get_by_role("button", name="Save and start my feed").click()
            expect(page.get_by_role("button", name="Saving…")).to_be_visible()
            self.assertEqual(len(held), 1)
            expect(field).to_be_disabled()
            expect(add_btn).to_be_disabled()
            expect(suggestion).to_be_disabled()
            expect(remove).to_be_disabled()
            suggestion.click(force=True)
            remove.click(force=True)
            add_btn.click(force=True)
            expect(page.get_by_text("Selected · 1")).to_be_visible()
            expect(page.locator('[data-competitor-group="selected"]').get_by_text("Syften")).to_be_visible()
            expect(suggestion).to_be_visible()
            held[0].fulfill(status=500, json={"error": "Temporary save failure"})
            expect(page.get_by_role("alert")).to_contain_text("Temporary save failure")
            expect(field).to_be_enabled()
            expect(add_btn).to_be_enabled()
            expect(suggestion).to_be_enabled()
            expect(remove).to_be_enabled()
            suggestion.click()
            page.get_by_role("button", name="Save and start my feed").click()
            expect(page).to_have_url(self.origin + "/feed")
            self.assertEqual(self.saves[0]["competitors"], [{"text": "Syften", "source": "founder"}])
            self.assertEqual(
                self.saves[1]["competitors"],
                [{"text": "Syften", "source": "founder"}, {"text": "GummySearch", "source": "founder"}],
            )
