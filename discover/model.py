"""Small language-model adapter for OpenRouter chat completions, configured from the server environment.

The key is read once and used only as a request header. Nothing here logs the key, and
errors carry fixed messages so neither keys nor page text can leak.
"""

import ipaddress
import json
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

DEFAULT_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash-1214"
MAX_TOKENS = 16000  # reasoning tokens count against this budget
TITLE = "earsburning"
SEARCH_TIMEOUT = 30
SEARCH_MAX_RESULTS = 15
SEARCH_MAX_TOKENS = 2000
SEARCH_SYSTEM = (
    "You find direct software or service competitors for a product using web search. "
    "Reply with one JSON object and nothing else: {\"competitors\": [{\"name\": \"...\", \"url\": \"https://...\"}]}. "
    "Include only real competitors with their official http or https website URL from the search results. "
    "Exclude the product itself, review blogs, directories, and social media profiles. "
    "If no suitable competitors are found, reply with {\"competitors\": []}."
)


def normalize_domain(value):
    """Normalize a URL or hostname for case-, www.-, and trailing-dot-insensitive comparison."""
    if not isinstance(value, str):
        return ""
    text = value.strip()
    if not text:
        return ""
    host = urlsplit(text).hostname if "://" in text else text
    if not host:
        return ""
    host = host.strip().lower().rstrip(".")
    return host.removeprefix("www.")


def is_safe_public_url(url):
    """Return True if url is a public http(s) URL without credentials or private/local hosts."""
    if not isinstance(url, str):
        return False
    text = url.strip()
    if not text or len(text) > 500 or any(ch.isspace() for ch in text):
        return False
    try:
        parts = urlsplit(text)
    except ValueError:
        return False
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password:
        return False
    host = parts.hostname.rstrip(".").lower()
    if not host or host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        return False
    try:
        if not ipaddress.ip_address(host.split("%")[0]).is_global:
            return False
    except ValueError:
        if "." not in host:
            return False
    return True


def normalize_competitors(raw_items, *, exclude_hosts=(), cited_domains=None, limit=SEARCH_MAX_RESULTS,
                          name_max=80):
    """Normalize, validate, deduplicate (by domain and name.casefold()), and cap competitor items."""
    if not isinstance(raw_items, list):
        return None
    excluded = {normalize_domain(h) for h in exclude_hosts}
    excluded.discard("")
    items, seen_domains, seen_names = [], set(), set()
    for entry in raw_items:
        if not isinstance(entry, dict):
            continue
        raw_name = entry.get("name")
        raw_url = entry.get("url")
        if not isinstance(raw_name, str) or not isinstance(raw_url, str):
            continue
        name = " ".join(raw_name.split())
        if not name:
            continue
        if len(name) > name_max:
            name = name[:name_max].rstrip()
        if not name:
            continue
        url = raw_url.strip()
        if not is_safe_public_url(url):
            continue
        domain = normalize_domain(url)
        if not domain or domain in excluded:
            continue
        if cited_domains is not None and domain not in cited_domains:
            continue
        name_key = name.casefold()
        if domain in seen_domains or name_key in seen_names:
            continue
        seen_domains.add(domain)
        seen_names.add(name_key)
        items.append({"name": name, "url": url})
        if len(items) >= limit:
            break
    return items


class ModelError(Exception):
    """The model call failed or returned unusable output."""


def _post(url, headers, body, timeout):
    request = Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    with urlopen(request, timeout=timeout) as response:
        return json.loads(response.read(1_000_000))


def _secret(environ):
    """The key from Secrets Manager when OPENROUTER_SECRET_ID is set, else None. Never prints the value."""
    secret_id = (environ.get("OPENROUTER_SECRET_ID") or "").strip()
    if not secret_id:
        return None
    from . import aws_secrets
    try:
        return aws_secrets.Client(environ=environ).get(secret_id).strip() or None
    except Exception:
        print("The OpenRouter key could not be read from Secrets Manager; AI drafts are off", flush=True)
        return None


