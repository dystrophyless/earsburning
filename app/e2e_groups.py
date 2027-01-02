"""Browser check of button heights in action groups on the real routes (#341).

Run `npm run build` first, then from app/:
`python e2e_groups.py [--record FILE | --compare FILE] [--shots DIR]` (or `npm run e2e:groups`).

Every text button in one group must share an approved height, at 1440 px with a
fine pointer and at 390 px with touch, in both themes. `--record` writes the
geometry and styles of the measured buttons; `--compare` fails on any difference
from such a file except the height of grouped buttons.
"""

import argparse
import json
import re
import sys
import tempfile
import traceback
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

from e2e import (
    EMAIL, ROOT, Clock, FakeMailer, finish_signup, heading, launch, serve, start_signup, verify_signup,
)

PLAN = ".billing-pricing .btn, .billing-current"
ALWAYS = (".post-actions", ".reply-actions", ".copy-popup .toast")
PAIRED = (".notice-actions", ".tray-foot", ".settings-actions", ".form-actions", ".billing-actions",
          ".ui-est__action", ".page-head-actions")
SELECTORS = [*ALWAYS, *PAIRED, PLAN]
RUNS = [(name, theme) for name in ("desktop", "touch") for theme in ("light", "dark")]
TOAST = ".toast-region:not(.copy-popup) .toast"

# Shared by every in-page call: the visible text buttons of each container of one group selector.
ROWS = """
const PLAN = %s;
const visible = (el) => {
  const box = el.getBoundingClientRect(), style = getComputedStyle(el);
  return box.width > 2 && box.height > 2 && style.display !== "none" && style.visibility !== "hidden";
};
const label = (el) => el.textContent.replace(/\\s+/g, " ").trim();
const rows = (selector) => {
  if (selector === PLAN) {
    return [...document.querySelectorAll(".billing-pricing")]
      .map((box) => [...box.querySelectorAll(".btn, .billing-current")].filter(visible));
  }
  return [...document.querySelectorAll(selector)]
    .map((box) => [...box.querySelectorAll(":scope > .button:not(.icon-button)")].filter(visible));
};
""" % json.dumps(PLAN)

MEASURE = "([selectors, always]) => {" + ROWS + """
  return selectors.flatMap((group) => rows(group).map((members, index) => ({
    group, index,
    heights: members.map((el) => Math.round(el.getBoundingClientRect().height * 2) / 2),
    labels: members.map(label),
  })).filter((row) => row.labels.length >= (always.includes(group) ? 1 : 2)));
}"""

FIND = "([selector, labels]) => {" + ROWS + """
  return rows(selector).find((members) => JSON.stringify(members.map(label)) === JSON.stringify(labels)) || null;
}"""

# Finite animations and transitions move boxes and blend colours; read only settled values.
SETTLE = """async () => {
  await document.fonts.ready;
  await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)));
  const running = document.getAnimations()
    .filter((a) => a.playState === "running" && a.effect?.getComputedTiming().iterations !== Infinity);
  await Promise.race([Promise.allSettled(running.map((a) => a.finished)), new Promise((done) => setTimeout(done, 2000))]);
}"""

STYLE = """(el) => {
  const box = el.getBoundingClientRect(), style = getComputedStyle(el);
  const round = (n) => Math.round(n * 2) / 2;
  const out = { x: round(box.x), width: round(box.width), height: round(box.height) };
  const names = ["background-color", "color", "font-weight", "font-size", "padding-left", "padding-right", "box-shadow"];
  for (const side of ["top", "right", "bottom", "left"]) names.push(`border-${side}-color`, `border-${side}-width`);
  for (const corner of ["top-left", "top-right", "bottom-left", "bottom-right"]) names.push(`border-${corner}-radius`);
  for (const name of names) out[name] = style.getPropertyValue(name);
  return out;
}"""

