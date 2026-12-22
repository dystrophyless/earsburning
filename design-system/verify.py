"""Browser check for the earsburning design system (#56).

Run `npm run build` first, then `python verify.py` from design-system/.
Needs Python 3.11+, Playwright for Python and an installed Google Chrome.
It serves dist/ on a random local port and never contacts the network.
"""

import functools
import http.server
import re
import sys
import threading
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
AXE = (ROOT / "node_modules" / "axe-core" / "axe.min.js").read_text(encoding="utf-8")
WIDTHS = (320, 390, 768, 899, 900, 1199, 1200, 1440)
THEMES = ("light", "dark")
AXE_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]

failures: list[str] = []
counted = [0]


def check(ok, message):
    counted[0] += 1
    if not ok:
        failures.append(message)
        print("  FAIL", message)


def serve():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    handler = functools.partial(Quiet, directory=str(DIST))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}/"


# Classic registry controls keep their own heights (#340), down to the WCAG 2.2
# target minimum of 24 px. verify_affect.py measures the exact heights.
CLASSIC_CONTROLS = (
    ".ui-tf__input, .ui-tf__action, .ui-sel__trigger, .ui-sel__option, "
    ".ui-seg__opt, .ui-tgl__item, .ui-dm__item, .ui-pm__item"
)

TARGETS_JS = """
classic => {
  // Inputs and focusable badges count on phones, where they are tapped.
  const phone = innerWidth <= 680;
  const sel = 'a[href], button, select, textarea, [role="tab"], [role="switch"]' + (phone ? ', input:not([type="hidden"]), .match[tabindex="0"]' : '');
  const small = [];
  for (const el of document.querySelectorAll(sel)) {
    const r = el.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) continue;                 // visually hidden
    if (el.closest('[hidden], dialog:not([open])')) continue;
    if (r.bottom < 0 || r.right < 0) continue;                 // parked skip link
    const b = getComputedStyle(el, '::before');
    const hit = b.content !== 'none' && b.position === 'absolute';
    const w = Math.max(r.width, hit ? parseFloat(b.width) || 0 : 0);
    const h = Math.max(r.height, hit ? parseFloat(b.height) || 0 : 0);
    const min = el.matches(classic) ? 23.5 : 43.5;
    if (w < min || h < min) small.push(`${el.tagName.toLowerCase()} "${(el.textContent || el.getAttribute('aria-label') || '').trim().slice(0, 30)}" ${Math.round(w)}x${Math.round(h)}`);
  }
  return small;
}
"""


def page_checks(page, label, targets=True):
    page.evaluate("document.fonts.ready")
    # A message that is still fading in has no final colour to measure.
    page.evaluate("""() => Promise.allSettled(document.getAnimations()
        .filter(a => Number.isFinite(a.effect.getComputedTiming().endTime) && (a.pending || a.playState === 'running'))
        .map(a => a.finished))""")
    overflow = page.evaluate("document.scrollingElement.scrollWidth - innerWidth")
    check(overflow <= 0, f"{label}: horizontal overflow {overflow}px")
    page.add_script_tag(content=AXE)
    result = page.evaluate(
        # Content scrolling under the sticky top bar or bottom tabs is not a target-size failure.
        """tags => axe.run(document, { runOnly: { type: 'tag', values: tags } }).then(r => r.violations
          .map(v => ({ ...v, nodes: v.id !== 'target-size' ? v.nodes : v.nodes.filter(n => {
            const by = n.any.flatMap(a => a.relatedNodes.map(x => document.querySelector(x.target.join(' '))));
            return !(by.length && by.every(e => e && e.closest('.shell-bottom, .shell-top')));
          }) }))
          .filter(v => v.nodes.length)
          .map(v => `${v.id}: ${v.nodes.slice(0, 3).map(n => n.target.join(' ')).join(' | ')}`))""",
        AXE_TAGS,
    )
    check(not result, f"{label}: axe {result}")
    if targets:
        small = page.evaluate(TARGETS_JS, CLASSIC_CONTROLS)
        check(not small, f"{label}: undersized targets {small[:4]}")


def new_page(browser, width, theme="light", height=900, reduced="no-preference"):
    mobile = width < 600
    ctx = browser.new_context(
        viewport={"width": width, "height": height},
        color_scheme=theme,
        reduced_motion=reduced,
        is_mobile=mobile,
        has_touch=mobile,
    )
    page = ctx.new_page()
    page.set_default_timeout(5000)
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("request", lambda r: errors.append("network " + r.url) if not r.url.startswith(("http://127.0.0.1", "data:", "blob:")) else None)
    return ctx, page, errors


