"""Text rules for owner messages and agent-written replies."""

from __future__ import annotations

import re
import unicodedata

MAX_INPUT = 1500

_SECRETS = tuple(re.compile(pattern, re.IGNORECASE) for pattern in (
    r"(?:gh[pousr]_|github_pat_)\w{4,}",
    r"(?<![a-z0-9])sk-[\w-]{8,}",
    r"(?<![a-z0-9])(?:(?:sk|rk)_(?:live|test)|whsec)_\w{8,}",
    r"(?<![a-z0-9])xox[a-z]-[\w-]{8,}",
    r"glpat-[\w-]{8,}",
    r"AIza[\w-]{20,}",
    r"(?:AKIA|ASIA)[0-9A-Z]{16}",
    r"(?<!\d)\d{6,}:[\w-]{20,}",
    r"eyJ[\w-]{5,}\.[\w-]{5,}\.[\w-]*",
    r"""(?:token|key|passw(?:or)?d|secret|authorization)s?["'`]?\s*[:=]\s*\S""",
    r"""(?:парол(?:ь|и)|токены?|ключи?|секреты?)["'`»]?\s*[:=]\s*\S""",
    r"\bbearer\s+(?!(?:tokens?|auth\w*|credentials?|scheme)\b)[\w.~+/=-]+",
    r"-----BEGIN[A-Z0-9 ]*PRIVATE KEY",
    r"//[^/\s?#]*@",
    r"""(?:(?<![\w.%+'-])[\w.%+'-]+|"[^"\r\n]+")@[\w-]+(?:\.[\w-]+)+""",
    r"(?<![a-z0-9])(?=[a-z0-9]*\d)(?=[a-z0-9]*[a-z])[a-z0-9]{32,}",
))
_URL = re.compile(r"https?://[^\s?#]*", re.IGNORECASE)
_RUN = re.compile(r"[A-Za-z0-9+/=_-]{32,}")
_PIECE = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+")
_VOWEL = re.compile(r"[aeiouy]", re.IGNORECASE)
_FOUR_NUMBERS = re.compile(r"(?<!\d)(?:\d+\.){3}\d+")
_TERM = re.compile(r"secret|api[\s_-]*key", re.IGNORECASE)
_ALLOWED_AFTER = re.compile(
    r" +(?:rotation|docs|documentation|section|management|manager|scanning|store|storage"
    r"|handling|policy|guide|readme)(?!\w)",
    re.IGNORECASE,
)

