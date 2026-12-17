"""Opt-in upstream fault injection for chaos drills (#207).

Off unless ``EB_FAULT_UPSTREAM=503`` is set in the task environment. Only that
exact value is honoured. The check runs on every request, so removing the
variable restores normal behaviour without code changes.
"""
import io
import os
from urllib.error import HTTPError

ENV = "EB_FAULT_UPSTREAM"


def active():
    return os.environ.get(ENV) == "503"


def guarded(opener):
    """Wrap a urlopen-style callable so external calls return HTTP 503 while the switch is on."""
    def call(request, *args, **kwargs):
        if active():
            url = getattr(request, "full_url", str(request))
            raise HTTPError(url, 503, "Injected upstream fault", {}, io.BytesIO(b""))
        return opener(request, *args, **kwargs)
    return call