PLACE = """(el) => {
  const box = el.getBoundingClientRect(), round = (n) => Math.round(n * 2) / 2;
  let node = el, previous = null;
  while (node && !previous) {
    previous = node.previousElementSibling;
    while (previous && !previous.getBoundingClientRect().height) previous = previous.previousElementSibling;
    node = node.parentElement;
  }
  return { y: round(box.y), gap: previous ? round(box.top - previous.getBoundingClientRect().bottom) : null };
}"""

UNCOVERED = """(el) => {
  el.scrollIntoView({ block: "center", inline: "center" });
  const box = el.getBoundingClientRect();
  const hit = document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2);
  return !!hit && el.contains(hit);
}"""


class Run:
    """One viewport and theme: the page, its failures and the recorded buttons."""

    def __init__(self, page, name, theme, failures, records, shots):
        self.page, self.name, self.theme = page, name, theme
        self.failures, self.records, self.shots = failures, records, shots
        self.coarse = name == "touch"
        self.where = (f"viewport {390 if self.coarse else 1440}, pointer {'coarse' if self.coarse else 'fine'}, "
                      f"theme {theme}")

    def fail(self, message):
        self.failures.append(message)
        print("  FAIL", message)

    def settle(self):
        self.page.evaluate(SETTLE)

    def find(self, selector, labels):
        """Wait until one container of `selector` shows exactly these buttons, and return them."""
        # A toast left from an earlier step would cover the phone reply sheet.
        expect(self.page.locator(TOAST)).to_have_count(0, timeout=10000)
        handle = self.page.wait_for_function(FIND, arg=[selector, labels], timeout=10000)
        self.settle()
        return [item.as_element() for item in handle.get_properties().values() if item.as_element()]

    def heights(self):
        route = urlsplit(self.page.url)
        route = route.path + (f"?{route.query}" if route.query else "")
        for row in self.page.evaluate(MEASURE, [SELECTORS, list(ALWAYS)]):
            heights = row["heights"]
            if self.coarse:
                wrong = min(heights) < 44
            else:
                wrong = any(height not in (28, 32, 40, 44) for height in heights)
            if wrong or len(set(heights)) > 1:
                buttons = ", ".join(f"{label!r} {height}" for label, height in zip(row["labels"], heights))
                self.fail(f"{route}, {self.where}, group {row['group']}: {buttons}")

    def group(self, state, selector, labels, fine):
        """A group the route must show, at its approved height."""
        buttons = self.find(selector, labels)
        self.heights()
        expected = 44 if self.coarse else fine
        actual = [round(button.bounding_box()["height"] * 2) / 2 for button in buttons]
        if actual != [expected] * len(labels):
            self.fail(f"{state}, {self.where}, group {selector}: {dict(zip(labels, actual))}, expected {expected}")
        self.shot(state, buttons[0])
        for button, label in zip(buttons, labels):
            self.record(state, label, button, grouped=True)

    def alone(self, state, label, button, *, main=False):
        """A button that stands by itself and keeps its own size."""
        self.settle()
        self.heights()
        self.record(state, label, button, grouped=False, main=main)

    def lone(self, state, selector, label):
        (button,) = self.find(selector, [label])
        self.alone(state, label, button)
        return button

    def shot(self, state, button):
        if self.shots:
            self.shots.mkdir(parents=True, exist_ok=True)
            row = button.evaluate_handle(
                "(el) => el.closest('.billing-pricing') || el.parentElement.closest('.notice, .tray, dialog, .post') "
                "|| el.parentElement").as_element()
            row.screenshot(path=self.shots / f"{state}--{self.name}--{self.theme}.png", animations="disabled")

    def rest(self):
        self.page.mouse.move(1, 1)
        self.page.evaluate("document.activeElement?.blur()")
        self.settle()

    def record(self, state, label, button, *, grouped, main=False):
        page = self.page
        key = f"{self.name}/{self.theme}|{state}|{label}"
        self.rest()
        uncovered = button.evaluate(UNCOVERED)
        self.settle()
        entry = {"grouped": grouped, "rest": button.evaluate(STYLE)}
        if main:
            entry["place"] = button.evaluate(PLACE)
        interactive = button.evaluate("(el) => el.matches('button, a[href]')")
        # A button behind the phone reply sheet cannot be reached; the record says so.
        if interactive and not uncovered:
            entry["covered"] = True
        elif interactive:
            button.hover()
            self.settle()
            if not button.evaluate("(el) => el.matches(':hover')"):
                self.fail(f"{key}: the pointer did not reach the button")
            entry["hover"] = button.evaluate(STYLE)
            self.rest()
            if not button.evaluate("(el) => el.disabled === true"):
                button.evaluate("(el) => el.focus()")
                page.keyboard.press("Shift+Tab")
                page.keyboard.press("Tab")
                self.settle()
                if button.evaluate("(el) => el === document.activeElement && el.matches(':focus-visible')"):
                    entry["focus"] = button.evaluate(STYLE)
                    entry["focus"]["outline"] = button.evaluate("(el) => getComputedStyle(el).outline")
                else:
                    self.fail(f"{key}: Tab did not reach the button")
                self.rest()
            if button.evaluate("(el) => !el.disabled && el.getAttribute('aria-disabled') !== 'true'"):
                button.hover()
                page.mouse.down()
                self.settle()
                entry["press"] = button.evaluate("(el) => getComputedStyle(el).transform")
                # Release elsewhere, so the button's action does not run.
                page.mouse.move(1, 1)
                page.mouse.up()
                self.rest()
        self.records[key] = entry


