"""Offline browser verification of the affectUI Classic migration (#293, #340).

Build first with npm run build, then run python verify_affect.py.
"""

import json
import re
import subprocess
from contextlib import contextmanager

from playwright.sync_api import Error, expect, sync_playwright

from verify import DIST, ROOT, THEMES, WIDTHS, app, check, counted, failures, page_checks, serve


BROWSER_TIMEOUT_MS = 8000

REGISTRY = {
    "text-field": ".ui-tf",
    "text-area": ".ui-ta",
    "select": ".ui-sel",
    "segmented-control": ".ui-seg",
    "toggle-group": ".ui-tgl",
    "skeleton": ".ui-skl",
    "tooltip": ".ui-tip",
    "dropdown-menu": ".ui-dm",
    "profile-menu": ".menu-trigger",
    "empty-state": ".ui-est",
    "badge": ".ui-bdg",
}
TEXT = ", ".join((
    ".ui-tf__label, .ui-tf__input, .ui-tf__message, .ui-tf__action, .ui-tf__count",
    ".ui-ta__label, .ui-ta__input, .ui-ta__message, .ui-ta__count, .field-meta .tnum",
    ".ui-sel__label, .ui-sel__value, .ui-sel__option, .ui-sel__message",
    ".ui-seg__opt, .ui-tgl__item, .ui-dm__item, .ui-pm__item, .ui-pm__name, .ui-pm__email",
    ".ui-tip__text, .ui-bdg, .ui-est__title, .ui-est__text, .choice-trigger",
))
# Pinned affectUI Classic values (#340): edges, fills and pointer-specific sizes.
CLASSIC = {
    "light": {"line": "#e6e6e8", "edge": "#d4d4d8", "focus": "#b4b4bb", "fill": "#ffffff", "readonly": "#fafafa"},
    "dark": {"line": "#2a2a2e", "edge": "#3a3a40", "focus": "#4e4e55", "fill": "#19191b", "readonly": "#151517"},
}
# The email-code active box keeps the dark ring of the approved S3 design, not the field focus grey.
OTP_ACTIVE_RING = {"light": "#171717", "dark": "#ededed"}
BOX_HEIGHT = {False: {"sm": 32, "md": 36, "lg": 40}, True: {"sm": 36, "md": 40, "lg": 44}}
FIELD_FONT = {"sm": "13px", "md": "13.5px", "lg": "14px"}
# Existing tests this issue is allowed to update.
ISSUE_340_TESTS = {
    "design-system/verify.py", "design-system/tests/affect-theme.test.mjs",
    "design-system/tests/contrast.test.mjs", "app/e2e.py",
    "discover/test_email_code.py", "discover/test_postgres.py",
}
FOCUSABLE = (
    ".ui-tf__input, .ui-ta__input, .ui-tf__action, .ui-ta__expand, "
    ".ui-sel__trigger, .ui-seg__opt, .ui-tgl__item, .menu-trigger, .choice-trigger, .hint, .icon-button"
)
KINDS = ["Audience", "Task", "Supported", "Not supported", "Limit"]
HAND_BUILT = ["Button", "Chip", "Notice", "Feedback", "Tray", "Match", "Recent post", "Popular", "Catalog tool selects"]

# All colors are resolved in Chromium. Keep fractional channels from color(srgb)
# and use the canvas only for other valid CSS color syntaxes.
PAINT = r"""
(() => {
  const canvas = document.createElement('canvas').getContext('2d', {willReadFrequently: true});
  const numbers = value => value.match(/-?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?/gi).map(Number);
  function color(value) {
    if (!value || !CSS.supports('color', value)) throw Error('Invalid color: ' + value);
    if (/^rgba?\(/.test(value)) {
      const [r,g,b,a=1] = numbers(value);
      return [r/255,g/255,b/255,a];
    }
    if (value.startsWith('color(srgb ')) {
      const [r,g,b,a=1] = numbers(value);
      return [r,g,b,a];
    }
    canvas.clearRect(0,0,1,1);
    canvas.fillStyle = value;
    canvas.fillRect(0,0,1,1);
    return Array.from(canvas.getImageData(0,0,1,1).data, v => v/255);
  }
  function over(top, bottom) {
    const alpha = top[3] + bottom[3]*(1-top[3]);
    return [...top.slice(0,3).map((v,i) =>
      alpha ? (v*top[3] + bottom[i]*bottom[3]*(1-top[3]))/alpha : 0), alpha];
  }
  function background(el) {
    const layers = [];
    for (let node = el; node; node = node.parentElement) {
      const paint = color(getComputedStyle(node).backgroundColor);
      layers.push(paint);
      if (paint[3] === 1) break;
    }
    return layers.reduceRight((back, front) => over(front,back), [1,1,1,1]);
  }
  function ratio(a,b) {
    const lum = rgb => rgb.slice(0,3).reduce((sum,raw,i) => {
      const v = Math.min(1, Math.max(0, raw));
      return sum + [0.2126,0.7152,0.0722][i] * (v <= .04045 ? v/12.92 : ((v+.055)/1.055)**2.4);
    }, 0);
    const x = lum(a), y = lum(b);
    return (Math.max(x,y)+.05)/(Math.min(x,y)+.05);
  }
  const against = (paint, back) => ratio(over(color(paint), back), back);
  function edge(s) {
    if (parseFloat(s.borderTopWidth) && color(s.borderTopColor)[3]) return s.borderTopColor;
    for (const shadow of s.boxShadow.split(/,(?![^()]*\))/)) {
      const paint = shadow.match(/(?:rgba?|color|oklch|oklab|lab|lch)\([^)]*\)/)?.[0];
      if (paint && /^0px 0px 0px 1px$/.test(shadow.replace(paint,'').trim())) return paint;
    }
    return 'transparent';
  }
  const token = name => color(getComputedStyle(document.documentElement).getPropertyValue(name).trim());
  const equal = (a,b) => a.every((v,i) => Math.abs(v-b[i]) <= 1/255);
  const visible = el => el.checkVisibility({checkOpacity: true, checkVisibilityCSS: true});
  function measure(el, state) {
    const s = getComputedStyle(el);
    const fill = background(el), outside = background(el.parentElement);
    if (state === 'edge' || state === 'ring') {
      const paint = state === 'edge' ? edge(s) : s.outlineColor;
      return [against(paint, outside), against(paint, fill)];
    }
    const paint = el.matches('input, textarea') && !el.value && el.placeholder
      ? getComputedStyle(el,'::placeholder').color : s.color;
    let opacity = 1;
    for (let node = el; node; node = node.parentElement) opacity *= Number(getComputedStyle(node).opacity);
    const ink = color(paint);
    ink[3] *= opacity;
    return [ratio(over(ink,fill),fill)];
  }
  return {color, edge, equal, measure, token, visible};
})()
"""


def browser_measure(locator, expression, arg=None):
    return locator.evaluate(f"(el, arg) => {{ const p = {PAINT}; return ({expression})(el, arg, p); }}", arg)


def settle_motion(locator):
    locator.evaluate("""async el => {
      await new Promise(requestAnimationFrame);
      await Promise.allSettled(el.getAnimations({subtree:true}).filter(a =>
        Number.isFinite(a.effect.getTiming().iterations)).map(a => a.finished));
    }""")


def settle_overlay(panel):
    panel.wait_for()
    panel.evaluate("""async (panel, timeoutMs) => {
      const deadline = performance.now() + timeoutMs;
      let stableFrames = 0;
      while (performance.now() < deadline) {
        await new Promise(requestAnimationFrame);
        const opening = panel.getAnimations({subtree: true}).some(animation =>
          (animation.pending || animation.playState === 'running')
          && Number.isFinite(animation.effect.getTiming().iterations));
        stableFrames = !opening && getComputedStyle(panel).opacity === '1' ? stableFrames + 1 : 0;
        if (stableFrames === 2) return;
      }
      throw new Error('Overlay did not settle at full opacity: ' + panel.className);
    }""", BROWSER_TIMEOUT_MS)


def coarse(page):
    return page.evaluate("matchMedia('(pointer: coarse)').matches")


