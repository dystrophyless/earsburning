# Tasks for #308

Criteria are the 1-based checkboxes in `spec.md`. Interfaces and decision rules are as written in `plan.md`. `docs/HANDOFF.md`, `docs/adr/`, `docs/specs/DATA_MODEL.md`, `docs/specs/ARCHITECTURE.md` and `docs/specs/features/` belong to the orchestrator.

### billing-sessions
- Goal: Add a read-only listing of an account's Polar checkout sessions to `discover/billing.py`.
  - Add `LOST_CHECKOUT_GRACE = 120` and `CHECKOUT_CLOCK_ALLOWANCE = 120` (both in seconds).
  - Add a frozen dataclass `CheckoutSession(id: str, status: str, created: datetime, account: str, url: str | None = field(default=None, repr=False), expires: str | None = None)`.
  - Add `Billing.checkout_sessions(account) -> list[CheckoutSession]`. It calls `GET /checkouts/?external_customer_id=<account>&page=N&limit=100` through `self._request` and follows `pagination.max_page` page by page, the same way `subscriptions()` does.
  - It raises `BillingError("Billing provider error")` if billing is not configured, if any page fails, or if any page has a body that is not a dict, missing `items` or a missing integer `pagination.max_page`. It also raises it for any item that:
    - has an `id` that doesn't match `ORDER_ID`;
    - has a status outside `open`/`confirmed`/`succeeded`/`expired`/`failed`;
    - has a missing or unparseable `created_at` (returned as a timezone-aware UTC `datetime`);
    - has no account reference (read `external_customer_id`, falling back to `customer_external_id`);
    - is `open` without an https `url` (use `_https_url`) or without `expires_at`.
  - A reference that differs from the requested account is returned unchanged. The caller rejects it.
  - Update the comment above `CHECKOUT_MAX_LIFETIME`: an ambiguous create is now recovered by listing the account's sessions, and the 24-hour lifetime is only the fallback.
  - Use fixed error messages only. Never put Polar bodies, URLs or tokens into errors or logs.
- Files: discover/billing.py, discover/test_billing_checkout_sessions.py
- Depends: none
- Criteria: 1, 8, 9, 14
- Tests: with a fake `call`:
  - The request URL carries `external_customer_id=account`, `page=1` and `limit=100`.
  - Two good pages return the sessions from both.
  - A failure on page 2 raises `BillingError`.
  - Each malformed case raises `BillingError`: unknown status, bad `created_at`, missing reference, open session without an https URL.
  - A session for another reference is returned with that reference.
  - An empty list returns `[]`.

