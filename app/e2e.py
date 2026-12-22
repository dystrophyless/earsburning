"""Browser check of the main earsburning journey against the real Discover server (#152).

Run `npm run build` first, then `python e2e.py` from app/ (or `npm run e2e`).
Needs Python 3.11+ and Playwright for Python with Chromium or Google Chrome.

The Discover HTTP handler runs with Auth in both modes, with and without the
email Verifier. Each server uses a temporary database. A fake mailer records
messages and a fake source returns fixed posts, so nothing leaves the machine.
Set EB_SHOTS to a directory for named S1–S6 screenshots.
"""

import json
import os
import re
import sqlite3
import sys
import tempfile
import time
import traceback
from contextlib import closing, contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))

from discover.__main__ import handler  # noqa: E402
from discover.auth import Auth  # noqa: E402
from discover.feed import Store  # noqa: E402
from discover.mailer import FakeMailer  # noqa: E402
from discover.model import Model  # noqa: E402
from discover.pages import PageError  # noqa: E402
from discover.verify import Verifier  # noqa: E402

EMAIL, PASSWORD, NEW_PASSWORD = "founder@example.com", "correct horse", "battery staple"
SIGNUP_API = "/api/auth/signup"
ENROLLMENT_HEADER = "x-signup-enrollment-id"
POSTS = [
    ("101", "Looking for a scheduler for 15 client accounts", "We manage social for small clients and need one calendar."),
    ("102", "Any tool that plans a content calendar for a team?", "Our spreadsheet stopped working once we hit five people."),
]


def source(product, terms):
    return [dict(id=f"hn:{key}", productId=product, title=title, platform="Hacker News", community="Ask HN",
                 url=f"https://news.ycombinator.com/item?id={key}", posted=f"2026-12-17T0{i}:00:00+00:00",
                 intent="request", matched_terms=list(terms[:1]), excerpt=excerpt)
            for i, (key, title, excerpt) in enumerate(POSTS)]


def fetch_page(url):
    """The product page the server reads in onboarding: one address fails, one is slow, one is sparse."""
    if "unreadable" in url:
        raise PageError("Could not fetch the page")
    if "slow" in url:
        time.sleep(1.5)
    if "sparse" in url:
        return "Coming soon."
    return "Planner is a shared content calendar for small teams."


def make_model(state):
    """Return a Model with a local post transport stubbing both complete and openrouter:web_search."""
    def post(url, headers, body, timeout):
        if "tools" in body:
            mode = state["search_mode"]
            if mode == "failed":
                raise RuntimeError("competitor search failed")
            if mode == "empty":
                return {
                    "choices": [{
                        "message": {
                            "role": "assistant",
                            "content": json.dumps({"competitors": []}),
                            "annotations": [{"type": "url_citation", "url_citation": {
                                "url": "https://example.com/search", "title": "Search",
                            }}],
                        },
                        "finish_reason": "stop",
                    }]
                }
            return {
                "choices": [{
                    "message": {
                        "role": "assistant",
                        "content": json.dumps({
                            "competitors": [
                                {"name": "Planner Self", "url": "https://www.sparse.example/about"},
                                {"name": "Buffer", "url": "https://buffer.com"},
                                {"name": "Buffer", "url": "https://buffer.com/pricing"},
                                {"name": "Hootsuite", "url": "https://hootsuite.com"},
                            ]
                        }),
                        "annotations": [
                            {"type": "url_citation", "url_citation": {
                                "url": "https://www.sparse.example/about", "title": "Sparse",
                            }},
                            {"type": "url_citation", "url_citation": {
                                "url": "https://buffer.com", "title": "Buffer",
                            }},
                            {"type": "url_citation", "url_citation": {
                                "url": "https://hootsuite.com", "title": "Hootsuite",
                            }},
                        ],
                    },
                    "finish_reason": "stop",
                }]
            }
        if state["fail_next_complete"]:
            state["fail_next_complete"] = False
            raise RuntimeError("model unavailable")
        user_msg = body["messages"][-1]["content"]
        if "Coming soon." in user_msg:
            draft = {
                "product": "",
                "description": "",
                "capabilities": [],
                "limits": [],
                "plans": [],
                "audience": [],
                "competitors": [],
                "phrases": [],
                "communities": [],
            }
        else:
            draft = {
                "product": "Planner",
                "description": "A shared content calendar for small teams.",
                "capabilities": ["Shared content calendar", "Post scheduling"],
                "limits": ["No video editing"],
                "plans": [],
                "audience": ["Small marketing teams"],
                "competitors": [],
                "phrases": ["content calendar", "social media scheduler", "team post planner"],
                "communities": ["smallbusiness", "marketing", "socialmedia", "entrepreneur", "SaaS"],
            }
        return {"choices": [{"message": {"role": "assistant", "content": json.dumps(draft)}, "finish_reason": "stop"}]}

    return Model("e2e-model", "e2e-key", post=post)


class Clock:
    offset = 0

    def __call__(self):
        return time.time() + self.offset

    def advance(self, seconds, page):
        self.offset += seconds
        page.clock.fast_forward(seconds * 1000)


@contextmanager
def serve(db, mailer, model_state, clock, *, verify_email=True):
    auth = Auth(db, clock=clock)
    verifier = Verifier(db, mailer, clock=clock) if verify_email else None
    owner = Store(db, account="owner")
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    base = f"http://127.0.0.1:{server.server_port}"
    app = handler(owner, None, auth=auth, verifier=verifier, model=make_model(model_state),
                  options=dict(sources=[source]), source_names=["hn", "reddit"], fetch_page=fetch_page,
                  app_dir=ROOT / "dist", app_url=base)
    server.RequestHandlerClass = app
    app.log_message = lambda *args: None
    # The browser drops keep-alive connections when the test closes it; that is not a failure.
    server.handle_error = lambda *args: None
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield base, auth, verifier
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def screenshot(page, name):
    if shots := os.environ.get("EB_SHOTS"):
        directory = Path(shots)
        directory.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=directory / f"{name}.png", full_page=True, animations="disabled")


def heading(page, text):
    expect(page.get_by_role("heading", level=1)).to_have_text(text)


def auth_response(page, path, action, *, method="POST"):
    with page.expect_response(lambda response: urlsplit(response.url).path == path
                              and response.request.method == method) as result:
        action()
    return result.value


