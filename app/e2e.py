"""Browser check of the main earsburning journey against the real Discover server (#152).

Run `npm run build` first, then `python e2e.py` from app/ (or `npm run e2e`).
Needs Python 3.11+ and Playwright for Python with Chromium or Google Chrome.

The server is discover/__main__.py with sign-in and email codes on a temporary
database. A fake mailer records the code instead of sending email and a fake
source returns fixed posts, so nothing leaves the machine.
"""

import json
import os
import traceback
import sys
import tempfile
import time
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
from discover.model import Model  # noqa: E402
from discover.pages import PageError  # noqa: E402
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


def serve(db, mailer, model_state):
    auth = Auth(db)
    verifier = Verifier(db, mailer)
    owner = Store(db, account="owner")
    app = handler(owner, None, auth=auth, verifier=verifier, model=make_model(model_state),
                  options=dict(sources=[source]), source_names=["hn"], fetch_page=fetch_page,
                  app_dir=ROOT / "dist")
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
        model_state = {"fail_next_complete": False, "search_mode": "found"}
        server = serve(os.path.join(tmp, "e2e.sqlite3"), mailer, model_state)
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
                    expect(page.get_by_role("heading", level=1)).to_have_text("Welcome! Let's find your first buyers")
                step("the emailed code opens onboarding", enter_code)

                def gated():
                    for path in ("/feed", "/product", "/settings", "/"):
                        page.goto(base + path)
                        expect(page).to_have_url(base + "/onboarding")
                        expect(page.get_by_role("heading", level=1)).to_have_text("Welcome! Let's find your first buyers")
                step("a new account stays on onboarding until it has a product", gated)

                def onboarding():
                    # S1 validates the URL, places the link icon inside the input, and stays on S1 on needs_details.
                    url = page.get_by_label("Product URL")
                    label_box = page.locator("label", has_text="Product URL").bounding_box()
                    input_box = url.bounding_box()
                    icon_box = page.locator(".onboarding-url-icon").bounding_box()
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
                    expect(page.get_by_role("button", name="No website? Describe your product instead")).to_be_visible()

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
                    expect(page.get_by_role("heading", level=1)).to_have_text("Review your product details")
                    expect(page.get_by_text("Step 2 of 3")).to_be_visible()
                    expect(page.get_by_text("Drafted with AI from your description")).to_be_visible()
                    expect(page.get_by_label("Product name")).to_have_value("Planner")
                    expect(page.get_by_label("What it does and who it's for")).to_have_value(
                        "A shared content calendar for small teams.",
                    )
                    expect(page.get_by_text("Automatic discovery settings")).to_have_count(0)
                    expect(page.locator('[data-competitor-group="suggested"]')).to_have_count(0)
                    expect(page.locator('[data-competitor-group="selected"]')).to_have_count(0)
                    expect(page.locator(".form-actions-sticky")).to_have_count(0)
                    s2_card_box = page.locator(".settings-card").bounding_box()
                    s2_actions_box = page.locator(".form-actions").bounding_box()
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
                    s3_actions_box = page.locator(".form-actions").bounding_box()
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
                    expect(page.get_by_text("slow.example", exact=True)).to_be_visible()
                    expect(page.get_by_role("button", name="Analyzing…")).to_be_visible()
                    expect(page.get_by_label("Product URL")).to_have_count(0)
                    expect(page.get_by_role("heading", level=1)).to_have_text("Review your product details", timeout=10000)
                    expect(page.get_by_text("Drafted with AI from slow.example")).to_be_visible()
                    page.get_by_role("button", name="Next").click()
                    expect(page.get_by_role("heading", level=1)).to_have_text("Choose competitors to track")
                    expect(page.get_by_text(
                        "No competitor suggestions were found for your product. You can continue without selecting any.",
                    )).to_be_visible()

                    page.get_by_role("button", name="Back").click()
                    page.get_by_role("button", name="Back").click()
                    model_state["search_mode"] = "failed"
                    url.fill("search-fail.example")
                    page.get_by_role("button", name="Analyze my product").click()
                    expect(page.get_by_role("heading", level=1)).to_have_text("Review your product details")
                    page.get_by_role("button", name="Next").click()
                    expect(page.get_by_role("heading", level=1)).to_have_text("Choose competitors to track")
                    expect(page.get_by_text(
                        "Competitor search couldn't finish right now. You can still confirm your profile and start your feed.",
                    )).to_be_visible()

                    # Return to found state, advance S1 -> S2 -> S3, select Buffer, and confirm only by button on S3.
                    page.get_by_role("button", name="Back").click()
                    page.get_by_role("button", name="Back").click()
                    model_state["search_mode"] = "found"
                    url.fill("planner.example")
                    page.get_by_role("button", name="Analyze my product").click()
                    expect(page.get_by_role("heading", level=1)).to_have_text("Review your product details")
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

                def empty_competitors_confirm():
                    page.get_by_role("link", name="Create an account").click()
                    expect(page).to_have_url(base + "/signup")
                    page.get_by_label("Email").fill("founder2@example.com")
                    page.get_by_label("Password", exact=True).fill(PASSWORD)
                    page.get_by_role("button", name="Continue").click()
                    expect(page).to_have_url(base + "/verify")
                    assert len(mailer.sent) == 2 and mailer.sent[1][0] == "founder2@example.com", mailer.sent
                    page.get_by_label("Code").first.fill(mailer.sent[1][1])
                    page.get_by_role("button", name="Confirm email").click()
                    expect(page).to_have_url(base + "/onboarding")

                    model_state["search_mode"] = "empty"
                    page.get_by_label("Product URL").fill("empty-comp.example")
                    page.get_by_role("button", name="Analyze my product").click()
                    expect(page.get_by_role("heading", level=1)).to_have_text("Review your product details")
                    page.get_by_role("button", name="Next").click()
                    expect(page.get_by_role("heading", level=1)).to_have_text("Choose competitors to track")
                    expect(page.get_by_text(
                        "No competitor suggestions were found for your product. You can continue without selecting any.",
                    )).to_be_visible()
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
