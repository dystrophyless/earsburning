from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from playwright.sync_api import sync_playwright
import pilot


def verify(path, browser):
    pilot.initialize(path)
    codes = pilot.issue(path, 2)
    server = pilot.ThreadingHTTPServer(("127.0.0.1", 0), pilot.Handler)
    server.path = path
    Thread(target=server.serve_forever, daemon=True).start()
    origin = "http://127.0.0.1:%d" % server.server_port
    page = browser.new_page(reduced_motion="reduce")
    page.set_default_timeout(3500)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "response", lambda r: errors.append(str(r.status)) if r.status >= 400 else None
    )
    page.on(
        "request",
        lambda r: errors.append(r.url)
        if not r.url.startswith(origin) and r.url.startswith("http")
        else None,
    )
    for width in (320, 390, 768, 1280):
        page.set_viewport_size({"width": width, "height": 820})
        page.goto(origin + f"/?width={width}#pricing")
        page.evaluate("document.fonts.ready")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert page.locator(".prices .btn").evaluate_all(
            "els=>els.every(e=>e.scrollWidth<=e.clientWidth+1)"
        )
        assert page.locator("#pricing details").count() == 0
        assert page.evaluate(
            "matchFor(profiles[0],0).matches && !matchFor(profiles[0],1).matches"
        )
        assert page.evaluate("matchFor({...profiles[0],freeLimit:15},1).matches")
        assert page.evaluate("!matchFor({...profiles[0],freeLimit:6},0).matches")
        for dialog in ("draft", "update", "freeprompt"):
            page.click(f'[data-show="{dialog}"]')
            assert page.locator(".button-pair").evaluate_all("""groups=>groups.filter(g=>g.offsetWidth).every(g=>{
                const [a,b]=g.children;
                return a.offsetHeight===b.offsetHeight && a.offsetWidth===b.offsetWidth &&
                    [a,b].every(el=>el.scrollWidth<=el.clientWidth+1);
            })""")
            page.keyboard.press("Escape")
        for selector in (".network-strip", ".coverage"):
            group = page.locator(selector)
            assert group.locator(".icons .x, .included .x").count() == 0
            assert group.locator(".x-extra .logo.x").count() == 1
            assert "+$29/mo" in group.locator(".x-extra").inner_text()
            assert group.locator(".x-extra").get_attribute("href") == "#x-monitoring"
        assert page.locator(".network-strip .icons .logo").count() == 3
        assert page.locator(".coverage .included .logo").count() == 4
        assert page.locator(".coverage").evaluate(
            "e => Math.abs(e.getBoundingClientRect().left+e.offsetWidth/2-document.documentElement.clientWidth/2)<2"
        )
        page.click(".network-strip .x-extra")
        assert page.url.endswith("#x-monitoring") and page.locator(
            "#x-monitoring"
        ).evaluate("el=>el.getBoundingClientRect().top<innerHeight")
        assert page.locator("#x-monitoring h3 .logo.x").is_visible()
        assert page.locator(".network-strip .logo.x").evaluate(
            "el => el.getBBox().width>0"
        )

        assert (
            page.locator(
                "#tools-title svg, #tools-title img, .request-row mark"
            ).count()
            == 0
        )
        calendar = page.locator("#features .label svg")
        assert calendar.evaluate("el => el.getBBox().width > 0")
        assert calendar.evaluate(
            "el => getComputedStyle(el).strokeWidth"
        ) == page.locator(".seal svg").first.evaluate(
            "el => getComputedStyle(el).strokeWidth"
        )
        assert page.locator("#faq details").count() == 8
        assert page.locator("#faq svg, #faq img, #faq .logo, #faq .x-mark").count() == 0
        faq_text = page.locator("#faq").text_content()
        assert all(
            name in faq_text
            for name in (
                "Telegram",
                "Slack",
                "Discord",
                "X monitoring",
                "Threads",
                "Buffer",
            )
        )
        assert page.inner_text("#follow-title") == "Know when to jump back in."
        assert page.inner_text(".setup strong") == "Threads"
        assert page.locator(".setup .platform.threads").is_visible()
        assert "Can I schedule a week of posts for free?" in page.inner_text(".setup")
        assert page.locator(".setup mark, .setup u, .request-row u").count() == 0
        assert page.locator(".setup, .request-row > span").evaluate_all(
            "els => els.every(e=>getComputedStyle(e).textDecorationLine==='none')"
        )
        assert page.locator(".request-row > svg.platform").count() == 3
        assert not page.locator(
            '[href*="github.com" i], [action*="github.com" i], #why .plot'
        ).count()
        assert "22 public requests" not in page.locator("body").text_content()
        assert not page.locator("#why a").count()
        for summary in page.locator("#faq summary").all():
            summary.click()
            assert summary.evaluate("el => el.parentElement.open")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        for card in page.locator(".request-row").all():
            card.click()
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            assert card.get_attribute("aria-pressed") == "true"
            assert card.inner_text() in page.inner_text(".setup")
            assert (
                page.locator(
                    ".request-row span svg, .reply-source svg, .suggestion svg, .outcomes svg, .hot p svg, .advice svg, #update .context p svg"
                ).count()
                == 0
            )
            assert page.locator(".setup svg").count() == 1
            page.locator(".outcomes button").last.click()
            assert page.inner_text(".hot h3") == "No alert"
            assert page.locator(".hot p svg, .advice svg, .outcomes svg").count() == 0
            assert page.is_visible(".hot .bell-off") and not page.is_visible(
                ".hot button"
            )
            if card.get_attribute("data-product") == "0":
                assert "15 posts" in page.inner_text(
                    ".advice"
                ) and "10" in page.inner_text(".advice")
            page.locator(".outcomes button").first.click()
            assert page.inner_text(".hot h3") == "You get an alert"
            assert page.is_visible(".hot .bell-on") and page.is_visible(".hot button")
            if card.get_attribute("data-product") == "0":
                assert "7 posts" in page.inner_text(
                    ".advice"
                ) and "10" in page.inner_text(".advice")
        page.click("[data-show=freeprompt]")
        assert page.is_visible("#prompt-text")
        page.keyboard.press("Escape")
        expected = ["Email", "Telegram", "Slack", "Discord", "Webhooks"]
        for i, count in enumerate((2, 5)):
            icons = page.locator(".channels").nth(i).locator(".channel")
            assert (
                icons.evaluate_all("els => els.map(el => el.ariaLabel)")
                == expected[:count]
            )
            assert icons.evaluate_all("""els => els.every(e => {
                const style = getComputedStyle(e);
                const glyph = e.querySelector('svg').getBoundingClientRect();
                const layout = e.getBoundingClientRect();
                return layout.height >= 32 && layout.width >= 18 &&
                    glyph.width >= 13 && glyph.width <= 19 &&
                    layout.top === els[0].getBoundingClientRect().top &&
                    getComputedStyle(e, '::before').content === 'none' &&
                    style.borderWidth === '0px' && style.boxShadow === 'none' &&
                    style.backgroundColor === 'rgba(0, 0, 0, 0)';
            })""")
            for icon in icons.all():
                icon.focus()
                assert (
                    icon.evaluate("el => getComputedStyle(el, '::after').visibility")
                    == "visible"
                )
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert page.locator(".prices").evaluate(
            "table => table.scrollWidth <= table.clientWidth + 1"
        )
        page.click('[data-name="Starter"]')
        assert page.inner_text("#plan-price") == "$19/mo"
        assert page.locator("#review .addon-title .logo.x").is_visible()
        page.select_option("#preferred", "X")
        assert page.is_visible("#x-hint") and not page.is_checked("#add-x")
        assert page.inner_text("#plan-price") == "$19/mo"
        page.check("#add-x")
        assert (
            not page.is_visible("#x-hint")
            and page.inner_text("#plan-price") == "$48/mo"
        )
        page.uncheck("#add-x")
        page.select_option("#preferred", "")
        assert not page.is_visible("#x-hint")
        assert page.locator("#reserve").evaluate("e => e.scrollWidth <= e.clientWidth")
        page.check("#addon")
        page.click("#more")
        page.click("#less")
        page.click("#less")
        assert not page.is_checked("#addon")
        page.keyboard.press("Escape")
        assert not page.locator("#reserve").is_visible()
    for plan, base in (("Starter", 19), ("Pro", 39)):
        for x in [False, True]:
            for extras in [0, 1, 2]:
                page.goto(origin + f"/?test={plan}{x}{extras}#pricing")
                page.click('[data-name="' + plan + '"]')
                if x:
                    page.check("#add-x")
                if extras:
                    page.check("#addon")
                if extras == 2:
                    page.click("#more")
                expected = "$" + str(base + 29 * x + 15 * extras)
                assert page.inner_text("#plan-price") == expected + "/mo", (
                    expected,
                    page.inner_text("#plan-price"),
                )
                assert page.inner_text("#continue-plan").endswith(expected + "/month")
                page.click("#continue-plan")
                assert expected + "/month" in page.inner_text("#choice")
                assert page.locator("#choice .logo.x").count() == int(x)
                assert not page.is_visible("#invitation")
                page.click("#reveal [data-close]")
    for pid, plan, x, extra in [
        (0, "Starter", False, False),
        (0, "Pro", True, False),
        (1, "Pro", True, True),
    ]:
        page.goto(origin + "/?p=" + codes[pid])
        page.click('nav [href="#pricing"]')
        page.wait_for_timeout(160)
        page.click('[data-name="' + plan + '"]')
        if x:
            page.check("#add-x")
        if extra:
            page.check("#addon")
        page.select_option("#preferred", "X" if x else "Reddit")
        page.click("#continue-plan")
        assert page.is_visible("#invitation")
        page.click("#reveal [data-close]")
        page.wait_for_load_state("networkidle")
    # Exercise copy actions without replacing the user's system clipboard.
    page.evaluate("""Object.defineProperty(navigator,'clipboard',{
        value:{writeText:async text=>{window.copiedText=text}}
    })""")
    for name in ("draft", "update", "freeprompt"):
        page.click(f'[data-show="{name}"]')
        dialog = page.locator("#" + name)
        field = dialog.locator("textarea")
        field.fill("Edited " + name)
        dialog.locator("[data-copy]").click()
        assert page.evaluate("window.copiedText") == "Edited " + name
        assert "copied" in dialog.locator('[role="status"]').inner_text()
        field.fill("Changed")
        assert not dialog.locator('[role="status"]').inner_text()
        dialog.locator("[data-close]").click()
    assert not errors, errors
    assert not page.context.cookies()
    assert page.request.get(origin + "/suite-v2.sqlite3").status == 404
    assert (
        page.request.post(origin + "/events/suite-v2", data={"version": "D14"}).status
        == 400
    )
    print("12 prices and 4 widths passed")
    report = pilot.report(path)
    print(report)
    assert report["first_by_monthly_price_usd"] == {19: 1, 83: 1}
    assert (
        report["qualified_visitors"]
        == report["confirmed_any"]
        == report["pricing_seen"]
        == 2
    )
    assert report["first_with_x"] == report["first_starter_19"] == 1
    assert report["preferred_network"] == {"Reddit": 1, "X": 1}
    assert report["excluded_untagged_or_test_opens"] == 16
    page.goto((pilot.ROOT / "index.html").as_uri())
    page.locator(".niches button").last.click()
    assert page.locator(".niches button").last.get_attribute("aria-pressed") == "true"
    page.click("[data-name=Pro]")
    page.check("#add-x")
    page.click("#continue-plan")
    assert "$68/month" in page.inner_text("#choice")
    assert not errors, errors
    server.shutdown()
    server.server_close()


if __name__ == "__main__":
    with TemporaryDirectory() as tmp, sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        try:
            verify(Path(tmp) / "qa.db", browser)
        finally:
            browser.close()