def row_targets(rows, label):
    rows.first.wait_for()
    touch = coarse(rows.page)
    for row in rows.all():
        row.scroll_into_view_if_needed()
        result = row.evaluate("""row => {
          const rect = row.getBoundingClientRect();
          const misses = [];
          // Hit test the row interior, clear of Chromium's shared-edge rounding.
          for (const fraction of [.25, .5, .75]) {
            const x = rect.left + rect.width * fraction;
            for (let offset = 2; offset <= rect.height - 2; offset++) {
              const hit = document.elementFromPoint(x, rect.top + offset);
              if (!row.contains(hit)) misses.push([fraction, offset]);
            }
          }
          return { height: row.offsetHeight, rich: row.hasAttribute('data-rich'),
            kind: row.classList.contains('ui-pm__item') ? 'pm' : 'list',
            misses: misses.length, sample: misses[0] };
        }""")
        if result["kind"] == "pm":
            expected = 36
        elif result["rich"]:
            expected = 48 if touch else 46
        else:
            expected = 40 if touch else 34
        name = row.inner_text().strip()
        check(result["height"] == expected and result["misses"] == 0,
              f"{label}: {name!r} has the Classic {expected}px clickable row {result}")


@contextmanager
def case(label):
    try:
        yield
    except (Error, AssertionError) as error:
        check(False, f"{label}: {str(error).splitlines()[0]}")


@contextmanager
def page_for(browser, base, width, theme, *, touch=False, reduced=False):
    with browser.new_context(
        viewport={"width": width, "height": 900},
        color_scheme=theme,
        has_touch=touch or width < 600,
        is_mobile=width < 600,
        reduced_motion="reduce" if reduced else "no-preference",
    ) as context:
        errors = []

        def local_only(route):
            if route.request.url.startswith((base, "data:", "blob:")):
                route.continue_()
            else:
                errors.append(f"external request to {route.request.url}")
                route.abort()

        context.route("**/*", local_only)
        page = context.new_page()
        page.set_default_timeout(BROWSER_TIMEOUT_MS)
        page.set_default_navigation_timeout(BROWSER_TIMEOUT_MS)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
        yield page
        check(not errors, f"{theme} {width}px, criteria 6/26: browser errors {errors}")


def navigate(page, url, ready):
    page.goto(url)
    page.locator(ready).first.wait_for()


def specimen(page, name):
    return page.locator(f'[data-registry-item="{name}"]')


def focused(control):
    return control.evaluate("el => document.activeElement === el")


def tab_to(page, control):
    control.wait_for()
    for _ in range(160):
        if focused(control):
            return
        page.keyboard.press("Tab")
    raise AssertionError(f"Tab did not reach {control}")


def ax(control, role, name, tag=""):
    # aria_snapshot is the current Playwright API for the accessibility tree.
    snapshot = control.aria_snapshot()
    expected = f'- {role} "{name}"'
    line = snapshot.splitlines()[0] if snapshot else ""
    # Playwright omits quotes on names without YAML metacharacters.
    plain = f"- {role} {name}"
    match = any(line == prefix or line.startswith((prefix + ":", prefix + " ["))
                for prefix in (expected, plain))
    check(match, f"criterion 21: expected {expected}, got {line}")
    if tag:
        check(tag in line, f"criterion 21: {name} {tag}: {line}")


def contrast(locator, label):
    ratios = browser_measure(
        locator, """(root, selector, p) => [root,...root.querySelectorAll(selector)]
          .filter(e => e.matches(selector))
          .filter(e => p.visible(e) && !e.closest(':disabled,[aria-disabled="true"],[data-disabled="true"]'))
          .filter(e => !e.matches('input,textarea') || e.value || e.placeholder)
          .map(e => [(e.labels?.[0]?.textContent || e.textContent || e.className).trim().slice(0,70),
                     p.measure(e,'text')])""",
        TEXT,
    )
    for element, values in ratios:
        check(min(values) >= 4.5,
              f"{label}, criterion 16: text {element!r} ratios {', '.join(f'{v:.3f}' for v in values)} >= 4.5")


def ring(control, label, expected=True, box=None):
    target = box if box is not None else control
    actual = browser_measure(target, """(el, _, p) => {
      const s = getComputedStyle(el);
      return {width: s.outlineWidth, offset: s.outlineOffset, style: s.outlineStyle,
        token: p.equal(p.color(s.outlineColor),p.token('--focus')), ratios: p.measure(el,'ring')};
    }""")
    if expected:
        check((actual["width"], actual["offset"], actual["style"], actual["token"]) == ("2px", "2px", "solid", True),
              f"{label}, criterion 15: keyboard ring {actual}")
        check(min(actual["ratios"]) >= 3, f"{label}, criterion 16: focus ring contrast {actual['ratios']}")
    else:
        check(actual["style"] == "none" or actual["width"] == "0px",
              f"{label}, criterion 15: pointer focus has no ring ({actual})")


def dark_colors(root, label, pairs):
    details = browser_measure(root, """(root, pairs, p) => pairs.flatMap(([sel, prop, token]) =>
      [...root.querySelectorAll(sel)].filter(p.visible).map(el => {
        const actual = p.color(getComputedStyle(el)[prop]);
        const expected = token.startsWith('#') ? p.color(token) : p.token(token);
        return [sel,prop,token,actual,p.equal(actual,expected)];
      }))""", pairs)
    for selector, prop, token, color, ok in details:
        check(ok, f"{label}, criterion 18: {selector} {prop} is {color}, expected {token}")
    fallback = browser_measure(root, """(root, selectors, p) => [...root.querySelectorAll(selectors)]
      .filter(p.visible).flatMap(el => ['color','backgroundColor'].flatMap(prop => {
        const value = p.color(getComputedStyle(el)[prop]);
        // Exact match: Classic dark surfaces sit one step away from #171717.
        // The Classic dark tooltip is inverted on purpose and is checked by value.
        if (el.matches('.ui-tip')) return [];
        return ['#ffffff','#171717','#e6e6e8'].some(x => p.color(x).every((v,i) => Math.abs(v-value[i]) < .5/255))
          ? [[el.className, prop, value]] : [];
      }))""", ", ".join((*REGISTRY.values(), ".ui-pm", ".ui-tf__box", ".ui-ta__box", ".ui-sel__field", ".ui-dm__panel")))
    check(not fallback, f"{label}, criterion 18: dark registry light fallback {fallback}")


def motion(page, label, *, reduced=False):
    actual = page.evaluate("""reduced => {
      const roots = [...document.querySelectorAll('.ui-skl')];
      const sheens = roots.map(e => {
        const s = getComputedStyle(e, '::after');
        return s.display === 'none' ? 'hidden' : s.animationName;
      });
      const animations = document.getAnimations().filter(a => {
        const target = a.effect?.target;
        // For a pseudo-element animation, Chromium exposes its originating element.
        const element = target instanceof Element ? target : target?.element;
        const ported = element && [...element.classList].some(name => name.startsWith('ui-'));
        return ported && (reduced || (!Number.isFinite(a.effect.getTiming().iterations)
          && a.animationName !== 'ui-skl-sweep'));
      }).map(a => a.animationName || a.transitionProperty);
      return {count: roots.length, sheens: [...new Set(sheens)], animations};
    }""", reduced)
    expected = ["hidden"] if reduced else ["ui-skl-sweep"]
    check(actual["count"] > 0 and actual["sheens"] == expected and not actual["animations"],
          f"{label}, criterion 17: Classic skeleton sheen {expected} and finite ported motion {actual}")


def catalog(page, base, label, theme):
    navigate(page, f"{base}#/components?theme={theme}", '[data-registry-item="badge"]')
    page_checks(page, f"{label}, criterion 6: catalog")
    lock = json.loads((ROOT / "affect/registry.lock.json").read_text(encoding="utf-8"))["items"]
    names = page.locator("[data-registry-item]").evaluate_all("els => els.map(e => e.dataset.registryItem).sort()")
    check(names == sorted(item["name"] for item in lock) == sorted(REGISTRY),
          f"{label}, criterion 5: one section per pinned registry item {names}")
    for item in lock:
        section = specimen(page, item["name"])
        section.wait_for()
        check(section.locator("code").inner_text() == item["name"]
              and section.locator("time").get_attribute("datetime") == item["retrieved"]
              and "MIT license" in section.inner_text(), f"{label}, criterion 5: {item['name']} provenance")
        check(section.locator(REGISTRY[item["name"]] + ":visible").first.is_visible()
              if item["name"] != "tooltip" else section.get_by_role("button", name="Check again").is_visible(),
              f"{label}, criterion 7: {item['name']} specimen")
    kept = page.get_by_role("region", name="Hand-built")
    check(kept.locator("dt").all_text_contents() == HAND_BUILT
          and all(s.strip() for s in kept.locator("dd").all_text_contents()),
          f"{label}, criteria 4/11: hand-built controls and reasons")
    contrast(page.locator("body"), f"{label} catalog rest")
    motion(page, label)
    if theme == "dark":
        dark_colors(page.locator("body"), label, [
            (".ui-tf__input, .ui-ta__input", "color", "--ink"),
            (".ui-tf__box:not(:has(:is(:disabled,[readonly],[aria-invalid=true]))), "
             ".ui-ta__box:not(:has(:is(:disabled,[readonly],[aria-invalid=true]))), .ui-sel__field",
             "backgroundColor", CLASSIC["dark"]["fill"]),
            (".ui-skl", "backgroundColor", "#242428"),
            (".ui-est__title", "color", "--ink"),
        ])


