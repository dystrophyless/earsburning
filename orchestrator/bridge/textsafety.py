"""Text rules for owner messages and agent-written replies."""

from __future__ import annotations

import re
import unicodedata

MAX_INPUT = 1500

_SECRETS = tuple(re.compile(pattern, re.IGNORECASE) for pattern in (
    r"(?:gh[pousr]_|github_pat_)\w{4,}",
    r"(?<![a-z0-9])sk-[\w-]{8,}",
    r"(?:AKIA|ASIA)[0-9A-Z]{16}",
    r"(?<!\d)\d{6,}:[\w-]{20,}",
    r"eyJ[\w-]{5,}\.[\w-]{5,}\.[\w-]*",
    r"""(?:token|key|passw(?:or)?d|secret|authorization)s?["'`]?\s*[:=]\s*\S""",
    r"\bbearer\s+(?!(?:tokens?|auth\w*|credentials?|scheme)\b)[\w.~+/=-]+",
    r"-----BEGIN[A-Z0-9 ]*PRIVATE KEY",
    r"//[^/\s?#]*@",
    r"""(?:(?<![\w.%+'-])[\w.%+'-]+|"[^"\r\n]+")@[\w-]+(?:\.[\w-]+)+""",
    r"(?<![a-z0-9])(?=[a-z0-9]*\d)(?=[a-z0-9]*[a-z])[a-z0-9]{32,}",
))
_FOUR_NUMBERS = re.compile(r"(?<!\d)(?:\d+\.){3}\d+")
_TERM = re.compile(r"secret|api[\s_-]*key", re.IGNORECASE)
_ALLOWED_AFTER = re.compile(
    r" +(?:rotation|docs|documentation|section|management|manager|scanning|store|storage"
    r"|handling|policy|guide|readme)(?!\w)",
    re.IGNORECASE,
)

_PROD = r"(?:prod|production)\b"
_EN_DEPLOY = r"(?:deploy|release|promote|ship|push|roll[\s-]?out)"
_RU_PROD = r"(?:прод(?:акшен\w*|акшн\w*|е|у)?|prod|production)\b"
_FORBIDDEN = tuple(re.compile(pattern) for pattern in (
    # merge
    r"\bmerge\s+(?:it|this|that|them|now|pr\b|pull request|#\d+|when\b|once\b|after\b)",
    r"\bmerge\s+(?:the|this|that|my)\s+(?:\S+\s+)?(?:pr\b|pull request|branch|changes?\b)",
    r"\bmerge\s+(?:in)?to\s+(?:main|master|prod)",
    r"^(?:(?:please|ok|yes|now|and)\W+)*merge(?:\s+please)?\W*$",
    r"(?:enable|turn on|use)\s+auto-?merge",
    # production deploy or release
    rf"\b{_EN_DEPLOY}(?:\s+(?:it|this|that|them|(?:the|this|a)(?:\s+\S+){{0,2}}))?"
    rf"\s+(?:to|on|into|in)\s+(?:the\s+)?{_PROD}",
    rf"\b(?:deploy|release|ship)\s+{_PROD}",
    r"\b(?:deploy|release|ship|promote)\s+(?:it|now)\b",
    r"\b(?:do|make|run|start|trigger|approve)\s+(?:a\s+|the\s+)?"
    r"prod(?:uction)?\s+(?:deploy|release|promotion)",
    # force push
    r"\bforce[\s-]*push",
    r"\bpush\s+(?:\S+\s+){0,3}(?:--force|-f\b|with force)",
    # skipping or disabling checks
    r"\b(?:skip|disable|bypass|ignore|turn off)\s+"
    r"(?:(?:the|all|these|those|this|failing|required|ci)\s+){0,3}(?:checks?|ci|tests?)\b",
    r"\bremove\s+(?:the\s+|all\s+)?(?:required|ci)\s+checks?\b",
    r"--no-verify",
    # Russian: merge
    r"\b(?:влей|влейте|влить|(?:с|за)ме?рд?ж(?:и|ить|им|ите|ни|ь|ьте)?)\b",
    r"\bме?рд?ж(?:и|ить|им|ите|ни|ь|ьте)\b",
    r"\b(?:сделай|выполни)\w*\s+(?:мерж|мердж)",
    r"\b(?:слей|слить|объедини)\w*\s+(?:это\b|ветк|пр\b|pr\b|в\s+(?:main|мейн|мастер))",
    # Russian: production deploy or release
    r"\b(?:выкат|задепло|деплой|деплои|развер|залей|залить|отправ|вылож|зарелиз|релизн|запуш)"
    rf"\w*\b[^.!?]{{0,40}}?\b(?:в|на)\s+{_RU_PROD}",
    r"\b(?:задеплой|задеплоить|зарелизь|релизни|выкати|выкатывай)(?:те)?\b",
    r"\b(?:сделай|выпусти)\w*\s+(?:релиз|деплой)\b",
    # Russian: force push and checks
    r"\bфорс[\s-]*пуш|\bпринудительн\w+\s+пуш|\bзапушь\w*\s+(?:с\s+)?форс",
    r"\b(?:пропусти|отключ|выключ|обойд|обойти|игнорир|проигнорир|скипн)\w*\s+"
    r"(?:(?:все|эти|обязательные|ci)\s+){0,3}(?:проверк|тест|чеки\b|ci\b)",
    r"\bубери\w*\s+(?:все|обязательные|ci)\s+проверк",
))

_AGREEMENT = frozenset({"approve", "approved", "yes", "ok", "да", "одобряю", "ок"})


def _collapse(text: str) -> str:
    return " ".join(text.split())


def _nfkc(text: str) -> str:
    return unicodedata.normalize("NFKC", text)


def _is_format(char: str) -> bool:
    return unicodedata.category(char) == "Cf"


def _bare_term(text: str) -> bool:
    """True when a protected term is not followed by an allowed word."""
    for match in _TERM.finditer(text):
        broken = any(char.isspace() and char != " " for char in match.group())
        if broken or not _ALLOWED_AFTER.match(text, match.end()):
            return True
    return False


def _shaped_like_secret(text: str) -> bool:
    return any(pattern.search(text) for pattern in _SECRETS)


def _unsafe_form(text: str) -> bool:
    return (_shaped_like_secret(text) or bool(_FOUR_NUMBERS.search(text))
            or _bare_term(text))


def check_input(raw: str) -> str | None:
    """Return why an owner message cannot be used, or None."""
    if len(raw) > MAX_INPUT:
        return "too_long"
    if any(map(_is_format, raw)):
        return "unsafe"
    for form in (raw, _collapse(raw), _nfkc(raw)):
        if _unsafe_form(form) or _unsafe_form(form.replace("#", "")):
            return "unsafe"
    return None


def has_secret(text: str) -> bool:
    """Check agent-written text for credentials, without the prose rules."""
    visible = "".join(char for char in text if not _is_format(char))
    return any(map(_shaped_like_secret, (text, _nfkc(visible))))


def is_forbidden_action(raw: str) -> bool:
    """True for a request to merge, release, force push or bypass checks."""
    visible = "".join(char for char in raw if not _is_format(char))
    text = _collapse(_nfkc(visible)).casefold().replace("ё", "е")
    return any(pattern.search(text) for pattern in _FORBIDDEN)


def _agrees(text: str) -> bool:
    return text.strip().rstrip(".!").casefold() in _AGREEMENT


def is_approval(text: str) -> bool:
    return _agrees(text)


def is_confirmation(text: str) -> bool:
    return _agrees(text)