def answer(route, body):
    route.fulfill(status=200, content_type="application/json", body=json.dumps(body))


def stub(page, pattern, body):
    page.route(pattern, lambda route: answer(route, body))


def access(**changes):
    """An /api/access answer (schema Access): payments on, restricted, nothing used yet."""
    free_check = dict(attempt="none", checks_used=0, rerun="unavailable", drafts_used=0, saved_drafts=0)
    free_check.update(changes.pop("free_check", {}))
    return dict(dict(payments=True, mode="restricted", plan=None, status=None, access_until=None, ended=None,
                     trial_eligible=True, pending_checkout=False, provider_error=False, saved_posts=True,
                     has_profile=True), free_check=free_check, **changes)


def billing(plan=None, subscription=None):
    plans = [dict(slug=slug, name=name, price=price, pitch="", features=["1"], available=True)
             for slug, name, price in (("starter", "Starter", 19), ("pro", "Pro", 39))]
    return dict(plan=plan, plans=plans, features=["Keywords or phrases"], invoices=[], configured=True,
                server="sandbox", error=None, next_payment=None, subscription=subscription,
                trial_eligible=plan is None, pending=False, provider_error=False)


def signed_out(run, base, mailer):
    page = run.page
    page.goto(base + "/login")
    heading(page, "Welcome back")
    expect(page.locator("html")).to_have_attribute("data-theme", run.theme)
    run.alone("login-main", "Sign in", page.get_by_role("button", name="Sign in", exact=True).element_handle(),
              main=True)
    page.goto(base + "/signup")
    heading(page, "Create your account")
    run.alone("signup-main", "Continue", page.get_by_role("button", name="Continue", exact=True).element_handle(),
              main=True)
    enrollment = start_signup(page, EMAIL)["enrollmentId"]
    verify_signup(page, mailer, EMAIL, enrollment)
    finish_signup(page, base, EMAIL, enrollment)


def onboarding(run, base):
    page = run.page
    analyze = page.get_by_role("button", name="Analyze my product")
    run.alone("onboarding-main", "Analyze my product", analyze.element_handle(), main=True)
    page.get_by_label("Product URL").fill("planner.example")
    analyze.click()
    heading(page, "Review your product")
    run.group("onboarding-footer", ".tray-foot", ["Back", "Next"], 40)
    page.get_by_label("What it does and who it's for").fill("A shared content calendar for agencies.")
    page.get_by_role("button", name="Back", exact=True).click()
    page.get_by_label("Product URL").fill("other.example")
    analyze.click()
    run.group("onboarding-replace", ".notice-actions", ["Draft again", "Keep my edits"], 32)
    page.get_by_role("button", name="Keep my edits").click()
    page.get_by_role("button", name="Next", exact=True).click()
    heading(page, "Choose competitors to track")
    # No competitors selected, so Brand Signals opens on its empty state.
    page.get_by_role("button", name="Save and start my feed").click()
    expect(page).to_have_url(base + "/feed")


