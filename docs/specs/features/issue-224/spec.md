## Goal

Users of the earsburning Discover feed look through public posts where people ask for a product, and decide which ones to answer. Right now every card in the app says "Not checked yet". The #145 verdict is never shown as a number the user can trust or filter on.

After this change, each request post is checked against the account's confirmed product facts and shows an "N% match" badge:

- A model reads the post and lists what the buyer requires.
- The model links each requirement to a saved product fact and quotes that fact.
- Code checks every quote and computes the percentage as the share of confirmed requirements.
- A hard requirement that definitely does not fit caps the badge at 49% (Weak).
- The badge tooltip gives the band, the main reason and the confirmed count.
- The minimum-match filter and the "Most relevant" sort use the same number.
- No number is invented. When the check is off, has not run or cannot run, the card says so honestly.

## Acceptance criteria

**Turning it on and what is sent**

- [ ] The fit check is off unless the server starts with an explicit flag. Without the flag or the key, Discover works as today, and each card's badge reads "Not checked yet" with a tooltip saying the fit check is off.
- [ ] For a post the #145 scorer marks as a request, only its title and excerpt (no author, no URL parameters) and the current account's confirmed product facts are sent to the model.
- [ ] A post that the #145 scorer does not mark as a request is never sent. Its card shows no percentage.

**Requirements**

- [ ] The model returns a list of requirements, each with `name`, `kind` (capability, price, platform, limit or other), `must` (true or false) and a short word-for-word quote from the post that supports it.
- [ ] A requirement whose post quote does not appear word for word in the title or excerpt is dropped and does not count toward the total.
- [ ] A request post with no remaining requirements shows the "no requirements" state and no percentage.

**Matching requirements to facts**

- [ ] For each requirement the model returns "supported", "unsupported" or "unknown". For "supported" and "unsupported" it also quotes one saved product fact of the current account.
- [ ] A "supported" or "unsupported" answer whose fact quote does not match a saved fact of the current account word for word counts as "unknown". This includes facts from another account. Missing evidence is "unknown", never "supported".

**Percentage, cap and band**

- [ ] The percentage equals round(100 × supported ÷ total requirements). Every requirement counts equally whatever its `must` value. "Unknown" counts in the total but never as supported.
- [ ] When at least one requirement with `must` = true is "unsupported", the badge shows min(percentage, 49), for example "49% match", with the Weak band. An "unsupported" requirement with `must` = false lowers the share but does not cap. The filter and the sort use the same capped number.
- [ ] Bands follow the capped number: Strong above 80, Good from 70 to 80, Moderate from 50 to 69, Weak below 50.
- [ ] A post that the #145 hard rules mark as not fitting (for example a stated budget below the cheapest plan) gets an "unsupported" requirement with `must` = true and that rule's reason, so its badge is capped at 49.

**API and card**

- [ ] On each card `/api/discover` returns the capped percentage, the band, the confirmed and total counts, the main reason and a state: checked, no requirements, not checked or off. The contract is documented in `discover/README.md`.
- [ ] The badge tooltip shows the band label, one main reason and "N of M requirements confirmed". The main reason is, in order: the first unsupported requirement with `must` = true; any other unsupported requirement; the first unknown requirement; otherwise a statement that all requirements are confirmed. An example of a reason: "Asks for LinkedIn on the free plan; you have it on paid plans only."
- [ ] The card shows no list of requirements or facts. It shows only the badge and its tooltip.
- [ ] The Fits, Partial, No fit and Unknown labels no longer appear anywhere on the app feed card.
- [ ] Posts showing "Not checked yet" or "no requirements" stay visible under any minimum-match filter. The filter and its default (70%) otherwise behave as in the design system, using the capped percentage.
- [ ] "Most relevant" sorts by the capped percentage, highest first. Ties, and posts without a percentage, keep the #145 server order.

**Failures, budget and caching**

- [ ] Each call has a timeout. Transient failures are retried with exponential backoff and jitter. Each post gets at most one check per refresh.
- [ ] A post shows "Not checked yet" when the check fails after retries, the response does not match the JSON schema, the refresh budget is used up, or no allowed provider is available under the price caps. In every case nothing is cached for the post, nothing crashes, the post stays in the feed, and the next refresh tries again.
- [ ] At most 20 checks run per refresh. The remaining posts show "Not checked yet" and wait for later refreshes.
- [ ] Results are cached by post ID, a hash of the post text and a version of the account's facts. A refresh with no changes makes no model call. Editing the post text or the account's facts triggers a new check on the next refresh.

