"""Score feed posts against the confirmed product profile and rank them (#145).

Three parts, each replaceable on its own:

* A provider turns one post and the profile into two probabilities, ``request``
  (is the author asking for a product) and ``fit`` (would this product answer it).
  ``RuleProvider`` needs no network. ``OpenRouterProvider`` asks the decision model
  piloted in docs/product/decider. ``provider_from_env`` picks one from the
  environment and falls back to rules, so no model is ever required.
* Hard rules from dated profile facts run on every read and override the
  provider: a post that needs something the product is not, or that states a
  budget below the cheapest plan, is "No fit" whatever the model said.
* Provider output is cached once per text version of a post, so a refresh
  scores only new or edited posts. A failed call stores nothing: the card shows
  Unknown and the next refresh tries again.

Only the public post title and excerpt and the confirmed profile are sent to a
provider. Keys are used as a request header only and never logged or stored.
Cost is logged per post without post text.
"""
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import logging
import re
import time
from urllib.request import Request, urlopen

from .fit_contract import HardRuleFinding
from . import db as database
from .account_guard import AccountGone, hold_account
from .db import connect
from .profile import ProfileStore

LOG = logging.getLogger("discover.scoring")
FITS, PARTIAL, NO_FIT, UNKNOWN = "fits", "partial", "no_fit", "unknown"
LABELS = {FITS: "Fits", PARTIAL: "Partial", NO_FIT: "No fit", UNKNOWN: "Unknown"}
FITS_AT, PARTIAL_AT = 0.66, 0.33
REQUEST_AT = 0.4
_WORD = re.compile(r"[a-z0-9]+")
_PROFILE_UNSET = object()
MAX_PER_REFRESH = 100
POST_CHARS = 1500
FRESH_HALF_LIFE_HOURS = 48
FRESH_BOOST = 0.5
OPENROUTER_URL = "https://openrouter.ai/api/v1/decisions"
OPENROUTER_MODEL = "perplexity/pplx-decider-flash-v1.3"
QUESTIONS = {  # Same typed questions as docs/product/decider/pilot.py
    "request": {
        "type": "choice",
        "instructions": "What is the author of this post doing?",
        "criteria": {
            "request": "Asking for recommendations, alternatives or a tool/product to use, and has not yet settled on one",
            "other": "Anything else: sharing work, announcing, discussing, complaining, asking a how-to or support "
                     "question, or already decided",
        },
    },
    "fit": {
        "type": "noul",
        "instructions": "Would the product described under 'product' be a relevant, on-topic recommendation in reply "
                        "to this post? It must match the task the author needs, and it must not be the tool the "
                        "author already uses and wants to replace.",
        "criteria": {
            "true": "The product directly addresses what the author is asking for",
            "false": "The product is off-topic, is the author's current tool they want to leave, or the post asks "
                     "for nothing",
        },
    },
}


class ScoreError(Exception):
    """A provider could not score a post. Messages are fixed, never post text or keys."""


class Score:
    """Provider output. ``matched`` lists profile facts (kind, name) that drove a rule-based score."""

    def __init__(self, request, fit, matched=()):
        if not all(isinstance(v, (int, float)) and 0 <= v <= 1 for v in (request, fit)):
            raise ScoreError("The provider returned an invalid score")
        self.request, self.fit, self.matched = float(request), float(fit), list(matched)


def words(text):
    return _WORD.findall((text or "").casefold())


def has_phrase(text, phrase):
    needle = " ".join(words(phrase))
    return bool(needle) and f" {needle} " in f" {' '.join(words(text))} "


def intent(text):
    """Request kind from the same English heuristics the feed uses."""
    from .feed import classify
    return classify(text)


def profile_text(profile):
    """Public product description sent to a model: what it does, what it is not, who it is for."""
    parts = [f"{profile['product']}: {profile['description']}".strip(": ")]
    for label, name in (("Does", "capabilities"), ("Is not and cannot", "limits"),
                        ("For", "audience"), ("Known alternatives", "competitors")):
        if profile.get(name):
            parts.append(f"{label}: " + "; ".join(i["text"] for i in profile[name]))
    return " ".join(parts)


