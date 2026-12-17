"""Small language-model adapter configured from the server environment.

The key is read once and used only as a request header. Nothing here logs, and
errors carry fixed messages so neither keys nor page text can leak.
"""

import json
from urllib.request import Request, urlopen

DEFAULT_URL = "https://api.anthropic.com/v1/messages"
VERSION = "2023-06-01"
MAX_TOKENS = 16000  # thinking tokens count against this budget


class ModelError(Exception):
    """The model call failed or returned unusable output."""


def _post(url, headers, body, timeout):
    request = Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    with urlopen(request, timeout=timeout) as response:
        return json.loads(response.read(1_000_000))


class Model:
    def __init__(self, model_id, key, url=DEFAULT_URL, post=_post, timeout=120):
        self.model_id, self.url, self.post, self.timeout = model_id, url, post, timeout
        self._key = key

    def __repr__(self):
        return f"Model({self.model_id!r})"

    @classmethod
    def from_env(cls, environ):
        """The configured model, or None when the model ID or key is missing."""
        model_id, key = (environ.get("EB_MODEL_ID") or "").strip(), (environ.get("EB_MODEL_KEY") or "").strip()
        if not model_id or not key:
            return None
        return cls(model_id, key, url=(environ.get("EB_MODEL_URL") or "").strip() or DEFAULT_URL)

    def complete(self, system, user, max_tokens=MAX_TOKENS):
        headers = {"content-type": "application/json", "x-api-key": self._key, "anthropic-version": VERSION}
        body = {"model": self.model_id, "max_tokens": max_tokens, "system": system,
                "messages": [{"role": "user", "content": user}]}
        try:
            reply = self.post(self.url, headers, body, self.timeout)
            stop = reply.get("stop_reason")
            text = "".join(part["text"] for part in reply["content"] if part.get("type") == "text")
        except Exception:
            raise ModelError("The model request failed") from None
        if stop == "max_tokens":
            raise ModelError("The model ran out of output budget")
        if stop == "refusal":
            raise ModelError("The model declined the request")
        if not text.strip():
            raise ModelError("The model returned no text")
        return text