**Model, route and configuration**

- [ ] Requests go to DeepSeek V4.1 Flash 1214 through OpenRouter with strict JSON schema output and reasoning turned off.
- [ ] Requests use, in order, the providers stepfun/fp8, deepinfra/fp8 and morph/fp8, and no others. Only fp8 quantization is allowed. Maximum prices are input $0.10 and output $0.50 per million tokens.
- [ ] When a provider's price rises above a cap (for example StepFun's undiscounted $0.30 / $1.20), the request is routed to the next provider in the list instead of being paid at the higher price.
- [ ] Changing the model ID, the provider order, the allowed quantizations or the price caps in configuration changes the request with no code change. Missing or invalid configuration leaves posts at "Not checked yet" with a logged configuration error and no crash.

**Secrets, logging, documents and evidence**

- [ ] The key comes from the environment. It never appears in code, logs, the database, responses or error messages.
- [ ] Each model call logs the provider, token counts and cost, without post text and without facts.
- [ ] Offline tests use a fake client and never contact the API. A small labeled eval set passes, including the PRD case: a buyer requiring LinkedIn on the free plan is "unknown" against a generic scheduling claim and "unsupported" against a paid-only LinkedIn integration.
- [ ] The PRD row V1-4 Fit check in `docs/specs/PRD.md` describes the percentage design instead of "No percentage score".
- [ ] The PR documents the measured tokens per post and the cost per post from one labeled sample.

## Out of scope

- Showing individual requirements, facts or their sources on the card or in any other screen.
- Editing or adding product facts from the card. The product facts form is #143.
- Reply drafts (#105).
- Changing how #145 decides whether a post is a request, or its scoring model and order other than breaking ties. Threshold tuning stays in #181.
- Bringing profile onboarding and pass reasons from `/classic` into the app, and removing `/classic`.
- The Claude API and Anthropic SDK, other model providers, direct provider keys, and ScaleDown.
- Live throughput-based routing, and automatic re-selection of providers.
- Any data-retention restriction on providers.

## Constraints

- The owner chose the model, route, price caps and quantization: DeepSeek V4.1 Flash 1214 on OpenRouter; stepfun/fp8, then deepinfra/fp8, then morph/fp8; input ≤ $0.10 and output ≤ $0.50 per million tokens; fp8 only. This replaces the Claude API, the Anthropic SDK and the `claude-opus-5-5` default from the earlier version of #144.
- The model matches requirements to facts and code verifies the quotes. This replaces the code-only comparison in the earlier version of #144.
- Record the chosen values in an ADR, with the evidence from the owner's 2026-12-18 snapshot of OpenRouter's public endpoint statistics (30-minute window):
  - **stepfun/fp8:** $0.075 / $0.30 / $0.0015 (input / output / cache read per million tokens), 75% discount; throughput p50/p75/p90/p95 of 212/172/125/96 tokens per second; latency p50 788 ms; retains prompts.
  - **deepinfra/fp8:** $0.098 / $0.294 / $0.00294, 51% discount; throughput 90/61/45/39; latency p50 706 ms; zero data retention.
  - **morph/fp8:** $0.10 / $0.40 / $0.003, no discount; throughput 190/138/84/55; latency p50 518 ms; zero data retention.
- The ADR also records the accepted trade-off: StepFun retains prompts, so the public post title and excerpt and the account's product facts may be stored by StepFun. The owner chose not to restrict data collection.
- The model ID, route, quantizations and price caps live in configuration, not in code.
- Turn reasoning off. It is on by default with high effort and spends output tokens. Enable it later only with evidence that it improves results.
- A model never produces the percentage, the cap or the band. Code computes them from verified answers only.
- Facts are scoped per account and come from the confirmed product profile and existing fact storage. Never use another account's facts, and never send them.
- The #145 verdict and order stay as internal inputs: whether a post is a request, hard rules, and tie-breaking.
- The badge and tooltip follow the design system. The design-system change is in scope: the badge shows the capped number, the tooltip keeps the confirmed count, and the "off" state gets a tooltip.
- The earlier implementation in closed PR #157 (branch `issue-144/fit-check-backend`) may be reused where it fits the design above.
- Keys, private conversations and raw provider responses stay out of commits and logs.