def fields(page, label):
    touch = coarse(page)
    roots = page.locator(".ui-tf:visible, .ui-ta:visible")
    check(roots.count() > 0, f"{label}, criterion 7: registry fields")
    for root in roots.all():
        field = root.locator("input, textarea").first
        caption = root.locator("label").first
        if not caption.count():
            caption = field.locator("xpath=ancestor::*[contains(concat(' ',normalize-space(@class),' '),' field ')][1]").locator("label")
        name = caption.inner_text().strip()
        check(caption.is_visible() and caption.bounding_box()["y"] < field.bounding_box()["y"],
              f"{label}, criterion 22: {name} label above the field")
        ax(field, "textbox", name)
        data = field.evaluate(r"""el => {
          const ids = (el.getAttribute('aria-describedby') || '').split(/\s+/).filter(Boolean);
          const box = el.closest('.ui-tf__box');
          const root = el.closest('.ui-tf, .ui-ta');
          return {size: getComputedStyle(el).fontSize, height: box ? box.offsetHeight : null,
            variant: root.dataset.size || 'md', area: el.tagName === 'TEXTAREA',
            descriptions: ids.map(id => document.getElementById(id)?.textContent?.trim() ?? null)};
        }""")
        font = "16px" if touch else FIELD_FONT["md" if data["area"] else data["variant"]]
        check(data["size"] == font, f"{label}, criterion 22: {name} font size {data['size']}, expected {font}")
        if not data["area"]:
            height = BOX_HEIGHT[touch][data["variant"]]
            check(data["height"] == height,
                  f"{label}, criterion 22: {name} field height {data['height']}, expected {height}")
        message = root.locator(".ui-tf__message, .ui-ta__message")
        if message.count():
            rect = field.bounding_box()
            check(message.is_visible() and message.bounding_box()["y"] >= rect["y"] + rect["height"]
                  and message.inner_text().strip() in data["descriptions"],
                  f"{label}, criteria 21/22: {name} description is linked and below input")
        if field.get_attribute("aria-invalid") == "true":
            check(message.count() == 1 and message.locator("svg").count() == 1,
                  f"{label}, criteria 21/22: {name} has one error message and icon")


def form_tab_order(page, label, names):
    if not names:
        return
    controls = [page.get_by_label(name, exact=True).first for name in names]
    tab_to(page, controls[0])
    for name, control in zip(names[1:], controls[1:]):
        page.keyboard.press("Tab")
        check(focused(control), f"{label}, criterion 20: next form tab stop is {name}")


def hover_contrast(page, label):
    for root in page.locator(".ui-tf:visible, .ui-ta:visible, .ui-sel:visible, .ui-seg:visible, .ui-tgl:visible").all():
        controls = root.locator("input, textarea, button")
        for control in controls.all():
            if not control.is_enabled() or not control.is_visible():
                continue
            control.hover()
            # Wait for finite hover effects before sampling the rendered foreground.
            settle_motion(root)
            contrast(root, label + " hover")


def field_interactions(page, label):
    root = specimen(page, "text-field")
    a = root.get_by_label("Product name", exact=True)
    b = root.get_by_label("Email (filled)", exact=True)
    box_a = a.locator("xpath=..")
    box_b = b.locator("xpath=..")
    a.click()
    ring(a, label + " click A", False, box_a)
    page.keyboard.type("Demo")
    ring(a, label + " type with pointer focus", False, box_a)
    page.keyboard.press("Tab")
    check(focused(b), f"{label}, criterion 20: Tab from Product name to Email")
    ring(b, label + " click A then Tab to B", box=box_b)
    page.keyboard.press("Shift+Tab")
    check(focused(a), f"{label}, criterion 20: Shift+Tab from Email to Product name")
    ring(a, label + " Shift+Tab to A", box=box_a)
    b.click()
    ring(a, label + " after clicking B", False, box_a)
    ring(b, label + " mouse focus B", False, box_b)
    password = root.get_by_label("Password", exact=True)
    toggle = root.locator(".ui-tf").filter(has=page.get_by_label("Password", exact=True))
    with case(label + " password visibility, criteria 21/22"):
        show = toggle.get_by_role("button", name="Show password")
        check(show.count() == 1, f"{label}, criteria 21/22: one Show password action, found {show.count()}")
        # Exercise the existing Show/Hide text action even if a second icon action is present.
        show.filter(has_text=re.compile(r"^Show$")).click()
        expect(password).to_have_js_property("type", "text", timeout=BROWSER_TIMEOUT_MS)
        toggle.get_by_role("button", name="Hide password").filter(has_text=re.compile(r"^Hide$")).click()
        expect(password).to_have_js_property("type", "password", timeout=BROWSER_TIMEOUT_MS)
    for name, error, hint in [
        ("Email (error)", "Enter an email like name@example.com.", "Use your work email."),
        ("Password (error)", "Use at least 8 characters.", "At least 8 characters."),
        ("Your reply (error)", "The community doesn't allow links in replies. Your text is kept.", "Write a reply to the post."),
    ]:
        field = page.get_by_label(name, exact=True)
        parent = page.locator(".ui-tf, .ui-ta").filter(has=field)
        check(field.get_attribute("aria-invalid") == "true" and parent.get_by_text(error, exact=True).is_visible()
              and parent.get_by_text(hint, exact=True).count() == 0,
              f"{label}, criteria 21/22: {name} error replaces its hint")
    reply = page.get_by_role("textbox", name="Your reply", exact=True)
    before = reply.bounding_box()["height"]
    reply.fill("One\nTwo\nThree\nFour\nFive\nSix")
    check(reply.bounding_box()["height"] > before, f"{label}, criterion 22: reply area grows with text")


def menu_link(item, href, label):
    check(item.evaluate("e => e.tagName === 'A'") and item.get_attribute("href") == href,
          f"{label}: link destination {item.get_attribute('href')!r}, expected {href!r}")


def menu_focus(page, item, label):
    check(focused(item), f"{label}, criterion 20: {item.inner_text().strip()} receives keyboard focus")
    ring(item, label + " " + item.inner_text().strip())


