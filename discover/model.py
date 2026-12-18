"""Small language-model adapter for OpenRouter chat completions, configured from the server environment.

The key is read once and used only as a request header. Nothing here logs the key, and
errors carry fixed messages so neither keys nor page text can leak.
"""

import json
from urllib.request import Request, urlopen

DEFAULT_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash-1214"
MAX_TOKENS = 16000  # reasoning tokens count against this budget
TITLE = "earsburning"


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

    def complete(self, system, user, max_tokens=MAX_TOKENS):
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {self._key}", "X-Title": TITLE}
        body = {"model": self.model_id, "max_tokens": max_tokens,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        try:
            reply = self.post(self.url, headers, body, self.timeout)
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