def app(base, query):
    return f"{base}#/app/discover?{query}"


def sweep(browser, base):
    print("Sweep: widths x themes x states")
    for theme in THEMES:
        for width in WIDTHS:
            ctx, page, errors = new_page(browser, width, theme)
            for name, query in (
                ("feed", "product=product-a&view=new"),
                ("c1 open consent", "product=product-a&view=new&open=c1&seed=consent&ns=s1"),
                ("c3 open", "product=product-a&view=new&open=c3&ns=s2"),
                ("partial", "product=product-a&view=new&queue=partial"),
                ("done", "product=product-a&view=done"),
            ):
                page.goto(app(base, query))
                page.wait_for_selector(".feed")
                label = f"{theme} {width} {name}"
                if name == "partial":
                    page.locator('article[data-id="c4"]').get_by_role("button", name="Show the whole post").click()
                page_checks(page, label)
                check(page.locator(".shell-side").is_visible() == (width >= 900), f"{label}: sidebar from 900 px")
                check(page.locator('.shell [aria-current="page"]:visible').first.inner_text().strip().startswith("Feed"), f"{label}: Feed is the current destination")
                check(page.locator(".post-why:not([hidden]) ~ .post-why:not([hidden])").count() == 0, f"{label}: one details panel per post")
                over = page.evaluate("Math.max(0, ...[...document.querySelectorAll('.post')].map(p => p.scrollWidth - p.clientWidth))")
                check(over <= 0, f"{label}: a post overflows by {over}px")
            text = page.evaluate("document.body.innerText")
            check(not re.search(r"Post reply|Posting as|Posted as", text), f"{theme} {width}: promises posting")
            check(not errors, f"{theme} {width}: console {errors[:3]}")
            ctx.close()


def empty_states(browser, base):
    print("Feed states")
    expected = {
        "loading": "Checking your sources",
        "caught-up": "You're caught up.",
        "setup": "Tell us what your product supports",
        "no-source": "No source is available yet.",
        "no-matches": "No suitable posts found",
        "outage": "We couldn't complete the latest check.",
        "partial": "1 source couldn't be checked.",
    }
    for theme in THEMES:
        for width in (390, 1440):
            ctx, page, errors = new_page(browser, width, theme)
            for state, text in expected.items():
                page.goto(app(base, f"product=product-a&view=new&queue={state}"))
                page.wait_for_selector(".feed")
                check(page.get_by_text(text).first.is_visible(), f"{theme} {width} {state}: '{text}' visible")
                page_checks(page, f"{theme} {width} feed {state}")
            page.goto(app(base, "product=product-c&view=new"))
            check(page.get_by_text("Tell us what your product supports").first.is_visible(), "product without setup shows setup")
            check(not errors, f"{theme} {width} states: console {errors[:3]}")
            ctx.close()


def catalog(browser, base):
    print("Catalog pages")
    for theme in THEMES:
        for width in (390, 1440):
            ctx, page, errors = new_page(browser, width, theme)
            for name in ("foundations", "components", "discover-parts", "screens", "app-parts", "app-screens"):
                page.goto(f"{base}#/{name}?theme={theme}")
                page.wait_for_selector(".catalog-main h1")
                page_checks(page, f"catalog {theme} {width} {name}")
            check(not errors, f"catalog {theme} {width}: console {errors[:3]}")
            ctx.close()


ACCOUNT_SCREENS = ("sign-in", "sign-up", "code", "sign-up-password", "sign-up-direct", "product", "product-no-facts", "settings")


