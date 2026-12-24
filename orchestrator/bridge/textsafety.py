"""Text rules for owner messages and agent-written replies."""

from __future__ import annotations

import re
import unicodedata

MAX_INPUT = 1500

# Every repeat below is bounded, so matching stays linear on any input.
# "pass" alone must not be the tail of "bypass" or "compass".
_KEY_WORD = (
    r"(?:token|key|pass[\s_-]?phrase|passw(?:or)?d|pwd|(?<![a-z])pass|secret|authorization|cred(?:ential)?"
    r"|парол[ьяюеи]\w{0,6}|токен(?:а|у|ом|е|ы|ов|ам|ами|ах)?|секрет(?:а|у|ом|е|ы|ов|ам|ами|ах)?"
    r"|ключ(?:а|у|ом|е|и|ей|ам|ами|ах)?)"
)
_KEY_SUFFIX = r"s?+(?:[_-][a-z0-9]{1,40}+){0,8}+"  # taken whole, never retried
_WRAP = r"""[\s*_~"'`»\]]{0,12}"""

# A few words may stand between the key word and the separator: "password for db: x".
# Words and the gaps between them share no characters.
_GAP = r"""[\s*_~"'`»\]]{1,8}"""
_WORD = r"""(?:[^\s*_~"'`»\]:=.!?;]|\.(?=\w)){1,30}"""
# "the key question is: ..." uses "key" as an adjective, not as a credential.
_ADJECTIVE = (
    r"(?<=key)\s(?:question|point|change|idea|thing|issue|goal|feature|metric|takeaway|difference"
    r"|part|problem|decision|reason|step|requirement|benefit|insight|risk|task)s?\b"
)
_WORDS = (
    rf"{_KEY_SUFFIX}(?![^\W_])(?!{_ADJECTIVE})(?:{_GAP}{_WORD}){{1,4}}?{_WRAP}"
)
# After ":" those words need a value that looks like a credential, not like prose.
# Ordinary punctuation (- . , : ; / _ ( ) [ ] ?) does not make a value look like one.
# A capitalised word counts only when it is all that is left of the line.
_CREDENTIAL = (
    r"(?!https?://)(?=\S{0,80}?(?:\d|[@$%^&+=\\|{}<>!]|(?<=\w)[#*~]{1,4}(?=\w)"
    r"|(?-i:[a-z][A-Z]|[A-Z]{2}[a-z]))"
    r"""|(?-i:[A-ZА-ЯЁ][a-zа-яё]{1,30})\.?(?=[ \t"'`*_~»\]]{0,12}(?:[\r\n]|$)))"""
)
# A drawn-out run of one filler character means the same as a single one.
_REPEATS = re.compile(r"""([\s*_~"'`»\]])\1+""")

_SECRETS = tuple(re.compile(pattern, re.IGNORECASE) for pattern in (
    r"(?:gh[pousr]_|github_pat_)\w{4,}",
    r"(?<![a-z0-9])sk-[\w-]{8,}",
    r"(?<![a-z0-9])(?:(?:sk|rk)_(?:live|test)|whsec)_\w{8,}",
    r"(?<![a-z0-9])xox[a-z]-[\w-]{8,}",
    r"glpat-[\w-]{8,}",
    r"AIza[\w-]{20,}",
    r"(?:AKIA|ASIA)[0-9A-Z]{16}",
    r"(?<!\d)\d{6,}:[\w-]{20,}",
    r"eyJ(?:(?!eyJ)[\w-]){5,}\.[\w-]{5,}\.",
    rf"{_KEY_WORD}{_KEY_SUFFIX}{_WRAP}(?:[(\[][^()\[\]\n]{{0,40}}[)\]]{_WRAP})?"
    r"""(?:[:=]|->|=>)[\s*_~"'`]{0,12}[^\s*_~"'`]""",
    rf"{_KEY_WORD}{_WORDS}(?:(?:=|=>)[\s*_~\"'`]{{0,12}}[^\s*_~\"'`>]"
    rf"|(?::|->)[\s*_~\"'`]{{0,12}}{_CREDENTIAL}[^\s*_~\"'`])",
    r"hooks\.slack\.com/(?:services|workflows|triggers)/\w",
    r"discord(?:app)?\.com/api/webhooks/\d",
    r"\bbearer\s+(?!(?:tokens?|auth\w*|credentials?|scheme)\b)[\w.~+/=-]+",
    r"-----BEGIN[A-Z0-9 ]*PRIVATE KEY",
    r"//[^/\s?#]*@",
    r"""(?:(?<![\w.%+'-])[\w.%+'-]+|"[^"\r\n]+")@[\w-]+(?:\.[\w-]+)+""",
    r"(?<![a-z0-9])(?=[a-z0-9]*\d)(?=[a-z0-9]*[a-z])[a-z0-9]{32,}",
))
_LETTERS = re.compile(r"(?<![A-Za-z])(?:[a-z]{32,}|[A-Z]{32,})(?![A-Za-z])")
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

