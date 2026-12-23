"""Browser check of button heights in action rows and groups (#341).

Run `npm run build` first, then `python verify_groups.py` from design-system/.
Needs the same tools as verify.py, whose server and page helpers it reuses.
"""

import sys

from playwright.sync_api import sync_playwright

from verify import DIST, THEMES, new_page, serve

WIDTHS = (1440, 390)  # 390 px gets touch emulation, so a coarse pointer.
GROUPS = (
    ".post-actions", ".reply-actions", ".copy-popup .toast", ".notice-actions", ".tray-foot",
    ".settings-actions", ".form-actions", ".billing-actions", ".ui-est__action", ".page-head-actions",
)
PAGES = ("foundations", "components", "discover-parts", "screens", "app-parts", "app-screens")
# Groups that must be found, so a changed catalog cannot silently empty the check.
EXPECTED = {
    "components": (".notice-actions", ".tray-foot"),
    "discover-parts": (".post-actions", ".reply-actions"),
    "screens": (".notice-actions",),
}

failures: list[str] = []
counted = [0]


def check(ok, message):
    counted[0] += 1
    if not ok:
        failures.append(message)
        print("  FAIL", message)


MEASURE_JS = """
selectors => {
  const visible = el => {
    const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    return r.width > 2 && r.height > 2 && s.display !== 'none' && s.visibility !== 'hidden';
  };
  return selectors.flatMap(group => [...document.querySelectorAll(group)].flatMap((el, index) => {
    const buttons = [...el.querySelectorAll(':scope > .button:not(.icon-button)')].filter(visible);
    const min = el.matches('.post-actions, .reply-actions, .copy-popup .toast') ? 1 : 2;
    if (!visible(el) || buttons.length < min) return [];
    return [{
      group, index,
      heights: buttons.map(b => Math.round(b.getBoundingClientRect().height * 2) / 2),
      labels: buttons.map(b => b.textContent.trim()),
    }];
  }));
}
"""


def measure_groups(page, selectors):
    return page.evaluate(MEASURE_JS, list(selectors))


def faults(group, coarse):
    heights = group["heights"]
    found = []
    if len(set(heights)) > 1:
        found.append("unequal heights")
    if coarse and min(heights) < 44:
        found.append("below 44 on touch")
    if not coarse and not set(heights) <= {28, 32, 40, 44}:
        found.append("not a control height")
    return found


def describe(group):
    return ", ".join(f"'{label}' {height}px" for label, height in zip(group["labels"], group["heights"]))


def button(label, variant="secondary", size="md", extra="", attrs="", inner=""):
    size_class = "" if size == "md" else f" button-{size}"
    return (f'<button type="button" class="button hit button-{variant}{size_class} {extra}" {attrs}>'
            f"{inner}{label}</button>")


ICON = '<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 8h10" stroke="currentColor"/></svg>'


def icon_button():
    return f'<button type="button" class="button hit button-ghost icon-button" aria-label="Close">{ICON}</button>'


def notice(*buttons, style=""):
    return (f'<div class="notice notice-info" style="{style}"><div class="notice-body">'
            f'<div class="notice-actions">{"".join(buttons)}</div></div></div>')


def row(css, *buttons):
    return f'<div class="{css}">{"".join(buttons)}</div>'


def empty(*buttons):
    return f'<div class="ui-est"><div class="ui-est__action">{"".join(buttons)}</div></div>'