def profile(page, base, label, width, theme):
    url = f"{base}#/app/account?screen=product&product=product-a&theme={theme}"
    target = ".shell-profile .menu-trigger:visible" if width >= 900 else ".profile-compact .menu-trigger:visible"
    navigate(page, url, target)
    trigger = page.locator(target).first
    card = trigger.locator("xpath=..").locator(".ui-pm:visible")
    tab_to(page, trigger)
    ring(trigger, label + " account trigger")
    page.keyboard.press("Enter")
    settle_overlay(card)
    check(trigger.get_attribute("aria-expanded") == "true", f"{label}, criterion 21: account expanded")
    card_rect, trigger_rect = card.bounding_box(), trigger.bounding_box()
    check(card_rect["y"] + card_rect["height"] <= trigger_rect["y"] if width >= 900
          else card_rect["y"] >= trigger_rect["y"] + trigger_rect["height"],
          f"{label}, criterion 8: account card opens {'above' if width >= 900 else 'below'} trigger")
    for cls, expected in (("name", "Alex Founder"), ("email", "founder@example.com"), ("avatar", "AF")):
        check(card.locator(f".ui-pm__{cls}:visible").inner_text().strip() == expected,
              f"{label}, criterion 8: account {cls} {expected}")
    check(card.locator(".ui-pm__setup").count() == 0, f"{label}, criterion 8: no setup bar")
    items = card.get_by_role("menuitem")
    check(items.all_inner_texts() == ["Billing", "Settings", "Sign out"], f"{label}, criterion 8: account actions")
    row_targets(card.locator(".ui-pm__item"), label + " criterion 7 account actions")
    for i, name in enumerate(("Billing", "Settings", "Sign out")):
        item = card.get_by_role("menuitem", name=name, exact=True)
        ax(item, "menuitem", name)
        if i:
            page.keyboard.press("ArrowDown")
        menu_focus(page, item, label)
    settle_overlay(card)
    contrast(card, label + " account focus")
    if theme == "dark":
        dark_colors(page.locator("body"), label + " account", [
            (".ui-pm__card", "backgroundColor", "--surface"),
            (".ui-pm__name", "color", "--ink"),
            (".ui-pm__email", "color", "--text-muted"),
        ])
    page.keyboard.press("Escape")
    check(not card.is_visible() and focused(trigger), f"{label}, criteria 20/21: account Escape returns focus")
    trigger.click()
    ring(trigger, label + " account pointer", False)
    card.get_by_role("menuitem", name="Billing").hover()
    settle_overlay(card)
    contrast(card, label + " account hover")
    menu_link(card.get_by_role("menuitem", name="Billing"), "/billing", label + " criterion 8 Billing")
    menu_link(card.get_by_role("menuitem", name="Settings"), "/settings", label + " criterion 8 Settings")
    card.get_by_role("menuitem", name="Settings").click()
    page.wait_for_url(re.compile(r"screen=settings"))
    check(not card.is_visible(), f"{label}, criterion 8: Settings routes and closes the account menu")
    page.locator(target).first.click()
    card.get_by_role("menuitem", name="Sign out").click()
    page.wait_for_url(re.compile(r"screen=sign-in"))


def switcher(page, base, label, theme):
    navigate(page, f"{base}#/app/account?screen=settings&product=product-a&theme={theme}", ".product-switch .menu-trigger:visible")
    trigger = page.locator(".product-switch .menu-trigger:visible").first
    panel = page.locator(".ui-dm__panel:visible")
    tab_to(page, trigger)
    ring(trigger, label + " product switcher")
    page.keyboard.press("ArrowDown")
    settle_overlay(panel)
    menu = panel.get_by_role("menu")
    names = ["Your scheduling app", "Your support inbox", "Your invoicing app", "Add product", "Product settings"]
    items = [menu.get_by_role("menuitemradio" if i < 3 else "menuitem", name=name, exact=True)
             for i, name in enumerate(names)]
    order = menu.locator('[role^="menuitem"], [role="separator"]').evaluate_all(
        "els => els.map(e => e.getAttribute('role') === 'separator' ? 'separator' : e.textContent.trim())"
    )
    check(len(order) == 6 and all(name in text for name, text in zip(names[:3], order[:3]))
          and order[3] == "separator" and order[-2:] == names[-2:],
          f"{label}, criterion 9: products, separator, and actions in order {order}")
    check(menu.get_by_role("menuitemradio").count() == 3 and
          [item.get_attribute("aria-checked") for item in items[:3]] == ["true", "false", "false"],
          f"{label}, criteria 9/21: all products shown, current product checked")
    row_targets(menu.locator(".ui-dm__item"), label + " criterion 9 product switcher")
    for index, item in enumerate(items):
        if index:
            page.keyboard.press("ArrowDown")
        menu_focus(page, item, label)
        settle_overlay(panel)
        contrast(panel, label + f" product menu focus {index + 1}")
    page.keyboard.press("ArrowDown")
    menu_focus(page, items[0], label + " wraps down")
    for item in reversed(items[1:]):
        page.keyboard.press("ArrowUp")
        menu_focus(page, item, label + " moves up")
    page.keyboard.press("Home")
    menu_focus(page, items[0], label + " Home")
    page.keyboard.press("End")
    menu_focus(page, items[-1], label + " End")
    page.keyboard.press("Escape")
    check(not panel.is_visible() and focused(trigger), f"{label}, criterion 20: switcher Escape returns focus")
    trigger.click()
    ring(trigger, label + " product pointer", False)
    page.keyboard.press("ArrowDown")
    active = panel.locator('[role^="menuitem"]:focus')
    check(active.count() == 1, f"{label}, criterion 15: clicked menu takes arrow focus")
    if active.count():
        ring(active, label + " clicked menu then ArrowDown")
    link = panel.get_by_role("menuitem", name="Product settings")
    ax(link, "menuitem", "Product settings")
    menu_link(link, "/product", label + " criterion 9 Product settings")
    link.hover()
    settle_overlay(panel)
    contrast(panel, label + " product menu hover")
    if theme == "dark":
        dark_colors(page.locator("body"), label + " product menu", [
            (".ui-dm__panel", "backgroundColor", CLASSIC["dark"]["fill"]),
        ])
    link.click()
    page.wait_for_url(re.compile(r"screen=product"))
    check(not panel.is_visible(), f"{label}, criterion 9: Product settings routes and closes the menu")


def select_field(page, label, kind_name="Fact kind"):
    combo = page.get_by_role("combobox", name=re.compile(rf"^{kind_name}\b")).first
    combo.wait_for()
    initial = combo.locator(".ui-sel__value").inner_text().strip()
    ax(combo, "combobox", f"{kind_name} {initial}")
    tab_to(page, combo)
    ring(combo, label + " select")
    page.keyboard.press("Space")
    panel = page.get_by_role("listbox")
    settle_overlay(panel)
    options = panel.get_by_role("option")
    check(combo.get_attribute("aria-expanded") == "true" and options.all_inner_texts() == KINDS,
          f"{label}, criteria 20/21: select options in approved order")
    check([o.get_attribute("aria-selected") for o in options.all()] == [str(k == initial).lower() for k in KINDS],
          f"{label}, criterion 21: select current option")
    row_targets(panel.locator(".ui-sel__option"), label + " criterion 7 fact kind")
    for key, index in (("End", -1), ("Home", 0), ("ArrowDown", 1), ("ArrowUp", 0), ("s", 2)):
        page.keyboard.press(key)
        check(combo.get_attribute("aria-activedescendant") == options.nth(index).get_attribute("id"),
              f"{label}, criterion 20: select {key}")
    options.nth(1).hover()
    settle_overlay(panel)
    contrast(panel, label + " select option hover")
    page.keyboard.press("Escape")
    check(not options.first.is_visible() and focused(combo) and combo.get_attribute("aria-expanded") == "false",
          f"{label}, criteria 20/21: select Escape restores focus and collapsed state")
    page.keyboard.press("Enter")
    page.keyboard.press("End")
    page.keyboard.press("Enter")
    check(combo.locator(".ui-sel__value").inner_text().strip() == "Limit",
          f"{label}, criterion 20: select Enter commits highlighted value")
    combo.click()
    ring(combo, label + " select pointer", False)
    page.keyboard.press("Escape")


def choice(page, label, name, options):
    trigger = page.get_by_role("button", name=re.compile(rf"^{name}\b")).first
    ax(trigger, "button", f"{name}, {options[0]}")
    tab_to(page, trigger)
    ring(trigger, label + f" {name} trigger")
    page.keyboard.press("Enter")
    panel = page.locator(".ui-dm__panel:visible")
    settle_overlay(panel)
    radios = panel.get_by_role("menuitemradio")
    radios.first.wait_for()
    check(radios.all_inner_texts() == options and trigger.get_attribute("aria-expanded") == "true",
          f"{label}, criteria 7/21: {name} registry radio menu {radios.all_inner_texts()}")
    ax(radios.first, "menuitemradio", options[0], " [checked]")
    row_targets(panel.locator(".ui-dm__item"), label + f" criterion 7 {name}")
    page.keyboard.press("ArrowDown")
    menu_focus(page, radios.nth(1), label + " toolbar choice")
    settle_overlay(panel)
    contrast(panel, label + f" {name} menu focus")
    page.keyboard.press("Space")
    check(options[1] in (trigger.get_attribute("aria-label") or trigger.inner_text()),
          f"{label}, criterion 20: {name} Space selects {options[1]}")
    trigger.click()
    ring(trigger, label + " toolbar pointer", False)
    page.keyboard.press("Escape")
    check(not panel.is_visible() and focused(trigger), f"{label}, criterion 20: toolbar Escape returns focus")


