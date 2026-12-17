## Goal
A founder preparing Discover V1 needs to record what their product does, so that later requirement checks can rely on evidence instead of guesses. Today the local Discover service stores only feed snapshots and decisions. It has nowhere to keep product facts, so a founder cannot save the product's audience, task, capabilities and limits together with their sources. An unverified capability could also be mistaken for a claim. After this change, a founder can save these four kinds of fact for one product, each with a source reference and a calendar date. A new store instance opened on the same database reloads exactly the saved values in save order. A capability that was never documented reads as `unknown`. An invalid batch is rejected and nothing is stored. Success means the new offline tests pass and the existing `discover` tests still pass unchanged.

## Acceptance criteria
- [ ] A founder saves audience, task, capabilities and limits, each with a dated source.
- [ ] Reload returns the same values.
- [ ] An undocumented capability stays unknown.
- [ ] A fact without a source or date is rejected unchanged.
- [ ] Cover both success and failure with repeatable local tests in new test files and document the results in the PR.
- [ ] `FactStore.save` stores one audience, one task, one capability and one limit for a product in a single call and returns the stored list.
- [ ] A new `FactStore` opened on the same SQLite path returns from `facts(product)` a list equal to the saved batch in submitted order, including value, source and date strings byte for byte, even when the batch is not grouped by kind.
- [ ] `capability(product, name)` returns value `unknown` with source and date `null` both for a name that was never saved and for any name on a product with no facts.
- [ ] Saving a capability with value `unknown`, or with any value other than `supported` or `unsupported` (for example `maybe`), raises `ValueError` and stores nothing.
- [ ] A batch whose source or date is missing, empty, non-string, not `YYYY-MM-DD`, an impossible date such as `2026-02-30`, or later than today in UTC raises `ValueError`, and prior facts and the row count stay unchanged.
- [ ] A batch with one invalid fact among valid ones raises `ValueError` and persists none of the batch.
- [ ] Saving the same kind and name again replaces the value returned on reload and keeps earlier rows as history.
- [ ] An unknown kind, a duplicate kind and name inside one batch, or an empty product or name each raises `ValueError` and stores nothing.
- [ ] Facts of one product are not returned for another product.
- [ ] Facts and the existing feed and decision tables coexist in one SQLite file, and `python -B -m unittest discover.test_feed` still passes unchanged.

## Out of scope
Live posting, paid services, unrelated modules and changes to the #56 design system. Also out of scope:
- HTTP endpoints or UI for facts.
- Multi-account or workspace isolation.
- Fetching or validating source URLs over the network.
- Fact expiry (`valid_until`) and optimistic `version` columns.
- Requirement matching against facts.
- Production deployment.

## Constraints
- **Dependency gate.** Neither the #96 storage contract nor the #97 proposal is in the repository. The only in-repo reference is `docs/product/eng-review.md` §1.4: `product_facts(id, product_id, code, attribute, value, evidence_url, verified_at, valid_until, version)`.
  - Before dispatching Dev, the coordinator must confirm that #96 and #97 accept this local mapping: `product_id`→`product`, `attribute`→`kind`, `code`→`name`, `evidence_url`→`source`, `verified_at`→`dated`, with `id`/`version` replaced by an append-only `seq`.
  - If the confirmation fails, Dev must not start. Return the Issue to PM for replanning.
- Use the Python 3.11+ standard library only. Add new files under `discover/` and change only the planned README section. Do not change `discover/feed.py`, `discover/__main__.py` or the existing tests.
- Kinds are exactly `audience`, `task`, `capability`, `limit`. A capability value is `supported` or `unsupported`. `unknown` is never stored. It only results from absent evidence.
- `dated` is an ISO calendar date `YYYY-MM-DD` that is not in the future in UTC. `source` is a non-empty reference string of at most 500 characters after strip. It is stored verbatim and never fetched.
- Every save is one transaction. Validate the whole batch before writing. On any error, raise `ValueError` and write nothing.
- Reload order is save order: current rows come back by ascending `seq`. A resaved fact moves to the position of its newest row.
- Tests run offline, use temporary database files, labeled synthetic fixtures and fixed past dates. The only exception is the future-date check, which computes tomorrow from the UTC clock. Tests contain no account data and no real customer facts.
- New tests go only in new test files. Never edit existing tests, CI, scripts or agent configuration.
- Use one Issue branch from current main. No production deployment.