# name: (markup, group selector, button count, height with a fine pointer)
FIXTURES = {
    "small and default notice": (notice(button("Small", size="sm"), button("Default", "primary")), ".notice-actions", 2, 40),
    "wrapping notice": (notice(button("Select the text", size="sm"), button("Open the thread (new tab)"),
                               button("Replied to the post", "ghost", "lg"), style="width: 240px"), ".notice-actions", 3, 40),
    "all-small notice": (notice(button("Keep my text", size="sm"), button("Replace", "primary", "sm")), ".notice-actions", 2, 32),
    "mixed post bar": (row("post-actions", button("Skip", "ghost", "sm"), button("Reply", "primary")), ".post-actions", 2, 32),
    "dialog footer": (row("settings-actions", button("Reset", "ghost", "sm"), button("Cancel", "ghost", "sm"),
                          button("Save changes", "primary")), ".settings-actions", 3, 40),
    "form actions": (row("form-actions", button("Cancel", "ghost", "sm"), button("Delete", "danger", "xs"),
                         button("Save product", "primary", "lg")), ".form-actions", 3, 40),
    "two-button empty state": (empty(button("Show all", size="sm"), button("Edit preferences", "primary")),
                               ".ui-est__action", 2, 40),
    "page header": (row("page-head-actions", button("Export", "ghost", "sm"), button("Add", "primary")),
                    ".page-head-actions", 2, 40),
    "loading button": (row("reply-actions", button("Drafting…", size="sm", extra="is-loading",
                                                   attrs='aria-disabled="true" aria-busy="true"',
                                                   inner='<span class="spinner" aria-hidden="true"></span>'),
                           button("Stop", "ghost", "sm")), ".reply-actions", 2, 32),
    "aria-disabled button": (row("form-actions", button("Add phrase", size="sm", attrs='aria-disabled="true"'),
                                 button("Save", "primary")), ".form-actions", 2, 40),
    "icon and label button": (notice(button("Open post", size="sm", inner=ICON), button("Replied", "primary")),
                              ".notice-actions", 2, 40),
    "variant swap": (row("reply-actions", button("Cancel", "ghost", "sm"),
                         button("Draft with AI", "primary", "sm", extra="swap")), ".reply-actions", 2, 32),
}

LONE_ROWS = {
    ".notice-actions": lambda b: notice(b),
    ".ui-est__action": lambda b: empty(b),
    ".form-actions": lambda b: row("form-actions", b),
    ".tray-foot": lambda b: row("tray-foot", b),
    ".page-head-actions": lambda b: row("page-head-actions", b),
}


def inject(page, blocks):
    """Show only the given markup, styled by the built stylesheet."""
    page.evaluate(
        """blocks => {
          document.getElementById('root').style.display = 'none';
          const host = document.createElement('div');
          host.style.cssText = 'display: grid; gap: 16px; padding: 16px';
          host.innerHTML = blocks.map(([name, html]) => `<div data-fixture="${name}">${html}</div>`).join('');
          document.body.append(host);
        }""",
        list(blocks),
    )


def open_page(page, base, name, theme):
    page.goto("about:blank")  # A hash change alone would keep injected fixtures.
    page.goto(f"{base}#/{name}?theme={theme}")
    page.wait_for_selector(".catalog-main h1")
    page.evaluate("document.fonts.ready")
    check(page.evaluate("document.documentElement.dataset.theme") == theme, f"{name} {theme}: theme not applied")


def catalog_groups(page, base, context, theme, coarse):
    for name in PAGES:
        open_page(page, base, name, theme)
        groups = measure_groups(page, GROUPS)
        found = {g["group"] for g in groups}
        for selector in EXPECTED.get(name, ()):
            check(selector in found, f"{name} {context}: no group {selector} to measure")
        for group in groups:
            problems = faults(group, coarse)
            check(not problems, f"{name} {context} {group['group']}[{group['index']}]: "
                                f"{', '.join(problems)}: {describe(group)}")


def fixtures(page, base, context, theme, coarse):
    open_page(page, base, "foundations", theme)
    inject(page, [(name, spec[0]) for name, spec in FIXTURES.items()])

    def verify(name, when=""):
        _, selector, count, fine = FIXTURES[name]
        expected = 44 if coarse else fine
        groups = measure_groups(page, [f'[data-fixture="{name}"] {selector}'])
        label = f"fixture '{name}'{when} {context} {selector}"
        if len(groups) != 1 or len(groups[0]["heights"]) != count:
            check(False, f"{label}: expected one group of {count} buttons, got {groups}")
            return
        check(groups[0]["heights"] == [expected] * count, f"{label}: expected {expected}px: {describe(groups[0])}")

    for name in FIXTURES:
        verify(name)
    lines = page.locator('[data-fixture="wrapping notice"] .button').evaluate_all(
        "buttons => new Set(buttons.map(b => b.offsetTop)).size")
    check(lines > 1, f"fixture 'wrapping notice' {context}: the buttons did not wrap")
    page.locator(".swap").evaluate("b => b.classList.replace('button-primary', 'button-ghost')")
    verify("variant swap", " after primary to ghost")


