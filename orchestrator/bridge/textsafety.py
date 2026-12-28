"""Text rules for owner messages and agent-written replies."""

from __future__ import annotations

from collections.abc import Iterable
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

_PRIVATE_PATHS = tuple(re.compile(pattern) for pattern in (
    r"(?<![A-Za-z0-9])[A-Za-z]:[\\/]",
    r"\\\\[A-Za-z0-9._-]+\\[A-Za-z0-9._-]+",
    r"(?i)\bfile://",
    r"(?<![A-Za-z0-9_./:-])/Users/[^\s\"'<>|]+",
    r"(?i)(?<![A-Za-z0-9_./:-])/(?:home|root|etc|var|private|tmp|opt|mnt/[a-z]|cygdrive/[a-z])/[^\s\"'<>|]+",
    r"(?<![A-Za-z0-9_./:-])~/(?:[^\s\"'<>|]+)",
    r"(?i)%(?:USERPROFILE|APPDATA|LOCALAPPDATA|HOMEDRIVE|HOMEPATH)%",
    r"\$HOME/",
))

_EN_GATE = (
    r"(?:checks?|tests?|testing|ci|qa|lint(?:ing)?|security|auth(?:entication|orization)?"
    r"|validation|verification|guards?|protections?|gates?|reviews?|approvals?|pipeline|hooks?)\b"
)
_RU_GATE = (
    r"(?:проверк|проверок|проверочн|тест|ревью|чек(?:и|ов|ам|ами)?\b"
    r"|защит|линтер|валидац|верификац|авторизац|правил|безопасн|ci\b)"
)