def feed(run, context):
    page = run.page
    posts = page.locator("article.post")
    expect(posts).to_have_count(2, timeout=15000)
    run.group("post-actions", ".post-actions", ["Skip", "Reply"], 32)

    held = []
    page.route("**/api/discover/reply/draft", lambda route: held.append(route))
    post = posts.first
    post.get_by_role("button", name="Reply", exact=True).click()
    field = post.get_by_role("textbox")
    expect(field).to_be_focused()
    run.group("post-actions-one", ".post-actions", ["Skip"], 32)
    run.group("reply-no-draft", ".reply-actions", ["Cancel", "Draft with AI"], 32)
    post.get_by_role("button", name="Draft with AI").click()
    run.group("reply-drafting", ".reply-actions", ["Cancel", "Drafting…", "Stop"], 32)
    post.get_by_role("button", name="Stop").click()
    for route in held:
        route.abort()
    page.unroute("**/api/discover/reply/draft")

    field.fill("We built Planner for small teams; happy to help.")
    with_draft = ["Cancel", "Redraft with AI", "Copy & open post"]
    run.group("reply-with-draft", ".reply-actions", with_draft, 32)
    stub(page, "**/api/discover/reply/draft", {"text": "A suggested reply."})
    post.get_by_role("button", name="Redraft with AI").click()
    run.group("draft-replace", ".notice-actions", ["Replace my text", "Keep my text"], 32)
    post.get_by_role("button", name="Keep my text").click()
    page.unroute("**/api/discover/reply/draft")

    with context.expect_page() as opened:
        post.get_by_role("button", name="Copy & open post").click()
    opened.value.close()
    page.bring_to_front()
    run.group("copy-confirmation", ".copy-popup .toast", ["Replied"], 40)
    page.get_by_role("button", name="Dismiss copy confirmation").click()

    page.evaluate("() => { navigator.clipboard.writeText = () => Promise.reject(new Error('denied')); }")
    post.get_by_role("button", name="Copy & open post").click()
    run.group("copy-failed", ".notice-actions", ["Select the text", "Open the thread (new tab)", "Replied"], 32)
    page.evaluate("() => { delete navigator.clipboard.writeText; }")
    post.get_by_role("button", name="Cancel", exact=True).click()
    expect(post.get_by_role("textbox")).to_have_count(0)

    page.get_by_role("button", name="Feed preferences").click()
    run.group("feed-preferences", ".settings-actions", ["Reset", "Cancel", "Save changes"], 40)
    page.get_by_role("dialog").get_by_role("button", name="Cancel", exact=True).click()
    expect(page.get_by_role("dialog")).to_have_count(0)

    posts.nth(1).get_by_role("button", name="Skip").click()
    toast = page.locator(TOAST).filter(has=page.get_by_role("button", name="Undo"))
    expect(toast).to_be_visible()
    toast.hover()  # Holds the toast open past its six seconds.
    undo = toast.locator(".button:not(.icon-button)")
    expect(undo).to_have_count(1)
    expect(undo).to_have_text("Undo")
    run.settle()
    height = round(undo.bounding_box()["height"] * 2) / 2
    if height != 32:  # Stands alone, so it keeps its small size with either pointer.
        run.fail(f"feedback toast, {run.where}: 'Undo' {height}, expected 32")
    run.alone("feedback-toast", "Undo", undo.element_handle())