def post_text(item):
    return ((item.get("title") or "") + "\n\n" + (item.get("excerpt") or ""))[:POST_CHARS].strip()


class RuleProvider:
    """Dictionary rules over the confirmed profile. Deterministic, offline, free."""

    name = "rules"

    def score(self, profile, item):
        text = post_text(item)
        request = {"request": 0.8, "uncertain": 0.3}.get(intent(text), 0.05)
        points, matched = 0, []
        for kind, name, weight in [("phrase", "phrases", 2), ("competitor", "competitors", 1)]:
            for entry in profile.get(name, []):
                if has_phrase(text, entry["text"]):
                    points += weight
                    matched.append((kind, entry["text"]))
        vocabulary = {}
        for name, kind in (("capabilities", "capability"), ("audience", "audience")):
            for entry in profile.get(name, []):
                for token in words(entry["text"]):
                    if len(token) >= 5:
                        vocabulary.setdefault(token, (kind, entry["text"]))
        shared = {t for t in words(text) if t in vocabulary}
        if len(shared) >= 2:
            points += 1
            matched.extend(dict.fromkeys(vocabulary[t] for t in shared))
        return Score(request, 0.1 if points == 0 else min(0.9, 0.3 + 0.2 * points), matched)


def _post(url, headers, body, timeout):
    request = Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    with urlopen(request, timeout=timeout) as response:
        return json.loads(response.read(1_000_000))


class OpenRouterProvider:
    """The OpenRouter Decisions API with typed questions. Selected by configuration only."""

    def __init__(self, key, model=OPENROUTER_MODEL, url=OPENROUTER_URL, post=_post, timeout=60):
        self.model, self.url, self.post, self.timeout = model, url, post, timeout
        self._key = key
        self.name = "openrouter:" + model
        self.usage = None

    def __repr__(self):
        return f"OpenRouterProvider({self.model!r})"

    def score(self, profile, item):
        headers = {"Content-Type": "application/json", "Authorization": "Bearer " + self._key}
        body = {"model": self.model, "questions": QUESTIONS,
                "state": {"product": profile_text(profile), "post": post_text(item)}}
        try:
            reply = self.post(self.url, headers, body, self.timeout)
            answers = reply["answers"]
            request = answers["request"]["probabilities"]["request"]
            fit = answers["fit"]["noul"]
            usage = reply.get("usage")
            self.usage = usage if isinstance(usage, dict) else None
            return Score(request, fit)
        except ScoreError:
            raise
        except Exception:
            raise ScoreError("The scoring request failed") from None


def provider_from_env(environ):
    """EB_SCORER selects ``rules`` (default) or ``openrouter``; the latter needs OPENROUTER_API_KEY
    and otherwise falls back to rules. EB_SCORER_MODEL overrides the model."""
    choice = (environ.get("EB_SCORER") or "rules").strip().lower()
    key = (environ.get("OPENROUTER_API_KEY") or "").strip()
    if choice == "openrouter" and key:
        return OpenRouterProvider(key, (environ.get("EB_SCORER_MODEL") or "").strip() or OPENROUTER_MODEL)
    return RuleProvider()


def setup(db):
    db.execute("""CREATE TABLE IF NOT EXISTS post_scores(
        account TEXT, product TEXT, id TEXT, basis TEXT, provider TEXT,
        request REAL, fit REAL, matched TEXT, scored TEXT,
        PRIMARY KEY(account, product, id, basis, provider))""")


def basis(item, profile):
    """One scored version: the post text plus the confirmed profile snapshot."""
    raw = json.dumps([post_text(item), profile["confirmed"]])
    return hashlib.sha256(raw.encode()).hexdigest()[:24]


