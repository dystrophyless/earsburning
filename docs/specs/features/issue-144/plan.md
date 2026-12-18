UI: required

## Implementation plan for #144

**Design approval.** The owner approved screen `discover-feed-match` in `docs/specs/features/issue-144/ui-spec.md`. The document records `Status: Approved`.

### Refresh and scoring

1. In `discover/__main__.py`, add an explicit `--fit-check` flag and read `OPENROUTER_API_KEY` from the server environment. With the flag absent or the key missing, every card is `off`, including cards with cached results. With the flag and key present but invalid routing configuration, log a sanitized configuration error and return `not_checked`. Discover starts and serves the feed in all three cases.
2. In `discover/feed.py`, run the fit stage after #145 has scored the refreshed posts. In `discover/scoring.py`, expose the existing request decision and hard-rule evidence to that stage. Use the request signal independently of product fit. Centralize the existing `0.4` low-intent boundary and test it at `0.4`. An absent request score is ineligible. A `No fit` verdict alone cannot distinguish a non-request from a genuine request with an impossible budget. Preserve #145 matching, ranking and existing consumers.
3. In `discover/fit.py`, take one snapshot of the confirmed facts for the active account and product, using `discover/profile.py` and `discover/facts.py`. Serialize the fact text needed for matching, including plan names, prices and restrictions. Exclude drafts, provenance URLs, timestamps and account identifiers from model input. Send just the post title, excerpt and this fact snapshot as data. Strip URL query parameters even when a URL appears inside the excerpt. Verify model quotes against the corresponding text actually sent. Keep the position mapping needed to reconcile verified model entries with local #145 findings.
4. Look up successful summaries before allocating checks. Give each distinct eligible uncached post one logical check per refresh, with a shared maximum of 20 across the refresh invocation, including its account loop. Process misses in server order. On later refreshes cached successes consume no slots. Rotate deferred work ahead of repeated failures so the first 20 failing posts cannot starve the rest. Coordinate overlapping refreshes for the same account/product so they cannot start concurrent checks for the same input.
5. Keep `/api/discover` read-only with respect to model calls. After `scoring.annotate` establishes server order, attach the current summary to each item. A changed fact or post invalidates the read immediately. Until a refresh checks the new input, that card is `not_checked`.

### Model contract and evidence

`discover/fit_contract.py`, owned by `verify-requirements`, is the single source of the wire schema and the shared Python interfaces. It exports `REQUIREMENTS_SCHEMA`, the validated `Requirement` record, `FitCheckError`, `HardRuleFinding` and `validate_response(payload: object) -> list[Requirement]`. The validator uses `REQUIREMENTS_SCHEMA` as its structural contract. Transport imports that same schema object for the outgoing request and calls that validator on the decoded response.

The callable shared by the live client, fake client and refresh stage is `check(title: str, excerpt: str, facts: tuple[str, ...]) -> list[Requirement]`. Its arguments are the prepared post fields and serialized confirmed facts for one account/product. An empty list means a valid empty model result. Transport exhaustion, an unavailable route, malformed JSON or a structurally invalid response raises `FitCheckError` with a sanitized failure category. These failures never return an empty list. The refresh stage maps them to uncached `not_checked`. Configuration validation occurs at startup.

Add `discover/fit_openrouter.py` for transport and `discover/fit-route.json` for model ID, ordered providers, quantizations and maximum input/output prices. Use catalog ID `deepseek/deepseek-v4.1-flash-1214` for **DeepSeek V4.1 Flash 1214**. Request strict JSON Schema output with reasoning disabled. The response is an object with one required `requirements` array. Each entry has these required fields:

| Field | Structural contract | Evidence rule |
|---|---|---|
| `name` | Nonempty string | Names one buyer requirement |
| `kind` | `capability`, `price`, `platform`, `limit` or `other` | Describes the buyer requirement |
| `must` | Boolean | Controls eligibility for the mandatory-contradiction cap |
| `post_quote` | String, including `""` and whitespace-only strings | Keep the entry only if the quote is nonblank and occurs verbatim within the prepared title or within the prepared excerpt |
| `verdict` | `supported`, `unsupported` or `unknown` | A decisive verdict needs verified fact evidence |
| `fact_quote` | String or null | For a decisive verdict, require a nonblank verbatim span within one serialized confirmed fact |

Reject malformed JSON, missing required fields, invalid types, invalid enums and extra properties for the whole post. Once the response passes structural validation, apply evidence checks per entry. A blank or nonliteral `post_quote` drops only that entry. In a response containing one valid supported entry and one blank-quote entry, the supported entry survives and the total is one. Downgrade a decisive verdict with null, blank or unverified fact evidence to `unknown`. Do not case-fold, stem, concatenate fields or combine fragments for model quote verification. The model interprets meaning. A successful literal check establishes that the cited text exists.

### Shared hard-rule finding

For an eligible request, `discover/scoring.py` supplies `HardRuleFinding | None` to the evaluator. Its evidence comes from the deterministic #145 decision. Use the exact string returned by `discover.scoring.post_text(item)`: #145 joins the original title and excerpt with `"\n\n"`, slices to `POST_CHARS`, then applies `.strip()`. Keep that order and the existing matcher, including rule priority and first-match behavior. Capture the occurrence that caused the decision. For a token-based limit match, record the original joined-text interval from the first matched token through the last.

Define the record in `discover/fit_contract.py`:

| Field | Type and meaning |
|---|---|
| `kind` | `Literal["price", "limit"]`. Map #145’s internal `plan` result to `price` and its `limit` result to `limit`. |
| `start`, `end` | Integer half-open character offsets into the exact joined string returned by `scoring.post_text(item)` |
| `post_quote` | Exact `scoring.post_text(item)[start:end]`, including any field separator or URL query text consumed by #145 |
| `fact_quote` | Evidence from the current confirmed fact snapshot, such as the cheapest plan’s price or applicable product limit |
| `reason` | The existing #145 rule reason |

Preserve the existing `hard_rule` return shape for current callers. Obtain the finding and the legacy result from the same decision. The finding has no single-field designation. It remains valid when its trigger crosses the field boundary, lies inside a removed URL query, or follows a removal that shifts prepared-text offsets. Keep the raw matched span internal. Only the approved summary, including the rule reason when selected, reaches the card. The model receives the same query-stripped fields as before.

**Deduplication.** Merge the finding after model response validation and individual evidence checks, before computing totals. Identify the ruled constraint by `(kind, start, end)` in #145’s joined-text coordinate system.

1. When preparing title and excerpt, retain a local mapping from surviving characters to original positions. Account for the join separator, truncation and leading trim when translating original positions into #145 coordinates. A removed query contributes no surviving characters. No mapping is sent to the provider.
2. Locate each verified model quote within its prepared field. For each exact occurrence, map its surviving characters to positions in the joined text. Compare those positions with `[start, end)`. Match when the quote’s mapped positions are contained in the trigger, or when the quote covers all surviving trigger positions. Require at least one shared source character. A gap from query removal supplies no evidence. A quote at an unrelated occurrence, a shared fact or a shared kind alone does not establish identity.
3. For a `price` finding, consider model entries of kind `price`. For a `limit` finding, consider `capability` and `limit`. Thus a verified price quote `$10` can identify the #145 trigger `budget\n\n$10` without the model ever quoting across fields. A trigger wholly removed from the model input has no surviving positions and yields no model-quote match.
4. Replace the first matching entry with the rule-backed `must=true, unsupported` entry and remove additional entries matching that constraint. Preserve unrelated entries in order. If none matches, append the finding once. A valid empty model result can therefore yield a checked mandatory contradiction. A failed model check still yields `not_checked`.

### Percentage and reason

Compute the integer percentage once in Python. Use nearest integer with halves rounded up, consistent with the design system’s `Math.round`. Each retained requirement counts once, including unknowns. For a verified mandatory contradiction use `min(percentage, 49)`. Derive the band from the final integer. Select one reason in the following order, preserving requirement order within each group:

