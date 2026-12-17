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
            for name, query in (
                ("feed", "product=product-a&view=new"),
                ("c1 open consent", "product=product-a&view=new&open=c1&seed=consent&ns=s1"),
                ("c3 open", "product=product-a&view=new&open=c3&ns=s2"),
                ("partial", "product=product-a&view=new&queue=partial"),
                ("saved", "product=product-a&view=saved"),
                ("done", "product=product-a&view=done"),
            ):
                page.goto(app(base, query))
                page.wait_for_selector(".feed")
                label = f"{theme} {width} {name}"
                if name == "partial":
                    page.locator('article[data-id="c4"]').get_by_role("button", name="Show the whole post").click()
                    page.locator('article[data-id="c4"]').get_by_role("button", name=re.compile("^Why it")).click()
                page_checks(page, label)
                check(page.locator(".topnav").is_visible() == (width >= 600), f"{label}: section nav visibility")
                check(page.locator(".post-why:not([hidden]) ~ .post-why:not([hidden])").count() == 0, f"{label}: one details panel per post")
                over = page.evaluate("Math.max(0, ...[...document.querySelectorAll('.post')].map(p => p.scrollWidth - p.clientWidth))")
                check(over <= 0, f"{label}: a post overflows by {over}px")
            text = page.evaluate("document.body.innerText")
            check(not re.search(r"Post reply|Posting as|Posted as|% match", text), f"{theme} {width}: promises posting or shows a score")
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
            for name in ("foundations", "components", "discover-parts", "screens"):
                page.goto(f"{base}#/{name}?theme={theme}")
                page.wait_for_selector(".catalog-main h1")
                page_checks(page, f"catalog {theme} {width} {name}")
            check(not errors, f"catalog {theme} {width}: console {errors[:3]}")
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
    box = c2.get_by_label("Your reply")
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
    check(c2.get_by_label("Your reply").input_value().startswith("Our flat price"), "draft kept after collapsing")
    c2.get_by_role("button", name="Redraft").click()
    c2.get_by_text("A draft is ready.").wait_for()
    c2.get_by_role("button", name="Keep my text").click()
    check(c2.get_by_label("Your reply").input_value().startswith("Our flat price"), "keep my text")

    # A late suggestion lands only in its own post.
    # On a phone the reply is a full-screen sheet, so close one before opening another.
    c2.get_by_role("button", name="Close the reply").click()
    c1 = post(page, "c1")
    c1.get_by_role("button", name="Reply", exact=True).click()
    c1.get_by_role("button", name="Draft", exact=True).click()
    c1.get_by_role("button", name="Close the reply").click()
    c2.get_by_role("button", name="Continue reply").click()
    page.wait_for_timeout(1800)
    check(c2.get_by_label("Your reply").input_value().startswith("Our flat price"), "late suggestion stays out of another post")
    c2.get_by_role("button", name="Close the reply").click()
    c1.get_by_role("button", name=re.compile("^(Continue reply|Reply)$")).click()
    check("scheduler" in c1.get_by_label("Your reply").input_value(), "late suggestion lands in its own post")

    # A blocked clipboard never shows Copied; the notice offers copying by hand.
    page.evaluate("window.open = (u) => { window.__opened = u; return null; }")
    page.evaluate("() => { window.__write = navigator.clipboard.writeText.bind(navigator.clipboard); navigator.clipboard.writeText = () => Promise.reject(new Error('blocked')); }")
    c1.get_by_role("button", name="Copy & open").click()
    c1.get_by_text("Couldn't copy.").wait_for()
    check(c1.get_by_text("Copied.").count() == 0, "blocked copy shows no Copied")
    check(page.evaluate("window.__opened") is None, "blocked copy opens nothing by itself")
    check(c1.get_by_role("link", name="Open the thread (new tab)").count() == 1, "blocked copy offers the thread link")
    c1.get_by_role("button", name="Select the text").click()
    check(page.evaluate("(() => { const e = document.activeElement; return e.tagName === 'TEXTAREA' && e.selectionEnd - e.selectionStart === e.value.length && e.value.length > 0; })()"), "Select the text selects the whole comment")
    page.evaluate("() => { navigator.clipboard.writeText = window.__write; }")
    c1.get_by_label("Your reply").press("End")
    c1.get_by_label("Your reply").type(" ")
    check(c1.get_by_text("Couldn't copy.").count() == 0, "editing clears the copy notice")

    # Copy and open: copies the text and opens the thread; nothing is posted.
    c1.get_by_role("button", name="Copy & open").click()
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
    c1.get_by_label("Your reply").type("!")
    check(c1.get_by_text("Copied.").count() == 0, "editing after copying drops the old confirmation")
    c1.get_by_role("button", name="Copy & open").click()
    c1.get_by_text("Copied.").wait_for()
    c1.get_by_role("button", name="Mark as replied").click()
    page.get_by_text("Marked as replied.").wait_for()
    check(post(page, "c1").count() == 0, "replied post leaves New")
    page.get_by_role("button", name="Undo").click()
    page.wait_for_timeout(200)
    check(post(page, "c1").count() == 1, "undo brings it back")
    check(page.evaluate("document.activeElement.closest('article')?.dataset.id") == "c1", "undo focuses the restored post")

    # Skip and Save move posts with undo and keep keyboard users in the feed.
    post(page, "c6").get_by_role("button", name="Skip").click()
    check(post(page, "c6").count() == 0, "skip removes the post from New")
    page.get_by_role("button", name="Undo").click()
    page.wait_for_timeout(200)
    check(post(page, "c6").count() == 1, "skip undo")
    check(page.evaluate("document.activeElement.closest('article')?.dataset.id") == "c6", "skip undo focuses the restored post")
    post(page, "c2").get_by_role("button", name="Save", exact=True).click()
    page.wait_for_timeout(100)
    check(page.evaluate("document.activeElement.tagName") == "H2", "focus moves to the next post")
    page.get_by_role("tab", name=re.compile("Saved")).click()
    check(post(page, "c2").count() == 1, "saved post is in Saved")
    check(post(page, "c5").locator(".post-closed").count() == 1 and post(page, "c5").get_by_role("button", name="Reply", exact=True).count() == 0, "closed thread offers no Reply")

    page.reload()
    page.wait_for_selector(".feed")
    post(page, "c2").get_by_role("button", name="Continue reply").click()
    check(post(page, "c2").get_by_label("Your reply").input_value().startswith("Our flat price"), "draft survives reload")
    check(not errors, f"flow {width}: console {errors[:3]}")
    ctx.close()