def restricted(run, base):
    """The paused feed and the free check, which the open-mode server cannot produce."""
    page = run.page
    items = page.request.get(base + "/api/discover").json()["items"]
    assert items, "no saved posts to show in the restricted states"

    def open_feed(answer, path="/feed"):
        page.unroute("**/api/access")
        stub(page, "**/api/access", answer)
        page.goto(base + path)

    open_feed(access())
    run.group("banner-see-plans", ".notice-actions", ["Run free check", "See plans"], 40)
    open_feed(access(ended=dict(plan="starter", kind="trial", date="2026-12-01T00:00:00+00:00"),
                     trial_eligible=False))
    run.group("banner-ended", ".notice-actions", ["Choose a plan", "Run free check"], 40)

    used = dict(attempt="done", checks_used=1, rerun="available", drafts_used=3)
    open_feed(access(free_check=used), "/feed?view=saved")
    run.lone("banner-used-check", ".notice-actions", "Start free trial")

    open_feed(access(saved_posts=False))
    run.group("free-check-start", ".notice-actions",
              ["Run free check", "Edit product first", "Skip and see plans"], 40)

    window = dict(start="2026-11-17T00:00:00+00:00", end="2026-12-17T00:00:00+00:00")
    result = dict(check_id=1, seq=1, finished="2026-12-17T00:00:00+00:00", window=window, sources=["Hacker News"],
                  terms=["content calendar"], items=items, qualifying=0, unscored=0, outcome="quiet", drafts_used=3)
    stub(page, "**/api/free-check", dict(
        attempt=dict(check_id=1, seq=1, state="done", started="2026-12-17T00:00:00+00:00", error=None),
        result=result))
    page.route("**/api/free-check/drafts", lambda route: answer(route, [])
               if route.request.method == "GET" else route.fulfill(status=204))
    open_feed(access(free_check=used))
    check_again = run.lone("free-check-again", ".free-check-rerun", "Check again")
    check_again.click()
    run.group("free-check-confirm", ".notice-actions", ["Run check", "Cancel"], 40)
    page.get_by_role("dialog").get_by_role("button", name="Cancel", exact=True).click()

    post = page.locator("article.post").first
    post.get_by_role("button", name=re.compile(r"^(Reply|Continue reply)$")).click()
    field = post.get_by_role("textbox")
    field.fill("We built Planner for small teams.")
    expect(post.get_by_text("You've used your 3 free AI drafts.")).to_be_visible()
    expect(post.get_by_role("button", name="Redraft with AI")).to_have_attribute("aria-disabled", "true")
    run.group("reply-draft-limit", ".reply-actions", ["Cancel", "Redraft with AI", "Copy & open post"], 32)
    for pattern in ("**/api/access", "**/api/free-check", "**/api/free-check/drafts"):
        page.unroute(pattern)


def pages(run, base):
    page = run.page
    page.goto(base + "/product")
    name = page.get_by_label("Name", exact=True)
    expect(name).to_have_value("Planner")
    run.lone("product-save", ".form-actions", "Save product")
    name.fill("Planner Pro")
    page.get_by_role("link", name="Feed", exact=True).first.click()
    run.group("product-unsaved", ".notice-actions", ["Keep editing", "Discard changes"], 32)
    page.get_by_role("button", name="Discard changes").click()
    expect(page).to_have_url(base + "/feed")

    # e2e.py has no fake for Brand Signals, which would search Hacker News over the network.
    stub(page, "**/api/discover/signals", dict(
        brand="Planner", competitors=[], window_days=30, state="ready", refreshing=False,
        checked="2026-12-17T00:00:00+00:00",
        products=[dict(name="Planner", own=True, count=0, capped=False, share=0,
                       moods=dict(positive=0, neutral=0, negative=0))],
        all_competitors=dict(count=0, capped=False, moods=dict(positive=0, neutral=0, negative=0)),
        posts=[]))
    page.goto(base + "/signals")
    add = run.lone("signals-empty", ".ui-est__action", "Add competitors")
    add.click()
    run.group("competitors-dialog", ".settings-actions", ["Cancel", "Save changes"], 40)
    page.get_by_role("dialog").get_by_role("button", name="Cancel", exact=True).click()

    page.goto(base + "/settings")
    run.lone("settings-sign-out", ".form-actions", "Sign out")

    stub(page, "**/api/access", access())
    stub(page, "**/api/billing", billing())
    page.goto(base + "/billing")
    run.group("billing-no-plan", ".billing-actions", ["Run free check", "Choose a plan"], 40)

    page.unroute("**/api/access")
    page.unroute("**/api/billing")
    stub(page, "**/api/access", access(mode="active", plan="starter", status="active", trial_eligible=False))
    stub(page, "**/api/billing", billing("starter", dict(
        id="sub_1", status="active", plan="starter", trial_end=None,
        current_period_end="2027-01-23T00:00:00+00:00", cancel_at_period_end=False, amount=1900, currency="usd")))
    page.goto(base + "/billing/plans")
    run.group("plan-table", PLAN, ["Current plan", "Choose Pro"], 44)


