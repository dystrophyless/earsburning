"""Telegram Bot API client for the phone bridge.

The bot token is part of every URL, so errors carry fixed text only and never
chain the failure that caused them.
"""
from __future__ import annotations

from collections.abc import Callable, Sequence
import json
from pathlib import Path
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.telegram.org"
TEXT_LIMIT = 4096
SEND_TIMEOUT = 30
FILE_TIMEOUT = 120
POLL_MARGIN = 10
MAX_RETRY_AFTER = 60
MAX_RESPONSE = 64 * 1024 * 1024
Buttons = Sequence[Sequence[tuple[str, str]]]
Transport = Callable[[str, "bytes | None", "dict[str, str]", float], "tuple[int, bytes]"]


class TelegramError(RuntimeError):
    """A failed call; ``definite`` means Telegram refused it, so nothing happened."""

    def __init__(self, message: str, *, definite: bool = False, retry_after: int | None = None):
        super().__init__(message)
        self.definite = definite
        self.retry_after = retry_after


def _urllib_transport(
    url: str, body: bytes | None, headers: dict[str, str], timeout: float
) -> tuple[int, bytes]:
    request = urllib.request.Request(url, data=body, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read(MAX_RESPONSE)
    except urllib.error.HTTPError as error:
        with error:
            return error.code, error.read(MAX_RESPONSE)


def _json_object(raw: bytes) -> dict:
    try:
        value = json.loads(raw)
    except (ValueError, RecursionError):
        return {}
    return value if isinstance(value, dict) else {}


def _refusal(status: int, raw: bytes) -> TelegramError:
    parameters = _json_object(raw).get("parameters")
    retry_after = parameters.get("retry_after") if isinstance(parameters, dict) else None
    return TelegramError(
        f"telegram request failed with status {int(status)}",
        definite=400 <= status < 500,
        retry_after=retry_after if isinstance(retry_after, int) else None,
    )


def _wait_allowed(error: TelegramError) -> bool:
    if not error.definite or error.retry_after is None:
        return False
    return 0 <= error.retry_after <= MAX_RETRY_AFTER


def _multipart(fields: dict[str, str], filename: str, data: bytes) -> tuple[bytes, str]:
    boundary = secrets.token_hex(16)
    name = "".join("_" if char in '"\\\r\n' else char for char in filename)
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode()
        for key, value in fields.items()
    ]
    header = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="document"; filename="{name}"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n"
    )
    parts += [header.encode("utf-8", "replace"), data, f"\r\n--{boundary}--\r\n".encode()]
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def _markup(buttons: Buttons | None) -> dict:
    keyboard = [
        [{"text": label, "callback_data": data} for label, data in row]
        for row in (buttons or ())
    ]
    return {"inline_keyboard": keyboard}


