### verify-requirements

- Goal: Own `discover/fit_contract.py`, the sole definition of `REQUIREMENTS_SCHEMA`, `Requirement`, `HardRuleFinding`, `FitCheckError`, `validate_response(payload: object) -> list[Requirement]` and the client contract `check(title: str, excerpt: str, facts: tuple[str, ...]) -> list[Requirement]`. Define `post_quote` as a required string permitting blank values. Invalid structure raises a sanitized `FitCheckError`. Implement input preparation, literal model-evidence verification and summary calculation in `discover/fit.py`. Strip URL query parameters and exclude author, provenance, drafts and account identifiers. Drop each blank or unverified model post quote independently. Downgrade decisive model verdicts without a verified fact quote to `unknown`. Consume `HardRuleFinding(kind, start, end, post_quote, fact_quote, reason)` with offsets in the exact joined string returned by `scoring.post_text(item)`. Preserve the finding independently of model-quote verification. Map surviving characters of verified per-field model quotes to joined-text positions and use the plan’s kind and containment rules to deduplicate. Replace the first matching entry, collapse duplicates for that constraint, preserve unrelated requirements and append a missing finding once. Compute half-up percentage, mandatory cap, band and main reason. Preserve the distinction between valid empty results and failed checks.
- Files: `discover/fit_contract.py`, `discover/fit.py`, `discover/test_fit.py`, `discover/fit_eval.py`, `discover/fixtures/fit_eval.json`
- Depends: none
- Criteria: 2, 4–14, 20, 29
- Tests: Use a fake client and labeled fixtures, including both free-plan LinkedIn cases. Pass one supported entry, one empty post quote and one whitespace-only post quote through validation and evaluation together. Expect `checked`, `1 of 1`, `100%`. Separately reject missing or wrongly typed fields. Test foreign facts, cross-field fragments and unverified evidence. Table-test rounding, boundaries, reason priority and `49%` with `4 of 5` confirmed. Exercise price and capability-limit findings against omitted, conflicting and duplicate entries while retaining a separate same-kind requirement. Test joined-span deduplication for `budget\n\n$10` against a verified `$10`, a wholly removed trigger with no surviving quote, and a visible trigger whose position shifted after query removal.

### openrouter-client

- Goal: Implement the callable defined by `verify-requirements`. Import `REQUIREMENTS_SCHEMA` for the outgoing strict schema and call `validate_response` on the decoded response. Return validated `Requirement` entries, including a valid empty list. Raise sanitized `FitCheckError` on malformed JSON, invalid structure, transport exhaustion or route exhaustion. Ship model ID `deepseek/deepseek-v4.1-flash-1214`, provider order and allowlist `stepfun/fp8`, `deepinfra/fp8`, `morph/fp8`, fp8 only, and gateway price caps of $0.10 input and $0.50 output per million tokens. Require parameter support, disable reasoning and allow fallback only within configured limits. Read `OPENROUTER_API_KEY` from the environment. Apply a timeout per attempt and at most three attempts with exponential backoff and jitter for transient failures. Emit sanitized per-attempt telemetry with actual provider, input/output tokens and reported cost, using null for unavailable measurements.
- Files: `discover/fit_openrouter.py`, `discover/fit-route.json`, `discover/test_fit_openrouter.py`
- Depends: verify-requirements
- Criteria: 4, 7, 19, 20, 23–29
- Tests: Capture the request and assert its strict schema equals the shared schema. Through the real client with a fake transport, return a valid empty array, a mixed response containing a blank quote, a wrongly typed quote and malformed JSON. Verify success versus `FitCheckError` according to the shared contract. Inspect reasoning and routing fields, vary each route setting, and simulate price fallback and allowlist exhaustion. Inject timeout, rate limit, transient and permanent failures. Check retries, jitter, telemetry and redaction offline.

### match-badge

- Goal: Implement approved screen `discover-feed-match` from `docs/specs/features/issue-144/ui-spec.md` in the design system. Give the badge, tooltip, minimum filter and relevance sort one shared way to read a conversation’s match summary. Preserve illustrative fixtures and distinguish mandatory from optional contradictions in them. Render the capped integer and band color. The checked tooltip includes the band label, main reason and confirmed count even when every requirement is confirmed. Use the approved neutral texts for `no_requirements`, `not_checked` and `off`. Preserve keyboard and hover access, the 70% default and visibility of every unnumbered state at every minimum.
- Files: `design-system/src/discover/fit.ts`, `design-system/src/discover/fixtures.ts`, `design-system/src/discover/PostMetrics.tsx`, `design-system/src/discover/FeedPreferences.tsx`, `design-system/src/discover/DiscoverApp.tsx`, `design-system/tests/match-summary.test.mjs`
- Depends: none
- Criteria: 1, 6, 10, 11, 14–18
- Tests: Exercise the approved four-state matrix, including `49% match` with `4 of 5 requirements confirmed`, an all-confirmed tooltip and distinct tooltips for the two `Not checked yet` badges. Check the shared minimum and relevance helpers against those same summaries. Run the existing design-system checks and verify the tooltip by hover and keyboard focus.