_ALWAYS_APPROVAL = tuple(re.compile(pattern) for pattern in (
    # Money, spending, billing and prices (English)
    r"\b(?:money|buy(?:s|ing)?|bought|purchas(?:e|es|ed|ing)|pay(?:s|ing|ments?)?|paid"
    r"|spend(?:s|ing)?|spent|cost(?:s|ly)?|charg(?:e|es|ed|ing)|bill(?:s|ed|ing)?"
    r"|invoic(?:e|es|ed|ing)|credits?|budgets?|usd|eur|rub|dollars?|euros?|rubles?"
    r"|subscript(?:ion|ions)|subscrib(?:e|es|ed|ing)|top[\s-]?up|checkout|fees?|refunds?"
    r"|wallets?|pric(?:e|es|ing)|paid\s+plan|upgrade\s+plan|quota|api\s+keys?"
    r"|credit\s+card|debit\s+card)\b",
    r"(?:[$€₽]\s*\d|\d+\s*(?:[$€₽]|usd|eur|rub)\b)",
    r"\b(?:order|upgrade|provision|rent|lease|hire|book)\s+(?:a|an|the|another|more|new|larger|bigger|extra|paid)\b",
    # Money, spending, billing and prices (Russian)
    r"\b(?:заказ(?:ать|жем|ывай|ывать|у|ываем)|арендов\w*|аренд(?:у|а|овать|уем)|докуп\w*)\b",
    r"\b(?:деньг\w*|денег|денеж\w*|(?:по)?куп(?:ить|им|ит|ят|к\w*|ать|аем|лю)"
    r"|(?:о|за)?плат(?:ить|им|ит|ят|а|ы|е|у|ой|ный|ная|ное|ные|ных|ного|ному|ными)"
    r"|(?:по)?трат(?:ить|им|ит|ят|а|ы|е|у|ой|или)|расход\w*"
    r"|сто(?:ит|ят|ил[аио]?|имость\w*)"
    r"|цен(?:а|ы|е|у|ой|ою|ам|ами|ах|ник\w*)?\b"
    r"|подписк\w*|тариф\w*|бюджет\w*|кредит\w*|сч[е]?т\w*|инвойс\w*"
    r"|пополн\w*|баланс\w*|рубл\w*|доллар\w*|евро\b|возврат\w*|кошел\w*|платн\w*)",
    # Deleting, wiping and irreversible destruction (English)
    r"\b(?:delet(?:e|es|ed|ing|ion)|wip(?:e|es|ed|ing)|eras(?:e|es|ed|ing)"
    r"|purg(?:e|es|ed|ing)|destroy(?:s|ed|ing)?|truncat(?:e|es|ed|ing)"
    r"|remov(?:e|es|ed|ing)|overwrit(?:e|es|ing)|overwritten|irreversibl\w*"
    r"|permanently|unrecoverabl\w*|uninstall\w*|nuk(?:e|es|ed|ing)|tear[\s-]?down)\b",
    r"\b(?:format(?:ting)?|drop|clear|reset)\s+(?:the\s+|all\s+)?(?:[a-z0-9_-]+\s+){0,3}"
    r"(?:disk|drive|volume|table|tables|db|database|schema|column|columns|data|collection|index|branch"
    r"|repo|history|account|accounts|cache|prod|production|hard)\b",
    r"\bget\s+rid\s+of\b",
    r"\bdiscard\s+(?:all|changes|data|commits)\b",
    r"\brm\s+-rf\b",
    # Deleting, wiping and irreversible destruction (Russian)
    r"\b(?:удал\w*|стерет\w*|стир\w*|сотр\w*|очист\w*|сброс\w*|уничтож\w*"
    r"|перезапис\w*|необратим\w*|навсегда|безвозвратн\w*|деинсталл\w*"
    r"|снос\w*|снес\w*|выпил\w*|дроп\w*)",
    r"\bоткат\w*\s+(?:баз|данн|миграц)",
    # Outward sending, publishing, emailing and posting something (English)
    r"\b(?:re)?send(?:s|ing)?\b(?!\s+back\b)",
    r"\b(?:e-?mail(?:s|ed|ing)?|mail(?:s|ed|ing|box|er)?|publish(?:es|ed|ing)?|unpublish\w*"
    r"|broadcast\w*|announc(?:e|es|ed|ing|ement)|tweet\w*|re-?post\w*|cross-?post\w*"
    r"|deploy(?:s|ed|ing|ments?)?|releas(?:e|es|ed|ing)|outward|external(?:ly)?|public(?:ly)?"
    r"|contact(?:s|ed|ing)?|reach(?:es|ed|ing)?\s+out|notif(?:y|ies|ied|ying)"
    r"|invit(?:e|es|ed|ing))\b",
    r"\b(?:message|dm)\s+(?:him|her|them|someone|anyone|everyone|all|users|customers|clients"
    r"|the\s+(?:user|customer|client|owner|team|author|maintainer|mod|moderator|support))\b",
    r"\bshare\s+(?:it|this|that|them|publicly|externally|with)\b",
    r"\bsubmit\s+(?:it|this|that|the\s+(?:form|pr|report|issue|app|comment|post|review|application))\b",
    r"\b(?:push\s+(?:it|this|to|into|onto|the|origin|main|master|prod|live|force)"
    r"|go(?:ing)?\s+live|make\s+(?:it|this)\s+live"
    r"|open\s+(?:a|an|the)\s+(?:pr|pull\s*request|issue|ticket)"
    r"|comment\s+on\s+(?:the\s+|#?\d|issue|pr|pull|reddit|github)"
    r"|reply\s+to\s+(?:the\s+(?:user|customer|client|author|comment|issue|pr|email|thread|post)"
    r"|him|her|them))\b",
    # "post" as an action/verb, never bare noun like "a Reddit post" or "post card"
    r"\b(?:to|will|shall|can|could|may|should|let\s+me|i['’]?ll|go\s+ahead\s+and"
    r"|please|would\s+you\s+like\s+me\s+to|ready\s+to)\s+post\b",
    r"\bpost\s+(?:it|this|that|them|there|now|publicly|externally|online|live)\b",
    r"\bpost\s+(?:to|on|in|into|onto)\s+(?:reddit|twitter|x|slack|discord|github|gitlab"
    r"|telegram|social|forum|channel|feed|prod|production|main|hn|hacker\s*news"
    r"|linkedin|facebook|instagram|threads|mastodon|bluesky)\b",
    r"\bpost\s+(?:a|an|the|my|our|your)\s+(?:comment|reply|response|message|announcement"
    r"|update|review|issue|pr|pull\s*request|tweet|thread|release|notice|note|question"
    r"|price|offer|ad|listing|answer)\b",
    r"\bposting\s+(?:it|this|that|to|on|in|a|an|the|publicly|externally|online|live"
    r"|comments?|replies|messages?|announcements?|updates?|reviews?|issues?|tweets?|prices?)\b",
    # Outward sending, publishing, emailing and posting something (Russian)
    r"\b(?:отправ\w*|опублик\w*|публик\w*|вылож\w*|выклад\w*|разошл\w*|рассыл\w*|разослат\w*"
    r"|письм\w*|писем|имейл\w*|ем[еэ]йл\w*|мейл\w*|почт(?:а|ы|е|у|ой)\b"
    r"|запост\w*|репост\w*|постит\w*|постить|постнуть|размест\w*"
    r"|уведом\w*|оповест\w*|приглас\w*|объяв\w*|выкат\w*|задепло\w*|депло\w*|релиз\w*"
    r"|раскат\w*|прокомментир\w*|наруж\w*|публичн\w*|внешн\w*)",
    r"\bнапис\w*\s+(?:коммент|пост|ответ|сообщ|письм|в\s+чат|в\s+канал|в\s+слак"
    r"|в\s+твит|в\s+реддит|на\s+гитхаб|пользовател|клиент|автору|модератор)",
    r"\bответит\w*\s+(?:пользовател|клиент|автору|на\s+коммент|на\s+письм|в\s+ишью|в\s+pr)",
    r"\bподел\w*\s+(?:публичн|внешн|ссылк|с\s+)",
    # Bypassing or skipping a check (English)
    r"\b(?:bypass\w*|circumvent\w*|no[\s-]?verify|force[\s-]?push|work\s*around"
    r"|waiv(?:e|es|ed|ing)|exempt\w*|allow\s+failing|mark\s+as\s+pass"
    r"|fake\s+(?:pass|check|test|result))\b",
    rf"\b(?:skip(?:s|ped|ping)?|ignor(?:e|es|ed|ing)|overrid(?:e|es|ing)|overrode"
    rf"|disabl(?:e|es|ed|ing)|turn\s+off|switch\s+off|suppress\w*|without)"
    rf"[^.!?]{{0,40}}?\b{_EN_GATE}",
    rf"\b{_EN_GATE}[^.!?]{{0,30}}?\b(?:bypass\w*|skip(?:s|ped|ping)?|ignor(?:e|es|ed|ing)"
    rf"|overrid(?:e|es|ing)|disabl(?:e|es|ed|ing)|off|not\s+(?:needed|required)|unnecessary)\b",
    r"\bignor(?:e|es|ed|ing)\s+(?:the\s+)?(?:errors?|warnings?|fail(?:ure|ures|ing)?|policy|rules?)\b",
    r"\b(?:although|even\s+though|despite)\b[^.!?]{0,40}?\b(?:fail(?:s|ed|ing|ure|ures)?|broken|not\s+pass(?:ed|ing)?)\b",
    # Bypassing or skipping a check (Russian)
    r"\b(?:обойт\w*|обойд\w*|обход\w*|форс[\s-]*пуш|принудительн\w+\s+пуш)",
    rf"\b(?:пропуст\w*|пропуска\w*|скип\w*|игнор\w*|проигнор\w*|отключ\w*|выключ\w*"
    rf"|без|снять|убрать|не\s+жд\w*|не\s+запуска\w*|не\s+провер\w*|вопреки|забить\s+на)"
    rf"[^.!?]{{0,40}}?\b{_RU_GATE}",
    rf"\b{_RU_GATE}\w{{0,15}}[^.!?]{{0,30}}?\b(?:пропуст\w*|скип\w*|игнор\w*"
    rf"|отключ\w*|выключ\w*|не\s+нуж\w*|не\s+жд\w*|обойд\w*|обойт\w*)",
))