class Telegram:
    def __init__(self, token: str, transport: Transport | None = None):
        self._token = token
        self._transport = transport or _urllib_transport

    def me(self) -> dict:
        return self._object("getMe", {}, SEND_TIMEOUT)

    def updates(self, offset: int | None, timeout: int) -> list[dict]:
        params: dict = {"timeout": timeout, "allowed_updates": ["message", "callback_query"]}
        if offset is not None:
            params["offset"] = offset
        result = self._call("getUpdates", params, timeout + POLL_MARGIN)
        if not isinstance(result, list):
            raise TelegramError("telegram returned an invalid response")
        return result

    def send_text(self, chat_id: int, text: str, buttons: Buttons | None = None) -> int:
        params: dict = {"chat_id": chat_id, "text": text}
        if buttons:
            params["reply_markup"] = _markup(buttons)
        return self._message_id(self._object("sendMessage", params, SEND_TIMEOUT))

    def answer_callback(self, callback_id: str, text: str | None = None) -> bool:
        params: dict = {"callback_query_id": callback_id}
        if text:
            params["text"] = text
        return bool(self._call("answerCallbackQuery", params, SEND_TIMEOUT))

    def edit_text(
        self, chat_id: int, message_id: int, text: str, buttons: Buttons | None = None
    ) -> None:
        params: dict = {
            "chat_id": chat_id,
            "message_id": message_id,
            "text": text,
            "reply_markup": _markup(buttons),
        }
        self._call("editMessageText", params, SEND_TIMEOUT)

    def edit_buttons(
        self, chat_id: int, message_id: int, buttons: Buttons | None = None
    ) -> None:
        params: dict = {
            "chat_id": chat_id,
            "message_id": message_id,
            "reply_markup": _markup(buttons),
        }
        self._call("editMessageReplyMarkup", params, SEND_TIMEOUT)

    def send_file(self, chat_id: int, path: Path, caption: str) -> int:
        try:
            data = Path(path).read_bytes()
        except OSError:
            raise TelegramError("telegram file cannot be read", definite=True) from None
        fields = {"chat_id": str(chat_id)}
        if caption:
            fields["caption"] = caption
        body, content_type = _multipart(fields, Path(path).name, data)
        result = self._post("sendDocument", body, content_type, FILE_TIMEOUT)
        return self._message_id(result)

    def download(self, file_id: str, dest: Path, max_bytes: int) -> None:
        info = self._object("getFile", {"file_id": file_id}, SEND_TIMEOUT)
        file_path, size = info.get("file_path"), info.get("file_size", 0)
        if not isinstance(file_path, str) or not isinstance(size, int):
            raise TelegramError("telegram returned an invalid response")
        if size > max_bytes:
            raise TelegramError("telegram file is too large", definite=True)
        url = f"{API}/file/bot{self._token}/{urllib.parse.quote(file_path)}"
        data = self._exchange(url, None, {}, FILE_TIMEOUT)
        if len(data) > max_bytes:
            raise TelegramError("telegram file is too large", definite=True)
        Path(dest).write_bytes(data)

    def _call(self, method: str, params: dict, timeout: float) -> object:
        body = json.dumps(params).encode("utf-8")
        return self._post(method, body, "application/json", timeout)

    def _object(self, method: str, params: dict, timeout: float) -> dict:
        result = self._call(method, params, timeout)
        if not isinstance(result, dict):
            raise TelegramError("telegram returned an invalid response")
        return result

    def _post(self, method: str, body: bytes, content_type: str, timeout: float) -> object:
        url = f"{API}/bot{self._token}/{method}"
        raw = self._exchange(url, body, {"Content-Type": content_type}, timeout)
        payload = _json_object(raw)
        if payload.get("ok") is not True or "result" not in payload:
            raise TelegramError("telegram returned an invalid response")
        return payload["result"]

    def _exchange(self, url: str, body: bytes | None, headers: dict, timeout: float) -> bytes:
        """Send once; repeat only after a definite 429 with a short wait."""
        try:
            return self._once(url, body, headers, timeout)
        except TelegramError as error:
            if not _wait_allowed(error):
                raise
            delay = error.retry_after
        time.sleep(delay)
        return self._once(url, body, headers, timeout)

    def _once(self, url: str, body: bytes | None, headers: dict, timeout: float) -> bytes:
        try:
            status, raw = self._transport(url, body, headers, timeout)
        except Exception:  # any transport failure may quote the URL
            status, raw = None, b""
        if status is None:
            raise TelegramError("telegram request failed") from None
        if status != 200:
            raise _refusal(status, raw) from None
        return raw

    @staticmethod
    def _message_id(result: object) -> int:
        message_id = result.get("message_id") if isinstance(result, dict) else None
        if not isinstance(message_id, int):
            raise TelegramError("telegram returned an invalid response")
        return message_id


def _units(char: str) -> int:
    return 2 if ord(char) > 0xFFFF else 1


def utf16_len(text: str) -> int:
    """Length of ``text`` in UTF-16 code units, matching Telegram's limit."""
    return sum(_units(char) for char in text)


def _cut(text: str, start: int, limit: int) -> int:
    """Return the end of the part that begins at ``start``."""
    used, end = 0, start
    while end < len(text) and used + _units(text[end]) <= limit:
        used += _units(text[end])
        end += 1
    if end == len(text):
        return end
    newline = text.rfind("\n", start, end)
    # A whitespace-only part would be refused by Telegram.
    if newline >= 0 and text[start:newline].strip():
        return newline + 1
    return end


def split_text(text: str, limit: int = TEXT_LIMIT) -> list[str]:
    """Split into parts of at most ``limit`` UTF-16 units; joining restores ``text``."""
    if limit < 2:
        raise ValueError("limit must be at least 2")
    parts, start = [], 0
    while start < len(text):
        end = _cut(text, start, limit)
        parts.append(text[start:end])
        start = end
    return parts