def tooltip(page, label):
    trigger = specimen(page, "tooltip").get_by_role("button", name="Check again", exact=True)
    trigger.hover()
    popover = page.get_by_role("tooltip", name="Check again")
    settle_overlay(popover)
    ax(popover, "tooltip", "Check again")
    contrast(popover, label + " tooltip hover")
    if page.locator("html").get_attribute("data-theme") == "dark":
        dark_colors(page.locator("body"), label, [
            (".ui-tip", "backgroundColor", "#fafafa"), (".ui-tip__text", "color", "#171717"),
        ])
    page.mouse.move(0, 0)
    popover.wait_for(state="hidden")
    tab_to(page, trigger)
    settle_overlay(popover)
    contrast(popover, label + " tooltip keyboard focus")
    ring(trigger, label + " tooltip trigger")
    page.keyboard.press("Escape")
    check(not popover.is_visible() and focused(trigger), f"{label}, criterion 20: Escape dismisses tooltip")


def badge_colors(badge, label, tint, ink, dot=None):
    result = browser_measure(badge, """(el, [tint,ink,dot], p) => {
      const style = getComputedStyle(el);
      const marker = el.querySelector('.ui-bdg__dot');
      const colors = [[style.backgroundColor,tint],[style.color,ink]];
      if (dot && marker) colors.push([getComputedStyle(marker).backgroundColor,dot]);
      return {dot: !dot || Boolean(marker), colors: colors.map(([raw,token]) =>
        [raw,token,p.equal(p.color(raw),p.token(token))])};
    }""", (tint, ink, dot))
    check(result["dot"] and all(row[2] for row in result["colors"]),
          f"{label}, criterion 10: badge colors {result}")


def badges(page, label):
    scope = specimen(page, "badge")
    names = [
        "Still active", "Going quiet", "Closed", "Paid", "Pending", "Posted", "Posting failed",
        "Planned", "New", "Changed since you last looked",
    ]
    for name in names:
        check(scope.locator(".ui-bdg").get_by_text(name, exact=True).first.is_visible(),
              f"{label}, criterion 10: {name} uses registry badge")
    check(page.locator(".ui-bdg[data-live], .ui-bdg [data-live]").count() == 0,
          f"{label}, criterion 10: no live badge")
    active = scope.locator(".ui-bdg").filter(has_text="Still active").first
    if active.count():
        badge_colors(active, label + " Still active", "--brand-tint", "--brand-text", "--brand")
        dot = active.locator(".ui-bdg__dot")
        sample = """el => [null,'::before','::after'].map(p => {
          const s = getComputedStyle(el,p);
          return [s.opacity,s.transform,s.animationName,el.getAnimations({subtree:true}).length];
        })"""
        first = dot.evaluate(sample)
        # The second sample detects drift even when a CSS animation is not listed.
        page.wait_for_timeout(1000)
        check(first == dot.evaluate(sample) and all(row[2:] == ["none", 0] for row in first),
              f"{label}, criterion 10: Still active dot is static {first}")
    for name, tone, tint, ink in (
        ("Going quiet", "warning", "--cooling-tint", "--cooling"),
        ("Closed", "neutral", "--closed-tint", "--closed"),
        ("Posting failed", "danger", "--error-tint", "--error"),
        ("Planned", "purple", "--closed-tint", "--closed"),
    ):
        badge = scope.locator(".ui-bdg").filter(has_text=re.compile(f"^{name}$")).first
        check(badge.get_attribute("data-tone") == tone, f"{label}, criterion 10: {name} tone {tone}")
        badge_colors(badge, label + f" {name}", tint, ink)


def matte_buttons(page, label):
    buttons = page.get_by_role("region", name="Button", exact=True).locator(".button")
    check(buttons.count() >= 10, f"{label}, criterion 12: variants, sizes, loading and disabled")
    for i, button in enumerate(buttons.all()):
        for state in ("rest", "hover", "focus", "press"):
            if state == "hover":
                button.hover()
            elif state == "focus" and button.is_enabled():
                # Tabbing from the preceding button switches Chrome to keyboard modality.
                if i:
                    buttons.nth(i - 1).focus()
                    page.keyboard.press("Tab")
                else:
                    tab_to(page, button)
            elif state == "press":
                button.hover()
                page.mouse.down()
            style = button.evaluate("""el => {
              const s = getComputedStyle(el);
              return [s.backgroundImage, s.boxShadow, parseFloat(s.borderTopLeftRadius), el.offsetHeight];
            }""")
            check(style[0:2] == ["none", "none"] and style[2] < style[3] / 2,
                  f"{label}, criterion 12: button {i + 1} {state} is matte and not pill shaped {style}")
            if state == "press":
                page.mouse.move(0, 0)
                page.mouse.up()


def segments(page, base, label, theme, *, touch):
    navigate(page, f"{base}#/components?theme={theme}", ".ui-seg")
    for item_name, group_role, role, accessible_name, names, attribute in (
        ("segmented-control", "tablist", "tab", "Discover views", ("New", "Done"), "aria-selected"),
        ("toggle-group", "group", "button", "Preview theme", ("Light", "Dark", "System"), "aria-pressed"),
    ):
        section = specimen(page, item_name)
        group = section.get_by_role(group_role, name=accessible_name)
        root = section.locator(REGISTRY[item_name])
        group.wait_for()
        options = group.get_by_role(role)
        heights = root.evaluate("""root => {
          const seg = root.classList.contains('ui-seg');
          const size = root.dataset.size || 'md';
          const touch = matchMedia(seg ? '(hover: none) and (pointer: coarse)' : '(pointer: coarse)').matches;
          let expected = seg
            ? (touch ? {sm: 40, md: 40, lg: 44} : {sm: 26, md: 30, lg: 36})[size]
            : (touch ? {sm: 36, md: 36, lg: 40} : {sm: 26, md: 30, lg: 36})[size];
          if (seg && !touch && root.dataset.variant === 'underline') expected += 6;
          return {expected, actual: [...root.querySelectorAll('.ui-seg__opt, .ui-tgl__item')].map(e => e.offsetHeight)};
        }""")
        check(set(heights["actual"]) == {heights["expected"]},
              f"{label}, criterion 7: {item_name} Classic option height {heights}")
        check(options.count() == len(names), f"{label}, criterion 21: {accessible_name} options")
        for i, name in enumerate(names):
            check(group.get_by_role(role, name=re.compile(rf"^{name}\b")).count() == 1,
                  f"{label}, criterion 21: {role} {name}")
        first, last = options.first, options.last
        first.scroll_into_view_if_needed()
        first.tap() if touch else first.click()
        baseline = [option.get_attribute(attribute) for option in options.all()]
        check(baseline == ["true"] + ["false"] * (len(names) - 1),
              f"{label}, criteria 20/21: initial {accessible_name} selection {baseline}")
        if role == "button":
            ax(first, role, names[0], " [pressed]")
        else:
            snapshot = first.aria_snapshot()
            check(re.search(r'\bNew\b', snapshot) and "[selected]" in snapshot,
                  f"{label}, criterion 21: selected New tab snapshot {snapshot}")
        if role == "button":
            first.tap() if touch else first.click()
            check(first.get_attribute(attribute) == "true", f"{label}, criterion 20: one theme always remains selected")
        ring(first, label + " clicked segment", False)
        a, b = first.bounding_box(), last.bounding_box()
        x, y = a["x"] + a["width"] / 2, a["y"] + a["height"] / 2
        end_x, end_y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        cdp = page.context.new_cdp_session(page) if touch else None

        def touch_event(kind, xx, yy):
            cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [] if kind == "touchEnd" else [{"x": xx, "y": yy}]})

        if touch:
            touch_event("touchStart", x, y)
        else:
            page.mouse.move(x, y)
            page.mouse.down()
        for step in range(5):
            xx, yy = x + (end_x - x) * step / 4, y + (end_y - y) * step / 4
            if step:
                if touch:
                    touch_event("touchMove", xx, yy)
                else:
                    page.mouse.move(xx, yy)
            check([option.get_attribute(attribute) for option in options.all()] == baseline
                  and not root.evaluate("e => e.hasAttribute('data-pressed') || !!e.querySelector('[data-pressed]')"),
                  f"{label}, criterion 20: {accessible_name} drag step {step} leaves selection and press state unchanged")
        if touch:
            touch_event("touchEnd", end_x, end_y)
            cdp.detach()
        else:
            page.mouse.up()
        check([option.get_attribute(attribute) for option in options.all()] == baseline
              and not root.evaluate("e => e.hasAttribute('data-pressed') || !!e.querySelector('[data-pressed]')"),
              f"{label}, criterion 20: {accessible_name} drag release leaves selection unchanged")
        last.tap() if touch else last.click()
        # A touch tap can dispatch its click after tap() returns.
        with case(f"{label}, criterion 20: {accessible_name} {'tap' if touch else 'click'} selects option"):
            expect(last).to_have_attribute(attribute, "true", timeout=BROWSER_TIMEOUT_MS)
        page.keyboard.press("Home")
        check(focused(first), f"{label}, criterion 20: {accessible_name} Home focuses first option")
        ring(first, label + f" {accessible_name} keyboard")
        page.keyboard.press("ArrowRight")
        check(focused(options.nth(1)), f"{label}, criterion 20: {accessible_name} ArrowRight moves focus")
        if role == "button":
            # The revised theme-switch contract uses toggle buttons. Arrows
            # navigate, and standard button activation changes the theme.
            page.keyboard.press("Space")
            check(page.locator("html").get_attribute("data-theme") == "dark",
                  f"{label}, criterion 18: theme switch applies the dark palette")
        check(options.nth(1).get_attribute(attribute) == "true",
              f"{label}, criterion 20: {accessible_name} second option selected")
        page.keyboard.press("End")
        check(focused(last), f"{label}, criterion 20: {accessible_name} End focuses last option")
        if role == "button":
            page.keyboard.press("Enter")
        check(last.get_attribute(attribute) == "true", f"{label}, criterion 20: {accessible_name} last option selected")