def check(browser, name, theme, failures, records, shots):
    print(f"- {name} {theme}")
    with tempfile.TemporaryDirectory() as tmp:
        clock = Clock()
        mailer = FakeMailer(clock=clock)
        model_state = {"fail_next_complete": False, "search_mode": "found"}
        with serve(str(Path(tmp) / "groups.sqlite3"), mailer, model_state, clock) as (base, _, _):
            size = dict(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True) \
                if name == "touch" else dict(viewport={"width": 1440, "height": 900})
            context = browser.new_context(color_scheme=theme, reduced_motion="reduce", **size)
            try:
                context.grant_permissions(["clipboard-read", "clipboard-write"], origin=base)
                context.route("https://news.ycombinator.com/**", lambda route: route.fulfill(
                    status=200, content_type="text/html", body="<title>thread</title>"))
                page = context.new_page()
                run = Run(page, name, theme, failures, records, shots)
                steps = [
                    ("sign in and sign up", lambda: signed_out(run, base, mailer)),
                    ("onboarding", lambda: onboarding(run, base)),
                    ("feed", lambda: feed(run, context)),
                    ("paused feed and free check", lambda: restricted(run, base)),
                    ("product, signals, settings and billing", lambda: pages(run, base)),
                ]
                for step, action in steps:
                    try:
                        action()
                    except Exception as e:
                        failures.append(f"{step} ({run.where}) at {page.url}: {e!r}")
                        print("  FAIL", step, traceback.format_exc()[-3000:])
                        break
            finally:
                context.close()


def differences(base, head):
    """Every recorded value that changed, apart from the height of grouped buttons."""
    def walk(key, field, old, new, grouped):
        if isinstance(old, dict) and isinstance(new, dict):
            for name in sorted(old.keys() | new.keys()):
                if not (grouped and name == "height"):
                    yield from walk(key, f"{field}.{name}" if field else name, old.get(name), new.get(name), grouped)
        elif old != new:
            yield f"{key}: {field} was {old!r}, is {new!r}"

    for key in sorted(base.keys() | head.keys()):
        if key not in base or key not in head:
            yield f"{key}: recorded only on the {'head' if key in head else 'base'}"
        else:
            yield from walk(key, "", base[key], head[key], head[key]["grouped"])


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record", type=Path, metavar="FILE")
    mode.add_argument("--compare", type=Path, metavar="FILE")
    parser.add_argument("--shots", type=Path, metavar="DIR")
    options = parser.parse_args()
    if not (ROOT / "dist" / "index.html").exists():
        sys.exit("Build the app first: npm run build")

    failures, records = [], {}
    with sync_playwright() as p:
        browser = launch(p)
        try:
            for name, theme in RUNS:
                check(browser, name, theme, failures, records, options.shots)
        finally:
            browser.close()

    if options.record:
        options.record.write_text(json.dumps(records, indent=1, sort_keys=True), encoding="utf-8")
        print(f"Recorded {len(records)} buttons in {options.record}")
    if options.compare:
        changed = list(differences(json.loads(options.compare.read_text(encoding="utf-8")), records))
        print(f"Compared {len(records)} buttons: {len(changed)} differences")
        for message in changed:
            print("  FAIL", message)
        failures += changed
    if failures:
        print(f"\n{len(failures)} failed")
        for message in failures:
            print(" -", message)
        sys.exit(1)
    print("\nAll checks passed")


if __name__ == "__main__":
    main()
