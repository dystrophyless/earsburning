# Tasks for #308

Criteria are the 1-based checkboxes in `spec.md`. Interfaces and decision rules are as written in `plan.md`. `docs/HANDOFF.md`, `docs/adr/`, `docs/specs/DATA_MODEL.md`, `docs/specs/ARCHITECTURE.md` and `docs/specs/features/` belong to the orchestrator.

Cards marked done are kept as history. The sandbox check found that the `external_customer_id` filter misses sessions without a Polar customer, so the open cards below change files that done cards owned. The rule that no two cards share a file applies to open cards.

### billing-sessions
- Status: done (f85ecd5). Superseded in part by `billing-sessions-fix`.
- Goal: Read-only listing of an account's Polar checkout sessions, with `CheckoutSession`, `LOST_CHECKOUT_GRACE`, `CHECKOUT_CLOCK_ALLOWANCE` and strict item validation.
- Files: discover/billing.py, discover/test_billing_checkout_sessions.py
- Depends: none
- Criteria: 1, 8, 9, 14
- Tests: as delivered.

### access-recovery
- Status: done (6bcaeed). Adjusted by `access-recovery-fix`.
- Goal: Recovery of an ambiguous create in `discover/access.py`: `checkout_lost_at`, `_recovery`, `Lookup`, `_recover_lost`, the 3-second pause, background lookups, the SQLite column and migration 0007, and fakes that raise `BillingError`.
- Files: discover/access.py, discover/migrations/0007_checkout_lost_at.sql, discover/test_checkout_recovery.py, discover/test_access_state.py, discover/test_paid_access_http.py
- Depends: billing-sessions
- Criteria: 1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14
- Tests: as delivered.

### recovery-http
- Status: done (file present in the worktree, not yet committed). Its fake's signature is adjusted by `access-recovery-fix`.
- Goal: Handler-level proof of adoption and grace through `discover/__main__.py`.
- Files: discover/test_checkout_recovery_http.py
- Depends: access-recovery
- Criteria: 1, 4, 6, 14
- Tests: as delivered.

### sandbox-check
- Status: done (failed step 1 and step 4; that finding led to the cards below).
- Files: none (report only)
- Depends: access-recovery
- Criteria: 15

### billing-sessions-fix
- Goal: Replace the account filter in `Billing.checkout_sessions` with a bounded, newest-first walk of the organisation's checkout list, filtered on our side, following plan.md "Listing walk".
  - New signature: `checkout_sessions(self, account, *, since)`, where `since` is a timezone-aware `datetime`.
  - Request `GET /checkouts/?sorting=-created_at&page=N&limit=100` through `self._request`. Never send `external_customer_id`.
  - Add `CHECKOUT_LIST_MAX_PAGES = 10`.
  - Every page must be a dict with a list `items` and an integer `pagination.max_page`.
  - For each item:
    - It must be a dict with a timezone-aware, parseable `created_at` (normalised to UTC), not newer than the previous item, across pages too.
    - If `created < since`, stop and return the kept sessions. `created == since` is kept.
    - The reference is `external_customer_id`, falling back to `customer_external_id`. If it is missing or not equal to `account`, skip the item without further validation.
    - Own items keep the existing strict validation (`_checkout_session`).
    - Drop duplicate ids, keeping the first.
  - Return after the page where `N >= max_page`. Raise if page `CHECKOUT_LIST_MAX_PAGES` ends without either stop.
  - All failures raise `BillingError("Billing provider error")`.
  - Update the comment above `CHECKOUT_MAX_LIFETIME` to record the sandbox finding: the account filter matches only sessions with an existing Polar customer.
  - Never log, store or return other accounts' items.
  - Update the existing tests in this file to the new query and signature.