def start_signup(page, email):
    heading(page, "Create your account")
    expect(page.locator("main input")).to_have_count(1)
    page.get_by_label("Email", exact=True).fill(email)
    response = auth_response(page, SIGNUP_API + "/start", page.get_by_role("button", name="Continue").click)
    assert response.status == 202, response.status
    expect(page).to_have_url(re.compile(r"/verify(?:\?|$)"))
    heading(page, "Check your email")
    expect(page.get_by_text(email, exact=True)).to_be_visible()
    return response.json()


def emailed_code(mailer, email):
    _, recipient, _, body, *_ = mailer.messages[-1]
    assert recipient == email
    (code,) = set(re.findall(r"\b\d{6}\b", body))
    return code


def code_field(page):
    return page.get_by_label("Email code, 6 digits")


def verify_signup(page, mailer, email, enrollment, *, capture=False):
    response = auth_response(page, SIGNUP_API + "/verify", lambda: code_field(page).fill(emailed_code(mailer, email)))
    assert response.status == 200, response.status
    assert response.request.headers[ENROLLMENT_HEADER] == enrollment
    if capture:
        expect(page.locator('.ui-otp[data-status="success"] .ui-otp__pill-inner')).to_have_text("Verified")
        screenshot(page, "S3--success--desktop")
    heading(page, "Set your password")
    expect(page).to_have_url(re.compile(r"/signup(?:\?|$)"))
    expect(page.get_by_text(email, exact=True)).to_be_visible()


def fill_passwords(page, password=PASSWORD):
    page.get_by_label("Password", exact=True).fill(password)
    page.get_by_label("Confirm password", exact=True).fill(password)


def finish_signup(page, base, email, enrollment):
    fill_passwords(page)
    response = auth_response(page, SIGNUP_API + "/complete",
                             page.get_by_role("button", name="Create account").click)
    assert response.status == 201, response.status
    assert response.request.post_data_json == {"password": PASSWORD}
    assert response.request.headers[ENROLLMENT_HEADER] == enrollment
    expect(page).to_have_url(base + "/onboarding")
    heading(page, "Welcome to earsburning")
    assert page.request.get(base + "/api/auth/me").json() == {"email": email, "verified": True}


def password_eye(page, field, eye):
    expect(field).to_have_attribute("placeholder", "••••••••")
    expect(field).to_have_attribute("type", "password")
    field.fill(PASSWORD)
    field.press("Tab")
    expect(eye).to_be_focused()
    page.keyboard.press("Enter")
    expect(field).to_have_attribute("type", "text")
    expect(eye).to_have_accessible_name("Hide password")
    page.keyboard.press("Space")
    expect(field).to_have_attribute("type", "password")
    expect(eye).to_have_accessible_name("Show password")
    eye.click()
    expect(field).to_have_attribute("type", "text")
    eye.click()
    expect(field).to_have_attribute("type", "password")
    expect(field).to_have_value(PASSWORD)
    field.clear()


