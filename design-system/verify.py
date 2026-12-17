"""Browser check for the EarsBurning design system (#56).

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

from playwright.sync_api import sync_playwright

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


TARGETS_JS = """
() => {
  const sel = 'a[href], button, select, textarea, [role="tab"], [role="switch"]';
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
    if (w < 43.5 || h < 43.5) small.push(`${el.tagName.toLowerCase()} "${(el.textContent || el.getAttribute('aria-label') || '').trim().slice(0, 30)}" ${Math.round(w)}x${Math.round(h)}`);
  }
  return small;
}
"""


def page_checks(page, label, targets=True):
    page.evaluate("document.fonts.ready")
    overflow = page.evaluate("document.scrollingElement.scrollWidth - innerWidth")
    check(overflow <= 0, f"{label}: horizontal overflow {overflow}px")
    page.add_script_tag(content=AXE)
    result = page.evaluate(
        "tags => axe.run(document, { runOnly: { type: 'tag', values: tags } }).then(r => r.violations.map(v => `${v.id}: ${v.nodes.slice(0, 3).map(n => n.target.join(' ')).join(' | ')}`))",
        AXE_TAGS,
    )
    check(not result, f"{label}: axe {result}")
    if targets:
        small = page.evaluate(TARGETS_JS)
        check(not small, f"{label}: targets under 44px {small[:4]}")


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
            wide, split = width >= 1200, width >= 900
            for name, query in (
                ("list", "product=product-a&tab=review"),
                ("c1", "product=product-a&tab=review&c=c1&seed=consent"),
                ("c3", "product=product-a&tab=review&c=c3"),
                ("c4 multilingual", "product=product-a&tab=review&c=c4&queue=partial"),
                ("unknown", "product=product-a&tab=review&c=c1&seed=unknown&ns=u"),
            ):
                page.goto(app(base, query))
                page.wait_for_selector(".inset")
                label = f"{theme} {width} {name}"
                page_checks(page, label)
                check(page.locator(".sidebar").count() == (1 if wide else 0), f"{label}: sidebar visibility")
                check(page.locator(".compact-header").count() == (0 if wide else 1), f"{label}: compact header")
                if name != "list":
                    check(page.locator(".queue").count() == (1 if split else 0), f"{label}: list pane")
                    post_overflow = page.evaluate("(() => { const p = document.querySelector('.post-text'); return p ? p.scrollWidth - p.clientWidth : 0 })()")
                    check(post_overflow <= 0, f"{label}: post text overflows")
            check(not errors, f"{theme} {width}: console {errors[:3]}")
            ctx.close()


def empty_states(browser, base):
    print("Queue states")
    for theme in THEMES:
        for width in (390, 1440):
            ctx, page, errors = new_page(browser, width, theme)
            expected = {
                "loading": "Checking your sources",
                "caught-up": "You're caught up.",
                "setup": "Tell us what your product supports",
                "no-source": "Discovery isn't available",
                "no-matches": "No suitable requests found",
                "outage": "We couldn't complete the latest check.",
                "partial": "1 source couldn't be checked.",
            }
            for state, text in expected.items():
                page.goto(app(base, f"product=product-a&tab=review&queue={state}"))
                page.wait_for_selector(".inset")
                check(page.get_by_text(text).first.is_visible(), f"{theme} {width} {state}: '{text}' visible")
                page_checks(page, f"{theme} {width} queue {state}")
            check(not errors, f"{theme} {width} states: console {errors[:3]}")
            ctx.close()


def catalog(browser, base):
    print("Catalog pages")
    for theme in THEMES:
        for width in (390, 1440):
            ctx, page, errors = new_page(browser, width, theme)
            for name in ("foundations", "components", "discover-parts", "screens"):
                page.goto(f"{base}#/{name}?theme={theme}")
                page.wait_for_selector(".catalog-main h1")
                page_checks(page, f"catalog {theme} {width} {name}")
            check(not errors, f"catalog {theme} {width}: console {errors[:3]}")
            ctx.close()


def composer_flows(browser, base):
    print("Composer flows")
    ctx, page, errors = new_page(browser, 1440)
    page.goto(app(base, "product=product-a&tab=review&c=c2&ns=flow"))
    box = page.get_by_label("Your reply")
    box.fill("Our flat price covers every channel.")
    box.press("Enter")
    page.wait_for_timeout(300)
    check(page.locator(".notice-success").count() == 0, "Enter must never post")
    check(box.input_value().endswith("\n"), "Enter inserts a new line")
    page.wait_for_timeout(500)
    check("Draft saved" in page.locator(".field-meta").inner_text(), "draft saved status")

    # Generate after typing asks before replacing text.
    page.get_by_role("button", name="Generate reply").click()
    page.get_by_text("A draft is ready. Replace your text with it?").wait_for()
    check(box.input_value().startswith("Our flat price"), "typed text kept while asking")
    page.get_by_role("button", name="Keep my text").click()
    check(box.input_value().startswith("Our flat price"), "keep my text")

    # Drafts survive navigation between conversations.
    page.locator('.conversation-row[data-id="c1"]').click()
    page.locator('.conversation-row[data-id="c2"]').click()
    check(page.get_by_label("Your reply").input_value().startswith("Our flat price"), "draft survives navigation")

    # A late generated draft reaches only the conversation that asked for it.
    page.locator('.conversation-row[data-id="c1"]').click()
    page.get_by_role("button", name="Generate reply").click()
    page.locator('.conversation-row[data-id="c6"]').click()
    page.wait_for_timeout(1800)
    check(page.get_by_label("Your reply").input_value() == "", "late draft must not land in another conversation")
    page.locator('.conversation-row[data-id="c1"]').click()
    check("Product A" in page.get_by_label("Your reply").input_value(), "late draft lands in its own conversation")

    # Posting: identity before the field, announced result, durable record.
    page.locator('.conversation-row[data-id="c2"]').click()
    post = page.get_by_role("button", name="Post reply")
    described = post.get_attribute("aria-describedby") or ""
    check(any("identity" in i for i in described.split()), "Post reply is described by the posting identity")
    post.click()
    page.get_by_text("Posted as u/founder").first.wait_for()
    live = page.get_by_test_id("live").inner_text()
    check("Posted as u/founder" in live, f"posting result announced, got '{live}'")
    page.reload()
    page.get_by_text("Posted as u/founder").first.wait_for()
    check(page.get_by_role("tab", name=re.compile("History")).count() == 1, "history tab exists")
    check(not errors, f"composer: console {errors[:3]}")
    ctx.close()

    # Unknown result blocks a repeat send and survives reload.
    ctx, page, errors = new_page(browser, 1440)
    page.goto(app(base, "product=product-a&tab=review&c=c2&ns=unk&post=unknown&check=found"))
    page.get_by_label("Your reply").fill("Reply")
    page.get_by_role("button", name="Post reply").click()
    page.get_by_text("We couldn't confirm whether your reply was posted.").wait_for()
    check(page.get_by_role("button", name="Post reply").get_attribute("aria-disabled") == "true", "repeat send blocked while unknown")
    page.get_by_role("button", name="Post reply").click(force=True)
    page.reload()
    page.get_by_text("We couldn't confirm whether your reply was posted.").wait_for()
    check(page.get_by_role("alert").count() >= 1, "unknown result is announced as an alert")
    page.get_by_role("button", name="Check again").click()
    page.get_by_text("Posted as u/founder").first.wait_for()
    check(not errors, f"unknown: console {errors[:3]}")
    ctx.close()

    # Rejected keeps text; Save and Close move with undo.
    ctx, page, errors = new_page(browser, 1440)
    page.goto(app(base, "product=product-a&tab=review&c=c2&ns=rej&post=reject"))
    page.get_by_label("Your reply").fill("Reply with https://example.com")
    page.get_by_role("button", name="Post reply").click()
    page.get_by_text("Your reply is still here.").wait_for()
    check(page.get_by_label("Your reply").input_value().startswith("Reply with"), "rejected keeps text")
    page.get_by_role("button", name="Save", exact=True).click()
    page.get_by_text("Saved for later.").wait_for()
    check(page.get_by_role("tab", name=re.compile("Saved")).inner_text().strip().endswith("2"), "saved count increases")
    page.get_by_role("button", name="Undo").click()
    page.wait_for_timeout(200)
    check(page.get_by_role("tab", name=re.compile("Saved")).inner_text().strip().endswith("1"), "undo restores")
    check(not errors, f"rejected: console {errors[:3]}")
    ctx.close()


def keyboard_and_mobile(browser, base):
    print("Keyboard and mobile")
    ctx, page, errors = new_page(browser, 1440)
    page.goto(app(base, "product=product-a&tab=review&c=c1&ns=kb"))
    page.keyboard.press("Tab")
    check(page.evaluate("document.activeElement.className") == "skip", "first Tab reaches the skip link")
    page.keyboard.press("Enter")
    check(page.evaluate("document.activeElement.id") == "workspace", "skip link moves focus to the workspace")
    page.locator('.conversation-row[data-id="c1"]').focus()
    page.keyboard.press("ArrowDown")
    check(page.evaluate("document.activeElement.dataset.id") == "c3", "ArrowDown moves between rows")
    page.keyboard.press("Enter")
    page.wait_for_function("location.hash.includes('c=c3')")
    page.get_by_role("tab", name=re.compile("To review")).focus()
    page.keyboard.press("ArrowRight")
    check(page.get_by_role("tab", name=re.compile("Saved")).get_attribute("aria-selected") == "true", "arrow keys switch tabs")
    page.goto(app(base, "product=product-a&tab=review&c=c1&ns=kb"))
    ev = page.get_by_role("button", name=re.compile("Evidence for 15 client accounts"))
    ev.focus()
    page.keyboard.press("Enter")
    check(ev.get_attribute("aria-expanded") == "true", "evidence opens by keyboard")
    sheet = page.evaluate("[...document.styleSheets].flatMap(s => [...s.cssRules]).map(r => r.cssText).join('\\n')")
    check(".link:visited" in sheet and "--link-visited" in sheet, "visited links are styled")
    check("::selection" in sheet, "text selection is styled")
    ctx.close()

    # Drawer: opens as a dialog, Escape closes and returns focus.
    ctx, page, errors = new_page(browser, 1024)
    page.goto(app(base, "product=product-a&tab=review&c=c1"))
    menu = page.get_by_role("button", name="Open navigation")
    menu.click()
    check(page.locator("dialog.drawer[open]").count() == 1, "drawer opens")
    page.keyboard.press("Escape")
    check(page.locator("dialog.drawer[open]").count() == 0, "Escape closes the drawer")
    check(page.evaluate("document.activeElement.getAttribute('aria-label')") == "Open navigation", "focus returns to the menu button")
    ctx.close()

    # Phone: list to detail and back restores tab, scroll and focus.
    ctx, page, errors = new_page(browser, 390, height=640)
    page.goto(app(base, "product=product-a&tab=review&ns=mob"))
    row = page.locator('.conversation-row[data-id="c6"]')
    row.scroll_into_view_if_needed()
    before = page.evaluate("scrollY")
    row.click()
    page.wait_for_function("location.hash.includes('c=c6')")
    check(page.evaluate("document.activeElement.tagName") == "H2", "detail title receives focus")
    page.get_by_role("button", name="Discover", exact=True).click()
    page.wait_for_function("!location.hash.includes('c=')")
    page.wait_for_timeout(150)
    check(abs(page.evaluate("scrollY") - before) <= 4, "scroll position restored")
    check(page.evaluate("document.activeElement.dataset.id") == "c6", "focus returns to the opened row")

    # Software keyboard: the editor and Post reply stay reachable.
    page.goto(app(base, "product=product-a&tab=review&c=c1&ns=kbd"))
    box = page.get_by_label("Your reply")
    box.focus()
    page.set_viewport_size({"width": 390, "height": 360})
    page.wait_for_timeout(300)
    top = box.evaluate("e => e.getBoundingClientRect().top")
    check(0 <= top < 360, f"editor visible with a reduced viewport (top {top})")
    btn = page.get_by_role("button", name="Post reply")
    btn.scroll_into_view_if_needed()
    hit = btn.evaluate("b => { const r = b.getBoundingClientRect(); const e = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2); return b.contains(e); }")
    check(hit, "Post reply is not covered when the viewport shrinks")
    check(not errors, f"mobile: console {errors[:3]}")
    ctx.close()


def reduced_motion(browser, base):
    print("Reduced motion")
    ctx, page, errors = new_page(browser, 1440, reduced="reduce")
    page.goto(app(base, "product=product-a&tab=review&queue=loading"))
    page.wait_for_selector(".skeleton")
    names = page.evaluate("[...document.querySelectorAll('.skeleton, .spinner')].map(e => getComputedStyle(e).animationName)")
    check(names and all(n == "none" for n in names), f"no animation under reduced motion {set(names)}")
    page.goto(app(base, "product=product-a&tab=review&c=c2&ns=rm"))
    page.get_by_label("Your reply").fill("x")
    t = page.get_by_role("button", name="Post reply").evaluate("b => getComputedStyle(b).transitionDuration")
    check(t in ("0s", "0s, 0s"), f"no transitions under reduced motion ({t})")
    ctx.close()


def main():
    if not (DIST / "index.html").exists():
        sys.exit("Run `npm run build` first.")
    server, base = serve()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        for step in (sweep, empty_states, catalog, composer_flows, keyboard_and_mobile, reduced_motion):
            step(browser, base)
        browser.close()
    server.shutdown()
    if failures:
        print(f"\n{len(failures)} of {counted[0]} check(s) failed")
        sys.exit(1)
    print(f"\nAll {counted[0]} browser checks passed")


if __name__ == "__main__":
    main()