### access-recovery
- Goal: Recover an ambiguous checkout create in `discover/access.py`, following plan.md "Approach" and "Decision rules". Public methods and decision types stay the same.
  1. **Column.** Add the nullable column `checkout_lost_at` with migration `discover/migrations/0007_checkout_lost_at.sql`: `ALTER TABLE billing_access ADD COLUMN IF NOT EXISTS checkout_lost_at TEXT;`. This is PostgreSQL-only syntax: tests must never apply 0007 to SQLite. On SQLite, `Access.__init__` runs the 0006 statement, then opens a `BEGIN IMMEDIATE` transaction, checks `PRAGMA table_info(billing_access)` and adds the column if missing. It catches `sqlite3.OperationalError` containing `duplicate column name`.
  2. **Setting the lost time.**
     - `finish_checkout` sets `checkout_lost_at = COALESCE(checkout_lost_at, now)` whenever it marks a row `uncertain` with `checkout_ambiguous = 1`.
     - The stale-`creating` conversion in `begin_checkout` sets it to the expired `checkout_inflight_until`.
     - `_claim` and `_clear` reset it to NULL.
     - A missing value on an ambiguous `uncertain` row means `checkout_started + LEASE`.
  3. **Pure decision function.** Add `_recovery(sessions, account, started, lost_at, now)`. It returns `Paid(id)`, `Adopt(session)`, `Release`, `Wait` or `Unclear(reason)`. A session matches when `created >= started - CHECKOUT_CLOCK_ALLOWANCE`. Apply these rules in order:
     1. Any session for another account → `Unclear("unreadable")`.
     2. Any matching `succeeded`/`confirmed` session → `Paid` with the newest one.
     3. Exactly one matching `open` session → `Adopt`.
     4. Two or more matching `open` sessions → `Unclear("several_open")`.
     5. Matching sessions exist, all are `expired`/`failed`, and at least one has `created >= started` → `Release`.
     6. Otherwise, if `now >= lost_at + LOST_CHECKOUT_GRACE` → `Release`.
     7. Otherwise → `Wait`.
  4. **No nested transactions.** In `_retry_uncertain(conn, ...)`:
     1. An ambiguous `uncertain` row that is `_reservation_expired` is cleared first (return `None`), even while a lookup pause is live.
     2. Then the existing order: live lease → `Pending`, retryable → `Retry`.
     3. Then, for an ambiguous `uncertain` row, set the lease `checkout_inflight_until = now + LEASE` on `conn` (guarded by token and state) and return a private `Lookup(token)`.
     4. Any other row returns `Pending`.

     `begin_checkout` handles `Lookup` only after its `with self._connection(write=True)` block exits, as it does for `_prepare_create`, by calling `_recover_lost(account, token, plan)`.
  5. **Recovery step.** `_recover_lost` opens no connection while it calls `billing.checkout_sessions(account)`. Then, in a new `BEGIN IMMEDIATE`, it re-reads the row. If the token or the `uncertain` state has changed, it returns `Pending` and writes nothing. Otherwise:
     - `Paid`: set `checkout_state = 'completed'` and `checkout_id`, clear the lease, return `Pending`.
     - `Adopt`: set `checkout_state = 'open'` with the session's id, URL and expiry, clear the lease, return `None`. The loop continues into the existing `_resolve_known(account, row, plan)`, which switches the product and returns `Reuse`.
     - `Release`: `_clear`, return `None`. The loop continues, claims anew and returns `Create`.
     - `Wait`, `Unclear`, or a `BillingError` from the listing: set `checkout_inflight_until = now + LOOKUP_PAUSE` (`LOOKUP_PAUSE = timedelta(seconds=3)`) and return `Pending`.

     This pause in the database is the only throttle. It applies across processes through the live-lease check, and there is no in-memory throttle map. Each outcome logs one fixed event name: `billing_checkout_recovered_open`, `billing_checkout_recovered_paid`, `billing_checkout_released`, or `billing_checkout_recovery_unclear` with a reason code from `failed`, `unreadable` or `several_open`. Never log ids, URLs, accounts or bodies.
  6. **Background.** Extend the `reconcile()` query with `OR (checkout_state = 'uncertain' AND checkout_ambiguous = 1)`. After the forced sync, re-read the row. Skip the lookup if the account is `_active`, the row is `_retryable`, the row holds a live lease or pause, or the row is no longer ambiguous and `uncertain`. An expired reservation is cleared as in step 4. Otherwise take the lease in a short write transaction, close it, then call `_recover_lost(account, token, plan=None)`. A release in the background never creates a session.
  7. **Unchanged.** The lookup never touches `access_until`. Definite first failures and rows with a known session never list. `POLAR_IDEMPOTENCY_WINDOW` stays 0.
  8. **Existing fakes.** In `discover/test_access_state.py`, add to `FakeBilling` only a method `checkout_sessions(self, account)` that raises `BillingError("Billing provider unavailable")`. In `discover/test_paid_access_http.py`, add the same method to `HttpBilling` only, so it never reaches the real network. Do not change any existing test case, assertion or other fake behaviour. `test_checkout_reservation.py` and `test_billing_gate_http.py` inherit these fakes and stay untouched.
