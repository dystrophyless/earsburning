"""Verify registry controls and menu navigation under the real Discover CSP (#293).

Run `npm run build`, then `python e2e_affect.py` from app/. The fixtures in
e2e.py provide a temporary database, fake mail, sources and model responses.
"""

import re
import sys
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlsplit

from playwright.sync_api import Error, expect, sync_playwright

from e2e import EMAIL, PASSWORD, POSTS, ROOT, emailed_code, fetch_page, launch, make_model, source

from discover.__main__ import handler
from discover.auth import Auth
from discover.feed import Store
from discover.mailer import FakeMailer
from discover.signals import Signals
from discover.verify import Verifier

CSP = "default-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'; object-src 'none'"
CSP_ERROR = re.compile(r"content.security.policy|\bCSP\b", re.IGNORECASE)
SCREEN_HEADINGS = {
    "/feed": "Feed",
    "/product": "Product",
    "/signals": "Brand Signals",
    "/settings": "Settings",
    "/billing": "Billing",
}
OPEN_PAGE_TIMEOUT = 5000


class FixtureServer(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        # A page navigation can cancel the browser's outstanding fixture requests.
        if not isinstance(sys.exception(), ConnectionError):
            super().handle_error(request, client_address)


def no_mentions(_name, _since, _until=None):
    return [], 0


def serve(db, mailer):
    model = make_model({"fail_next_complete": False, "search_mode": "found"})
    app = handler(
        Store(db, account="owner"), None, auth=Auth(db), verifier=Verifier(db, mailer),
        model=model, options={"sources": [source]}, source_names=["hn"],
        fetch_page=fetch_page, app_dir=ROOT / "dist",
        brand_signals=Signals(fetch=no_mentions, background=False),
    )
    app.log_message = lambda *args: None
    server = FixtureServer(("127.0.0.1", 0), app)
    Thread(target=server.serve_forever, daemon=True).start()
    return server


def heading(page, name):
    return page.get_by_role("heading", name=name, level=1, exact=True)


def no_style_elements(page):
    assert page.evaluate("document.querySelectorAll('style').length") == 0, (
        f"{page.url} contains a runtime <style> element"
    )


def styled_field(field):
    box = field.locator("xpath=ancestor::*[contains(concat(' ', @class, ' '), ' ui-tf__box ')]")
    expect(box).to_be_visible()
    expect(box).to_have_css("box-shadow", re.compile(r"0px 0px 0px 1px"))


def audit_screen(page, base, path):
    response = page.goto(base + path)
    assert response is not None and response.ok, f"Could not serve {path}"
    assert response.headers.get("content-security-policy") == CSP, f"Changed CSP on {path}"
    expect(page).to_have_url(base + path)
    expect(heading(page, SCREEN_HEADINGS[path])).to_be_visible()
    if path == "/feed":
        expect(page.get_by_role("heading", name=POSTS[0][1])).to_be_visible(timeout=15000)
        page.get_by_role("button", name="Folder, Inbox", exact=True).click()
        inbox = page.locator(".ui-dm__panel").get_by_role("menuitemradio", name="Inbox", exact=True)
        expect(inbox).to_have_attribute("aria-checked", "true")
    elif path == "/product":
        styled_field(page.get_by_label("Name", exact=True))
    elif path == "/signals":
        expect(page.get_by_role("heading", name="Mentions", exact=True)).to_be_visible()
    elif path == "/settings":
        styled_field(page.get_by_label("Current password", exact=True))
    elif path == "/billing":
        expect(page.get_by_role("heading", name="Current plan", exact=True)).to_be_visible()
    no_style_elements(page)


def sign_up(page, base, mailer, check):
    response = page.goto(base + "/login")
    expect(heading(page, "Welcome back")).to_be_visible()

    def audit_login():
        assert response is not None and response.ok, "Could not serve /login"
        assert response.headers.get("content-security-policy") == CSP, "Changed CSP on /login"
        styled_field(page.get_by_label("Email", exact=True))
        no_style_elements(page)

    check("criteria 2, 19 /login", audit_login)
    page.get_by_role("link", name="Sign up", exact=True).click()
    expect(page).to_have_url(base + "/signup")
    expect(heading(page, "Create your account")).to_be_visible()
    page.get_by_label("Email", exact=True).fill(EMAIL)
    check("criteria 2, 19 /signup", lambda: no_style_elements(page))
    page.get_by_role("button", name="Continue", exact=True).click()
    expect(page).to_have_url(re.compile(r"/verify(?:\?|$)"))
    expect(heading(page, "Check your email")).to_be_visible()
    code = page.get_by_label("Email code, 6 digits")
    expect(code).to_be_visible()
    check("criteria 2, 19 /verify", lambda: no_style_elements(page))
    assert len(mailer.messages) == 1 and mailer.messages[0][1] == EMAIL, "Expected one local email code"
    code.fill(emailed_code(mailer, EMAIL))
    expect(page).to_have_url(re.compile(r"/signup(?:\?|$)"))
    expect(heading(page, "Set your password")).to_be_visible()
    page.get_by_label("Password", exact=True).fill(PASSWORD)
    page.get_by_label("Confirm password", exact=True).fill(PASSWORD)
    check("criteria 2, 19 /signup password step", lambda: no_style_elements(page))
    page.get_by_role("button", name="Create account", exact=True).click()
    expect(page).to_have_url(base + "/onboarding")
    expect(heading(page, "Welcome to earsburning")).to_be_visible()
    url = page.get_by_label("Product URL", exact=True)
    check("criterion 19 /onboarding field edge", lambda: styled_field(url))
    check("criteria 2, 19 /onboarding website step", lambda: no_style_elements(page))
    url.fill("planner.example")
    page.get_by_role("button", name="Analyze my product", exact=True).click()
    expect(heading(page, "Review your product")).to_be_visible()
    check("criteria 2, 19 /onboarding review step", lambda: no_style_elements(page))
    page.get_by_role("button", name="Next", exact=True).click()
    expect(heading(page, "Choose competitors to track")).to_be_visible()
    page.locator('[data-competitor-group="suggested"]').get_by_role("button", name="Buffer").click()
    check("criteria 2, 19 /onboarding competitors step", lambda: no_style_elements(page))
    page.get_by_role("button", name="Save and start my feed", exact=True).click()
    expect(page).to_have_url(base + "/feed")


def audit_failed_reload(page, base):
    """A saved competitor list survives a failed reload and is what the next save extends (#54)."""
    signals_url = base + "/api/discover/signals"
    page.goto(base + "/signals")
    expect(page.get_by_role("heading", name="Mentions", exact=True)).to_be_visible()
    manage = page.get_by_role("button", name=re.compile("competitors", re.IGNORECASE)).first
    dialog = page.get_by_role("dialog", name="Manage competitors")

    def save(name):
        manage.click()
        dialog.get_by_label("Competitor name", exact=True).fill(name)
        with page.expect_response(lambda r: r.url == base + "/api/discover/competitors") as response:
            dialog.get_by_role("button", name="Save changes", exact=True).click()
        assert response.value.ok, f"Saving {name} returned {response.value.status}"
        expect(dialog).to_be_hidden()
        return response.value.request.post_data_json["competitors"]

    page.route(signals_url, lambda route: route.abort())
    try:
        first = save("Alpha")
        second = save("Beta")
    finally:
        page.unroute(signals_url)
    assert second == [*first, "Beta"], f"Second save sent {second} after saving {first}"
    stored = page.request.get(signals_url).json()["competitors"]
    assert stored == second, f"Server holds {stored}, expected {second}"


def check_link(page, base, trigger_selector, menu_selector, name, path, click_type, options):
    page.goto(base + "/feed")
    expect(page).to_have_url(base + "/feed")
    trigger = page.locator(trigger_selector)
    trigger.click()
    menu = page.locator(menu_selector).get_by_role("menu")
    link = menu.get_by_role("menuitem", name=name, exact=True).and_(menu.locator("a[href]"))
    expect(link).to_have_attribute("href", path)

    context = page.context
    if click_type == "plain click":
        opened = []

        def record_page(tab):
            opened.append(tab)

        context.on("page", record_page)
        try:
            # A same-origin reload would lose this property even if it landed on the right path.
            page.evaluate("window.__affectOriginalDocument = document")
            link.click()
            expect(page).to_have_url(base + path)
            expect(heading(page, SCREEN_HEADINGS[path])).to_be_visible()
            assert page.evaluate("window.__affectOriginalDocument === document"), "Loaded a new document"
            assert not opened, f"Opened {len(opened)} new page(s)"
            expect(trigger).to_have_attribute("aria-expanded", "false")
            expect(menu).to_be_hidden()
        finally:
            context.remove_listener("page", record_page)
            for tab in opened:
                tab.close()
        return

    original_url = page.url
    with context.expect_page(timeout=OPEN_PAGE_TIMEOUT) as opened:
        link.click(**options)
    tab = opened.value
    try:
        tab.wait_for_load_state("load", timeout=OPEN_PAGE_TIMEOUT)
        assert urlsplit(tab.url).path == path, f"New page loaded {tab.url}, expected {path}"
        expect(heading(tab, SCREEN_HEADINGS[path])).to_be_visible()
        assert urlsplit(tab.url).path == path, f"New page redirected to {tab.url}, expected {path}"
        assert page.url == original_url, f"Original page moved from {original_url} to {page.url}"
    finally:
        tab.close()


def run(browser, base, mailer, check, failures):
    csp_events = []
    csp_errors = []
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    try:
        context.set_default_timeout(5000)
        # Only the local fixture server may receive browser requests.
        context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(base + "/")
                      else route.abort())
        context.expose_binding("reportCspViolation", lambda _, details: csp_events.append(details))
        context.add_init_script("""document.addEventListener('securitypolicyviolation', event => {
          window.reportCspViolation(`${location.pathname}: ${event.effectiveDirective} blocked ${event.blockedURI}`);
        });""")

        def console(message):
            if message.type == "error" and CSP_ERROR.search(message.text):
                csp_errors.append(f"{message.page.url if message.page else 'browser'}: {message.text}")

        context.on("console", console)
        page = context.new_page()
        if not check("local signup and onboarding fixture", lambda: sign_up(page, base, mailer, check)):
            return
        for path in SCREEN_HEADINGS:
            check(f"criteria 2, 19 {path}", lambda: audit_screen(page, base, path))
        check("competitors saved while the reload fails (#54)", lambda: audit_failed_reload(page, base))

        modifier = "Meta" if sys.platform == "darwin" else "Control"
        modifier_label = "Cmd" if modifier == "Meta" else "Ctrl"
        click_types = (
            ("plain click", {}),
            (f"{modifier_label}+click", {"modifiers": [modifier]}),
            ("middle-click", {"button": "middle"}),
        )
        for width, account, switcher in (
            (1440, ".shell-profile", ".shell-side .product-switch"),
            (390, ".profile-compact", ".shell-top .product-switch"),
        ):
            page.set_viewport_size({"width": width, "height": 900})
            for criterion, trigger, menu, name, path in (
                (8, account, f"{account} .ui-pm", "Settings", "/settings"),
                (8, account, f"{account} .ui-pm", "Billing", "/billing"),
                (9, switcher, f"{switcher} .ui-dm__panel", "Product settings", "/product"),
            ):
                for click_type, options in click_types:
                    case = f"{name} {click_type} (criterion {criterion}, {width}px)"
                    prefix = "" if click_type == "plain click" else "unverified: "
                    check(case, lambda: check_link(page, base, f"{trigger} .menu-trigger", menu,
                                                    name, path, click_type, options), prefix)
    finally:
        context.close()
        for label, entries in (("securitypolicyviolation", csp_events), ("console CSP error", csp_errors)):
            for entry in dict.fromkeys(entries):
                failures.append(f"criterion 19 {label}: {entry}")
        if not csp_events and not csp_errors:
            print("PASS criterion 19 browser CSP reporting")


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not (ROOT / "dist" / "index.html").is_file():
        sys.exit("Build the app first: npm run build")

    failures = []

    def check(label, action, failure_prefix=""):
        try:
            action()
        except (AssertionError, Error) as error:
            failures.append(f"{failure_prefix}{label}: {error}")
            print(f"FAIL {failure_prefix}{label}", flush=True)
            return False
        print(f"PASS {label}", flush=True)
        return True

    with TemporaryDirectory() as temp, sync_playwright() as playwright:
        mailer = FakeMailer()
        server = serve(str(Path(temp) / "affect.sqlite3"), mailer)
        try:
            browser = launch(playwright)
            try:
                run(browser, f"http://127.0.0.1:{server.server_port}", mailer, check, failures)
            finally:
                browser.close()
        finally:
            server.shutdown()
            server.server_close()

    if failures:
        sys.exit("\n".join([f"\n{len(failures)} checks failed", *failures]))
    print("\nAll checks passed")


if __name__ == "__main__":
    main()