class Model:
    def __init__(self, model_id, key, url=DEFAULT_URL, post=_post, timeout=120):
        self.model_id, self.url, self.post, self.timeout = model_id, url, post, timeout
        self._key = key

    def __repr__(self):
        return f"Model({self.model_id!r})"

    @classmethod
    def from_env(cls, environ):
        """The configured model, or None when no OpenRouter key is available."""
        key = (environ.get("OPENROUTER_API_KEY") or "").strip() or _secret(environ)
        if not key:
            return None
        return cls((environ.get("EB_MODEL_ID") or "").strip() or DEFAULT_MODEL, key,
                   url=(environ.get("EB_MODEL_URL") or "").strip() or DEFAULT_URL)

    def _headers(self):
        return {"Content-Type": "application/json", "Authorization": f"Bearer {self._key}", "X-Title": TITLE}

    def complete(self, system, user, max_tokens=MAX_TOKENS):
        body = {"model": self.model_id, "max_tokens": max_tokens,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        try:
            reply = self.post(self.url, self._headers(), body, self.timeout)
            choice = reply["choices"][0]
            finish = choice.get("finish_reason")
            text = choice["message"].get("content") or ""
            if not isinstance(text, str):
                raise TypeError
        except Exception:
            raise ModelError("The model request failed") from None
        if finish == "length":
            raise ModelError("The model ran out of output budget")
        if not text.strip():
            raise ModelError("The model returned no text")
        return text

    @staticmethod
    def _cited_domains(reply, message):
        """Extract verified public domains from OpenRouter url_citation annotations and citations."""
        cited = set()
        annotations = message.get("annotations")
        if isinstance(annotations, list):
            for entry in annotations:
                if not isinstance(entry, dict) or entry.get("type") != "url_citation":
                    continue
                citation = entry.get("url_citation")
                url = citation.get("url") if isinstance(citation, dict) else None
                if is_safe_public_url(url):
                    domain = normalize_domain(url)
                    if domain:
                        cited.add(domain)
        citations = reply.get("citations")
        if isinstance(citations, list):
            for url in citations:
                if is_safe_public_url(url):
                    domain = normalize_domain(url)
                    if domain:
                        cited.add(domain)
        return cited

    def search_competitors(self, product, description, *, exclude_hosts=(), max_results=SEARCH_MAX_RESULTS,
                           timeout=SEARCH_TIMEOUT):
        """Find competitors via OpenRouter openrouter:web_search; returns {'status', 'items'}."""
        body = {
            "model": self.model_id,
            "max_tokens": SEARCH_MAX_TOKENS,
            "messages": [
                {"role": "system", "content": SEARCH_SYSTEM},
                {"role": "user", "content": f"Product: {product}\nDescription: {description}"},
            ],
            "tools": [
                {
                    "type": "openrouter:web_search",
                    "parameters": {"engine": "auto", "max_results": max_results},
                }
            ],
        }
        try:
            reply = self.post(self.url, self._headers(), body, min(self.timeout, timeout))
            choice = reply["choices"][0]
            finish = choice.get("finish_reason")
            message = choice["message"]
            text = message.get("content") or ""
            if not isinstance(text, str) or finish == "length" or not text.strip():
                return {"status": "failed", "items": []}
        except Exception:
            return {"status": "failed", "items": []}
        cited = self._cited_domains(reply, message)
        has_tool_calls = isinstance(message.get("tool_calls"), list) and bool(message.get("tool_calls"))
        if not cited and not has_tool_calls:
            return {"status": "failed", "items": []}
        start, end = text.find("{"), text.rfind("}")
        try:
            data = json.loads(text[start:end + 1])
        except (ValueError, TypeError):
            return {"status": "failed", "items": []}
        if not isinstance(data, dict):
            return {"status": "failed", "items": []}
        raw_competitors = data.get("competitors")
        items = normalize_competitors(raw_competitors, exclude_hosts=exclude_hosts, cited_domains=cited,
                                      limit=max_results)
        if items is None:
            return {"status": "failed", "items": []}
        if items:
            return {"status": "found", "items": items}
        return {"status": "empty", "items": []}