def negatives(page, base, context, theme):
    open_page(page, base, "foundations", theme)
    sizes = {"sm": 32, "md": 40}
    inject(page, [(f"lone {size} {selector}", wrap(button("Alone", size=size)))
                  for selector, wrap in LONE_ROWS.items() for size in sizes])
    for selector in LONE_ROWS:
        for size, expected in sizes.items():
            height = page.locator(f'[data-fixture="lone {size} {selector}"] .button').bounding_box()["height"]
            check(height == expected, f"lone {size} button in {selector} {context}: {height}px, expected {expected}px")

    # The default 40 px icon button must not follow its group's 32 or 40 px rule out of square.
    open_page(page, base, "foundations", theme)
    inject(page, [
        ("square post bar", row("post-actions", icon_button(), button("Reply", "primary", "sm"))),
        ("square form", row("form-actions", icon_button(), button("Cancel", "ghost", "sm"), button("Save", "primary"))),
    ])
    for name in ("square post bar", "square form"):
        box = page.locator(f'[data-fixture="{name}"] .icon-button').bounding_box()
        check(box["width"] == box["height"] == 40,
              f"icon button in {name} {context}: {box['width']}x{box['height']}px, expected 40px square")

    open_page(page, base, "components", theme)
    specimen = page.locator(".specimen-row").filter(has=page.locator(".specimen-label", has_text="Sizes"))
    heights = specimen.locator(".button").evaluate_all("bs => bs.map(b => b.getBoundingClientRect().height)")
    check(heights == [44, 40, 32, 28], f"catalog size specimen {context}: {heights}, expected 44, 40, 32, 28")


def self_test(page, base, context, theme):
    """Without the group rules, the measuring function must report the mixed fixtures."""
    open_page(page, base, "foundations", theme)
    inject(page, [(name, spec[0]) for name, spec in FIXTURES.items()])
    # The build bundles the stylesheets; only action-groups.css uses the --action- properties.
    disabled = page.evaluate("""() => {
      let count = 0;
      const walk = rules => [...rules].forEach(rule => {
        if (rule.style && rule.style.cssText.includes('--action-')) { rule.style.cssText = ''; count++; }
        if (rule.cssRules) walk(rule.cssRules);
      });
      [...document.styleSheets].forEach(sheet => walk(sheet.cssRules));
      return count;
    }""")
    check(disabled > 0, f"self-test {context}: no action-groups.css rule found to disable")
    mismatched = [g for g in measure_groups(page, GROUPS) if len(set(g["heights"])) > 1]
    check(bool(mismatched), f"self-test {context}: checker cannot detect unequal heights")


def main():
    if not (DIST / "index.html").exists():
        sys.exit("Run `npm run build` first.")
    server, base = serve()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        for theme in THEMES:
            for width in WIDTHS:
                ctx, page, errors = new_page(browser, width, theme)
                coarse = page.evaluate("matchMedia('(pointer: coarse)').matches")
                context = f"{width}px {'coarse' if coarse else 'fine'} {theme}"
                print(context)
                check(coarse == (width < 600), f"{context}: unexpected pointer type")
                catalog_groups(page, base, context, theme, coarse)
                fixtures(page, base, context, theme, coarse)
                if not coarse:
                    negatives(page, base, context, theme)
                check(not errors, f"{context}: console {errors[:3]}")
                ctx.close()
                if not coarse:
                    ctx, page, errors = new_page(browser, width, theme)
                    self_test(page, base, context, theme)
                    check(not errors, f"self-test {context}: console {errors[:3]}")
                    ctx.close()
        browser.close()
    server.shutdown()
    if failures:
        print(f"\n{len(failures)} of {counted[0]} check(s) failed")
        for failure in failures:
            print("  -", failure)
        sys.exit(1)
    print(f"\nAll {counted[0]} group height checks passed")


if __name__ == "__main__":
    main()