- Files: discover/billing.py, discover/test_billing_checkout_sessions.py
- Depends: none
- Criteria: 1, 8, 9, 14
- Tests:
  - The query is exactly `sorting=-created_at`, `page=1`, `limit=100`, with no `external_customer_id`.
  - A mixed page returns only own sessions. A foreign item and an item with no reference are skipped even when otherwise malformed.
  - The walk stops at the first item older than `since`, with no further request. An item exactly at `since` is kept.
  - Two pages are walked when the first is all newer than `since`.
  - The last page ends the walk.
  - Out of order within a page and across pages → `BillingError`.
  - Any item without a valid `created_at` → `BillingError`.
  - Page 2 fails → `BillingError`.
  - 10 full pages without the stop → `BillingError`, with exactly 10 requests.
  - A duplicate id across pages is returned once.
  - A malformed own item still raises.
  - Not configured → `BillingError`.

### access-recovery-fix
- Goal: Pass the match window to the listing.
  - In `Access._recover_lost(account, token, plan)`, before listing, read the row in a short read-only connection (`self._read(account)`). If `checkout_token != token`, return `Pending` without listing.
  - Compute `started = _parse(checkout_started)`, falling back to the lost time (`_parse(checkout_lost_at)`, or `started + LEASE` as today), then `now`.
  - Call `self.billing.checkout_sessions(account, since=started - timedelta(seconds=polar.CHECKOUT_CLOCK_ALLOWANCE))` with no write transaction open. The rest of `_recover_lost`, `Lookup`, `_retry_uncertain` and `_background_lookup` stay as they are.
  - Keep the foreign check in `_recovery` as a safety net that returns `Unclear("unreadable")`. Update its docstring to say `checkout_sessions` never returns foreign sessions.
  - Change the signature of the existing test fakes to `checkout_sessions(self, account, *, since=None)` and keep their behaviour: `FakeBilling` in `discover/test_access_state.py` and `HttpBilling` in `discover/test_paid_access_http.py` still raise `BillingError`. The fakes in `discover/test_checkout_recovery.py` and `discover/test_checkout_recovery_http.py` record `since` alongside the account. No other change to existing test cases or assertions.
  - Rewrite the "foreign" scenario in `test_checkout_recovery.py`: the fake's listing filters by account as the real method does, so a listing of only another account's sessions takes the grace path. Add a direct `_recovery` test for the safety net.
- Files: discover/access.py, discover/test_checkout_recovery.py, discover/test_checkout_recovery_http.py, discover/test_access_state.py, discover/test_paid_access_http.py
- Depends: none (interface fixed in plan.md; runs in parallel with `billing-sessions-fix`)
- Criteria: 1, 2, 8, 11, 14
- Tests:
  - A lost acknowledgement lists once with `since == checkout_started - 120s`.
  - A token changed before the listing → `Pending` and zero listing calls.
  - Only another account's sessions → `Pending` inside the grace period, then `Create` at `+120s`.
  - `_recovery` with a foreign session → `Unclear("unreadable")`.
  - The full suite passes.

### sandbox-recheck
- Goal: Re-run the sandbox check with the sandbox token (`POLAR_SERVER=sandbox`), locally from the Issue worktree with both fixes in place. Report to the orchestrator for the PR description. Commit nothing.
  1. Create a checkout for a fresh reference with no Polar customer. Confirm that `checkout_sessions(<ref>, since=…)` returns it, open, with `created_at` parsed.
  2. Confirm that a fresh unknown reference returns `[]` while step 1's session is inside the window.
  3. Confirm that `succeeded` sessions of an existing reference parse.
  4. Simulate a lost acknowledgement. Confirm that the next `begin_checkout` returns `Reuse` and that Polar lists exactly one open session for the reference.
  5. Confirm that an empty listing inside the grace period returns `Pending`.
  6. Confirm that a recent `since` needed one request.

  Report step, expected, observed and pass or fail. Use placeholders for session ids and references. No tokens, emails, URLs or account ids.
- Files: none (report only)
- Depends: billing-sessions-fix, access-recovery-fix
- Criteria: 15