def score_items(path, account, items, provider, profile, clock=time.monotonic):
    """Score posts that have no stored result for their text version. Returns (scored, failed).

    A failure leaves the post unscored so the next refresh retries it. Nothing here
    logs post text, and the newest MAX_PER_REFRESH posts are tried per call.
    """
    done = failed = 0
    with closing(connect(path)) as db:
        if not database.once(path, "scores", setup):
            setup(db)
        product = profile["product"]
        have = {tuple(r) for r in db.execute(
            "SELECT id, basis FROM post_scores WHERE account=? AND product=? AND provider=?",
            (account, product, provider.name))}
        db.commit()  # Release the server connection while waiting on model calls.
        todo = [i for i in items if (i["id"], basis(i, profile)) not in have][:MAX_PER_REFRESH]
        for item in todo:
            started = clock()
            try:
                result = provider.score(profile, item)
            except ScoreError:
                failed += 1
                LOG.info("score failed provider=%s post=%s", provider.name, item["id"])
                continue
            usage = getattr(provider, "usage", None) or {}
            cost = usage.get("cost") if isinstance(usage.get("cost"), (int, float)) else None
            LOG.info("scored provider=%s post=%s seconds=%.2f cost=%s", provider.name, item["id"],
                     clock() - started, cost)
            try:
                with db:
                    hold_account(db, account)
                    db.execute("""INSERT INTO post_scores VALUES(?,?,?,?,?,?,?,?,?)
                        ON CONFLICT(account, product, id, basis, provider) DO UPDATE SET request=excluded.request,
                        fit=excluded.fit, matched=excluded.matched, scored=excluded.scored""",
                               (account, product, item["id"], basis(item, profile), provider.name,
                                result.request, result.fit, json.dumps(result.matched),
                                datetime.now(timezone.utc).isoformat()))
            except AccountGone:
                LOG.info("Score write skipped because the account was deleted")
                break
            done += 1
    return done, failed


def scorer(provider):
    """Hook for Store.refresh: score the fresh snapshot once the founder has a confirmed profile."""
    def run(store, product, items):
        profile = ProfileStore(store.path, store.account).get()
        if profile is not None and profile["product"] == product:
            return score_items(store.path, store.account, items, provider, profile)
        return 0, 0
    return run


def _prices(text):
    return [float(n.replace(",", "")) for n in re.findall(r"(?<![\w.])\$\s?([0-9][0-9,]*(?:\.[0-9]+)?)", text or "")]


def _phrase_span(text, phrase):
    needle = words(phrase)
    if not needle:
        return None
    folded = text.casefold()
    matches = list(_WORD.finditer(folded))
    tokens = [match.group() for match in matches]
    for start in range(len(tokens) - len(needle) + 1):
        end = start + len(needle)
        if tokens[start:end] == needle:
            first, last = matches[start].start(), matches[end - 1].end()
            if len(folded) == len(text):
                return first, last
            # Casefold can expand a source character into multiple characters.
            positions = [index for index, char in enumerate(text) for _ in char.casefold()]
            return positions[first], positions[last - 1] + 1
    return None


def _hard_rule(profile, item):
    text = post_text(item)
    for entry in profile.get("limits", []):
        term = re.sub(r"^(?:is |are |does |do |will )?(?:not|no|never|cannot|can't|without)\s+(?:an? |the |be |a )?",
                      "", entry["text"].strip(), flags=re.I)
        if span := _phrase_span(text, term):
            return f"The post needs {term}, which the product is not or cannot do.", entry, "limit", span
    prices = [p for plan in profile.get("plans", []) for p in _prices(plan.get("price", ""))]
    if prices:
        low = min(prices)
        for m in re.finditer(r"(?:under|below|less than|at most|up to|max(?:imum)?|budget(?: of)?|within)\s*"
                             r"(?:is\s*)?\$\s?([0-9][0-9,]*(?:\.[0-9]+)?)", text, re.I):
            wanted = float(m.group(1).replace(",", ""))
            if wanted < low:
                plan = next(p for p in profile["plans"] if low in _prices(p.get("price", "")))
                reason = f"The post's budget is below the cheapest plan ({plan['price']})."
                return reason, plan, "plan", m.span()
    return None


def hard_rule(profile, item):
    """The first violated limit or price, as (reason, fact entry, kind), or None."""
    decision = _hard_rule(profile, item)
    return decision[:3] if decision else None


