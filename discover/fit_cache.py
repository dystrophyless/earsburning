"""Scope verified match summaries to the original post and confirmed facts."""

import hashlib
import json
import logging
from contextlib import closing
from copy import copy
from pathlib import Path
from threading import Lock

from . import db as database
from . import fit, scoring
from .account_guard import AccountGone, hold_account
from .db import connect
from .fit_openrouter import OpenRouterClient
from .profile import LISTS, ProfileStore


MAX_CHECKS = 20
LOG = logging.getLogger(__name__)
_KEY = "account=? AND product=? AND post=? AND post_digest=? AND facts_digest=? AND model=? AND evaluator=?"


def setup(db):
    db.execute("""CREATE TABLE IF NOT EXISTS fit_matches (
        account TEXT NOT NULL, product TEXT NOT NULL, post TEXT NOT NULL,
        post_digest TEXT NOT NULL, facts_digest TEXT NOT NULL, model TEXT NOT NULL,
        evaluator TEXT NOT NULL, summary TEXT NOT NULL,
        PRIMARY KEY(account, product, post, post_digest, facts_digest, model, evaluator))""")


def _digest(value):
    return hashlib.sha256(json.dumps(value, separators=(",", ":"), sort_keys=True).encode()).hexdigest()


def _facts_digest(profile):
    # Hash the original matching inputs, including the raw price and limit text used by #145.
    return _digest([profile["description"], {
        name: [(entry["text"], entry.get("price")) for entry in profile.get(name, ())]
        for name in LISTS
    }])


def _lookup(db, key):
    row = db.execute(f"SELECT summary FROM fit_matches WHERE {_KEY}", key).fetchone()
    return json.loads(row[0]) if row is not None else None


def _save(path, key, summary):
    """Save a summary and return False if the account has been deleted."""
    try:
        with closing(connect(path)) as db, db:
            hold_account(db, key[0])
            db.execute("""INSERT INTO fit_matches
                (account, product, post, post_digest, facts_digest, model, evaluator, summary)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(account, product, post, post_digest, facts_digest, model, evaluator)
                DO NOTHING""", (*key, json.dumps(summary)))
    except AccountGone:
        LOG.info("Fit check cache write skipped because the account was deleted")
        return False
    return True


class FitCheck:
    """One server's cached read path and refresh coordinator."""

    def __init__(self, provider, client=None, *, invalid_config=False):
        self.provider = provider
        self.client = client
        self.neutral = fit.unscored("off" if client is None and not invalid_config else "not_checked")
        self._lock = Lock()
        self._generation = 0
        self._failures = {}

    def _keys(self, store, feed, profile):
        if profile is None or profile["product"] != feed["productId"]:
            return
        version = _facts_digest(profile)
        for item in feed["items"]:
            if scoring.is_request(item["fit"].get("request")):
                post_digest = _digest([item.get("title"), item.get("excerpt")])
                yield item, (store.account, feed["productId"], item["id"], post_digest, version,
                             self.client.model_id, fit.EVALUATOR_VERSION)

    def annotate(self, store, feed):
        """Preserve the legacy annotation and attach summaries without calling the model."""
        profile = ProfileStore(store.path, store.account).get()
        scoring.annotate(store.path, store.account, self.provider, feed, profile=profile)
        for item in feed["items"]:
            item["match"] = self.neutral.copy()
        if self.client is not None:
            try:
                with closing(connect(store.path)) as db:
                    for item, key in self._keys(store, feed, profile):
                        if summary := _lookup(db, key):
                            item["match"] = summary
            except database.Error:
                LOG.warning("Fit check cache read failed")
        return feed

    @property
    def enabled(self):
        return self.client is not None

    def check_items(self, store, product, items, attempts):
        """Attach match summaries and return this batch's reported model usage."""
        usage = dict(calls=0, input_tokens=0, output_tokens=0, cost_usd=0.0, usage_missing=0)
        for item in items:
            item["match"] = self.neutral.copy()
        if not self.enabled:
            return usage
        profile = getattr(store, "profile", None)
        if profile is None:
            profile = ProfileStore(store.path, store.account).get()
        facts = fit.confirmed_facts(profile)
        client = self.client
        if isinstance(client, OpenRouterClient):
            # Keep per-batch usage local, while sharing the original circuit breaker.
            client = copy(client)
            original_log = client._log

            def log(entry):
                original_log(entry)
                usage["calls"] += 1
                for name in ("input_tokens", "output_tokens", "cost_usd"):
                    usage[name] += entry[name] or 0
                usage["usage_missing"] += entry["input_tokens"] is None or entry["output_tokens"] is None

            client._log = log

        with closing(connect(store.path)) as db:
            misses = []
            for item, key in self._keys(store, dict(productId=product, items=items), profile):
                summary = _lookup(db, key)
                if summary is None:
                    misses.append((item, key))
                else:
                    item["match"] = summary
        for item, key in misses:
            finding = scoring.hard_rule_finding(profile, item)
            calls_before = usage["calls"]
            for _ in range(attempts):
                summary = fit.evaluate(item, facts, client.check, finding)
                item["match"] = summary
                if summary["state"] in ("checked", "no_requirements"):
                    try:
                        if not _save(store.path, key, summary):
                            return usage
                    except database.Error:
                        LOG.warning("Fit check cache write failed")
                    break
                # The OpenRouter client already retries transport failures.
                if usage["calls"] - calls_before >= attempts:
                    break
        return usage

    def refresh(self, targets):
        """Check a shared batch of (Store, product) scopes after #145 scoring."""
        if self.client is None:
            return
        with self._lock:
            self._generation += 1
            pending = []
            seen = set()
            for store, product in targets:
                target = store.path if database.is_postgres(store.path) else Path(store.path).resolve()
                scope = (target, store.account, product)
                if scope in seen:
                    continue
                seen.add(scope)
                try:
                    pending.extend(self._misses(store, product, scope))
                except database.Error:
                    LOG.warning("Fit check cache read failed")
            # Never-attempted work comes first. Among retries, give the oldest failures a turn.
            pending.sort(key=lambda candidate: candidate[0])
            deleted_accounts = set()
            for _, scope, key, item, facts, profile in pending[:MAX_CHECKS]:
                account_scope = (scope[0], scope[1])
                if account_scope in deleted_accounts:
                    continue
                failures = self._failures[scope]
                summary = fit.evaluate(item, facts, self.client.check, scoring.hard_rule_finding(profile, item))
                if summary["state"] not in ("checked", "no_requirements"):
                    failures[key] = self._generation
                    continue
                try:
                    if not _save(scope[0], key, summary):
                        deleted_accounts.add(account_scope)
                except database.Error:
                    LOG.warning("Fit check cache write failed")
                    failures[key] = self._generation
                else:
                    failures.pop(key, None)

    def _misses(self, store, product, scope):
        profile = ProfileStore(store.path, store.account).get()
        feed = scoring.annotate(store.path, store.account, self.provider, store.feed(product), profile=profile)
        facts = fit.confirmed_facts(profile)
        previous = self._failures.get(scope, {})
        failures = self._failures[scope] = {}
        seen = set()
        with closing(connect(store.path)) as db:
            for item, key in self._keys(store, feed, profile):
                if item["id"] in seen:
                    continue
                seen.add(item["id"])
                if _lookup(db, key) is None:
                    attempted = previous.get(key, 0)
                    if attempted:
                        failures[key] = attempted
                    yield attempted, scope, key, item, facts, profile
