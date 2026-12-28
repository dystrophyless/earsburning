"""Thin wrappers around the bb and GitHub command lines.

A failed call or an unexpected answer raises one of ``watchdog.CALL_ERRORS``, so
that a caller never mistakes "cannot tell" for "no". The exception is
``session_spec``, which returns None when no provider is usable.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import json
import os
from pathlib import Path
import subprocess

from .. import watch_detect, watchdog

REPOSITORY = "dystrophyless/earsburning"
ISSUE_LIMIT = 200
GH_TIMEOUT = 60
_PLUGIN_KINDS = frozenset({None, "plugin", "plugin_form", "form"})
_QUEUED_KEYS = ("status", "delivery", "outcome", "result")


@dataclass(frozen=True)
class ThreadInfo:
    id: str
    provider: str | None
    permission_mode: str | None
    parent: str | None
    archived: bool
    title: str


@dataclass(frozen=True)
class Question:
    key: str
    prompt: str
    options: list[tuple[str, str]]  # (value, label)
    multi: bool
    free_text: bool
    required: bool
    context: str  # title, short label and option descriptions


@dataclass(frozen=True)
class Interaction:
    id: str
    thread: str
    status: str
    shape: str  # "user_question" | "plugin" | "other"
    questions: list[Question]


def _require(condition: object, what: str) -> None:
    if not condition:
        raise RuntimeError(f"{what} returned an unexpected shape")


def _rows(value: object, what: str) -> list[dict]:
    _require(isinstance(value, list) and all(isinstance(row, dict) for row in value), what)
    return value


def _opt_str(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _parse_options(raw_options: object) -> tuple[list[tuple[str, str]], list[str]] | None:
    if raw_options is None:
        return [], []
    if not isinstance(raw_options, list):
        return None
    pairs: list[tuple[str, str]] = []
    descriptions: list[str] = []
    for option in raw_options:
        if not isinstance(option, dict):
            return None
        value, label = option.get("value"), option.get("label")
        if not isinstance(value, str) or not isinstance(label, str):
            return None
        pairs.append((value, label))
        desc = option.get("description")
        if isinstance(desc, str) and desc.strip():
            descriptions.append(desc.strip())
    return pairs, descriptions


def _parse_question(item: object, *, title: str) -> Question | None:
    if not isinstance(item, dict):
        return None
    key, prompt = item.get("id"), item.get("prompt")
    if not isinstance(key, str) or not key or not isinstance(prompt, str):
        return None
    parsed = _parse_options(item.get("options"))
    if parsed is None:
        return None
    options, descriptions = parsed
    short_label = item.get("shortLabel")
    parts = [title.strip(), short_label.strip() if isinstance(short_label, str) else ""]
    parts.extend(descriptions)
    context = "\n".join(part for part in parts if part)
    return Question(
        key=key,
        prompt=prompt,
        options=options,
        multi=bool(item.get("multiSelect", False)),
        free_text=bool(item.get("allowFreeText", False)),
        required=bool(item.get("required", True)),
        context=context,
    )


def _parse_questions(raw_questions: object, *, title: str) -> list[Question]:
    if not isinstance(raw_questions, list) or not raw_questions:
        return []
    parsed: list[Question] = []
    for item in raw_questions:
        question = _parse_question(item, title=title)
        if question is None:
            return []
        parsed.append(question)
    return parsed


def _shape_questions(raw: dict) -> tuple[str, list[Question]]:
    payload = raw.get("payload")
    if not isinstance(payload, dict):
        return "other", []
    kind = payload.get("kind")
    if kind == "user_question":
        questions = _parse_questions(payload.get("questions"), title="")
        return ("user_question", questions) if questions else ("other", [])
    origin = raw.get("origin")
    is_ask_plugin = (
        isinstance(origin, dict)
        and origin.get("kind") == "plugin"
        and origin.get("pluginId") == "ask-user-question"
    )
    if kind in _PLUGIN_KINDS and is_ask_plugin:
        data = payload.get("data")
        raw_qs = data.get("questions") if isinstance(data, dict) else None
        title = _opt_str(payload.get("title")) or ""
        questions = _parse_questions(raw_qs, title=title)
        return ("plugin", questions) if questions else ("other", [])
    return "other", []


def _parse_interaction(raw: object, thread: str) -> Interaction:
    _require(isinstance(raw, dict), "bb thread interactions")
    interaction_id = raw.get("id")
    status = raw.get("status")
    _require(isinstance(interaction_id, str) and bool(interaction_id), "bb thread interactions")
    _require(isinstance(status, str), "bb thread interactions")
    shape, questions = _shape_questions(raw)
    return Interaction(
        id=interaction_id,
        thread=_opt_str(raw.get("threadId")) or thread,
        status=status,
        shape=shape,
        questions=questions,
    )


def _validated_answers(interaction: Interaction, texts_by_key: dict[str, str]) -> list[tuple[str, str]]:
    known = {q.key for q in interaction.questions}
    if any(key not in known for key in texts_by_key):
        raise ValueError("unknown question key")
    missing = [q.key for q in interaction.questions if q.required and q.key not in texts_by_key]
    if missing:
        raise ValueError("missing required answer")
    return [(q.key, texts_by_key[q.key]) for q in interaction.questions if q.key in texts_by_key]


def _is_queued(result: object) -> bool:
    if not isinstance(result, dict):
        return False
    if result.get("queued") is True or bool(result.get("queuedMessageId")):
        return True
    return any(result.get(key) == "queued" for key in _QUEUED_KEYS)


class Bb:
    def __init__(self, call: Callable | None = None):
        self.call = call or watchdog._default_bb

    def project_threads(
        self, project: str, *, include_archived: bool = False, include_hidden: bool = False
    ) -> list[dict]:
        args = ["--project", project]
        if include_archived:
            args.append("--include-archived")
        if include_hidden:
            args.append("--include-hidden")
        return watchdog._list_threads(self.call, *args)

    def pending_interactions(self, thread: str) -> list[Interaction]:
        data = self.call("thread", "interactions", "list", thread)
        return [
            _parse_interaction(row, thread)
            for row in _rows(data, "bb thread interactions list")
            if row.get("status") == "pending"
        ]

    def interaction(self, interaction_id: str, thread: str) -> Interaction:
        data = self.call("thread", "interactions", "show", interaction_id, thread)
        row = data["interaction"] if isinstance(data, dict) and isinstance(data.get("interaction"), dict) else data
        return _parse_interaction(row, thread)

    def answer(self, interaction: Interaction, texts_by_key: dict[str, str]) -> None:
        if interaction.shape not in ("user_question", "plugin"):
            raise ValueError("cannot answer this interaction shape")
        items = _validated_answers(interaction, texts_by_key)
        if interaction.shape == "user_question":
            args = ["thread", "interactions", "answer", interaction.id, interaction.thread]
            for key, text in items:
                args.extend(["--text", f"{key}={text}"])
            self.call(*args, timeout=watchdog.SLOW_CALL_TIMEOUT)
            return
        answers = {key: {"selected": [], "freeText": text} for key, text in items}
        value = json.dumps({"answers": answers}, ensure_ascii=False)
        self.call(
            "thread", "interactions", "respond", interaction.id, interaction.thread,
            "--value", value, timeout=watchdog.SLOW_CALL_TIMEOUT,
        )

    def thread_info(self, thread: str) -> ThreadInfo:
        data, row = watchdog._show(self.call, thread)
        exec_opts = data.get("executionOptions")
        mode = _opt_str(exec_opts.get("permissionMode")) if isinstance(exec_opts, dict) else None
        return ThreadInfo(
            id=_opt_str(row.get("id")) or thread,
            provider=_opt_str(row.get("providerId")),
            permission_mode=mode,
            parent=_opt_str(row.get("parentThreadId")),
            archived=bool(row.get("archivedAt") or row.get("deletedAt")),
            title=_opt_str(row.get("title")) or "",
        )

    def provider_modes(self) -> dict[str, list[str]]:
        rows = _rows(self.call("provider", "list"), "bb provider list")
        result: dict[str, list[str]] = {}
        for row in rows:
            provider_id = row.get("id")
            if not isinstance(provider_id, str):
                continue
            caps = row.get("capabilities")
            modes = (caps.get("permissionModes") if isinstance(caps, dict) else None)
            if modes is None:
                modes = row.get("permissionModes")
            if modes is None:
                result[provider_id] = []
                continue
            _require(
                isinstance(modes, list) and all(isinstance(mode, str) for mode in modes),
                "bb provider list",
            )
            result[provider_id] = list(modes)
        return result

    def prompt_history(self, thread: str, limit: int = 50) -> list[dict]:
        data = self.call("thread", "history", thread, "--limit", str(limit))
        return _rows(data, "bb thread history")

    def tell(self, thread: str, text: str, image: Path | None = None) -> str:
        args = ["thread", "tell", thread, "--message-file", "-"]
        if image is not None:
            args.extend(["--image", str(Path(image).resolve())])
        result = self.call(*args, prompt=text, timeout=watchdog.SLOW_CALL_TIMEOUT)
        return "queued" if _is_queued(result) else "sent"

    def spawn_session(
        self, project: str, checkout: Path, spec: tuple, title: str, prompt: str
    ) -> str:
        provider, model, reasoning = spec
        result = self.call(
            "thread", "spawn",
            "--project", project,
            "--environment", str(checkout),
            "--provider", provider,
            "--model", model,
            "--reasoning-level", reasoning,
            "--title", title,
            "--permission-mode", "auto",
            "--prompt-file", "-",
            prompt=prompt,
            timeout=watchdog.SLOW_CALL_TIMEOUT,
        )
        _require(isinstance(result, dict) and result.get("id"), "bb thread spawn")
        return result["id"]

    def find_by_token(self, project: str, token: str) -> list[str]:
        if not token:
            return []
        rows = self.project_threads(project, include_archived=True, include_hidden=True)
        tag = f"[eb-bridge-{token}]"
        return [
            row["id"]
            for row in rows
            if isinstance(row.get("id"), str) and tag in (row.get("title") or "")
        ]

    def transcribe(self, path: Path) -> str:
        """The transcript exactly as the service returned it."""
        data = self.call(
            "voice", "transcribe", str(path), "--type", "audio/ogg",
            timeout=watchdog.SLOW_CALL_TIMEOUT,
        )
        _require(isinstance(data, dict) and isinstance(data.get("text"), str), "bb voice")
        return data["text"]

    def session_spec(self) -> tuple[str, str, str] | None:
        """The first provider with automatic review and usable quota, or None."""
        try:
            modes = self.provider_modes()
        except watchdog.CALL_ERRORS:
            return None
        pool = watchdog._pool(self.call)
        if not isinstance(pool, dict):
            return None
        now = watchdog._utc_now()
        for spec in watchdog.ORDER:
            if "auto" not in (modes.get(spec[0]) or []):
                continue
            at = watch_detect.usable_at(pool, spec[0], now)
            if at is not None and at <= now:
                return spec
        return None


def _default_gh(*args: str) -> object:
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("EB_")}
    proc = subprocess.run(
        ["gh", *args],
        capture_output=True,
        text=True,
        encoding="utf8",
        timeout=GH_TIMEOUT,
        env=env,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args[:2])} failed")
    return json.loads(proc.stdout)


class Gh:
    """Read-only GitHub access."""

    def __init__(self, call: Callable | None = None):
        self.call = call or _default_gh

    def open_issues(self) -> list[tuple[int, str]]:
        data = self.call(
            "issue", "list", "--repo", REPOSITORY, "--state", "open",
            "--limit", str(ISSUE_LIMIT), "--json", "number,title",
        )
        result: list[tuple[int, str]] = []
        for row in _rows(data, "gh issue list"):
            number, title = row.get("number"), row.get("title")
            _require(isinstance(number, int) and isinstance(title, str), "gh issue list")
            result.append((number, title))
        return result
