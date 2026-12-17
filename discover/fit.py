"""Prepare fit-check inputs and summarize only verified evidence."""

import re
from dataclasses import dataclass, replace
from heapq import merge
from typing import Literal, TypedDict

from . import scoring
from .fit_contract import FitCheckError, FitClient, HardRuleFinding, Requirement
from .profile import LISTS


EVALUATOR_VERSION = "4"
_ATTACHED_QUERY = re.compile(r"""\?(?=\S)[^\s)\]>"'\x60]*""")
# Apostrophes can occur in query values. Quotes that cannot occur in a URL,
# angle brackets and whitespace separate tokens.
_TEXT_TOKEN = re.compile(r'[^\s<>"`]+')
_WRAPPED_DESTINATION = re.compile(r"(?:[^?#()]*\])?\(")
_MARKDOWN_LINK = re.compile(r"\[[^\[\]]*\]\(")
_NEUTRAL_REASONS = {
    "no_requirements": "The post names no requirement to check against your product facts.",
    "not_checked": "Not checked against your product facts yet.",
    "off": "The fit check is off.",
}

Band = Literal["strong", "good", "moderate", "weak"]
NeutralState = Literal["no_requirements", "not_checked", "off"]


class MatchSummary(TypedDict):
    state: Literal["checked", "no_requirements", "not_checked", "off"]
    percentage: int | None
    band: Band | None
    confirmed: int | None
    total: int | None
    reason: str


@dataclass(frozen=True)
class _PostField:
    text: str
    positions: tuple[int | None, ...]


def _closing_parenthesis(text, start, end):
    depth = 1
    for pos in range(start, end):
        if text[pos] == "(":
            depth += 1
        elif text[pos] == ")":
            depth -= 1
            if depth == 0:
                return pos
    return end


def _token_spans(text):
    for token in _TEXT_TOKEN.finditer(text):
        pending = [token.span()]
        while pending:
            start, end = pending.pop()
            if start >= end:
                continue
            wrapped = _WRAPPED_DESTINATION.match(text, start, end) or _MARKDOWN_LINK.match(text, start, end)
            if wrapped:
                close = _closing_parenthesis(text, wrapped.end(), end)
                pending.append((close + 1, end))
                if wrapped.group() == "(":
                    # A prose wrapper can contain multiple Markdown links.
                    pending.append((wrapped.end(), close))
                else:
                    yield wrapped.end(), close
                continue
            link = _MARKDOWN_LINK.search(text, start, end)
            if link and "?" not in text[start:link.start()]:
                yield start, link.start()
                pending.append((link.start(), end))
            else:
                yield start, end


def _url_query_spans(text):
    for start, end in _token_spans(text):
        fragment = text.find("#", start, end)
        if fragment != -1:
            end = fragment
        query = text.find("?", start, end)
        if query <= start or query + 1 == end:
            continue
        if any(marker in text[start:query] for marker in "/.:["):
            # Closing prose delimiters may share a token with the URL.
            end = _closing_parenthesis(text, query + 1, end)
            bracket = text.find("]", query + 1, end)
            if bracket != -1:
                end = bracket
            if text[end - 1] == "'":
                end -= 1
            yield query, end


def _surviving_characters(text):
    start = 0
    # Scan the whole source for attached question marks. URL recognition can
    # extend a removal through apostrophes or balanced parentheses in a value.
    attached = (match.span() for match in _ATTACHED_QUERY.finditer(text))
    for query_start, query_end in merge(attached, _url_query_spans(text)):
        yield from range(start, query_start)
        start = max(start, query_end)
    yield from range(start, len(text))


def _without_queries(text):
    return "".join(text[i] for i in _surviving_characters(text))


def confirmed_facts(profile) -> tuple[str, ...]:
    """Serialize the current account's ProfileStore.get() snapshot."""
    if profile is None:
        return ()
    facts = []
    if description := profile.get("description"):
        facts.append(f"Product description: {description}")
    for list_name, (kind, _, _) in LISTS.items():
        for entry in profile.get(list_name, ()):
            name = entry["text"]
            if kind == "plan":
                facts.append(f"Plan: {name}: {entry['price']}")
            else:
                facts.append(f"{kind.capitalize()}: {name}")
    return tuple(_without_queries(fact) for fact in facts)