def email_first_signup(page, browser, base, db, auth, mailer, clock):
    # Run both the resend countdown and server expirations without wall-clock sleeps.
    page.clock.install()
    page.get_by_role("link", name="Sign up", exact=True).click()
    heading(page, "Create your account")
    screenshot(page, "S2--default--desktop")
    before = len(mailer.messages)
    email = page.get_by_label("Email", exact=True)
    email.fill("invalid")
    page.get_by_role("button", name="Continue").click()
    expect(email).to_have_attribute("aria-invalid", "true")
    expect(email).to_be_focused()
    assert len(mailer.messages) == before
    screenshot(page, "S2--error--desktop")

    initial = start_signup(page, EMAIL)
    enrollment = initial["enrollmentId"]
    assert len(mailer.messages) == before + 1
    assert auth.account(EMAIL) is None
    screenshot(page, "S3--default--desktop")
    original_code = emailed_code(mailer, EMAIL)
    wrong_code = "000000" if original_code != "000000" else "111111"
    code_field(page).fill(wrong_code[:3])
    expect(code_field(page)).to_have_value(wrong_code[:3])
    rejected = auth_response(page, SIGNUP_API + "/verify", lambda: code_field(page).fill(wrong_code))
    assert rejected.json()["code"] == "signup_code_wrong"
    expect(code_field(page)).to_have_accessible_description("That code didn't work.")
    screenshot(page, "S3--rejected--desktop")
    expect(code_field(page)).to_have_value("")

    clock.advance(601, page)
    # Refresh uses the server's resend deadline instead of the mounted countdown.
    page.reload()
    heading(page, "Check your email")
    expired = auth_response(page, SIGNUP_API + "/verify", lambda: code_field(page).fill(original_code))
    assert expired.json()["code"] == "signup_code_expired"
    expect(code_field(page)).to_have_value("")
    heading(page, "Check your email")
    resend = page.get_by_role("button", name="Resend code", exact=True)
    resent = auth_response(page, SIGNUP_API + "/resend", resend.click)
    assert resent.status == 202
    assert len(mailer.messages) == before + 2
    current_code = emailed_code(mailer, EMAIL)
    if current_code != original_code:  # Two independently issued six-digit codes can coincide.
        superseded = auth_response(page, SIGNUP_API + "/verify", lambda: code_field(page).fill(original_code))
        assert superseded.json()["code"] == "signup_code_wrong"
        expect(code_field(page)).to_have_value("")
    verify_signup(page, mailer, EMAIL, enrollment, capture=True)
    assert auth.account(EMAIL) is None
    for path in ("/api/auth/me", "/api/discover", "/api/discover/product"):
        assert page.request.get(base + path).status == 401, path
    foreign = browser.new_context()
    try:
        other = foreign.new_page()
        other.goto(base + "/signup")
        heading(other, "Create your account")
        other.goto(base + "/feed")
        expect(other).to_have_url(base + "/login")
    finally:
        foreign.close()

    screenshot(page, "S4--default--desktop")
    fill_passwords(page)
    page.reload()
    heading(page, "Set your password")
    expect(page.get_by_text("Verification is active for this browser. Choose a password to finish.")).to_be_visible()
    password = page.get_by_label("Password", exact=True)
    confirm = page.get_by_label("Confirm password", exact=True)
    expect(password).to_have_value("")
    expect(confirm).to_have_value("")
    expect(password).to_have_accessible_description("At least 8 characters.")
    screenshot(page, "S4--resumed--desktop")
    eyes = page.get_by_role("button", name=re.compile(r"^(Show|Hide) password$"))
    expect(eyes).to_have_count(2)
    password_eye(page, password, eyes.nth(0))
    expect(confirm).to_have_attribute("type", "password")
    password_eye(page, confirm, eyes.nth(1))
    expect(password).to_have_attribute("type", "password")

    complete_requests = []

    def record_complete(request):
        if urlsplit(request.url).path == SIGNUP_API + "/complete":
            complete_requests.append(request)

    page.on("request", record_complete)
    fill_passwords(page)
    confirm.fill(NEW_PASSWORD)
    page.get_by_role("button", name="Create account").click()
    expect(confirm).to_have_attribute("aria-invalid", "true")
    expect(confirm).to_have_accessible_description(re.compile("match", re.I))
    expect(confirm).to_be_focused()
    assert not complete_requests
    assert auth.account(EMAIL) is None
    screenshot(page, "S4--mismatch--desktop")
    page.remove_listener("request", record_complete)

    clock.advance(901, page)
    page.reload()
    heading(page, "Create your account")
    expect(page.get_by_text("Your email verification expired.", exact=True)).to_be_visible()
    screenshot(page, "S2--expired--desktop")
    assert auth.account(EMAIL) is None
    fresh = start_signup(page, EMAIL)
    assert fresh["enrollmentId"] != enrollment
    verify_signup(page, mailer, EMAIL, fresh["enrollmentId"])
    finish_signup(page, base, EMAIL, fresh["enrollmentId"])
    with closing(sqlite3.connect(db)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM users WHERE email=?", (EMAIL,)).fetchone() == (1,)


def stale_tabs_signup(page, base, invite, db, auth, mailer):
    previous_email = "previous@example.com"
    current_email = "founder2@example.com"
    page.goto(invite)
    old = start_signup(page, previous_email)["enrollmentId"]
    verify_signup(page, mailer, previous_email, old)
    stale_tabs = [page.context.new_page() for _ in range(2)]
    try:
        for tab in stale_tabs:
            tab.goto(base + "/signup")
            heading(tab, "Set your password")
            expect(tab.get_by_text(previous_email, exact=True)).to_be_visible()
        cancelled = auth_response(page, SIGNUP_API + "/status",
                                  page.get_by_role("button", name="Use another email").click, method="DELETE")
        assert cancelled.status == 204
        assert cancelled.request.headers[ENROLLMENT_HEADER] == old
        heading(page, "Create your account")
        new = start_signup(page, current_email)["enrollmentId"]
        assert new != old
        verify_signup(page, mailer, current_email, new)

        finish_tab, cancel_tab = stale_tabs
        fill_passwords(finish_tab, NEW_PASSWORD)
        completion = auth_response(finish_tab, SIGNUP_API + "/complete",
                                   finish_tab.get_by_role("button", name="Create account").click)
        cancellation = auth_response(cancel_tab, SIGNUP_API + "/status",
                                     cancel_tab.get_by_role("button", name="Use another email").click, method="DELETE")
        for response in (completion, cancellation):
            assert response.status == 409
            assert response.json()["code"] == "signup_enrollment_changed"
            assert response.request.headers[ENROLLMENT_HEADER] == old
        for tab in stale_tabs:
            expect(tab.get_by_text(current_email, exact=True)).to_be_visible()
            expect(tab.get_by_label("Password", exact=True)).to_have_value("")
        active = page.request.get(base + SIGNUP_API + "/status").json()
        assert (active["stage"], active["enrollmentId"], active["email"]) == ("password", new, current_email)
        assert auth.account(previous_email) is None
        assert auth.account(current_email) is None
        finish_signup(page, base, current_email, new)
        with closing(sqlite3.connect(db)) as connection:
            attribution = connection.execute(
                "SELECT ref, utm_source, utm_medium, utm_campaign FROM signup_attribution WHERE account=?",
                (auth.account(current_email),),
            ).fetchone()
        assert attribution == (parse_qs(urlsplit(invite).query)["ref"][0], "share", "referral", "invite")
    finally:
        for tab in stale_tabs:
            tab.close()


def ended_signups(browser, base, mailer, clock):
    """A password step that is gone: only an explicit signup_used sends the person to Login."""
    def verified(page, email):
        page.goto(base + "/signup")
        enrollment = start_signup(page, email)["enrollmentId"]
        verify_signup(page, mailer, email, enrollment)
        return enrollment

    def ended_on_email_step(page):
        heading(page, "Create your account")
        expect(page).to_have_url(base + "/signup")
        alert = page.get_by_role("alert")
        expect(alert).to_contain_text("This signup has ended.")
        expect(alert).to_contain_text("Enter your email to start again, or sign in if you already finished.")

    contexts = []

    def tab():
        contexts.append(browser.new_context())
        return contexts[-1].new_page()

    try:
        late = tab()
        verified(late, "late@example.com")
        late.goto("about:blank")
        clock.offset += 80 * 60  # Past the password window and its grace hour.
        late.goto(base + "/signup")
        ended_on_email_step(late)
        start_signup(late, "late@example.com")

        cancelled = tab()
        verified(cancelled, "cancelled@example.com")
        other = cancelled.context.new_page()
        other.goto(base + "/signup")
        heading(other, "Set your password")
        other.get_by_role("button", name="Use another email").click()
        heading(other, "Create your account")
        cancelled.reload()
        ended_on_email_step(cancelled)

        first, second = tab(), tab()
        first.goto(base + "/signup")
        enrollment = start_signup(first, "twice@example.com")["enrollmentId"]
        code = emailed_code(mailer, "twice@example.com")
        clock.offset += 61
        verified(second, "twice@example.com")
        code_field(first).fill(code)
        heading(first, "Set your password")
        finish_signup(first, base, "twice@example.com", enrollment)
        fill_passwords(second, NEW_PASSWORD)
        response = auth_response(second, SIGNUP_API + "/complete",
                                 second.get_by_role("button", name="Create account").click)
        assert (response.status, response.json()["code"]) == (409, "signup_used")
        expect(second).to_have_url(base + "/login")
        expect(second.get_by_role("alert")).to_contain_text("This signup was already completed.")
        expect(second.get_by_role("alert")).to_contain_text("Sign in to continue.")
    finally:
        for context in contexts:
            context.close()


def private_guidance(page, base, mailer):
    page.goto(base + "/signup")
    before = len(mailer.messages)
    start_signup(page, EMAIL)
    assert len(mailer.messages) == before + 1
    _, recipient, _, body, *_ = mailer.messages[-1]
    assert recipient == EMAIL
    assert base + "/login" in body
    assert re.search(r"\b\d{6}\b", body) is None
    reply = auth_response(page, SIGNUP_API + "/verify", lambda: code_field(page).fill("123456"))
    assert reply.status == 400 and reply.json()["code"] == "signup_code_wrong"
    heading(page, "Check your email")
    assert page.request.get(base + "/api/auth/me").status == 401
    page.get_by_role("button", name="Use another email").click()
    heading(page, "Create your account")
    assert len(mailer.messages) == before + 1


def legacy_verification(browser, base, auth, verifier, mailer):
    email = "legacy@example.com"
    auth.signup(email, PASSWORD)
    verifier.start(email)
    legacy = browser.new_context()
    try:
        page = legacy.new_page()
        page.goto(base + "/login")
        page.get_by_label("Email", exact=True).fill(email)
        page.get_by_label("Password", exact=True).fill(PASSWORD)
        page.get_by_role("button", name="Sign in", exact=True).click()
        expect(page).to_have_url(base + "/verify")
        heading(page, "Check your email")
        assert page.request.get(base + "/api/discover").status == 403
        recipient, code = mailer.sent[-1]
        assert recipient == email
        response = auth_response(page, "/api/auth/verify", lambda: code_field(page).fill(code))
        assert response.status == 200
        assert ENROLLMENT_HEADER not in response.request.headers
        expect(page).to_have_url(base + "/onboarding")
        heading(page, "Welcome to earsburning")
        assert page.request.get(base + "/api/auth/me").json() == {"email": email, "verified": True}
    finally:
        legacy.close()


def direct_signup(browser, db, model_state):
    clock = Clock()
    mailer = FakeMailer(clock=clock)
    with serve(db, mailer, model_state, clock, verify_email=False) as (base, _, _):
        direct = browser.new_context()
        try:
            page = direct.new_page()
            navigations = []
            page.on("framenavigated", lambda frame: navigations.append(urlsplit(frame.url).path)
                    if frame == page.main_frame else None)
            page.goto(base + "/signup")
            heading(page, "Create your account")
            page.get_by_label("Email", exact=True).fill(EMAIL)
            page.get_by_label("Password", exact=True).fill(PASSWORD)
            response = auth_response(page, SIGNUP_API, page.get_by_role("button", name="Create account").click)
            assert response.status == 201
            expect(page).to_have_url(base + "/onboarding")
            heading(page, "Welcome to earsburning")
            assert "/verify" not in navigations
            assert page.request.get(base + "/api/auth/me").json() == {"email": EMAIL}
            assert not mailer.sent and not mailer.messages
        finally:
            direct.close()


def selection(field):
    return field.evaluate("(input) => input.value.slice(input.selectionStart, input.selectionEnd)")


def invite_copy(page):
    field = page.get_by_label("Invite link", exact=True)
    copy = page.get_by_role("button", name="Copy invite link", exact=True)
    expect(field).to_have_attribute("readonly", "")
    expect(copy).to_have_count(1)
    field_box = page.locator(".ui-tf__box", has=field)
    expect(field_box.get_by_role("button", name="Copy invite link")).to_have_count(1)
    invite = field.input_value()
    screenshot(page, "S5--invite-default--desktop")
    copy.focus()
    page.keyboard.press("Shift+Tab")
    expect(field).to_be_focused()
    assert selection(field) == invite
    screenshot(page, "S5--invite-focused--desktop")
    page.keyboard.press("Tab")
    expect(copy).to_be_focused()
    screenshot(page, "S5--invite-copy-focus--desktop")
    page.keyboard.press("Enter")
    expect(copy).to_have_attribute("data-copied", "true")
    expect(page.get_by_role("tooltip").filter(has_text="Copied")).to_be_visible()
    expect(page.locator('[role="status"][aria-live="polite"]').filter(has_text="Invite link copied.")).to_have_count(1)
    expect(page.get_by_text("Invite link copied.", exact=True)).to_have_count(1)
    assert page.evaluate("navigator.clipboard.readText()") == invite
    screenshot(page, "S5--invite-copied--desktop")

    page.evaluate("""() => {
        navigator.clipboard.writeText = () => Promise.reject(new Error("Clipboard denied"));
    }""")
    try:
        copy.click()
        expect(page.get_by_text("Select the link above and copy it manually.", exact=True)).to_be_visible()
        assert selection(field) == invite
    finally:
        page.evaluate("() => { delete navigator.clipboard.writeText; }")
    return invite


def preset_heights(page, dialog, expected):
    field = dialog.locator(".ui-tf__box", has=page.get_by_label("Minimum match score"))
    height = field.bounding_box()["height"]
    assert abs(height - expected) < 1, height
    presets = dialog.get_by_role("group", name="Score presets").get_by_role("button")
    expect(presets).to_have_count(5)
    for button in presets.all():
        assert abs(button.bounding_box()["height"] - height) < 1


def touch_preferences(browser, page, base):
    touch = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True,
                                storage_state=page.context.storage_state())
    try:
        mobile = touch.new_page()
        mobile.goto(base + "/feed")
        expect(mobile.locator("html")).to_have_attribute("data-theme", "dark")
        assert mobile.evaluate("matchMedia('(pointer: coarse)').matches")
        mobile.get_by_role("button", name="Feed preferences").click()
        dialog = mobile.get_by_role("dialog", name="Feed preferences")
        score = dialog.get_by_label("Minimum match score")
        expect(score).to_have_css("font-size", "16px")
        expect(score).to_have_value("90")
        expect(dialog.get_by_role("checkbox", name="Reddit")).not_to_be_checked()
        preset_heights(mobile, dialog, expected=40)
        screenshot(mobile, "S6--dark--mobile")
        score.fill("125")
        expect(dialog.get_by_role("button", name="Save changes")).to_be_disabled()
        screenshot(mobile, "S6--dark-invalid--mobile")
    finally:
        touch.close()