def focus_sweep(page, label):
    """Exercise browser Tab order and measure the actual painted focus targets."""
    page.locator(".catalog-main").focus()
    reached = []
    eligible = page.locator(FOCUSABLE).evaluate_all("""els => els
      .filter(e => e.tabIndex >= 0 && !e.disabled && e.checkVisibility())
      .map((e,i) => { e.dataset.verifyTab = String(i); return String(i); })""")
    active = page.locator(":focus")
    for _ in range(160):
        page.keyboard.press("Tab")
        key = active.first.get_attribute("data-verify-tab") if active.count() else None
        if key is None:
            continue
        if key in reached:
            break
        reached.append(key)
        target = active.locator("xpath=ancestor-or-self::*[contains(concat(' ',normalize-space(@class),' '),' ui-tf__box ') or contains(concat(' ',normalize-space(@class),' '),' ui-ta__box ')][1]")
        if not target.count() or not active.evaluate("e => e.matches('input,textarea')"):
            target = active
        ring(active, label + f" Tab stop {key}", box=target)
        contrast(active, label + f" focused Tab stop {key}")
        if target != active:
            contrast(target, label + f" focused Tab stop {key}")
    if reached:
        start = eligible.index(reached[0])
        check(reached == eligible[start:] + eligible[:start],
              f"{label}, criterion 20: keyboard stop order {reached}, expected DOM order {eligible}")
    check(set(eligible) == set(reached), f"{label}, criterion 20: missing keyboard stops {set(eligible) - set(reached)}")


def app_surfaces(page, base, label, theme):
    for screen, heading, roots, stops in (
        ("sign-in", "Sign in", (".ui-tf",), ("Email", "Password", "Show password")),
        ("sign-up", "Create your account", (".ui-tf",), ("Email",)),
        ("sign-up-password", "Set your password", (".ui-tf",), ("Password", "Show password", "Confirm password")),
        ("sign-up-direct", "Create your account", (".ui-tf",), ("Email", "Password", "Show password")),
        ("product", "Product", (".ui-tf", ".ui-sel"), ("Name", "Phrase 1")),
        ("settings", "Settings", (".ui-tf", ".ui-tgl"), ("Current password", "Show password", "New password")),
    ):
        for state in ("idle", "error"):
            with case(f"{label} {screen} {state}, criteria 7/16/21/22"):
                url = f"{base}#/app/account?screen={screen}&state={state}&theme={theme}"
                navigate(page, url, "h1")
                page.reload()
                page.locator("h1").wait_for()
                if screen == "product":
                    page.get_by_role("button", name="Add fact").click()
                for root in roots:
                    check(page.locator(root).first.is_visible(), f"{label}, criterion 7: {screen} shows {root}")
                fields(page, f"{label} {screen} {state}")
                page_checks(page, f"{label} {screen} {state}, criterion 6")
                contrast(page.locator("body"), f"{label} {screen} {state}")
                if state == "idle":
                    form_tab_order(page, f"{label} {screen}", stops)
                    hover_contrast(page, f"{label} {screen}")
                if screen in ("product", "settings"):
                    current = page.get_by_role("link", name=heading, exact=True).filter(visible=True)
                    check(current.count() == 1 and current.get_attribute("aria-current") == "page",
                          f"{label}, criterion 21: {heading} current navigation")
                if screen == "product" and state == "idle":
                    select_field(page, f"{label} product", "Kind")


def feed(page, base, label):
    navigate(page, app(base, "product=product-a&view=new"), ".feed")
    check(page.locator(".feed .ui-dm:visible").count() > 0, f"{label}, criterion 7: feed choice menus")
    check(page.locator(".feed .ui-seg:visible").count() > 0, f"{label}, criterion 7: feed registry tabs")
    for name, count in (("Folder", 2), ("Sort posts", 3)):
        with case(f"{label} feed {name}, criteria 7/16"):
            trigger = page.locator(".feed").get_by_role("button", name=re.compile(rf"^{name},"))
            trigger.click()
            panel = page.locator(".ui-dm__panel:visible")
            settle_overlay(panel)
            rows = panel.locator(".ui-dm__item")
            check(rows.count() == count, f"{label}, criterion 7: {name} shows {count} registry rows")
            row_targets(rows, label + f" criterion 7 feed {name}")
            contrast(panel, label + f" feed {name}")
            page.keyboard.press("Escape")
            panel.wait_for(state="hidden")
    for selector in (".match", ".metric.recent", ".metric.popular"):
        detail = page.locator(f".feed {selector}")
        check(detail.count() > 0 and not detail.locator(".ui-bdg").count()
              and not page.locator(f".feed .ui-bdg:is({selector}), .feed .ui-bdg {selector}").count(),
              f"{label}, criterion 10: {selector} stays hand-built in the feed")
    reply = page.locator('article[data-id="c2"]').get_by_role("button", name="Reply", exact=True)
    tab_to(page, reply)
    page.keyboard.press("Enter")
    field = page.get_by_role("textbox", name="Reply to")
    field.wait_for()
    check(focused(field), f"{label}, criterion 20: Enter on Reply focuses reply textarea")
    ring(field, label + " Enter on Reply", box=field.locator("xpath=.."))
    ax(field, "textbox", "Reply to u/quietcoffee")
    contrast(page.locator("body"), label + " feed reply focus")
    navigate(page, app(base, "product=product-a&view=new&queue=loading"), ".feed .ui-skl")
    motion(page, label + " loading feed")
    navigate(page, app(base, "product=product-a&view=new&queue=no-matches"), ".feed .ui-est")


def paint(locator):
    """Edge, fill and text of a field box after its transitions finish."""
    settle_motion(locator)
    return browser_measure(locator, """(el, _, p) => {
      const s = getComputedStyle(el);
      const input = el.querySelector('input, textarea, .ui-sel__value') || el;
      return {edge: p.color(p.edge(s)), fill: p.color(s.backgroundColor), ink: p.color(getComputedStyle(input).color)};
    }""")


def is_color(page, actual, value):
    return page.evaluate("""([actual, value]) => {
      const canvas = document.createElement('canvas').getContext('2d', {willReadFrequently: true});
      canvas.fillStyle = value.startsWith('--')
        ? getComputedStyle(document.documentElement).getPropertyValue(value).trim() : value;
      canvas.fillRect(0, 0, 1, 1);
      const [r, g, b] = canvas.getImageData(0, 0, 1, 1).data;
      return [r, g, b].every((v, i) => Math.abs(v - actual[i] * 255) <= 1);
    }""", [actual, value])


def expect_paint(page, box, label, **expected):
    actual = paint(box)
    for part, value in expected.items():
        check(is_color(page, actual[part], value),
              f"{label}: {part} is {[round(v * 255) for v in actual[part]]}, expected {value}")