1. Mandatory contradiction, using the #145 reason for a rule-derived finding.
2. Other contradiction.
3. First unknown, explaining which requirement lacks confirmation.
4. “All requirements are confirmed by your product facts.”

Generate the sentence from the selected requirement and verified evidence. An unverified fact quote must never appear as the explanation.

### API, cache and card

`GET /api/discover` adds `items[].match`. Preserve `items[].fit` for existing #145 consumers. Document these invariants in `discover/README.md` and mirror them in `app/src/api.ts`.

| `state` | `percentage` and `band` | `confirmed` and `total` | `reason` |
|---|---|---|---|
| `checked` | Integer 0–100 and `strong`, `good`, `moderate` or `weak` | Integers, `0 ≤ confirmed ≤ total`, `total > 0` | One nonempty sentence |
| `no_requirements` | Both null | Both zero | No requirement found |
| `not_checked` | Both null | Both null | Neutral unchecked message |
| `off` | Both null | Both null | Fit check is off |

Persist successful `checked` and `no_requirements` summaries in SQLite. Use a unique key over account, product, post ID, a digest of the two distinctly encoded **original** post fields, and a version digest of the canonical confirmed fact snapshot. Hashing the original fields ensures that an edit confined to a stripped URL query invalidates a #145-dependent summary even if the model payload is identical. Namespace the cache by evaluator/schema version and configured model. Write the complete summary atomically after validation. No cache rows for ineligible posts, provider failures, schema failures or deferred checks. An in-flight response for an old snapshot can only populate its old key.

In `design-system/src/discover/fit.ts`, `fixtures.ts` and `PostMetrics.tsx`, give the existing `Match` badge, `fitHint`, `passesMinimum` and `relevance` one common summary. Keep illustrative fixtures usable. Give their mandatory and optional contradictions explicit semantics. Today the badge displays `score`, the filter reads `effective`, and the fully confirmed tooltip omits the count. Update all three paths together.

In `app/src/feed-model.ts`, map `items[].match` onto the conversation. Treat an absent summary from an older server as `not_checked`. In `app/src/screens/Feed.tsx`, use that same summary for minimum-match filtering and sorting. Keep the default at 70%. All three unnumbered states pass every minimum. “Most relevant” places numbered cards first by descending percentage, then unnumbered cards. Preserve incoming #145 order within equal percentages and within the unnumbered group. Render approved screen `discover-feed-match`.

### Transport, failures and measurement

Use the configured provider order and an allowlist containing exactly those endpoints. Require support for the requested parameters, fp8 quantization and gateway-enforced maximum prices on every attempt. Permit fallback within the allowlist. A price increase at StepFun must allow DeepInfra or Morph to serve the same request under the caps. Exhaustion yields `not_checked`.

Use a finite per-attempt timeout and at most three transport attempts per logical check. Retry timeouts, rate limits and transient server failures with bounded exponential backoff and jitter. Invalid schema, invalid configuration and permanent request errors end the check. Log one sanitized event per attempt with outcome, actual provider, input/output tokens and reported cost. Use null for unavailable measurements, including a timeout before a provider responds. Never substitute zeros or the first configured provider for missing telemetry. Keep headers, raw responses, prompts, facts and post text out of logs and errors.

### Reuse, risks and verification

Reuse the refresh integration, fake-client pattern, SQLite lookup structure and labeled eval harness from closed PR #157. Its `AnthropicModel`, stemming/quantity comparison, extraction-only cache and old README contract implement superseded decisions. Port the relevant tests and fixtures to `discover/test_fit.py`, `discover/fit_eval.py` and `discover/fixtures/fit_eval.json` against current `main`.