def account_screens(browser, base):
    print("Application frame and account screens")
    for theme in THEMES:
        for width in WIDTHS:
            ctx, page, errors = new_page(browser, width, theme)
            for screen in ACCOUNT_SCREENS:
                for state in ("idle", "error"):
                    page.goto(f"{base}#/app/account?screen={screen}&state={state}&theme={theme}")
                    page.wait_for_selector("h1")
                    label = f"{theme} {width} {screen} {state}"
                    page_checks(page, label)
                    check(page.locator("h1").count() == 1, f"{label}: one h1")
                    if screen in ("product", "settings"):
                        side = page.locator(".shell-side").is_visible()
                        bottom = page.locator(".shell-bottom").is_visible()
                        check(side == (width >= 900) and bottom == (width < 900), f"{label}: sidebar from 900 px, bottom bar below")
                        current = page.locator('[aria-current="page"]:visible')
                        check(current.count() == 1, f"{label}: one current destination")
            check(not errors, f"{theme} {width} account: console {errors[:3]}")
            ctx.close()
    # Behaviour: errors focus the first invalid field; Show reveals the password; code keeps digits.
    ctx, page, errors = new_page(browser, 390)
    page.goto(f"{base}#/app/account?screen=sign-up")
    page.get_by_role("button", name="Continue").click()
    check(page.evaluate("document.activeElement.type") == "email", "sign-up: empty submit focuses Email")
    check(page.get_by_text("Enter a valid email address.").is_visible(), "sign-up: email error shown")
    check(page.locator(".auth-card input").count() == 1, "sign-up: Email is the only input")
    page.goto(f"{base}#/app/account?screen=sign-up-direct")
    page.get_by_label("Email", exact=True).fill("founder@example.com")
    page.get_by_label("Password", exact=True).fill("short")
    page.get_by_role("button", name="Create account").click()
    check(page.get_by_text("Use at least 8 characters.").first.is_visible(), "direct sign-up: password rule shown")
    page.get_by_role("button", name="Show password").click()
    check(page.get_by_label("Password", exact=True).get_attribute("type") == "text", "Show reveals the password")
    page.goto(f"{base}#/app/account?screen=sign-up-password")
    password = page.get_by_label("Password", exact=True)
    confirm = page.get_by_label("Confirm password", exact=True)
    password.fill("long enough")
    confirm.fill("not the same")
    page.get_by_role("button", name="Create account").click()
    check(page.get_by_text("Passwords don't match.").is_visible() and confirm.get_attribute("aria-invalid") == "true", "final sign-up: mismatch is linked to Confirm password")
    reveal = page.get_by_role("button", name="Show password")
    reveal.first.click()
    check(password.get_attribute("type") == "text" and confirm.get_attribute("type") == "password" and password.input_value() == "long enough", "final sign-up: each eye reveals only its own input")
    page.goto(f"{base}#/app/account?screen=code")
    page.get_by_label("Email code, 6 digits").fill("12 34-5")
    check(page.get_by_label("Email code, 6 digits").input_value() == "12345", "code field keeps only digits")
    page.goto(f"{base}#/app/account?screen=product")
    add = page.get_by_role("button", name="Add phrase")
    add.click()
    check(page.evaluate("document.activeElement.dataset.key") == "phrase-3", "Add phrase focuses the new field")
    page.locator('[data-key="name"]').focus()
    add.click()
    check(page.evaluate("document.activeElement.dataset.key") == "phrase-3" and page.locator('[data-key^="phrase-"]').count() == 4, "Add phrase reuses an empty row")
    for i in range(3, 10):
        if i > 3:
            add.click()
        page.keyboard.type(f"phrase {i}")
    check(add.get_attribute("aria-disabled") == "true", "Add phrase stops at 10")
    check(page.get_by_text("10 of 10").is_visible(), "phrase count counts filled phrases")
    # Product switcher: another product loads its own data; unsaved edits ask first.
    switcher = page.locator(".product-switch .menu-trigger:visible").first
    switcher.click()
    page.get_by_role("menuitemradio", name=re.compile("support inbox", re.I)).click()
    check(page.get_by_role("button", name="Keep editing").is_visible(), "switching with unsaved changes asks first")
    keep = page.get_by_role("button", name="Keep editing")
    check(keep.evaluate("e => e === document.activeElement") and keep.evaluate("e => { const r = e.getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; }"), "the unsaved-changes prompt is focused and in view")
    page.get_by_role("button", name="Discard changes").click()
    check("support" in page.locator('[data-key="name"]').input_value().lower(), "the form shows the chosen product")
    switcher.click()
    page.get_by_role("menuitem", name="Add product").click()
    check(page.locator('[data-key="name"]').input_value() == "", "Add product opens a blank form")
    page.locator('[data-key="name"]').fill("New A")
    page.locator('[data-key="phrase-0"]').fill("new phrase")
    page.get_by_role("button", name="Save product").click()
    page.locator('[data-key="name"]').fill("New B")
    page.wait_for_timeout(1000)
    check(page.locator('[data-key="name"]').input_value() == "New B" and page.get_by_text("Unsaved changes").is_visible(), "edits made while a new product saves are kept")
    # Leaving Discover keeps the chosen product.
    page.goto(f"{base}#/app/discover?product=product-b&view=new")
    page.reload()
    page.locator('a[href*="screen=product"]:visible').first.click()
    check("support" in page.locator('[data-key="name"]').input_value().lower(), "Product opened from Discover shows the chosen product")
    page.set_viewport_size({"width": 1280, "height": 800})
    gap = page.evaluate("getComputedStyle(document.querySelector('.shell-nav')).rowGap")
    check(gap == "8px", f"sidebar items are 8 px apart ({gap})")
    # Tabbing through the form never leaves a field under the Save bar.
    page.set_viewport_size({"width": 320, "height": 640})
    page.goto(f"{base}#/app/account?screen=product&state=error&product=product-a")
    page.reload()
    page.get_by_role("button", name="Save product").click()
    page.wait_for_timeout(900)
    page.locator('[data-key="name"]').focus()
    hidden = []
    for _ in range(30):
        page.keyboard.press("Tab")
        page.wait_for_timeout(30)
        covered = page.evaluate("""() => { const el = document.activeElement; if (el.closest('.form-actions-sticky, .shell-bottom, .shell-top') || !el.closest('.product-form')) return null;
          const r = el.getBoundingClientRect(); const bar = document.querySelector('.form-actions-sticky').getBoundingClientRect();
          return r.bottom > bar.top + 1 ? el.dataset.key || el.tagName : null; }""")
        if covered:
            hidden.append(covered)
    check(not hidden, f"focused fields stay clear of the Save bar ({hidden[:3]})")
    # Sidebar: logo, product switcher and profile menu work from the keyboard.
    page.set_viewport_size({"width": 1280, "height": 800})
    page.goto(f"{base}#/app/account?screen=settings&product=product-a")
    page.reload()
    side = page.locator(".shell-side")
    check(side.locator(".logo").is_visible(), "sidebar shows the logo")
    switch = side.locator(".product-switch .menu-trigger")
    switch.focus()
    page.keyboard.press("ArrowDown")
    check(page.locator('[role="menuitemradio"][aria-checked="true"]').first.evaluate("e => e === document.activeElement"), "switcher opens on the current product")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    check("Your support inbox" in switch.inner_text(), "choosing a product switches it")
    check(switch.evaluate("e => e === document.activeElement"), "focus returns to the switcher")
    more = side.locator(".shell-profile .menu-trigger")
    check(side.locator(".profile-name").inner_text().startswith("Alex Founder"), "profile shows the name")
    more.click()
    check(page.get_by_role("menuitem", name="Sign out").is_visible(), "profile menu offers Sign out")
    page.keyboard.press("Escape")
    check(more.evaluate("e => e === document.activeElement") and page.locator('[role="menu"]').count() == 0, "Escape closes the menu and returns focus")
    page.goto(f"{base}#/app/account?screen=product-no-facts")
    check(page.get_by_text("Facts can't be saved yet.").is_visible() and page.get_by_role("button", name="Add fact").count() == 0, "factsSlot replaces the facts editor")
    check(not errors, f"account behaviour: console {errors[:3]}")
    ctx.close()