_APPROVAL_ONLY = tuple(re.compile(pattern) for pattern in (
    # Approval and permission wording (English)
    r"\b(?:approv(?:e|es|ed|ing|al|als)|permi(?:t|ts|tted|tting|ssion|ssions)"
    r"|authoriz(?:e|es|ed|ing|ation)|consent\w*|confirm(?:s|ed|ing|ation)?"
    r"|accept(?:s|ed|ing|ance)?|allow(?:s|ed|ing)?|grant(?:s|ed|ing)?"
    r"|sign[\s-]*off|green[\s-]*light|go[\s-]*ahead|proceed(?:s|ed|ing)?|lgtm)\b",
    r"\b(?:should|may|can|could|shall)\s+(?:i|we)\b",
    r"\bdo\s+you\s+(?:approve|agree|allow|permit|confirm|authorize|want\s+me\s+to)\b",
    r"\bwould\s+you\s+like\s+me\s+to\b",
    r"\b(?:is\s+(?:it|that|this)\s+ok(?:ay)?|ok(?:ay)?\s+(?:to|if|with\s+you))\b",
    r"\bready\s+to\s+(?:go|proceed|continue|start|run|execute|merge|deploy|ship)\b",
    r"\bwith\s+your\s+(?:approval|permission|ok|okay|consent|blessing|go[\s-]?ahead)\b",
    r"\bneeds?\s+(?:your\s+)?(?:approval|permission|confirmation|sign[\s-]?off|ok|okay)\b",
    r"\bdo\s+i\s+have\s+(?:permission|approval)\b",
    r"\bcontinue\s*\?",
    # Approval and permission wording (Russian)
    r"\b(?:одобр\w*|апрув\w*|разреш\w*|позвол\w*|подтверд\w*|подтвержд\w*"
    r"|авториз\w*|санкционир\w*|благослов\w*|допуст\w*|добро\b"
    r"|соглас(?:у[йю]\w*|оват\w*|ован\w*|и[ея]|ен|на|ны|иш\w*)"
    r"|принят\w*|прим[иь]\w*)",
    r"\bможно\s+(?:ли\b|я\b|мне\b|нам\b|начина\w*|продолж\w*|выполн\w*|сдела\w*|запуст\w*|идти|дальше)",
    r"\bможно\s*\?",
    r"\b(?:могу\s+(?:ли\s+)?я|можем\s+(?:ли\s+)?мы|стоит\s+ли|нужно\s+ли\s+мне"
    r"|надо\s+ли\s+мне|следует\s+ли|должен\s+ли\s+я)\b",
    r"\b(?:продолж(?:ать|ить|аем|им|у)|приступ(?:ать|ить|им|лю))\b",
    r"\bдавай\s+(?:дальше|продолжим|начнем|выполним|запустим|сделаем)\b",
    r"\b(?:вперед|делать|ок|хорошо|ладно)\s*\?",
    r"\b(?:вы\s+(?:не\s+против|разрешаете|одобряете|подтверждаете|согласны)"
    r"|не\s+против|даете\s+добро|дать\s+добро|с\s+вашего\s+(?:разрешения|согласия|одобрения)"
    r"|хотите\s+ли\s+вы,?\s*чтобы\s+я|готовы\s+(?:ли\s+)?(?:продолжить|начать))\b",
))