def _prepare_post(item):
    title = item.get("title") or ""
    excerpt = item.get("excerpt") or ""
    excerpt_offset = len(title) + 2
    untrimmed = (title + "\n\n" + excerpt)[:scoring.POST_CHARS]
    # post_text slices the joined string first, then trims it.
    first = len(untrimmed) - len(untrimmed.lstrip())
    last = len(untrimmed.rstrip())

    def field(text, offset):
        surviving = tuple(_surviving_characters(text))
        positions = tuple(offset + i - first if first <= offset + i < last else None for i in surviving)
        return _PostField("".join(text[i] for i in surviving), positions)

    return field(title, 0), field(excerpt, excerpt_offset)


def _verify(requirements, fields, facts):
    verified = []
    for requirement in requirements:
        quote = requirement.post_quote
        if not quote.strip() or not any(quote in field.text for field in fields):
            continue
        if requirement.verdict != "unknown":
            evidence = requirement.fact_quote
            if not evidence or not evidence.strip() or not any(evidence in fact for fact in facts):
                requirement = replace(requirement, verdict="unknown", fact_quote=None)
        verified.append(requirement)
    return verified


def _identifies_finding(requirement, fields, finding, trigger):
    if requirement.kind != finding.kind and (finding.kind, requirement.kind) != ("limit", "capability"):
        return False
    for field in fields:
        quote = requirement.post_quote
        start = field.text.find(quote)
        while start != -1:
            positions = {pos for pos in field.positions[start:start + len(quote)] if pos is not None}
            if positions and (positions <= trigger or trigger <= positions):
                return True
            start = field.text.find(quote, start + 1)
    return False


def _merge_finding(requirements, fields, finding):
    trigger = {
        pos for field in fields for pos in field.positions
        if pos is not None and finding.start <= pos < finding.end
    }
    rule = Requirement(finding.kind, finding.kind, True, finding.post_quote, "unsupported", finding.fact_quote)
    merged = []
    inserted = False
    for requirement in requirements:
        if trigger and _identifies_finding(requirement, fields, finding, trigger):
            if not inserted:
                merged.append(rule)
                inserted = True
        else:
            merged.append(requirement)
    if not inserted:
        merged.append(rule)
    return merged, rule


def unscored(state: NeutralState) -> MatchSummary:
    count = 0 if state == "no_requirements" else None
    return MatchSummary(state=state, percentage=None, band=None, confirmed=count, total=count,
                        reason=_NEUTRAL_REASONS[state])


def band(percentage: int) -> Band:
    if percentage > 80:
        return "strong"
    if percentage >= 70:
        return "good"
    if percentage >= 50:
        return "moderate"
    return "weak"


def _reason(contradiction, unknown, rule, finding):
    if contradiction is not None:
        if contradiction is rule:
            return finding.reason
        name = " ".join((contradiction.name.strip() or contradiction.post_quote).split()).rstrip(".?!")
        fact = " ".join(contradiction.fact_quote.split())
        return f"Asks for {name}, but your product facts contradict it ({fact})."
    if unknown is not None:
        name = " ".join((unknown.name.strip() or unknown.post_quote).split()).rstrip(".?!")
        return f"No saved fact confirms {name}."
    return "All requirements are confirmed by your product facts."


def evaluate(
    item, facts: tuple[str, ...], check: FitClient, finding: HardRuleFinding | None = None,
) -> MatchSummary:
    """Check one post with its confirmed fact snapshot and optional #145 finding."""
    fields = _prepare_post(item)
    try:
        model_result = check(fields[0].text, fields[1].text, facts)
    except FitCheckError:
        return unscored("not_checked")
    requirements = _verify(model_result, fields, facts)
    rule = None
    if finding is not None:
        requirements, rule = _merge_finding(requirements, fields, finding)
    if not requirements:
        return unscored("no_requirements")

    total = len(requirements)
    confirmed = sum(r.verdict == "supported" for r in requirements)
    percentage = (200 * confirmed + total) // (2 * total)
    mandatory = next((r for r in requirements if r.must and r.verdict == "unsupported"), None)
    if mandatory is not None:
        percentage = min(percentage, 49)
    contradiction = mandatory or next((r for r in requirements if r.verdict == "unsupported"), None)
    unknown = next((r for r in requirements if r.verdict == "unknown"), None)
    return MatchSummary(
        state="checked", percentage=percentage, band=band(percentage), confirmed=confirmed, total=total,
        reason=_reason(contradiction, unknown, rule, finding),
    )