def classic_field(page, label, route, name, box, control, theme):
    """Rest, hover, mouse focus and keyboard focus of one field on one route."""
    values = CLASSIC[theme]
    where = f"{label} route {route} {name}, criteria 1/2/8/9"
    box.scroll_into_view_if_needed()
    page.evaluate("document.activeElement?.blur()")
    page.mouse.move(0, 0)
    expect_paint(page, box, where + " rest", edge=values["line"], fill=values["fill"])
    box.hover()
    expect_paint(page, box, where + " hover", edge=values["edge"])
    control.click()
    expect_paint(page, box, where + " mouse focus", edge=values["focus"])
    ring(control, where + " mouse focus", False, box)
    # A select closes again. Classic then shows the resting edge under the keyboard
    # ring, while text fields keep the focus edge.
    select = control.get_attribute("role") == "combobox"
    if select:
        page.keyboard.press("Escape")
    page.mouse.move(0, 0)
    control.focus()
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Tab")
    check(focused(control), f"{where}: Tab returns to the control")
    ring(control, where + " keyboard focus", box=box)
    expect_paint(page, box, where + " keyboard focus", edge=values["line" if select else "focus"])
    print(f"  measured {theme} route {route}: {name}", flush=True)


def classic_fields(page, base, label, theme):
    account = f"{base}#/app/account?theme={theme}&product=product-a&screen="
    for route, screen, name in (("/login", "sign-in", "Email"), ("/settings", "settings", "Current password")):
        navigate(page, account + screen, "h1")
        control = page.get_by_label(name, exact=True)
        classic_field(page, label, route, f"text field {name}", control.locator("xpath=.."), control, theme)

    navigate(page, account + "product", "h1")
    page.get_by_role("button", name="Add fact").click()
    combo = page.get_by_role("combobox", name=re.compile(r"^Kind\b")).first
    classic_field(page, label, "/product", "select", combo, combo, theme)

    navigate(page, app(base, "product=product-a&view=new") + f"&theme={theme}", ".feed")
    page.locator('article[data-id="c2"]').get_by_role("button", name="Reply", exact=True).click()
    area = page.get_by_role("textbox", name="Reply to")
    classic_field(page, label, "/feed", "reply text area", area.locator("xpath=.."), area, theme)

    navigate(page, f"{base}#/components?theme={theme}", ".ui-tf")
    for name, state in (("Email (disabled)", "disabled"), ("Your reply (locked while we check)", "read-only")):
        control = page.get_by_label(name, exact=True)
        box = control.locator("xpath=..")
        where = f"{label} {name}, criterion {state} click"
        box.scroll_into_view_if_needed()
        page.mouse.move(0, 0)
        before = paint(box)
        control.click(force=True)
        page.mouse.move(0, 0)
        check(paint(box) == before, f"{where}: look is unchanged {before} -> {paint(box)}")
        ring(control, where, False, box)
    control = page.get_by_label("Email (error)", exact=True)
    box = control.locator("xpath=..")
    control.click()
    expect_paint(page, box, f"{label} error mouse focus, criterion 20", edge="--error")
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Tab")
    check(focused(control), f"{label}: Tab returns to the error field")
    expect_paint(page, box, f"{label} error keyboard focus, criterion 20", edge="--error")
    ring(control, f"{label} error keyboard focus", box=box)

    # The theme toggle repaints the fields without a reload.
    navigate(page, account + "settings", "h1")
    page.evaluate("window.__same = true")
    other = "dark" if theme == "light" else "light"
    page.get_by_role("button", name=other.title(), exact=True).click()
    page.evaluate("document.activeElement?.blur()")
    page.mouse.move(0, 0)
    box = page.get_by_label("Current password", exact=True).locator("xpath=..")
    expect_paint(page, box, f"{label} live switch to {other}, criterion 2",
                 edge=CLASSIC[other]["line"], fill=CLASSIC[other]["fill"])
    check(page.evaluate("window.__same"), f"{label}: theme switch did not reload")

    # Simulated autofill: DevTools forces the pseudo-class. This is not browser autofill.
    navigate(page, account + "sign-in", "h1")
    cdp = page.context.new_cdp_session(page)
    cdp.send("DOM.enable")
    cdp.send("CSS.enable")
    root = cdp.send("DOM.getDocument")["root"]["nodeId"]
    for kind in ("email", "password"):
        node = cdp.send("DOM.querySelector", {"nodeId": root, "selector": f'[data-testid="login-{kind}"]'})["nodeId"]
        cdp.send("CSS.forcePseudoState", {"nodeId": node, "forcedPseudoClasses": ["autofill"]})
        shadow = page.get_by_test_id(f"login-{kind}").evaluate("el => getComputedStyle(el).boxShadow")
        check("inset" in shadow, f"{label}, criterion 10: simulated {kind} autofill paints the input ({shadow})")
    cdp.detach()


def classic_otp(page, base, label, theme):
    values = CLASSIC[theme]
    navigate(page, f"{base}#/app/account?screen=code&theme={theme}", ".ui-otp__box")
    page.evaluate("document.activeElement?.blur()")
    page.mouse.move(0, 0)

    def edge(locator, expected, state):
        settle_motion(locator)
        actual = browser_measure(locator, """(el, _, p) => {
          const shadow = getComputedStyle(el).boxShadow;
          return p.color(shadow.match(/(?:rgba?|color)\\([^)]*\\)/)[0]);
        }""")
        check(is_color(page, actual, expected),
              f"{label}, criterion 11: email-code {state} edge {actual}, expected {expected}")

    box = page.locator(".ui-otp__box").last
    edge(box, values["line"], "rest")
    # The transparent code input covers the boxes, so move the pointer instead of hover().
    rect = box.bounding_box()
    page.mouse.move(rect["x"] + rect["width"] / 2, rect["y"] + rect["height"] / 2)
    edge(box, values["edge"], "hover")
    code = page.get_by_label("Email code, 6 digits")
    active = page.locator(".ui-otp__ring")

    def keyboard_ring():
        return active.evaluate("""el => {
          const probe = document.createElement('i');
          probe.style.color = 'var(--focus)';
          el.after(probe);
          const blue = getComputedStyle(probe).color;
          probe.remove();
          return getComputedStyle(el).boxShadow.includes(blue + ' 0px 0px 0px 6px');
        }""")

    code.focus()
    edge(active, OTP_ACTIVE_RING[theme], "focus")
    check(not keyboard_ring(), f"{label}, criterion 15: email-code focus without Tab has no keyboard ring")
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Tab")
    check(focused(code), f"{label}: Tab returns to the email code")
    edge(active, OTP_ACTIVE_RING[theme], "keyboard focus")
    check(keyboard_ring(), f"{label}, criterion 15: email-code Tab focus shows the 2 px keyboard ring")