def post(page, pid):
    return page.locator(f'article[data-id="{pid}"]')


def comment_flow(browser, base, width):
    print(f"Reply flow at {width}px")
    ctx, page, errors = new_page(browser, width, height=800)
    ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=base.rstrip("/"))
    page.goto(app(base, f"product=product-a&view=new&ns=flow{width}"))
    c2 = post(page, "c2")
    c2.scroll_into_view_if_needed()
    c2.get_by_role("button", name="Reply", exact=True).click()
    page.wait_for_timeout(400)
    box = c2.get_by_role("textbox", name="Reply to")
    check(box.evaluate("e => e === document.activeElement"), "Reply moves focus into the field")
    check(c2.evaluate("a => a.querySelector('.post-foot').compareDocumentPosition(a.querySelector('.post-editor')) & 4"), "editor opens under the post")
    check(page.locator(".post-editor").count() == 1, "only one editor is open")
    box.type("Our flat price covers every channel.")
    box.press("Enter")
    check(box.input_value().endswith("\n"), "Enter inserts a new line and sends nothing")
    page.wait_for_timeout(800)
    check("Saved " in c2.locator(".reply-note").inner_text(), "draft saved status")

    # Closing keeps the draft and the feed position, and returns focus to the button.
    foot = c2.locator(".post-foot")
    before = foot.evaluate("f => f.getBoundingClientRect().top")
    box.evaluate("e => e.focus({ preventScroll: true })")
    page.keyboard.press("Escape")
    page.wait_for_timeout(200)
    check(page.locator(".post-editor").count() == 0, "Escape collapses the editor")
    focused = page.evaluate("document.activeElement.textContent")
    check(focused == "Continue reply", f"focus returns to Continue reply, got '{focused}'")
    after = foot.evaluate("f => f.getBoundingClientRect().top")
    check(abs(after - min(max(before, 96), 800 - 96)) <= 4, f"feed position kept ({before} -> {after})")
    check("Draft saved" in c2.inner_text(), "collapsed post shows the saved draft")

    # Suggest after typing asks before replacing.
    c2.get_by_role("button", name="Continue reply").click()
    check(c2.get_by_role("textbox", name="Reply to").input_value().startswith("Our flat price"), "draft kept after collapsing")
    c2.get_by_role("button", name="Redraft with AI").click()
    c2.get_by_text("A draft is ready.").wait_for()
    c2.get_by_role("button", name="Keep my text").click()
    check(c2.get_by_role("textbox", name="Reply to").input_value().startswith("Our flat price"), "keep my text")

    # A late suggestion lands only in its own post.
    # On a phone the reply is a full-screen sheet, so close one before opening another.
    c2.get_by_role("button", name="Cancel", exact=True).click()
    c1 = post(page, "c1")
    c1.get_by_role("button", name="Reply", exact=True).click()
    c1.get_by_role("button", name="Draft with AI", exact=True).click()
    c1.get_by_role("button", name="Cancel", exact=True).click()
    c2.get_by_role("button", name="Continue reply").click()
    page.wait_for_timeout(1800)
    check(c2.get_by_role("textbox", name="Reply to").input_value().startswith("Our flat price"), "late suggestion stays out of another post")
    c2.get_by_role("button", name="Cancel", exact=True).click()
    c1.get_by_role("button", name=re.compile("^(Continue reply|Reply)$")).click()
    check("scheduler" in c1.get_by_role("textbox", name="Reply to").input_value(), "late suggestion lands in its own post")

    # A blocked clipboard never shows Copied; the notice offers copying by hand.
    page.evaluate("window.open = (u) => { window.__opened = u; return null; }")
    page.evaluate("() => { window.__write = navigator.clipboard.writeText.bind(navigator.clipboard); navigator.clipboard.writeText = () => Promise.reject(new Error('blocked')); }")
    c1.get_by_role("button", name="Copy & open post").click()
    c1.get_by_text("Couldn't copy.").wait_for()
    check(c1.get_by_text("Copied.").count() == 0, "blocked copy shows no Copied")
    check(page.evaluate("window.__opened") is None, "blocked copy opens nothing by itself")
    check(c1.get_by_role("link", name="Open the thread (new tab)").count() == 1, "blocked copy offers the thread link")
    c1.get_by_role("button", name="Select the text").click()
    check(page.evaluate("(() => { const e = document.activeElement; return e.tagName === 'TEXTAREA' && e.selectionEnd - e.selectionStart === e.value.length && e.value.length > 0; })()"), "Select the text selects the whole comment")
    page.evaluate("() => { navigator.clipboard.writeText = window.__write; }")
    c1.get_by_role("textbox", name="Reply to").press("End")
    c1.get_by_role("textbox", name="Reply to").type(" ")
    check(c1.get_by_text("Couldn't copy.").count() == 0, "editing clears the copy notice")

    # Copy and open: copies the text and opens the thread; nothing is posted.
    c1.get_by_role("button", name="Copy & open post").click()
    c1.get_by_text("Copied.").wait_for()
    check(page.evaluate("window.__opened").endswith("example1"), "Copy and open opens the thread")
    clip = page.evaluate("navigator.clipboard.readText()")
    check("scheduler" in clip, "Copy and open copies the draft")
    try:
        expect(page.get_by_test_id("live")).to_contain_text("Copied", timeout=2000)
        announced = True
    except AssertionError:
        announced = False
    check(announced, "copy is announced")
    c1.get_by_role("textbox", name="Reply to").type("!")
    check(c1.get_by_text("Copied.").count() == 0, "editing after copying drops the old confirmation")
    c1.get_by_role("button", name="Copy & open post").click()
    c1.get_by_text("Copied.").wait_for()
    c1.get_by_role("button", name="Replied", exact=True).click()
    page.get_by_text("Marked as replied.").wait_for()
    check(post(page, "c1").count() == 0, "replied post leaves New")
    page.get_by_role("button", name="Undo").click()
    page.wait_for_timeout(200)
    check(post(page, "c1").count() == 1, "undo brings it back")
    check(page.evaluate("document.activeElement.closest('article')?.dataset.id") == "c1", "undo focuses the restored post")

    # Skip moves posts with undo and keep keyboard users in the feed.
    post(page, "c4").get_by_role("button", name="Skip").click()
    check(post(page, "c4").count() == 0, "skip removes the post from New")
    page.get_by_role("button", name="Undo").click()
    page.wait_for_timeout(200)
    check(post(page, "c4").count() == 1, "skip undo")
    check(page.evaluate("document.activeElement.closest('article')?.dataset.id") == "c4", "skip undo focuses the restored post")
    closed = post(page, "c5")
    check(closed.count() == 0 or (closed.get_by_role("button", name="Replies closed").is_disabled() and closed.get_by_role("button", name="Reply", exact=True).count() == 0), "closed thread offers no Reply")

    page.reload()
    page.wait_for_selector(".feed")
    post(page, "c2").get_by_role("button", name="Continue reply").click()
    check(post(page, "c2").get_by_role("textbox", name="Reply to").input_value().startswith("Our flat price"), "draft survives reload")
    check(not errors, f"flow {width}: console {errors[:3]}")
    ctx.close()