| Spec criteria, in order | Verification |
|---|---|
| 1–3 | Exercise flag/key combinations and absent, low and qualifying #145 request scores. Capture fake-client input for two accounts with distinct facts and a URL containing a query. Assert exact payload fields, account isolation and zero calls for ineligible posts. |
| 4–8 | Test every requirement kind, literal post spans, cross-field fragments, an empty array, all entries dropped, missing fact evidence, partial paraphrases and another account’s quote. In one mixed response, retain a valid supported entry alongside empty and whitespace-only post quotes. Separately verify that a missing or wrongly typed quote field invalidates the whole response. |
| 9–12 | Check equal weighting, half-up rounding, unknowns in the denominator, band boundaries 49/50, 69/70 and 80/81, optional versus mandatory contradictions, and a raw score above 80 capped to 49. Exercise both a #145 budget conflict (`plan → price`) and a prohibited capability (`limit → limit`). Check the exact joined-text span, fact and reason. Cover omitted, conflicting and duplicate entries, plus a separate same-kind requirement. Run the cross-field and URL regressions below. |
| 13–18 | Exercise authenticated `/api/discover` and the real app adapter. Check all four DTO shapes, reason precedence, badge copy, tooltip count including all-confirmed, absence of legacy labels and lists, default and maximum filters, and stable ordering of ties and unnumbered cards. Verify tooltip access by hover and keyboard focus. |
| 19–22 | Inject transport, clock, sleep and jitter. Test transient recovery, exhausted attempts, malformed output, no allowed provider, duplicate IDs, overlapping refreshes and more than 20 misses. Run successive refreshes with unchanged input, altered original text and edited confirmed facts. Include a query-only edit that changes a hard-rule decision while the model input stays identical. Verify call counts, deferred progress, cache contents and feed availability. |
| 23–26 | Assert that the outgoing strict schema equals `REQUIREMENTS_SCHEMA`, reasoning is disabled and routing controls are exact. Pass fake gateway responses through the actual client and shared validator to distinguish valid empty, mixed evidence and invalid structure. Change each route setting in a test configuration. Simulate an overpriced first provider and an exhausted allowlist. Check invalid/missing config diagnostics and zero unrestricted requests. |
| 27–29 | Capture logs, API responses and persisted summaries using sentinel secrets and private text. Verify telemetry fields and absence of sensitive material. Run offline fake-client tests and the labeled eval, including LinkedIn on the free plan against generic scheduling (`unknown`) and paid-only LinkedIn (`unsupported`). |
| 30–31 | Update V1-4 and directly conflicting nearby copy in `docs/specs/PRD.md`, the API contract in `discover/README.md`, and the V1 handoff row in `docs/HANDOFF.md`. Separately from offline tests, run one public-safe labeled post through the configured route. Record actual provider, input/output tokens, measured cost for that post and expected versus observed outcome in the PR. |

**Hard-rule regressions.** Use eligible requests, a cheapest plan above $10 and four independent supported requirements so the cap is observable. Assert `49`, `weak`, `4 of 5` and the existing #145 reason in each case.

- End the title with `budget` and begin the excerpt with `$10`. Assert the rule span is exactly `budget\n\n$10`. Reject a model entry quoting that joined string. Deduplicate a model price entry quoting only `$10` against the rule.
- Put the complete trigger `under$10` inside a stripped URL query. Assert #145 records that original joined-text slice, the model receives no query, a model quote using the removed text is dropped, and the rule contributes one mandatory contradiction.
- Place a visible `under $10` immediately after a URL with a stripped query. Assert the rule offsets still index the original joined text and a verified model quote using the visible words maps to that occurrence and counts once.

### Queue worker

The queue worker uses the same explicit fit-check opt-in and route configuration as the web process. Each SQS delivery attempt refreshes one account and product with a budget of 20 logical checks. Workers do not share a durable budget. A redelivery reuses committed successes and may retry work without a committed result. If a worker stops after the provider charges for a call but before the cache write commits, redelivery can incur another charge. Managed PostgreSQL installations create `fit_matches` through `discover/migrations/0003_fit_matches.sql` before deploying the updated worker.