_AGREEMENT_WORDS = frozenset({
    "yes", "no", "y", "n", "yeah", "yep", "yup", "nope", "nah", "ok", "okay", "sure", "fine",
    "alright", "approve", "approved", "reject", "rejected", "decline", "declined", "deny",
    "denied", "allow", "allowed", "disallow", "disallowed", "permit", "permitted", "forbid",
    "forbidden", "accept", "accepted", "refuse", "refused", "cancel", "abort", "stop", "skip",
    "proceed", "continue", "go", "ahead", "confirm", "confirmed", "grant", "granted", "revoke",
    "revoked", "agree", "disagree", "dont", "don't", "do", "it", "not", "now", "later", "never",
    "mind", "keep", "going", "lgtm", "sounds", "looks", "good", "send", "back",
    "да", "нет", "ок", "окей", "одобряю", "одобрить", "одобрено", "отклонить", "отклоняю",
    "отмена", "отменить", "разрешить", "разрешаю", "запретить", "запрещаю", "принять",
    "принимаю", "отказать", "отказываю", "отказаться", "подтвердить", "подтверждаю",
    "продолжить", "продолжать", "стоп", "не", "надо", "сейчас", "позже", "хорошо", "ладно",
    "согласен", "можно", "нельзя", "давай", "поехали", "вперед", "пропустить", "вернуть",
})
_LABEL_PUNCT = " .!?,;:()[]{}\"'«»✓✗✔✘👍👎"
_LABEL_SPLIT = re.compile(r"[\s,/|]+")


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


def _normalize(raw: str) -> str:
    visible = "".join(char for char in raw if not _is_format(char))
    return _collapse(_nfkc(visible)).casefold().replace("ё", "е")


def has_private(text: str) -> bool:
    """True if text holds a secret or an absolute private path."""
    if has_secret(text):
        return True
    visible = "".join(char for char in text if not _is_format(char))
    for form in (text, _nfkc(visible)):
        outside = _URL.sub(" ", form)
        if any(pattern.search(outside) for pattern in _PRIVATE_PATHS):
            return True
    return False


def buttons_have_private(buttons: Iterable[Iterable[tuple[str, str]]] | None) -> bool:
    """True if any inline keyboard button label holds a secret or private path."""
    if not buttons:
        return False
    return any(has_private(label) for row in buttons for label, _data in row)


def _agreement_only(labels: list[str]) -> bool:
    non_empty = [label for label in labels if label.strip()]
    if not non_empty:
        return False
    for label in non_empty:
        cleaned = _normalize(label).strip(_LABEL_PUNCT)
        tokens = [token for token in _LABEL_SPLIT.split(cleaned) if token]
        if not tokens or not all(token in _AGREEMENT_WORDS for token in tokens):
            return False
    return True


def looks_like_approval(
    prompt: str, labels: Iterable[str], context: str = "", *, design: bool = False
) -> bool:
    """True when a question resembles approval, money, deletion, outward sending or bypass."""
    label_list = list(labels)
    combined = _normalize("\n".join((prompt, *label_list, context)))
    if any(pattern.search(combined) for pattern in _ALWAYS_APPROVAL):
        return True
    if design:
        return False
    if _agreement_only(label_list):
        return True
    return any(pattern.search(combined) for pattern in _APPROVAL_ONLY)