- Files: discover/access.py, discover/migrations/0007_checkout_lost_at.sql, discover/test_checkout_recovery.py, discover/test_access_state.py, discover/test_paid_access_http.py
- Depends: billing-sessions
- Criteria: 1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14
- Tests: in `discover/test_checkout_recovery.py`, with a subclass of `CheckoutBilling` whose listing can be scripted. Each starts from a lost acknowledgement with `POLAR_IDEMPOTENCY_WINDOW` at 0, and lookups that follow a non-final outcome are at least 3 seconds apart:
  - The next `begin_checkout` lists exactly once.
  - Adopt open → `Reuse`, product switched to the clicked plan, zero creates.
  - Paid + open, paid + expired and two paid → `completed` and `Pending`.
  - Expired/failed sessions created after `started` → immediate `Create`. A single failed session at `started - 60s` → `Pending` at `+10s`, then `Create` at `+120s`.
  - Absent at `+117s` → `Pending`, then `+120s` → `Create`.
  - Sessions at `started-119s` and `started-121s` are matched and ignored respectively.
  - Listing failure, two open sessions and a foreign reference → `Pending`, nothing created, `checkout_inflight_until` equals now plus 3 s. The 24 h 10 min fallback still releases, including 1 second after a failed lookup.
  - A call 1 second after a `Wait`, on `self.access` and on `self.other`, doesn't list and leaves `checkout_inflight_until` unchanged.
  - A stale token: the listing fake swaps in a new reservation mid-call, and the new row is left unchanged.
  - `reconcile()` with no click adopts open, marks paid, releases at or after `+120s` and stays pending on failure. It makes zero listing calls for active, retryable or leased rows.
  - `allows()` stays false after `Paid` until the subscription sync shows an active subscription.
  - A definite first failure and a known open session never list.
  - The SQLite column is added to an existing database created without it, and two `Access` instances on a new file both start.

### recovery-http
- Goal: Prove the recovery through the real HTTP handler in `discover/__main__.py`, without changing the handler.
  - Subclass `PaidCase` and `HttpBilling` from `discover/test_paid_access_http.py` in the new file, with a scriptable `checkout_sessions`. Patch `POLAR_IDEMPOTENCY_WINDOW` to 0 for these tests.
  - The first paid checkout `POST` hits a lost acknowledgement: `create_checkout` raises `CheckoutAmbiguous` after the fake has recorded a session. The response is 502 with the fixed billing error.
  - Next click, when the listing returns that one open session: 200 with that session's URL, and no second create.
  - Next click, when the listing is empty: 409 `pending` at `+60s`, with `pending_checkout` true in the access state.
  - The same empty listing at `+121s`: 200 with a new session's URL.
  - Responses contain no Polar body content.
- Files: discover/test_checkout_recovery_http.py
- Depends: access-recovery
- Criteria: 1, 4, 6, 14
- Tests:
  - Lost acknowledgement, then adopt open → 200 with the existing session, one create in total.
  - Lost acknowledgement, then empty listing → 409 `pending` at `+60s`, then 200 with a new session at `+121s`.

### sandbox-check
- Goal: Check the behaviour against the Polar sandbox with the sandbox token (`POLAR_SERVER=sandbox`), run locally from the Issue worktree with the finished code. Report the results back to the orchestrator for the PR description. Commit nothing.
  1. Create a checkout for a fresh test account reference. Call `Billing.checkout_sessions` and confirm that the session is returned, which field name carries the account reference, and that `created_at` parses.
  2. Confirm that an unknown reference returns `[]`.
  3. Confirm the listed status of an expired or earlier session if one exists.
  4. Simulate a lost acknowledgement in a local run. Wrap `create_checkout` so it raises `CheckoutAmbiguous` after Polar has created the session. Confirm that the next `begin_checkout` adopts that session (returns `Reuse`) and that Polar then lists exactly one open session for the reference.
  5. Confirm that an empty listing inside the grace period returns `Pending`.

  The report gives step, expected and observed for each step, plus pass or fail. It names session ids only by placeholder and contains no tokens, emails, URLs or account ids. If the account-reference field name differs from the one implemented, report it as a failure for `billing-sessions`.
- Files: none (report only)
- Depends: access-recovery
- Criteria: 15