def keyboard_and_mobile(browser, base):
    print("Keyboard and phone")
    ctx, page, errors = new_page(browser, 1440)
    page.goto(app(base, "product=product-a&view=new&ns=kb"))
    page.keyboard.press("Tab")
    check(page.evaluate("document.activeElement.className") == "skip", "first Tab reaches the skip link")
    page.keyboard.press("Enter")
    check(page.evaluate("document.activeElement.id") == "feed", "skip link moves focus to the feed")
    page.get_by_role("tab", name=re.compile("New")).focus()
    page.keyboard.press("ArrowRight")
    check(page.get_by_role("tab", name=re.compile("Saved")).get_attribute("aria-selected") == "true", "arrow keys switch views")
    page.goto(app(base, "product=product-a&view=new&ns=kb"))
    details = post(page, "c1").get_by_role("button", name=re.compile("^Why it"))
    details.focus()
    page.keyboard.press("Enter")
    check(details.get_attribute("aria-expanded") == "true", "details open by keyboard")
    listed = post(page, "c1").locator(".post-why").inner_text().lower()
    check(all(n in listed for n in ("one calendar across all clients", "client approval before posting", "no per-seat pricing")) and "60 posts" not in listed, "Details lists the post's own needs and nothing else")
    verdict = post(page, "c3").locator(".post-head .verdict").inner_text()
    check(verdict.strip() == "No fit", f"deal-breaker post reads No fit ({verdict!r})")
    signals = post(page, "c3").locator(".signals").inner_text()
    check(signals.count("DM") == 1, f"signal row names the missing need once ({signals!r})")
    sheet = page.evaluate("[...document.styleSheets].flatMap(s => [...s.cssRules]).map(r => r.cssText).join('\\n')")
    check(".link:visited" in sheet and "--link-visited" in sheet, "visited links are styled")
    check("::selection" in sheet, "text selection is styled")
    ctx.close()

    # Software keyboard: the field and Copy and open stay reachable.
    ctx, page, errors = new_page(browser, 390, height=844)
    page.goto(app(base, "product=product-a&view=new&ns=kbd"))
    post(page, "c1").get_by_role("button", name="Reply", exact=True).click()
    box = post(page, "c1").get_by_label("Your reply")
    box.type("Hi")
    page.set_viewport_size({"width": 390, "height": 360})
    page.wait_for_timeout(400)
    top = box.evaluate("e => e.getBoundingClientRect().top")
    check(0 <= top < 360, f"field visible with a reduced viewport (top {top})")
    btn = post(page, "c1").get_by_role("button", name="Copy & open")
    bottom = btn.evaluate("b => b.getBoundingClientRect().bottom")
    check(56 <= top and bottom <= 360, f"field and Copy and open both in view after shrinking ({top}..{bottom})")
    # Opening with the keyboard already up shows the field and the main action together.
    box.evaluate("e => e.blur()")
    post(page, "c1").get_by_role("button", name="Close the reply").click()
    page.evaluate("window.scrollTo(0, 0)")
    post(page, "c3").get_by_role("button", name="Reply", exact=True).click()
    page.wait_for_timeout(700)
    t3 = post(page, "c3").get_by_label("Your reply").evaluate("e => e.getBoundingClientRect().top")
    b3 = post(page, "c3").locator(".reply-actions .button-primary").evaluate("b => b.getBoundingClientRect().bottom")
    check(56 <= t3 and b3 <= 360, f"opening at 390x360 shows the field and the main action ({t3}..{b3})")
    btn = post(page, "c3").locator(".reply-actions .button-primary")
    hit = btn.evaluate("b => { const r = b.getBoundingClientRect(); const e = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2); return b.contains(e); }")
    check(hit, "Copy and open is not covered when the viewport shrinks")
    check(not errors, f"phone: console {errors[:3]}")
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
        for step in (sweep, empty_states, catalog, keyboard_and_mobile, reduced_motion):
            step(browser, base)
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