def launch(p):
    try:
        return p.chromium.launch(channel="chrome")
    except Exception:
        return p.chromium.launch()


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not (ROOT / "dist" / "index.html").exists():
        sys.exit("Build the app first: npm run build")
    failures = []
    with tempfile.TemporaryDirectory() as tmp:
        clock = Clock()
        mailer = FakeMailer(clock=clock)
        model_state = {"fail_next_complete": False, "search_mode": "found"}
        db = Path(tmp) / "e2e.sqlite3"
        with serve(str(db), mailer, model_state, clock) as (base, auth, verifier), sync_playwright() as p:
            browser = launch(p)
            context = browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme="light")
            context.grant_permissions(["clipboard-read", "clipboard-write"], origin=base)
            # Copy & open post opens the thread in a new tab; answer it locally instead of the network.
            context.route("https://news.ycombinator.com/**", lambda route: route.fulfill(
                status=200, content_type="text/html", body="<title>thread</title>"))
            page = context.new_page()
            errors = []
            # 401 before sign-in and 404 before product setup are answers the app expects;
            # the browser still logs them, so judge HTTP failures by status instead.
            page.on("console", lambda m: errors.append(m.text)
                    if m.type == "error" and not m.text.startswith("Failed to load resource") else None)
            page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 500 else None)
            page.on("pageerror", lambda e: errors.append(str(e)))

            def step(name, run):
                print("-", name)
                try:
                    run()
                except Exception as e:
                    failures.append(f"{name}: {e!r}")
                    print("  FAIL", traceback.format_exc()[-3000:])
                    screenshot(page, "failure")
                    raise

            try:
                step("direct signup signs in and opens onboarding without email verification",
                     lambda: direct_signup(browser, str(Path(tmp) / "direct.sqlite3"), model_state))
                step("legacy users verify with their existing password",
                     lambda: legacy_verification(browser, base, auth, verifier, mailer))

                def signed_out():
                    page.goto(base + "/feed")
                    expect(page).to_have_url(base + "/login")
                    heading(page, "Welcome back")
                    expect(page.get_by_text("Sign in to your account", exact=True)).to_be_visible()
                    expect(page.get_by_role("link", name="Forgot password?")).to_have_count(0)
                    screenshot(page, "S1--default--desktop")
                    password_eye(page, page.get_by_label("Password", exact=True),
                                 page.get_by_role("button", name=re.compile(r"^(Show|Hide) password$")))
                    expect(page).to_have_url(base + "/login")
                step("signed-out visitor lands on Classic sign in", signed_out)

                step("email-first signup handles rejection, resend, refresh, expiry and mismatch before onboarding",
                     lambda: email_first_signup(page, browser, base, db, auth, mailer, clock))

                def gated():
                    for path in ("/feed", "/product", "/settings", "/"):
                        page.goto(base + path)
                        expect(page).to_have_url(base + "/onboarding")
                        expect(page.get_by_role("heading", level=1)).to_have_text("Welcome to earsburning")
                step("a new account stays on onboarding until it has a product", gated)

                def onboarding():
                    # S1 validates the URL, places the link icon inside the input, and stays on S1 on needs_details.
                    url = page.get_by_label("Product URL")
                    label_box = page.locator("label", has_text="Product URL").bounding_box()
                    input_box = url.bounding_box()
                    icon_box = page.locator(".input-leading").bounding_box()
                    assert label_box and input_box and icon_box
                    assert icon_box["x"] >= input_box["x"]
                    assert icon_box["y"] >= input_box["y"]
                    assert icon_box["y"] + icon_box["height"] <= input_box["y"] + input_box["height"]
                    assert icon_box["y"] >= label_box["y"] + label_box["height"]

                    page.get_by_role("button", name="Analyze my product").click()
                    expect(page.get_by_text("Enter a website address, such as https://example.com.")).to_be_visible()
                    expect(url).to_be_focused()
                    url.fill("not a website")
                    page.get_by_role("button", name="Analyze my product").click()
                    expect(page.get_by_text("Enter a website address, such as https://example.com.")).to_be_visible()
                    expect(page.get_by_role("button", name="Describe your product instead")).to_be_visible()

                    # Unreadable page -> needs_details with retry and Describe my product.
                    url.fill("unreadable.example")
                    page.get_by_role("button", name="Analyze my product").click()
                    failed = page.get_by_role("alert").filter(has_text="We couldn't read this page.")
                    expect(failed).to_be_visible()
                    expect(failed.get_by_role("button", name="Try again")).to_be_visible()
                    expect(failed.get_by_role("button", name="Describe my product")).to_be_visible()
                    expect(url).to_have_value("https://unreadable.example")
                    expect(page.get_by_text("Step 2 of 3")).to_have_count(0)
                    failed.get_by_role("button", name="Try again").click()
                    expect(failed).to_be_visible()

                    # Edit URL to a sparse page -> needs_details stays on S1.
                    url.fill("https://www.sparse.example/app?ref=1")
                    page.get_by_role("button", name="Analyze my product").click()
                    sparse = page.get_by_role("alert").filter(
                        has_text="We couldn't find enough product details on this page.",
                    )
                    expect(sparse).to_be_visible()
                    expect(page.get_by_text("Step 2 of 3")).to_have_count(0)

                    # Switch to short 2-field input; send exclude_host from the last submitted URL.
                    sparse.get_by_role("button", name="Describe my product").click()
                    expect(page.get_by_label("Product URL")).to_have_count(0)
                    page.get_by_role("button", name="Analyze my product").click()
                    expect(page.get_by_text("Enter your product's name.")).to_be_visible()
                    expect(page.get_by_text("Add a sentence about what it does and who it is for.")).to_be_visible()
                    page.get_by_label("Product name").fill("Planner")
                    page.get_by_label("What does it do, and who is it for?").fill(
                        "A shared content calendar for small teams.",
                    )

                    # model_unavailable retains fields and allows retry.
                    model_state["fail_next_complete"] = True
                    with page.expect_request("**/api/discover/profile/draft") as draft_req:
                        page.get_by_role("button", name="Analyze my product").click()
                    assert draft_req.value.post_data_json == {
                        "product": "Planner",
                        "description": "A shared content calendar for small teams.",
                        "exclude_host": "www.sparse.example",
                    }, draft_req.value.post_data_json
                    unavail = page.get_by_role("alert").filter(
                        has_text="Automatic profile drafting is temporarily unavailable.",
                    )
                    expect(unavail).to_be_visible()
                    expect(page.get_by_label("Product name")).to_have_value("Planner")
                    expect(page.get_by_label("What does it do, and who is it for?")).to_have_value(
                        "A shared content calendar for small teams.",
                    )
                    expect(page.get_by_text("Step 2 of 3")).to_have_count(0)

                    # Retry opens S2 only when ready, with prefilled editable fields and no competitors or discovery card.
                    model_state["search_mode"] = "found"
                    unavail.get_by_role("button", name="Try again").click()
                    expect(page.get_by_role("heading", level=1)).to_have_text("Review your product")
                    expect(page.get_by_text("Step 2 of 3")).to_be_visible()
                    expect(page.get_by_text("Drafted from your description.")).to_be_visible()
                    expect(page.get_by_label("Product name")).to_have_value("Planner")
                    expect(page.get_by_label("What it does and who it's for")).to_have_value(
                        "A shared content calendar for small teams.",
                    )
                    expect(page.get_by_text("Automatic discovery settings")).to_have_count(0)
                    expect(page.locator('[data-competitor-group="suggested"]')).to_have_count(0)
                    expect(page.locator('[data-competitor-group="selected"]')).to_have_count(0)
                    expect(page.locator(".form-actions-sticky")).to_have_count(0)
                    s2_card_box = page.locator(".settings-card").bounding_box()
                    s2_actions_box = page.locator(".tray-foot").bounding_box()
                    assert s2_card_box and s2_actions_box
                    assert s2_actions_box["y"] >= s2_card_box["y"] + s2_card_box["height"]

                    # Edit description on S2 and advance to S3.
                    page.get_by_label("What it does and who it's for").fill(
                        "A shared content calendar for small teams and agencies.",
                    )
                    page.get_by_role("button", name="Next").click()
                    expect(page.get_by_role("heading", level=1)).to_have_text("Choose competitors to track")
                    expect(page.get_by_text("Step 3 of 3")).to_be_visible()
                    expect(page.get_by_text("Automatic discovery settings")).to_have_count(0)
                    expect(page.locator(".form-actions-sticky")).to_have_count(0)
                    s3_card_box = page.locator(".settings-card").bounding_box()
                    s3_actions_box = page.locator(".tray-foot").bounding_box()
                    assert s3_card_box and s3_actions_box
                    assert s3_actions_box["y"] >= s3_card_box["y"] + s3_card_box["height"]

                    # Own domain (www.sparse.example) was excluded and duplicates were collapsed.
                    suggested = page.locator('[data-competitor-group="suggested"]')
                    expect(suggested.get_by_role("button", name="Planner Self")).to_have_count(0)
                    expect(suggested.get_by_role("button", name="Buffer")).to_have_count(1)
                    expect(suggested.get_by_role("button", name="Hootsuite")).to_have_count(1)
                    expect(page.locator('[data-competitor-empty="selected"]')).to_be_visible()

                    # Select and return competitors (+ Name <-> Name x), check link and no duplicates.
                    suggested.get_by_role("button", name="Buffer").click()
                    selected = page.locator('[data-competitor-group="selected"]')
                    buffer_link = selected.get_by_role("link", name="Buffer")
                    expect(buffer_link).to_be_visible()
                    expect(buffer_link).to_have_attribute("href", "https://buffer.com/")
                    expect(buffer_link).to_have_attribute("target", "_blank")
                    expect(selected.get_by_role("button", name="Remove Buffer")).to_be_visible()
                    expect(suggested.get_by_role("button", name="Buffer")).to_have_count(0)

                    suggested.get_by_role("button", name="Hootsuite").click()
                    expect(page.locator('[data-competitor-empty="suggested"]')).to_be_visible()
                    selected.get_by_role("button", name="Remove Hootsuite").click()
                    expect(suggested.get_by_role("button", name="Hootsuite")).to_have_count(1)
                    expect(selected.get_by_role("link", name="Buffer")).to_have_count(1)

                    # Back from S3 -> S2 -> S3 preserves product edits and selected competitors.
                    page.get_by_role("button", name="Back").click()
                    expect(page.get_by_text("Step 2 of 3")).to_be_visible()
                    expect(page.get_by_label("What it does and who it's for")).to_have_value(
                        "A shared content calendar for small teams and agencies.",
                    )
                    page.get_by_role("button", name="Next").click()
                    expect(page.get_by_text("Step 3 of 3")).to_be_visible()
                    expect(page.locator('[data-competitor-group="selected"]').get_by_role("link", name="Buffer")).to_have_count(1)

                    # Go Back S3 -> S2 -> S1 to test waiting state, empty, and failed search states.
                    page.get_by_role("button", name="Back").click()
                    page.get_by_role("button", name="Back").click()
                    page.get_by_role("button", name="Use my website instead").click()

                    model_state["search_mode"] = "empty"
                    url.fill("slow.example")
                    page.get_by_role("button", name="Analyze my product").click()
                    expect(page.get_by_text("Replace your edited profile?")).to_be_visible()
                    page.get_by_role("button", name="Draft again").click()
                    expect(page.get_by_role("heading", level=1)).to_have_text("Analyzing your product…")
                    expect(page.get_by_text("Reading slow.example…")).to_be_visible()
                    expect(page.get_by_role("button", name="Analyzing…")).to_be_visible()
                    expect(page.get_by_label("Product URL")).to_have_attribute("readonly", "")
                    expect(page.get_by_role("heading", level=1)).to_have_text("Review your product", timeout=10000)
                    expect(page.get_by_text("Drafted from slow.example.")).to_be_visible()
                    page.get_by_role("button", name="Next").click()
                    expect(page.get_by_role("heading", level=1)).to_have_text("Choose competitors to track")
                    expect(page.get_by_text("No competitors found")).to_be_visible()

                    page.get_by_role("button", name="Back").click()
                    page.get_by_role("button", name="Back").click()
                    model_state["search_mode"] = "failed"
                    url.fill("search-fail.example")
                    page.get_by_role("button", name="Analyze my product").click()
                    expect(page.get_by_role("heading", level=1)).to_have_text("Review your product")
                    page.get_by_role("button", name="Next").click()
                    expect(page.get_by_role("heading", level=1)).to_have_text("Choose competitors to track")
                    expect(page.get_by_text("Competitor search didn't finish")).to_be_visible()

                    # Return to found state, advance S1 -> S2 -> S3, select Buffer, and confirm only by button on S3.
                    page.get_by_role("button", name="Back").click()
                    page.get_by_role("button", name="Back").click()
                    model_state["search_mode"] = "found"
                    url.fill("planner.example")
                    page.get_by_role("button", name="Analyze my product").click()
                    expect(page.get_by_role("heading", level=1)).to_have_text("Review your product")
                    expect(page).to_have_url(base + "/onboarding")
                    page.get_by_role("button", name="Next").click()
                    expect(page.get_by_role("heading", level=1)).to_have_text("Choose competitors to track")
                    page.locator('[data-competitor-group="suggested"]').get_by_role("button", name="Buffer").click()
                    with page.expect_request(
                        lambda r: r.url.endswith("/api/discover/profile") and r.method == "PUT",
                    ) as save_req:
                        page.get_by_role("button", name="Save and start my feed").click()
                    saved_body = save_req.value.post_data_json
                    assert saved_body["confirmed"] is True, saved_body
                    assert saved_body["product"] == "Planner", saved_body
                    assert saved_body["url"] == "https://planner.example", saved_body
                    assert saved_body["competitors"] == [{"text": "Buffer", "source": "founder"}], saved_body
                    assert len(saved_body["capabilities"]) == 2, saved_body
                    assert len(saved_body["phrases"]) == 3, saved_body
                    assert len(saved_body["communities"]) == 5, saved_body
                    assert len(saved_body["audience"]) == 1, saved_body
                    expect(page).to_have_url(base + "/feed")
                step("onboarding covers S1, S2, S3 states, competitors, and opens the feed", onboarding)

                def home():
                    for path in ("/", "/login", "/signup", "/onboarding"):
                        page.goto(base + path)
                        expect(page).to_have_url(base + "/feed")
                step("after onboarding the feed is the home page", home)

                def sidebar():
                    nav = page.get_by_role("navigation")
                    for name in ("Feed", "Product", "Settings"):
                        expect(nav.get_by_role("link", name=name).first).to_be_visible()
                step("the sidebar has Feed, Product and Settings", sidebar)

                def feed():
                    expect(page.get_by_role("heading", name=POSTS[0][1])).to_be_visible(timeout=15000)
                    expect(page.get_by_role("heading", name=POSTS[1][1])).to_be_visible()
                step("the feed shows the found posts", feed)

                def preferences():
                    page.get_by_role("button", name="Feed preferences").click()
                    dialog = page.get_by_role("dialog", name="Feed preferences")
                    hn = dialog.get_by_role("checkbox", name="Hacker News")
                    reddit = dialog.get_by_role("checkbox", name="Reddit")
                    score = dialog.get_by_label("Minimum match score")
                    save = dialog.get_by_role("button", name="Save changes")
                    expect(hn).to_be_checked()
                    expect(reddit).to_be_checked()
                    expect(score).to_have_value("70")
                    expect(score).to_have_attribute("inputmode", "numeric")
                    expect(dialog.get_by_text("2 of 2", exact=True)).to_be_visible()
                    screenshot(page, "S6--default--desktop")

                    dialog.get_by_text("Hacker News", exact=True).click()
                    expect(hn).not_to_be_checked()
                    expect(dialog.get_by_text("0 of 2", exact=True)).to_be_visible()
                    hn.press("Tab")
                    expect(reddit).to_be_focused()
                    page.keyboard.press("Space")
                    expect(reddit).not_to_be_checked()
                    expect(save).to_be_disabled()
                    expect(dialog.get_by_text("Select a source.", exact=True)).to_be_visible()
                    dialog.get_by_role("button", name="Select all").click()
                    expect(hn).to_be_checked()
                    expect(reddit).to_be_checked()

                    score.focus()
                    assert selection(score) == "70"
                    for invalid in ("", "12.5", "125"):
                        score.fill(invalid)
                        expect(score).to_have_attribute("aria-invalid", "true")
                        expect(score).to_have_accessible_description("Use whole numbers, 0 to 100.")
                        expect(save).to_be_disabled()
                    screenshot(page, "S6--invalid-score--desktop")
                    presets = dialog.get_by_role("group", name="Score presets")
                    preset_heights(page, dialog, expected=36)
                    presets.get_by_role("button", name="Any", exact=True).click()
                    expect(score).to_have_value("0")
                    expect(save).to_be_enabled()
                    score.fill("100")
                    expect(save).to_be_enabled()
                    dialog.get_by_text("Reddit", exact=True).click()
                    expect(reddit).not_to_be_checked()
                    score.fill("90")
                    screenshot(page, "S6--mixed--desktop")
                    save.click()
                    expect(dialog).to_have_count(0)
                    # Posts the fit check has not scored stay visible whatever the minimum.
                    expect(page.get_by_role("heading", name=POSTS[0][1])).to_be_visible()
                    expect(page.get_by_text("Not checked yet").first).to_be_visible()
                    page.reload()
                    page.get_by_role("button", name="Feed preferences").click()
                    expect(reddit).not_to_be_checked()
                    expect(hn).to_be_checked()
                    expect(score).to_have_value("90")
                    dialog.get_by_role("button", name="Reset").click()
                    expect(reddit).to_be_checked()
                    expect(score).to_have_value("70")
                    dialog.get_by_role("button", name="Cancel").click()
                    page.get_by_role("button", name="Feed preferences").click()
                    expect(reddit).not_to_be_checked()
                    expect(score).to_have_value("90")
                    dialog.get_by_role("button", name="Cancel").click()
                step("feed preferences support keyboard, preview, validation, persistence and cancellation", preferences)

                def decide():
                    post = page.locator("article", has=page.get_by_role("heading", name=POSTS[0][1]))
                    post.get_by_role("button", name="Skip").click()
                    expect(page.get_by_role("heading", name=POSTS[0][1])).to_have_count(0)
                    page.reload()
                    expect(page.get_by_role("heading", name=POSTS[1][1])).to_be_visible()
                    expect(page.get_by_role("heading", name=POSTS[0][1])).to_have_count(0)
                    page.get_by_role("button", name="Folder").click()
                    page.get_by_role("menuitemradio", name="Done (1)").click()
                    done = page.locator("article", has=page.get_by_role("heading", name=POSTS[0][1]))
                    expect(done.get_by_text("Skipped")).to_be_visible()
                step("a skipped post stays in Done after a reload", decide)

                def reply():
                    page.get_by_role("button", name="Folder").click()
                    page.get_by_role("menuitemradio", name="Inbox").click()
                    post = page.locator("article", has=page.get_by_role("heading", name=POSTS[1][1]))
                    post.get_by_role("button", name="Reply").click()
                    field = post.get_by_role("textbox")
                    expect(field).to_be_focused()
                    field.fill("We built Planner for small teams; happy to help.")
                    with context.expect_page() as opened:
                        post.get_by_role("button", name="Copy & open post").click()
                    tab = opened.value
                    tab.wait_for_load_state()
                    assert tab.url == f"https://news.ycombinator.com/item?id={POSTS[1][0]}", tab.url
                    tab.close()
                    copied = page.evaluate("navigator.clipboard.readText()")
                    assert copied == "We built Planner for small teams; happy to help.", copied
                    page.get_by_role("region", name="Reply copied").get_by_role("button", name="Replied").click()
                    expect(page.get_by_role("heading", name=POSTS[1][1])).to_have_count(0)
                    page.reload()
                    page.get_by_role("button", name="Folder").click()
                    page.get_by_role("menuitemradio", name="Done (2)").click()
                    done = page.locator("article", has=page.get_by_role("heading", name=POSTS[1][1]))
                    expect(done.get_by_text("You replied")).to_be_visible()
                step("Reply copies the text, opens the post and Replied stays after a reload", reply)

                def product_reload():
                    page.get_by_role("navigation").get_by_role("link", name="Product").first.click()
                    expect(page).to_have_url(base + "/product")
                    page.reload()
                    expect(page.get_by_label("Name", exact=True)).to_have_value("Planner")
                    expect(page.get_by_label("Phrase 1", exact=True)).to_have_value("content calendar")
                    expect(page.get_by_role("link", name="classic setup page")).to_have_attribute("href", "/classic")
                step("the product survives a reload", product_reload)

                def classic():
                    page.goto(base + "/classic")
                    expect(page.get_by_role("heading", level=1)).to_have_text("Discover")
                    page.goto(base + "/product")
                    expect(page.get_by_label("Name", exact=True)).to_have_value("Planner")
                step("the classic page still opens for the product profile", classic)

                def unsaved():
                    page.get_by_label("Name", exact=True).fill("Planner Pro")
                    nav = page.get_by_role("navigation").first
                    nav.get_by_role("link", name="Feed").click()
                    expect(page.get_by_text("You have unsaved changes to your product.")).to_be_visible()
                    expect(page).to_have_url(base + "/product")
                    page.get_by_role("button", name="Keep editing").click()
                    expect(page.get_by_label("Name", exact=True)).to_have_value("Planner Pro")
                    nav.get_by_role("link", name="Feed").click()
                    page.get_by_role("button", name="Discard changes").click()
                    expect(page).to_have_url(base + "/feed")
                    page.get_by_role("navigation").first.get_by_role("link", name="Product").click()
                    expect(page.get_by_label("Name", exact=True)).to_have_value("Planner")
                step("leaving unsaved product edits asks first and Discard keeps the saved product", unsaved)

                invite = None

                def settings():
                    nonlocal invite
                    page.get_by_role("navigation").get_by_role("link", name="Settings").first.click()
                    expect(page).to_have_url(base + "/settings")
                    expect(page.get_by_role("main").get_by_text(EMAIL)).to_be_visible()
                    invite = invite_copy(page)
                    page.get_by_role("button", name="Dark", exact=True).click()
                    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
                    page.reload()
                    expect(page.get_by_label("Invite link", exact=True)).to_have_value(invite)
                    screenshot(page, "S5--invite-dark--desktop")
                    page.get_by_label("Current password").fill(PASSWORD)
                    page.get_by_label("New password", exact=True).fill(NEW_PASSWORD)
                    page.get_by_role("button", name="Change password").click()
                    expect(page.get_by_text("Password changed.", exact=True)).to_be_visible()
                    page.get_by_role("button", name="Sign out").click()
                    expect(page).to_have_url(base + "/login")
                step("settings copy the invite link, handle clipboard failure, change theme and password", settings)

                def sign_in_again():
                    page.get_by_label("Email").fill(EMAIL)
                    page.get_by_label("Password", exact=True).fill(NEW_PASSWORD)
                    page.get_by_role("button", name="Sign in").click()
                    expect(page).to_have_url(base + "/feed")
                    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
                step("the new password signs in and the theme is kept", sign_in_again)
                step("dark touch feed preferences preserve saved choices and match preset heights",
                     lambda: touch_preferences(browser, page, base))

                def profile_menu():
                    page.get_by_role("button", name="Account menu").click()
                    menu = page.get_by_role("menu", name="Account menu")
                    expect(menu.get_by_text(EMAIL).first).to_be_visible()
                    menu.get_by_role("menuitem", name="Sign out").click()
                    expect(page).to_have_url(base + "/login")
                    page.goto(base + "/feed")
                    expect(page).to_have_url(base + "/login")
                step("the profile menu signs out and the feed needs sign-in again", profile_menu)

                clock.advance(61, page)
                step("existing account sees the same public code screen and receives private sign-in guidance",
                     lambda: private_guidance(page, base, mailer))
                step("stale completion and cancellation preserve the current signup and its invite attribution",
                     lambda: stale_tabs_signup(page, base, invite, db, auth, mailer))

                def empty_competitors_confirm():
                    model_state["search_mode"] = "empty"
                    page.get_by_label("Product URL").fill("empty-comp.example")
                    page.get_by_role("button", name="Analyze my product").click()
                    expect(page.get_by_role("heading", level=1)).to_have_text("Review your product")
                    page.get_by_role("button", name="Next").click()
                    expect(page.get_by_role("heading", level=1)).to_have_text("Choose competitors to track")
                    expect(page.get_by_text("No competitors found")).to_be_visible()
                    with page.expect_request(
                        lambda r: r.url.endswith("/api/discover/profile") and r.method == "PUT",
                    ) as save_req:
                        page.get_by_role("button", name="Save and start my feed").click()
                    assert save_req.value.post_data_json["competitors"] == [], save_req.value.post_data_json
                    expect(page).to_have_url(base + "/feed")
                    page.get_by_role("button", name="Account menu").click()
                    page.get_by_role("menu", name="Account menu").get_by_role("menuitem", name="Sign out").click()
                    expect(page).to_have_url(base + "/login")
                step("confirming onboarding with empty competitors saves [] and opens the feed", empty_competitors_confirm)

                step("an ended password step offers a new start, and a completed one leads to sign in",
                     lambda: ended_signups(browser, base, mailer, clock))

                step("no console errors", lambda: (_ for _ in ()).throw(AssertionError(errors)) if errors else None)
            except Exception:
                pass
            finally:
                browser.close()
    if failures:
        print(f"\n{len(failures)} failed")
        sys.exit(1)
    print("\nAll checks passed")


if __name__ == "__main__":
    main()