def feed_preferences(page, base, label, theme):
    values = CLASSIC[theme]
    where = f"{label} route /feed preferences"
    navigate(page, app(base, "product=product-a&view=new&ns=prefs") + f"&theme={theme}", ".feed")
    opener = page.get_by_role("button", name=re.compile("Feed preferences|Preferences")).first
    opener.click()
    dialog = page.locator("dialog.project-settings")
    dialog.wait_for()
    boxes = dialog.get_by_role("checkbox")
    save = dialog.get_by_role("button", name="Save changes")
    score = dialog.get_by_role("textbox", name="Minimum match score")
    field = score.locator("xpath=..")
    check(boxes.count() == 5, f"{where}, criterion 42: five source checkboxes")

    first = boxes.first
    check(first.evaluate("e => e.type === 'checkbox' && getComputedStyle(e).appearance === 'none'"),
          f"{where}, criterion 42: styled native checkbox")
    checked = first.is_checked()
    first.locator("xpath=..").click()
    check(first.is_checked() != checked, f"{where}, criterion 42: label click toggles the source")
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Tab")
    first.focus()
    page.keyboard.press("Space")
    check(first.is_checked() == checked, f"{where}, criterion 42: Space toggles the source")
    # The offset ring sits on the row around the checkbox, not on the checkbox fill.
    outline = browser_measure(first, """(el, _, p) => {
      const s = getComputedStyle(el);
      return {width: s.outlineWidth, offset: s.outlineOffset, style: s.outlineStyle,
        token: p.equal(p.color(s.outlineColor), p.token('--focus')), outside: p.measure(el, 'ring')[0]};
    }""")
    check((outline["width"], outline["offset"], outline["style"], outline["token"]) == ("2px", "2px", "solid", True)
          and outline["outside"] >= 3, f"{where}, criterion 42: checkbox keyboard ring {outline}")

    page.mouse.move(0, 0)
    for box in boxes.all():
        box.uncheck()
    page.mouse.move(0, 0)
    settle_motion(dialog)
    for state in ("unchecked", "checked"):
        if state == "checked":
            dialog.get_by_role("button", name="Select all").click()
            page.mouse.move(0, 0)
            settle_motion(dialog)
            check(all(box.is_checked() for box in boxes.all()), f"{where}, criterion 42: Select all")
        else:
            check(save.is_disabled(), f"{where}, criterion 42: no source blocks saving")
        fill = browser_measure(first, "(el, _, p) => p.color(getComputedStyle(el).backgroundColor)")
        expected = "--primary" if state == "checked" else values["fill"]
        check(is_color(page, fill, expected), f"{where}, criterion 42: {state} fill {fill}, expected {expected}")

    classic_field(page, label, "/feed", "minimum match score", field, score, theme)
    check(score.get_attribute("inputmode") == "numeric" and "%" in field.inner_text(),
          f"{where}, criterion 43: numeric keyboard and percent suffix")
    height = field.evaluate("e => e.offsetHeight")
    expected = 40 if coarse(page) else 36
    presets = dialog.locator(".score-presets button").evaluate_all("els => els.map(e => e.offsetHeight)")
    check(height == expected and presets == [height] * 5,
          f"{where}, criterion 43: presets {presets} match the {height}px field")
    for value, valid in (("0", True), ("100", True), ("", False), ("7.5", False), ("101", False), ("-1", False)):
        score.fill(value)
        described = score.get_attribute("aria-describedby")
        message = dialog.get_by_text("Use whole numbers, 0 to 100.")
        check(save.is_enabled() == valid and message.is_visible() != valid
              and (valid or message.get_attribute("id") == described),
              f"{where}, criterion 43: score {value!r} valid={valid}")
    score.fill("70")
    boxes.first.uncheck()
    save.click()
    dialog.wait_for(state="hidden")
    opener.click()
    dialog.wait_for()
    check(score.input_value() == "70" and not boxes.first.is_checked(),
          f"{where}, criteria 42/43: saved values restored on reopen")
    contrast(dialog, where)
    # The labelled row is the checkbox's target, so measure that instead of the 16px box.
    rows = dialog.locator(".source-options label").evaluate_all("els => els.map(e => e.offsetHeight)")
    check(len(rows) == 5 and min(rows) >= 44, f"{where}: source rows {rows}")
    page_checks(page, where, targets=False)


def source_checks():
    repo = ROOT.parent
    paths = ["design-system/verify.py", "design-system/tests/*.test.mjs", "app/e2e.py",
             "app/test_*.py", "discover/test_*.py"]
    remote_main = subprocess.run(
        ["git", "show-ref", "--verify", "--quiet", "refs/remotes/origin/main"], cwd=repo,
    )
    if remote_main.returncode != 1:
        remote_main.check_returncode()
    baseline = "main" if remote_main.returncode == 1 else "origin/main"
    merge_base = subprocess.check_output(
        ["git", "merge-base", "HEAD", baseline], cwd=repo, text=True,
    ).strip()
    main_differences = subprocess.check_output(
        ["git", "diff", baseline, "--diff-filter=CDMRTUXB", "--name-only", "--", *paths],
        cwd=repo, text=True,
    ).splitlines()
    previous_tests = subprocess.check_output(
        ["git", "diff", merge_base, "HEAD", "--diff-filter=CDMRTUXB", "--name-only", "--", *paths],
        cwd=repo, text=True,
    ).splitlines()
    working_tests = subprocess.check_output(
        ["git", "diff", "HEAD", "--diff-filter=CDMRTUXB", "--name-only", "--", *paths],
        cwd=repo, text=True,
    ).splitlines()
    previous_tests, working_tests, main_differences = (
        sorted(set(names) - ISSUE_340_TESTS) for names in (previous_tests, working_tests, main_differences))
    check(not previous_tests and not working_tests, f"criterion 27: existing tests changed {previous_tests + working_tests}")
    check(not main_differences, f"criterion 27: existing-test differences relative to {baseline} {main_differences}")
    readme = (ROOT / "affect/README.md").read_text(encoding="utf-8")
    check(all(name in readme for name in HAND_BUILT[:-1]) and "catalog" in readme.lower(),
          "criterion 4: provenance README lists retained controls")
    for folder in (ROOT / "src", repo / "app/src"):
        for source in folder.rglob("*.tsx"):
            if (ROOT / "src/ui/affect") in source.parents:
                continue
            contents = source.read_text(encoding="utf-8")
            legacy_control = re.search(r'className="(?:tabs|choice-list|tooltip)"', contents)
            native_menu = re.search(r'<\w+[^>]*\srole="menu"', contents) and source != ROOT / "src/app/Menu.tsx"
            check(not legacy_control and not native_menu,
                  f"criterion 4: legacy markup in {source.relative_to(repo)}")


def main():
    if not (DIST / "index.html").is_file():
        raise SystemExit("Run npm run build in design-system/ first.")
    source_checks()
    server, base = serve()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="chrome")
            for theme in THEMES:
                url = f"{base}#/components?theme={theme}"
                for width in WIDTHS:
                    label = f"{theme} {width}px"
                    print(label, flush=True)
                    with page_for(browser, base, width, theme) as page:
                        with case(label + " catalog, criteria 5/6/7/16/17/18"):
                            catalog(page, base, label, theme)
                        if width not in (390, 1440):
                            continue
                        for title, verify in (
                            ("fields criteria 21/22", lambda: fields(page, label)),
                            ("hover contrast criterion 16", lambda: hover_contrast(page, label)),
                            ("field interactions criteria 15/20–22", lambda: field_interactions(page, label)),
                            ("badge criterion 10", lambda: badges(page, label)),
                            ("matte buttons criterion 12", lambda: matte_buttons(page, label)),
                            ("Tab sweep criteria 15/16/20", lambda: focus_sweep(page, label)),
                            ("select criteria 7/20/21", lambda: select_field(page, label)),
                            ("choice criteria 7/20/21", lambda: choice(page, label, "Folder", ["Inbox", "Done"])),
                            ("tooltip criteria 7/16/18/20/21", lambda: tooltip(page, label)),
                        ):
                            with case(f"{label} {title}"):
                                page.goto(url)
                                page.reload()
                                page.locator(".catalog-main").wait_for()
                                verify()
                        with case(f"{label} profile menu criteria 8/15/20/21"):
                            profile(page, base, label, width, theme)
                        with case(f"{label} product switcher criteria 9/15/20/21"):
                            switcher(page, base, label, theme)
                        with case(f"{label} feed criteria 7/10/15/16/17/20/21"):
                            feed(page, base, label)
                        app_surfaces(page, base, label, theme)
                for width, touch in ((680, False), (1024, True), (1440, False), (390, True)):
                    label = f"{theme} {width}px {'touch' if touch else 'mouse'}"
                    with page_for(browser, base, width, theme, touch=touch) as page:
                        if width in (680, 1024):
                            with case(f"{label} sizing criterion 22"):
                                navigate(page, url, ".ui-tf")
                                check(page.evaluate("matchMedia('(pointer: coarse)').matches") == touch,
                                      f"{label}, criterion 22: expected pointer type")
                                fields(page, label)
                        else:
                            with case(f"{label} drag criterion 20"):
                                segments(page, base, label, theme, touch=touch)
                for title, verify in (("field parity", classic_fields), ("email-code edges", classic_otp)):
                    # A fresh context each time: the field check flips the saved theme.
                    with page_for(browser, base, 1440, theme) as page:
                        with case(f"{theme} Classic {title}"):
                            verify(page, base, f"{theme} 1440px", theme)
                for width, touch in ((1440, False), (390, True)):
                    label = f"{theme} {width}px"
                    with page_for(browser, base, width, theme, touch=touch) as page:
                        with case(f"{label} feed preferences criteria 42/43"):
                            feed_preferences(page, base, label, theme)
                with page_for(browser, base, 1440, theme, reduced=True) as page:
                    with case(f"{theme} reduced motion criterion 17"):
                        navigate(page, url, ".ui-skl")
                        motion(page, theme + " reduced motion", reduced=True)
    finally:
        server.shutdown()
        server.server_close()
    print(f"\n{len(failures)} failures in {counted[0]} checks")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
