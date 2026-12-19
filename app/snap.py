"""Render the static prototype bundle to desktop and mobile screenshots."""

import argparse
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import stat
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlencode

from playwright.sync_api import Browser, BrowserType, Error, Page, sync_playwright

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist-prototype"
FEATURES = ROOT.parent / "docs" / "specs" / "features"
VIEWPORTS = {"desktop": {"width": 1440, "height": 900}, "mobile": {"width": 390, "height": 844}}
TIMEOUT_MS = 10_000
READY = "[data-prototype-ready]"
FAILURE = "[data-prototype-error]"
SCREENSHOT_NAME = re.compile(r'[^/\\:*?"<>|]+--[^/\\:*?"<>|]+--(?:desktop|mobile)\.png')


class SnapshotError(Exception):
    pass


class InvalidOutputError(SnapshotError):
    pass


class StaticBundle(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def end_headers(self):
        # Allow local HTTP connections while Chromium blocks WebSocket handshakes.
        self.send_header("Content-Security-Policy", f"connect-src http://127.0.0.1:{self.server.server_port}")
        super().end_headers()


@contextmanager
def serve(bundle: Path):
    handler = partial(StaticBundle, directory=str(bundle))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            worker.join()


def launch(chromium: BrowserType) -> Browser:
    args = [
        "--no-proxy-server",
        "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
        "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
    ]
    for channel in ("chrome", "msedge"):
        try:
            return chromium.launch(channel=channel, args=args)
        except Error:
            pass
    try:
        return chromium.launch(args=args)
    except Error as exc:
        raise SnapshotError(f"Could not launch Chrome, Edge or Playwright Chromium: {exc}") from exc


def read_screens(page: Page, origin: str, feature: str) -> dict[str, list[str]] | None:
    page.goto(f"{origin}/prototype.html", wait_until="domcontentloaded")
    page.wait_for_function("() => window.__EB_PROTOTYPES__ !== undefined")
    return page.evaluate(
        "feature => Object.hasOwn(window.__EB_PROTOTYPES__, feature) "
        "? window.__EB_PROTOTYPES__[feature] : null",
        feature,
    )


def capture(
    page: Page, origin: str, feature: str, screen: str, state: str, size: str, destination: Path,
) -> None:
    """Save a full-page PNG for one prototype state, or raise SnapshotError."""
    query = urlencode({"feature": feature, "screen": screen, "state": state})
    try:
        page.set_viewport_size(VIEWPORTS[size])
        page.goto(f"{origin}/prototype.html?{query}", wait_until="domcontentloaded")
        marker = page.wait_for_function(
            "([ready, error]) => document.querySelector(error) || document.querySelector(ready)",
            arg=[READY, FAILURE],
        )
        error = marker.evaluate(
            "(element, selector) => element.matches(selector) ? element.textContent : null",
            FAILURE,
        )
        if error is not None:
            raise SnapshotError(error.strip() or "Prototype reported a render error")
        page.screenshot(path=destination, full_page=True, animations="disabled")
    except (Error, SnapshotError) as exc:
        raise SnapshotError(f"{screen} / {state} / {size}: {exc}") from exc


def previous_screenshots(output: Path) -> list[Path]:
    if output.is_symlink():
        raise InvalidOutputError(f"Output must be a directory: {output}")
    if not output.exists():
        return []
    if not output.is_dir() or output.resolve() != output:
        raise InvalidOutputError(f"Output must be a directory: {output}")

    files = list(output.iterdir())
    for file in files:
        if not SCREENSHOT_NAME.fullmatch(file.name) or not stat.S_ISREG(file.lstat().st_mode):
            raise InvalidOutputError(f"Output contains an entry that is not a snapshot file: {file}")
    return files


def replace_output(stage: Path, output: Path) -> None:
    if not output.exists():
        stage.rename(output)
        return

    # Keep the previous set outside the automatically cleaned staging folder
    # so it can be recovered even if restoring its name fails.
    backup = stage.parent.with_name(f"{stage.parent.name}-previous")
    output.rename(backup)
    try:
        # Check the moved directory for changes made during capture.
        files = previous_screenshots(backup)
        stage.rename(output)
    except (OSError, InvalidOutputError):
        try:
            backup.rename(output)
        except OSError as exc:
            raise SnapshotError(f"Could not restore output. Previous screenshots are at {backup}") from exc
        raise
    for file in files:
        file.unlink()
    backup.rmdir()


def snapshot(page: Page, origin: str, feature: str, screens: dict[str, list[str]], output: Path) -> int:
    if not screens:
        raise SnapshotError(f"Prototype {feature} has no screens")

    filenames = set()
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".snap-", dir=output.parent) as scratch:
        stage = Path(scratch) / "screens"
        stage.mkdir()
        for screen, states in screens.items():
            if not states:
                raise SnapshotError(f"Screen {screen} has no states")
            for state in states:
                if not screen or not state or any(char in screen + state for char in '/\\:*?"<>|'):
                    raise SnapshotError(f"Invalid screenshot name for {screen!r} / {state!r}")
                for size in VIEWPORTS:
                    filename = f"{screen}--{state}--{size}.png"
                    if filename.casefold() in filenames:
                        raise SnapshotError(f"Duplicate screenshot name: {filename}")
                    capture(page, origin, feature, screen, state, size, stage / filename)
                    filenames.add(filename.casefold())
        replace_output(stage, output)
    return len(filenames)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("feature")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    if args.feature == "example" and args.out is None:
        parser.error("example requires --out")
    if not (DIST / "prototype.html").is_file():
        print("Missing dist-prototype/prototype.html. Run npm run build:prototype.", file=sys.stderr)
        return 2

    try:
        output = args.out or FEATURES / args.feature / "design" / "screens"
        output = output.parent.resolve() / output.name
        if output == ROOT or output in ROOT.parents:
            raise InvalidOutputError(f"Output cannot contain the app: {output}")
        previous_screenshots(output)

        with serve(DIST) as origin, sync_playwright() as playwright:
            browser = launch(playwright.chromium)
            try:
                context = browser.new_context(service_workers="block", device_scale_factor=1)
                context.route(
                    "**/*",
                    lambda route: route.continue_() if route.request.url.startswith(f"{origin}/") else route.abort(),
                )
                page = context.new_page()
                page.set_default_timeout(TIMEOUT_MS)
                screens = read_screens(page, origin, args.feature)
                if screens is None:
                    print(f"Unknown prototype feature: {args.feature}", file=sys.stderr)
                    return 2

                count = snapshot(page, origin, args.feature, screens, output)
            finally:
                browser.close()
    except InvalidOutputError as exc:
        print(f"Snapshot refused: {exc}", file=sys.stderr)
        return 2
    except (Error, OSError, SnapshotError) as exc:
        print(f"Snapshot failed: {exc}", file=sys.stderr)
        return 1

    print(f"Captured {count} screenshots in {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
