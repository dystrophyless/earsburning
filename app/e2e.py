"""Browser check of the main earsburning journey against the real Discover server (#152).

Run `npm run build` first, then `python e2e.py` from app/ (or `npm run e2e`).
Needs Python 3.11+ and Playwright for Python with Chromium or Google Chrome.

The server is discover/__main__.py with sign-in and email codes on a temporary
database. A fake mailer records the code instead of sending email and a fake
source returns fixed posts, so nothing leaves the machine.
"""

import os
import traceback
import sys
import tempfile
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))

from discover.__main__ import handler  # noqa: E402
from discover.auth import Auth  # noqa: E402
from discover.feed import Store  # noqa: E402
from discover.mailer import FakeMailer  # noqa: E402
from discover.verify import Verifier  # noqa: E402

EMAIL, PASSWORD, NEW_PASSWORD = "founder@example.com", "correct horse", "battery staple"
POSTS = [
    ("101", "Looking for a scheduler for 15 client accounts", "We manage social for small clients and need one calendar."),
    ("102", "Any tool that plans a content calendar for a team?", "Our spreadsheet stopped working once we hit five people."),
]


def source(product, terms):
    return [dict(id=f"hn:{key}", productId=product, title=title, platform="Hacker News", community="Ask HN",
                 url=f"https://news.ycombinator.com/item?id={key}", posted=f"2026-12-17T0{i}:00:00+00:00",
                 intent="request", matched_terms=list(terms[:1]), excerpt=excerpt)
            for i, (key, title, excerpt) in enumerate(POSTS)]