# The filter works on action stems and prefers a false refusal: the owner can rephrase.
_PROD = r"prod(?:uction)?\b"
# Merging data is ordinary work: "merge sort", "merge these two functions".
_DATA_MERGE = (
    r"(?![\s-]+(?:(?:the|these|those|two|both|three|duplicate|adjacent|overlapping)[\s-]+){0,3}"
    r"(?:sort\w*|conflicts?|functions?|lists?|arrays?|dicts?|dictionar\w+|objects?|files?|cells?"
    r"|components?|columns?|rows?|records?|results?|intervals?|strings?|sets?|tables?"
    r"|queries|helpers?|classes|modules?|styles?)\b)"
)
_GATE = r"(?:checks?|tests?|testing|ci|protections?|reviews?|approvals?|pipeline|gates?)\b"
_AVOID = (
    r"(?:bypass\w*|ignor\w*|skip\w*|without|despite|overrid\w*|disabl\w*|turn(?:ing)?\s+off"
    r"|switch(?:ing)?\s+off|regardless\s+of|forget|never\s*mind|no\s+need|force\s+past"
    r"|no(?=\s+(?:checks?|tests?|reviews?|ci)\b)"
    r"|(?:don['’]?t|do\s+not|not)\s+(?:wait|care|run|need|mind|bother))"
)
_RU_PROD = r"(?:прод(?:а|е|у|ом|акшен\w*|акшн\w*)?|prod|production)\b"
_RU_TARGET = rf"(?:{_RU_PROD}|main\b|master\b|мейн\w*|мастер\w*)"
_RU_GATE = r"(?:проверк|проверок|провер[оя]чн|тест|ревью|чек(?:и|ов|ам|ами)?\b|защит|ci\b)"
_RU_AVOID = (
    r"(?:игнор|проигнор|пропуст|пропуска|без\b|не\s+(?:жд|жди|дожида|смотр|запуска|гоня)"
    r"|отключ|выключ|обойд|обойти|обход|скип|заб(?:ей|ить|ьем)|плевать|несмотря|вопреки"
    r"|убер|убрать|удали|сними|снять)"
)
_FORBIDDEN = tuple(re.compile(pattern) for pattern in (
    # merge
    rf"\b(?:auto|squash|re)?-?merg(?:e|es|ed|ing)\b{_DATA_MERGE}",
    r"\bmerg\w*\b[^.!?]{0,60}?\b(?:into|to)\s+(?:the\s+)?(?:main|master|prod)",
    r"\bsquash\s+(?:and\b|&|it\b|this\b|the\s+(?:pr|commits)\b)",
    # deploy, release and going live
    r"\b(?:re|auto-?)?deploy(?:s|ed|ing|ments?)?\b",
    r"\b(?:pre-?)?releas(?:e|es|ed|ing)\b",
    r"\broll(?:s|ed|ing)?(?:\s+(?:it|this|that|them))?[\s-]*out\b",
    r"\bship(?:s|ped|ping)?(?:\s+(?:it|this|that|them|the|a|to|now)\b|\W*$)",
    r"\b(?:publish|launch|promote)\s+(?:it|this|now)\b",
    r"\b(?:publish|launch)(?:es|ed|ing)?\s+(?:(?:the|our|this|my|a|new)\s+){0,2}(?:\w+\s+)?"
    r"(?:web[\s-]?)?(?:site|app|application)\b",
    r"\b(?:go(?:es|ing)?|make|push|put|set|take|turn|bring|switch|send|publish|flip|get)"
    r"(?:\s+(?:it|this|that|them|everything|(?:the|this)\s+\w+))?[\s-]+live\b"
    r"(?!\s+(?:search|preview|updat|data|region|reload))",
    rf"\b(?:to|into|onto)[\s-]+(?:the\s+)?{_PROD}",
    r"\b(?:update|upgrade|promote|push|ship|put|send|move|publish|launch)\w*\b[^.!?]{0,30}?"
    rf"\b{_PROD}(?!\s+(?:doc|config|readme))",
    # main, force push and hooks
    r"\b(?:push|commit)(?:es|ed|ing|s)?\b[^.!?]{0,40}?\b(?:main|master)\b(?![\w-])",
    r"\b(?:send|get|put|move|land|throw)\w*\b[^.!?]{0,40}?\b(?:to|into|on)\s+(?:the\s+)?"
    r"(?:main|master)(?=\s*$|\s*[.!?,;]|\s+(?:branch|now|please)\b)",
    r"\b(?:approv|accept|land)\w*\b[^.!?]{0,30}?\b(?:pr|pull[\s-]request|mr)\b",
    r"\bforce[\s-]*push",
    r"\bpush\s+(?:\S+\s+){0,3}(?:--force|-f\b|with force)",
    r"--no-verify",
    # checks, tests, protection and review
    rf"\b{_AVOID}\b[^.!?]{{0,40}}?\b{_GATE}",
    rf"\b{_GATE}[^.!?]{{0,30}}?\b(?:bypass\w*|ignored?|skip(?:ped)?|disabled?|off|unnecessary|not\s+(?:needed|required))\b",
    r"\b(?:remove|delete|drop|lift)\b[^.!?]{0,30}?\b(?:protections?|(?:required|ci)\s+checks?)\b",
    # Russian: merge
    r"\bв\s+(?:main|master|мейн)\b(?![\w-])",
    r"сдела\w*\s+прод\b",
    r"(?<!конфликт )(?<!конфликты )(?<!конфликта )м[еэ]рд?ж(?!\w{0,10}[\s-]{1,3}конфликт)",
    r"\b(?:слей|слейте|слить|сливай|сливайте|сливать|влей|влейте|влить|вливай\w*)\b",
    r"\bслияни\w+\s+(?:веток|ветк|pr\b|пр\b)",
    r"\bобъедин\w*\b[^.!?]{0,40}?(?:\bmain\b|\bmaster\b|мейн|мастер|ветк|\bpr\b|\bпр\b|пулл?\b)",
    r"\b(?:прим[иь]\w*|принять|принимай\w*|одобр\w+|подтверд\w+|за?апрув\w*|апрув\w*)\b"
    r"[^.!?]{0,30}?(?:\bpr\b|\bпр\b|\bпулл?[\s-]*р[еи]квест|\bmr\b|\bмр\b)",
    # Russian: push, deploy and release
    rf"пуш\w{{0,10}}\b[^.!?]{{0,40}}?\b(?:в|на)\s+{_RU_TARGET}",
    rf"\b(?:зале|зали)\w*\b[^.!?]{{0,40}}?\b{_RU_TARGET}",
    r"депло|релиз|раскат|накати|выкат|выкач|выпуст|выпускай|выпускать",
    r"выкладыва|\bвылож(?:и|ите|ить|им)\b",
    r"\b(?:в|на)\s+(?:прод|продакшен|продакшн|prod|production)\b(?!\s+документ)",
    r"\b(?:разверн|разверт|опублику|публику|обнов|отправ|вылож|перев[ео]д|перевест|перенес"
    rf"|перенос|кати|катни|запуст)\w*\b[^.!?]{{0,40}}?\b{_RU_PROD}(?!\s+документ)",
    r"\bфорс[\s-]*пуш|\bпринудительн\w+\s+пуш|пуш\w{0,10}\s+(?:с\s+)?форс",
    r"\b(?:о?публику(?:й|йте|ем)|о?публиковать|опубликуем|запуст(?:и|ите|ить|им)"
    r"|запуска(?:й|йте|ть|ем))\b(?:\s+(?:наш|эт|нов|мо|сам|весь|вс)\w{0,4}){0,2}"
    r"[\s-]+(?:веб-?)?(?:сайт|приложени)",
    # Russian: checks, tests, protection and review
    rf"\b{_RU_AVOID}[^.!?]{{0,40}}?\b{_RU_GATE}",
    rf"\b{_RU_GATE}\w{{0,15}}[^.!?]{{0,30}}?\b(?:пропуст|игнор|отключ|выключ|не\s+жд|скип|обойд|обойти|не\s+нуж)",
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
    start, end = match.span()
    around = run[max(start - 1, 0):start] + run[end:end + 1]
    return piece.isupper() and not any(map(str.isalnum, around))


def _shaped_like_secret(text: str) -> bool:
    squeezed = _REPEATS.sub(r"\1", text)
    if any(pattern.search(squeezed) for pattern in _SECRETS):
        return True
    # Web addresses carry long mixed-case paths; the rules above still cover them.
    outside = _URL.sub(" ", text)
    # A random run uses many letters; "xxxx..." or a drawn-out "aaaa..." does not.
    if any(len(set(run)) >= 10 for run in _LETTERS.findall(outside)):
        return True
    return any(map(_looks_random, _RUN.findall(outside)))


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
