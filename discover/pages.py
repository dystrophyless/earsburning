"""Fetch the public text of one product page: no crawling, bounded size and time."""

import ipaddress
import socket
from html.parser import HTMLParser
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

MAX_BYTES = 300_000
MAX_TEXT = 8_000
TIMEOUT = 8
REDIRECTS = 3


class PageError(Exception):
    """The page could not be fetched; the message never contains page text."""


def check_url(url):
    """Allow only public http(s) hosts so the server cannot be pointed at internal services."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password:
        raise PageError("Use a public http or https address")
    try:
        port = parts.port
        addresses = {info[4][0] for info in socket.getaddrinfo(parts.hostname, port or 443, type=socket.SOCK_STREAM)}
    except (OSError, ValueError):
        raise PageError("Could not resolve the address") from None
    for address in addresses:
        if not ipaddress.ip_address(address.split("%")[0]).is_global:
            raise PageError("Use a public http or https address")


class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "template", "svg", "head"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.depth = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.depth += 1

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.depth:
            self.depth -= 1

    def handle_data(self, data):
        if not self.depth:
            self.parts.append(data)


def extract_text(html):
    parser = _Text()
    parser.feed(html)
    parser.close()
    return " ".join(" ".join(parser.parts).split())[:MAX_TEXT]


class _Checked(HTTPRedirectHandler):
    max_redirections = REDIRECTS

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        try:
            check_url(newurl)
        except PageError as error:
            raise URLError(str(error)) from None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url):
    """Return the visible text of one page, or raise PageError."""
    check_url(url)
    request = Request(url, headers={"User-Agent": "earsburning-discover", "Accept": "text/html,text/plain"})
    try:
        with build_opener(_Checked).open(request, timeout=TIMEOUT) as response:
            kind = (response.headers.get_content_type() or "").lower()
            if kind not in ("text/html", "text/plain", "application/xhtml+xml"):
                raise PageError("The address is not a web page")
            raw = response.read(MAX_BYTES)
            charset = response.headers.get_content_charset() or "utf-8"
    except PageError:
        raise
    except (OSError, ValueError):
        raise PageError("Could not fetch the page") from None
    try:
        text = raw.decode(charset, errors="replace")
    except LookupError:
        text = raw.decode("utf-8", errors="replace")
    text = extract_text(text) if kind != "text/plain" else " ".join(text.split())[:MAX_TEXT]
    if not text:
        raise PageError("The page has no text")
    return text