def serve(db, mailer):
    auth = Auth(db)
    verifier = Verifier(db, mailer)
    owner = Store(db, account="owner")
    app = handler(owner, None, auth=auth, verifier=verifier, options=dict(sources=[source]),
                  source_names=["hn"], app_dir=ROOT / "dist")
    server = ThreadingHTTPServer(("127.0.0.1", 0), app)
    app.log_message = lambda *args: None
    # The browser drops keep-alive connections when the test closes it; that is not a failure.
    server.handle_error = lambda *args: None
    Thread(target=server.serve_forever, daemon=True).start()
    return server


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
        mailer = FakeMailer()
        server = serve(os.path.join(tmp, "e2e.sqlite3"), mailer)
        base = f"http://127.0.0.1:{server.server_port}"
        with sync_playwright() as p:
            browser = launch(p)
            context = browser.new_context(viewport={"width": 1280, "height": 900})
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

            shots = os.environ.get("EB_SHOTS")

            def step(name, run):
                print("-", name)
                try:
                    run()
                    if shots:
                        page.screenshot(path=os.path.join(shots, f"{len(os.listdir(shots)):02d}.png"), full_page=True)
                except Exception as e:  # report every failed step, not just the first
                    failures.append(f"{name}: {e!r}")
                    print("  FAIL", traceback.format_exc()[-3000:])
                    page.screenshot(path=str(Path(tmp).parent / "earsburning-e2e-failure.png"))
                    raise

            try:
                step("signed-out visitor lands on sign in", lambda: (
                    page.goto(base + "/feed"),
                    expect(page).to_have_url(base + "/login"),
                    expect(page.get_by_role("heading", level=1)).to_have_text("Sign in to earsburning"),
                ))

                def sign_up():
                    page.get_by_role("link", name="Create an account").click()
                    expect(page).to_have_url(base + "/signup")
                    page.get_by_label("Email").fill(EMAIL)
                    page.get_by_label("Password", exact=True).fill(PASSWORD)
                    page.get_by_role("button", name="Continue").click()
                    expect(page).to_have_url(base + "/verify")
                    expect(page.get_by_text(EMAIL)).to_be_visible()
                step("sign up leads to the email code step", sign_up)

                def enter_code():
                    assert len(mailer.sent) == 1 and mailer.sent[0][0] == EMAIL, mailer.sent
                    code = mailer.sent[0][1]
                    page.get_by_label("Code").first.fill(code)
                    page.get_by_role("button", name="Confirm email").click()
                    expect(page).to_have_url(base + "/onboarding")
                    expect(page.get_by_text("Step 1 of 2")).to_be_visible()
                step("the emailed code opens onboarding", enter_code)

                def gated():
                    for path in ("/feed", "/product", "/settings", "/"):
                        page.goto(base + path)
                        expect(page).to_have_url(base + "/onboarding")
                        expect(page.get_by_role("heading", level=1)).to_have_text("Tell us about your product")
                step("a new account stays on onboarding until it has a product", gated)

                def onboarding():
                    page.get_by_role("button", name="Build my profile").click()
                    expect(page.get_by_text("Enter your website address.")).to_be_visible()
                    page.get_by_role("button", name="I don't have a website").click()
                    page.get_by_role("button", name="Build my profile").click()
                    expect(page.get_by_text("Enter your product's name.")).to_be_visible()
                    page.get_by_label("Product name").fill("Planner")
                    page.get_by_role("button", name="Build my profile").click()
                    expect(page.get_by_text("Add a sentence about what it does and who it is for.")).to_be_visible()
                    page.get_by_label("What it does and who it is for").fill("A shared content calendar for small teams.")
                    page.get_by_role("button", name="Build my profile").click()
                    expect(page.get_by_text("Step 2 of 2")).to_be_visible()
                    expect(page.get_by_text("Fill in your profile.")).to_be_visible()
                    expect(page.get_by_label("Product name")).to_have_value("Planner")
                    expect(page.get_by_label("Competitors 1", exact=True)).to_be_visible()
                    page.get_by_role("button", name="Save and open my feed").click()
                    expect(page.get_by_text("Fix the highlighted fields, then save again.")).to_be_visible()
                    expect(page).to_have_url(base + "/onboarding")
                    page.get_by_label("What your product does 1", exact=True).fill("Plans posts on a shared calendar")
                    page.get_by_label("Search phrases 1", exact=True).fill("content calendar")
                    page.get_by_label("Communities 1", exact=True).fill("r/smallbusiness")
                    page.get_by_role("button", name="Save and open my feed").click()
                    expect(page).to_have_url(base + "/feed")
                step("onboarding needs details and a profile, then opens the feed", onboarding)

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
                    expect(dialog.get_by_role("checkbox", name="Hacker News")).to_be_checked()
                    dialog.get_by_label("Minimum match score").fill("90")
                    dialog.get_by_role("button", name="Save changes").click()
                    expect(dialog).to_have_count(0)
                    # Posts the fit check has not scored stay visible whatever the minimum.
                    expect(page.get_by_role("heading", name=POSTS[0][1])).to_be_visible()
                    expect(page.get_by_text("Not checked yet").first).to_be_visible()
                step("feed preferences list the product's sources and keep unscored posts", preferences)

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

                def settings():
                    page.get_by_role("navigation").get_by_role("link", name="Settings").first.click()
                    expect(page).to_have_url(base + "/settings")
                    expect(page.get_by_role("main").get_by_text(EMAIL)).to_be_visible()
                    page.get_by_role("button", name="Dark", exact=True).click()
                    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
                    page.get_by_label("Current password").fill(PASSWORD)
                    page.get_by_label("New password", exact=True).fill(NEW_PASSWORD)
                    page.get_by_role("button", name="Change password").click()
                    expect(page.get_by_text("Password changed.", exact=True)).to_be_visible()
                    page.get_by_role("button", name="Sign out").click()
                    expect(page).to_have_url(base + "/login")
                step("settings switch the theme, change the password and sign out", settings)

                def sign_in_again():
                    page.get_by_label("Email").fill(EMAIL)
                    page.get_by_label("Password", exact=True).fill(NEW_PASSWORD)
                    page.get_by_role("button", name="Sign in").click()
                    expect(page).to_have_url(base + "/feed")
                    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
                step("the new password signs in and the theme is kept", sign_in_again)

                def profile_menu():
                    page.get_by_role("button", name="Account menu").click()
                    menu = page.get_by_role("menu", name="Account menu")
                    expect(menu.get_by_text(EMAIL).first).to_be_visible()
                    menu.get_by_role("menuitem", name="Sign out").click()
                    expect(page).to_have_url(base + "/login")
                    page.goto(base + "/feed")
                    expect(page).to_have_url(base + "/login")
                step("the profile menu signs out and the feed needs sign-in again", profile_menu)

                step("no console errors", lambda: (_ for _ in ()).throw(AssertionError(errors)) if errors else None)
            except Exception:
                pass
            finally:
                browser.close()
                server.shutdown()
                server.server_close()
    if failures:
        print(f"\n{len(failures)} failed")
        sys.exit(1)
    print("\nAll checks passed")


if __name__ == "__main__":
    main()