def keyboard_and_mobile(browser, base):
    print("Keyboard and phone")
    ctx, page, errors = new_page(browser, 1440)
    page.goto(app(base, "product=product-a&view=new&ns=kb"))
    page.keyboard.press("Tab")
    check(page.evaluate("document.activeElement.className") == "skip", "first Tab reaches the skip link")
    page.keyboard.press("Enter")
    check(page.evaluate("document.activeElement.tagName") == "MAIN" and page.evaluate("!!document.activeElement.querySelector('#feed')"), "skip link moves focus to the main area with the feed")
    # Match badge: share of confirmed requirements, Weak when one does not fit, main reason on focus.
    page.evaluate("""localStorage.setItem('discover-preferences:kb:product-a', JSON.stringify({ minimum: 0, sources: ['Reddit', 'Hacker News', 'Threads', 'Bluesky', 'X'] }))""")
    page.reload()
    page.wait_for_selector(".feed")
    badge = post(page, "c3").locator(".post-head .match")
    check(badge.inner_text().strip() == "49% match" and "match-weak" in badge.get_attribute("class"), f"a misfit caps the badge at Weak ({badge.inner_text()!r})")
    badge.scroll_into_view_if_needed()
    page.wait_for_timeout(150)
    badge.focus()
    tip = badge.locator('[role="tooltip"]')
    tip.wait_for(state="visible")
    check(tip.is_visible() and tip.inner_text().startswith("Weak match. Asks for an Instagram DM inbox"), f"the tooltip gives the main reason ({tip.inner_text()!r})")
    unchecked = post(page, "c7").locator(".post-head .match")
    check(unchecked.inner_text().strip() == "Not checked yet", "a post without a fit check says so")
    sheet = page.evaluate("[...document.styleSheets].flatMap(s => [...s.cssRules]).map(r => r.cssText).join('\\n')")
    check(".link:visited" in sheet and "--link-visited" in sheet, "visited links are styled")
    check("::selection" in sheet, "text selection is styled")
    ctx.close()

    # Software keyboard: the field and Copy and open stay reachable.
    ctx, page, errors = new_page(browser, 390, height=844)
    page.goto(app(base, "product=product-a&view=new&ns=kbd"))
    post(page, "c1").get_by_role("button", name="Reply", exact=True).click()
    box = post(page, "c1").get_by_role("textbox", name="Reply to")
    box.type("Hi")
    page.set_viewport_size({"width": 390, "height": 360})
    page.wait_for_timeout(400)
    top = box.evaluate("e => e.getBoundingClientRect().top")
    check(0 <= top < 360, f"field visible with a reduced viewport (top {top})")
    btn = post(page, "c1").get_by_role("button", name="Copy & open post")
    bottom = btn.evaluate("b => b.getBoundingClientRect().bottom")
    check(56 <= top and bottom <= 360, f"field and Copy and open both in view after shrinking ({top}..{bottom})")
    # Opening with the keyboard already up shows the field and the main action together.
    box.evaluate("e => e.blur()")
    post(page, "c1").get_by_role("button", name="Cancel", exact=True).click()
    page.evaluate("window.scrollTo(0, 0)")
    post(page, "c4").get_by_role("button", name="Reply", exact=True).click()
    page.wait_for_timeout(700)
    t4 = post(page, "c4").get_by_role("textbox", name="Reply to").evaluate("e => e.getBoundingClientRect().top")
    b4 = post(page, "c4").locator(".reply-actions .button-primary").evaluate("b => b.getBoundingClientRect().bottom")
    check(56 <= t4 and b4 <= 360, f"opening at 390x360 shows the field and the main action ({t4}..{b4})")
    btn = post(page, "c4").locator(".reply-actions .button-primary")
    hit = btn.evaluate("b => { const r = b.getBoundingClientRect(); const e = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2); return b.contains(e); }")
    check(hit, "Copy and open is not covered when the viewport shrinks")
    # The phone sheet is modal: Tab never leaves it.
    post(page, "c4").get_by_role("textbox", name="Reply to").focus()
    outside = []
    for _ in range(12):
        page.keyboard.press("Tab")
        if not page.evaluate("!!document.activeElement.closest('.post-editor, .copy-popup')"):
            outside.append(page.evaluate("document.activeElement.outerHTML.slice(0, 80)"))
    check(not outside, f"phone sheet keeps Tab inside ({outside[:2]})")
    # After copying, Replied is in the Tab loop.
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    post(page, "c4").get_by_role("textbox", name="Reply to").fill("Thanks, try our scheduler.")
    with page.context.expect_page() as opened:
        post(page, "c4").get_by_role("button", name="Copy & open post").click()
    opened.value.close()
    reached = False
    for _ in range(12):
        page.keyboard.press("Tab")
        if page.evaluate("document.activeElement.textContent.trim()") == "Replied":
            reached = True
            break
    check(reached, "Replied is reachable with Tab in the phone sheet")
    check(not errors, f"phone: console {errors[:3]}")
    ctx.close()
    # Keep my text returns focus to the field.
    ctx, page, errors = new_page(browser, 1280)
    page.goto(app(base, "product=product-a&view=new&open=c1&seed=consent&ns=keep"))
    post(page, "c1").get_by_role("button", name="Keep my text").click()
    check(page.evaluate("document.activeElement.tagName") == "TEXTAREA", "Keep my text returns focus to the field")
    ctx.close()