def hard_rule_finding(profile, item) -> HardRuleFinding | None:
    """Return the same rule's verified fact and its original joined-text trigger."""
    from .fit import confirmed_facts

    decision = _hard_rule(profile, item)
    if decision is None:
        return None
    reason, entry, kind, (start, end) = decision
    fact, = confirmed_facts({"plans" if kind == "plan" else "limits": [entry]})
    return HardRuleFinding("price" if kind == "plan" else "limit", start, end,
                           post_text(item)[start:end], fact, reason)


def is_request(request):
    return request is not None and request >= REQUEST_AT


def verdict(profile, item, cached, hours=None):
    """Card verdict from cached provider output and the current facts. ``cached`` is a row or None."""
    ruled = hard_rule(profile, item)
    fact = None
    if ruled:
        reason, entry, kind = ruled
        fact = dict(kind=kind, name=entry["text"], source=entry["source"], dated=entry["dated"])
        return dict(verdict=NO_FIT, label=LABELS[NO_FIT], reason=reason, fact=fact, request=cached and cached[0],
                    fit=0.0, rank=0.0, hard_rule=True)
    if cached is None:
        return dict(verdict=UNKNOWN, label=LABELS[UNKNOWN], reason="Not scored yet; it will be retried on the "
                    "next refresh.", fact=None, request=None, fit=None, rank=None, hard_rule=False)
    request, fit, matched = cached
    state = FITS if fit >= FITS_AT else PARTIAL if fit >= PARTIAL_AT else NO_FIT
    found = next(((k, n) for k, n in matched if k in ("phrase", "competitor", "capability", "audience")), None)
    if found:
        entry = next((e for e in profile.get({"phrase": "phrases", "competitor": "competitors",
                      "capability": "capabilities", "audience": "audience"}[found[0]], [])
                      if e["text"] == found[1]), None)
        if entry:
            fact = dict(kind=found[0], name=entry["text"], source=entry["source"], dated=entry["dated"])
    reason = {FITS: "Looks like a request your product answers.",
              PARTIAL: "Partly related to what your product does.",
              NO_FIT: "Does not look like something your product answers."}[state]
    if not is_request(request) and state != NO_FIT:
        reason = "Matches your product, but the author may not be asking for a tool."
    boost = 1 + FRESH_BOOST * 0.5 ** ((hours or 0) / FRESH_HALF_LIFE_HOURS)
    return dict(verdict=state, label=LABELS[state], reason=reason, fact=fact, request=request, fit=fit,
                rank=request * fit * boost, hard_rule=False)


def annotate(path, account, provider, feed, *, profile=_PROFILE_UNSET):
    """Add a ``fit`` verdict to every item and sort by rank: scored first, best first; unknown last, newest first."""
    if profile is _PROFILE_UNSET:
        profile = ProfileStore(path, account).get()
    items = feed["items"]
    feed["provider"] = provider.name
    if profile is None:
        for item in items:
            item["fit"] = dict(verdict=UNKNOWN, label=LABELS[UNKNOWN], fact=None, rank=None, hard_rule=False,
                               reason="Confirm your product profile to see how posts fit.")
        return feed
    with closing(connect(path)) as db:
        if not database.once(path, "scores", setup):
            setup(db)
        rows = {(r[0], r[1]): (r[2], r[3], json.loads(r[4])) for r in db.execute(
            "SELECT id, basis, request, fit, matched FROM post_scores WHERE account=? AND product=? AND provider=?",
            (account, profile["product"], provider.name))}
    now = datetime.now(timezone.utc)
    for item in items:
        try:
            hours = max(0.0, (now - datetime.fromisoformat(item["posted"])).total_seconds() / 3600)
        except (KeyError, TypeError, ValueError):
            hours = None
        item["fit"] = verdict(profile, item, rows.get((item["id"], basis(item, profile))), hours)
    items.sort(key=lambda i: (i["fit"]["rank"] is None, -(i["fit"]["rank"] or 0.0), _newest(i)))
    return feed


def _newest(item):
    try:
        return -datetime.fromisoformat(item["posted"]).timestamp()
    except (KeyError, TypeError, ValueError):
        return 0.0