### refresh-match

- Goal: Integrate the shared client and evaluator after #145 scoring. Centralize the existing `request >= 0.4` gate. In `discover/scoring.py`, expose `HardRuleFinding | None` from the existing rule decision while preserving #145’s matcher, rule priority and legacy callers. Map `plan` to `price` and `limit` to `limit`. Supply the half-open trigger offsets and literal slice of `scoring.post_text(item)`, current confirmed fact and existing reason. Keep the finding valid across the title/excerpt join and when URL-query removal hides or shifts its trigger. Pass it to the evaluator for deduplication in joined-text coordinates. Add `--fit-check`. Missing flag or key yields `off`, including with a warm cache. Invalid configuration yields `not_checked` with a sanitized diagnostic. Share a 20-check budget across one refresh invocation and its account loop. Deduplicate posts, coordinate overlapping refreshes and give deferred work a turn ahead of repeated failures. Atomically cache successful summaries by account, product, post ID, digest of the original post fields, fact version, model and evaluator version. Attach `items[].match` on GET using current inputs. Preserve `items[].fit`, #145 order and read-only GET behavior.
- Files: `discover/__main__.py`, `discover/feed.py`, `discover/scoring.py`, `discover/fit_cache.py`, `discover/test_fit_refresh.py`, `discover/test_fit_http.py`
- Depends: verify-requirements, openrouter-client
- Criteria: 1–3, 6, 8, 10, 12, 13, 19–22, 26–29
- Tests: Drive refresh and authenticated GET with a fake client, two accounts and a temporary database. Test missing, below-threshold and exactly `0.4` request signals. Exercise real #145 budget and capability-limit conflicts. Add three end-to-end budget regressions: `budget` at the end of the title with `$10` at the start of the excerpt, `under$10` wholly inside a stripped query, and `under $10` adjacent to a URL whose query was stripped. In each case assert the legacy decision, joined-text slice, current fact, existing reason, single denominator contribution and `49%` with `4 of 5` confirmed. Inspect the captured model input for per-field separation and query removal. Change only a query that caused a rule hit and confirm cache invalidation. Check all four API shapes, zero calls on GET, the shared 20-check limit, overlapping refreshes, deferred progress and stale-input invalidation. Inject client failures and verify feed availability, absence of failed cache entries, later retry and secret redaction.

### app-feed-match

- Goal: Connect `items[].match` to the production app’s approved `discover-feed-match` screen. Type the four API states, map an absent summary from an older server to `not_checked`, and pass the summary through `toConversation` to the shared badge and preference helpers. Use the capped percentage for “Most relevant”. Keep #145 order within equal scores and within the unnumbered group. Render only the badge and its tooltip for fit information.
- Files: `app/src/api.ts`, `app/src/feed-model.ts`, `app/src/screens/Feed.tsx`, `app/test_feed_match.py`
- Depends: match-badge
- Criteria: 1, 3, 6, 10, 13–18
- Tests: Drive the real feed screen with controlled API responses covering all four states and a missing `match` field. Check approved badge and tooltip copy, including all-confirmed, and absence of requirement lists and legacy verdict labels. Exercise default 70%, minimum 100%, and a minimum low enough to reveal the capped card. Check descending order, tied scores and multiple unnumbered cards against their incoming order.

### document-fit-contract

- Goal: Document `GET /api/discover` in `discover/README.md`, including `items[].match` types, nullability, counts, reason priority, eligibility, opt-in configuration, retry and cache behavior. Update V1-4 and directly conflicting nearby text in `docs/specs/PRD.md` to describe the capped percentage, evidence rules and approved card. The orchestrator owns the V1 row in `docs/HANDOFF.md` at delivery.
- Files: `discover/README.md`, `docs/specs/PRD.md`
- Depends: refresh-match, app-feed-match
- Criteria: 13, 30
- Tests: Compare the documented examples for all four states with the HTTP contract tests. Read V1-4 and its LinkedIn example against the labeled eval and approved screen. Check that directly related PRD text consistently describes the percentage and the single visible reason.

### measure-labeled-sample

- Goal: Use the orchestrator-provided environment key to run one public-safe labeled post through the implemented production route. Record the sample identifier, expected and observed outcome, model, actual provider, measured input/output tokens and reported USD cost for the post. Return the measurement as PR-ready text to the orchestrator for inclusion in the PR. Keep the key, prompt and raw response out of the evidence.
- Files: none
- Depends: document-fit-contract
- Criteria: 27, 28, 31
- Tests: Compare the observed summary with the label and reconcile the per-post measurement with telemetry for every attempt belonging to that check. If a call lacks usage or cost data, identify the missing measurement explicitly and leave criterion 31 open until measured evidence is available.