def reduced_motion(browser, base):
    print("Reduced motion")
    ctx, page, errors = new_page(browser, 1440, reduced="reduce")
    page.goto(app(base, "product=product-a&view=new&queue=loading"))
    page.wait_for_selector(".skeleton")
    names = page.evaluate("[...document.querySelectorAll('.skeleton, .spinner')].map(e => getComputedStyle(e).animationName)")
    check(names and all(n == "none" for n in names), f"no animation under reduced motion {set(names)}")
    page.goto(app(base, "product=product-a&view=new&ns=rm"))
    t = post(page, "c1").get_by_role("button", name="Reply", exact=True).evaluate("b => getComputedStyle(b).transitionDuration")
    check(t in ("0s", "0s, 0s"), f"no transitions under reduced motion ({t})")
    ctx.close()


def main():
    if not (DIST / "index.html").exists():
        sys.exit("Run `npm run build` first.")
    server, base = serve()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        only = set(sys.argv[1:])  # e.g. `python verify.py account_screens`
        for step in (sweep, empty_states, catalog, account_screens, keyboard_and_mobile, reduced_motion):
            if not only or step.__name__ in only:
                step(browser, base)
        if not only or "comment_flow" in only:
            for width in (390, 1440):
                comment_flow(browser, base, width)
        browser.close()
    server.shutdown()
    if failures:
        print(f"\n{len(failures)} of {counted[0]} check(s) failed")
        sys.exit(1)
    print(f"\nAll {counted[0]} browser checks passed")


if __name__ == "__main__":
    main()
