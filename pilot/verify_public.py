"""Chrome test of the public app using a local transport instead of a public DNS record."""

from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright
from test_public import ORIGIN, serving
import pilot


def run():
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        path = Path(tmp) / "browser.sqlite3"
        with serving(path) as base:
            (code,) = pilot.issue(path, 1)
            browser = pw.chromium.launch(channel="chrome")
            page = browser.new_page(reduced_motion="reduce")
            errors = []

            def forward(route):
                req = route.request
                url = urlsplit(req.url)
                if url.hostname != "pilot.example.com":
                    errors.append(url.hostname)
                    route.abort()
                    return
                headers = {
                    k: v
                    for k, v in req.headers.items()
                    if k in ("content-type", "origin", "sec-fetch-site")
                }
                response = page.request.fetch(
                    base + url.path + ("?" + url.query if url.query else ""),
                    method=req.method,
                    headers=headers,
                    data=req.post_data_buffer,
                )
                if response.status >= 400:
                    errors.append((url.path, response.status))
                route.fulfill(response=response)

            page.route("**/*", forward)
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on(
                "console",
                lambda msg: errors.append(msg.text) if msg.type == "error" else None,
            )
            page.goto(ORIGIN + "/?p=" + code)
            for selector, size in [
                ('link[rel="icon"][type="image/svg+xml"]', None),
                ('link[rel="icon"][type="image/png"]', 32),
                ('link[rel="apple-touch-icon"]', 180),
            ]:
                dimensions = page.locator(selector).evaluate(
                    """async link => {
                        const image = new Image();
                        image.src = link.href;
                        await image.decode();
                        return [image.naturalWidth, image.naturalHeight];
                    }"""
                )
                if size:
                    assert dimensions == [size, size], (selector, dimensions)
            page.click('nav [href="#pricing"]')
            page.click('[data-name="Starter"]')
            page.check("#add-x")
            page.select_option("#preferred", "X")
            page.click("#continue-plan")
            page.wait_for_load_state("networkidle")
            assert "$48/month" in page.inner_text("#choice")
            assert not errors, errors
            browser.close()
        result = pilot.report(path)
        assert result["first_by_monthly_price_usd"] == {48: 1}, result
        assert result["preferred_network"] == {"X": 1}
        print("Chrome + Waitress, local transport: one Starter + X confirmation.")


if __name__ == "__main__":
    run()