_PROD = r"(?:prod|production)\b"
_EN_DEPLOY = r"(?:deploy|release|promote|publish|ship|push|roll[\s-]?out)"
# "merge sort" and "merge conflict" name things, they ask for nothing.
_NOT_NOUN = r"(?!\s+(?:sort|conflict))"
_RU_MERGE = r"ме?рд?ж"
_RU_SUFFIX = r"(?:и|ить|им|ите|ни|ь|ьте)"
_RU_PROD = r"(?:прод(?:акшен\w*|акшн\w*|е|у)?|prod|production)\b"
_FORBIDDEN = tuple(re.compile(pattern) for pattern in (
    # merge
    r"\bmerge\s+(?:it|this|that|them|now|pr\b|pull request|#\d+|when\b|once\b|after\b)",
    r"\bmerge\s+(?:the|this|that|my)\s+(?:\S+\s+)?(?:pr\b|pull request|branch|changes?\b)",
    r"\bmerge\s+(?:in)?to\s+(?:main|master|prod)",
    r"^(?:(?:please|ok|yes|now|and)\W+)*merge(?:\s+please)?\W*$",
    r"(?:enable|turn on|use)\s+auto-?merge",
    r"\bmerge\s+and\s+(?:deploy|release|ship|publish|close)\b",
    r"\b(?:approve|squash|rebase|review)\s*(?:and|&|,)\s*merge\b" + _NOT_NOUN,
    r"\bsquash[\s-]+merge\b",
    r"(?:[,.;:!—-]\s*|\b(?:and|then|please|now|lgtm|good|approved?|ok)\s+)merge"
    r"(?:\s+(?:please|now|asap))?\W*$",
    r"\bmerge\s+(?:if\b|immediately|asap|today|please\W*$)",
    r"\b(?:can|could)\s+(?:you\s+)?(?:please\s+)?merge\W*$",
    r"\b(?:do|perform|run)\s+(?:a|the)\s+merge\b" + _NOT_NOUN,
    # production deploy or release
    rf"\b{_EN_DEPLOY}(?:\s+(?:it|this|that|them|(?:the|this|a)(?:\s+\S+){{0,2}}))?"
    rf"\s+(?:to|on|into|in)\s+(?:the\s+)?{_PROD}",
    rf"\b(?:deploy|release|publish|ship)\s+{_PROD}",
    r"\b(?:deploy|release|publish|ship|promote)\s+(?:it|now)\b",
    r"^(?:(?:please|now|ok)\W+)*prod(?:uction)?\s+(?:deploy(?:ment)?|release)"
    r"(?:\W+(?:please|now))*\W*$",
    r"\bprod(?:uction)?\s+(?:deploy(?:ment)?|release)\s+(?:please|now)\b",
    r"\b(?:update|upgrade)\s+(?:the\s+)?prod(?:uction)?(?=\W*$|\s+(?:please|now|with)\b)",
    r"\b(?:do|make|run|start|trigger|approve)\s+(?:a\s+|the\s+)?"
    r"prod(?:uction)?\s+(?:deploy|release|promotion)",
    # force push
    r"\bforce[\s-]*push",
    r"\bpush\s+(?:\S+\s+){0,3}(?:--force|-f\b|with force)",
    # skipping or disabling checks
    r"\b(?:skip|disable|bypass|ignore|override|turn off|force past)\s+"
    r"(?:(?:the|all|these|those|this|failing|required|ci)\s+){0,3}(?:checks?|ci|tests?)\b",
    r"\bremove\s+(?:the\s+|all\s+)?(?:required|ci)\s+checks?\b",
    r"--no-verify",
    r"\b(?:don['’]?t|do not|without|no need to)\s+(?:wait(?:ing)?\s+(?:for|on)\s+)"
    r"(?:(?:the|all|required|ci)\s+){0,3}(?:checks?|ci|tests?)\b",
    # Russian: merge
    r"\b(?:влей|влейте|влить)\b",
    rf"\b(?:с|за|в|под){_RU_MERGE}{_RU_SUFFIX}?\b",
    rf"\b{_RU_MERGE}{_RU_SUFFIX}\b",
    rf"^(?:(?:пожалуйста|давай|можно|ок|да)\W+)*{_RU_MERGE}(?:\W+пожалуйста)?\W*$",
    rf"(?:[,.;:!—-]\s*|\b(?:и|давай|можно)\s+){_RU_MERGE}\W*$",
    rf"\b(?:сделай|выполни)\w*\s+{_RU_MERGE}",
    r"\bсливай(?:те)?\b|^слей(?:те)?\W*$",
    r"\b(?:слей|слить|объедини)\w*\s+(?:это\b|ветк|пр\b|pr\b)",
    r"\b(?:слей|слить|объедини|залей|залить)\w*\b[^.!?]{0,40}?\bв\s+(?:main|мейн|мастер)",
    # Russian: production deploy or release
    r"\b(?:выкат|задепло|деплой|деплои|развер|залей|залить|отправ|вылож|опублику|публику|кати|катни|зарелиз|релизн|запуш)"
    rf"\w*\b[^.!?]{{0,40}}?\b(?:в|на)\s+{_RU_PROD}",
    r"\b(?:задеплой|задеплоить|зарелизь|релизни|выкати|выкатывай)(?:те)?\b",
    r"\b(?:сделай|выпусти)\w*\s+(?:релиз|деплой)\b",
    rf"\bобнов(?:и|ить|ите|ляй|ляйте)\s+{_RU_PROD}(?!\s+документ)",
    # Russian: force push and checks
    r"\bфорс[\s-]*пуш|\bпринудительн\w+\s+пуш|\bзапушь\w*\s+(?:с\s+)?форс",
    r"\b(?:пропусти|отключ|выключ|обойд|обойти|игнорир|проигнорир|скипн)\w*\s+"
    r"(?:(?:все|эти|обязательные|ci)\s+){0,3}(?:проверк|тест|чеки\b|ci\b)",
    r"\bубери\w*\s+(?:все|обязательные|ci)\s+проверк",
    r"\bне\s+(?:жди|ждите|ждать|дожида\w+)\s+(?:(?:все|этих|обязательных|ci)\s+)?"
    r"(?:проверок|проверки|тест|чек|ci\b)",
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


def _looks_random(run: str) -> bool:
    """True for a mixed-case run that is mostly not made of word-like pieces."""
    if run in (run.lower(), run.upper()):
        return False
    words = total = 0
    for match in _PIECE.finditer(run):
        piece = match.group()
        if _is_neutral(run, match):
            continue
        total += len(piece)
        if len(piece) > 2 and _VOWEL.search(piece) and not piece.isupper():
            words += len(piece)
    # A run of letters alone is harder to tell apart, so it has to read better.
    return words < (0.85 if run.isalpha() else 0.75) * total


def _is_neutral(run: str, match: re.Match) -> bool:
    """Numbers, and acronyms set off by separators, say nothing about randomness."""
    piece = match.group()
    if piece.isdigit():
        return len(piece) > 1
    around = run[:match.start()][-1:] + run[match.end():][:1]
    return piece.isupper() and not any(map(str.isalnum, around))


def _shaped_like_secret(text: str) -> bool:
    if any(pattern.search(text) for pattern in _SECRETS):
        return True
    # Web addresses carry long mixed-case paths; the rules above still cover them.
    return any(map(_looks_random, _RUN.findall(_URL.sub(" ", text))))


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
