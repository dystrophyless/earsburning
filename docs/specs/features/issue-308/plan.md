UI: none

# Plan for #308: recover lost Polar checkout sessions

## Approach

All recovery logic goes in the existing checkout reservation in `discover/access.py`. A read-only listing call goes in `discover/billing.py`. The HTTP handler in `discover/__main__.py` stays unchanged. `begin_checkout` keeps returning the same decisions (`Create`, `Reuse`, `Pending`, `Active`), and `poll()` already calls `access.reconcile()`.

1. **Remember when the lost attempt ended.** Add the nullable column `checkout_lost_at` to `billing_access`. It is set in two places:
   - `finish_checkout` sets `checkout_lost_at = COALESCE(checkout_lost_at, now)` whenever it marks the row `uncertain` with `checkout_ambiguous = 1`. That covers `Ambiguous`, and `Definite` on an already ambiguous row.
   - The stale-`creating` conversion in `begin_checkout` sets it to the expired `checkout_inflight_until`.

   `_claim` and `_clear` reset it to NULL. If a row has `uncertain` with `checkout_ambiguous = 1` but no `checkout_lost_at`, the value is taken as `checkout_started + LEASE`.
2. **List the account's recent sessions in Polar.** `Billing.checkout_sessions(account, *, since)` walks the organisation's checkout list newest first: `GET /checkouts/?sorting=-created_at&page=N&limit=100`. It keeps only the account's own sessions. See "Listing walk" below.

   Sandbox finding, 20 December 2026: the `external_customer_id` query parameter filters on Polar's customer table. A session whose Polar customer doesn't exist yet, which is the normal case for a first checkout, is never returned. Every other parameter tried was ignored or matched nothing, so the filter runs on our side.
3. **Decide with one pure function.** `_recovery(sessions, account, started, lost_at, now)` in `access.py` returns one of:
   - `Paid(id)`
   - `Adopt(session)`
   - `Release`
   - `Wait`
   - `Unclear(reason)`

   The rules below are applied in order.
4. **Run the lookup without nesting transactions.** `_retry_uncertain(conn, account, row, now)` keeps this order:
   1. An ambiguous `uncertain` row that is `_reservation_expired` is cleared (return `None`).
   2. Live lease → `Pending`.
   3. Retryable → `Retry`.
   4. An ambiguous `uncertain` row takes the lookup lease and returns a private sentinel `Lookup(token)`. The lease is `checkout_inflight_until = now + LEASE`, written on the caller's connection and guarded by token and state.
   5. Any other row returns `Pending`.

   `begin_checkout` handles `Lookup` after its `with self._connection(write=True)` block has exited, the same way it handles `_prepare_create`. It calls `_recover_lost(account, token, plan)`:
   1. Read the row in a short read-only connection. If the token has changed, return `Pending`. Otherwise compute `started = checkout_started`, falling back to `lost_at`, then `now`, and `since = started - CHECKOUT_CLOCK_ALLOWANCE`.
   2. Call `billing.checkout_sessions(account, since=since)` with no connection open.
   3. Open a new write transaction and re-read the row. If `checkout_token` or `checkout_state = 'uncertain'` has changed, return `Pending` and write nothing.
   4. Otherwise apply the decision, guarded by token and state.

   Results by outcome:
   - `Paid`: set `checkout_state = 'completed'` and `checkout_id`, clear the lease, return `Pending`.
   - `Adopt`: set `checkout_state = 'open'` with the session's id, URL and expiry, clear the lease, return `None`.
   - `Release`: `_clear`, which also clears the lease, return `None`.
   - `Wait`, `Unclear`, or a `BillingError` from the listing: set `checkout_inflight_until = now + LOOKUP_PAUSE` (3 seconds) and return `Pending`.

   `None` means "continue the `begin_checkout` loop". After an adoption, the next iteration sees `open` and goes through the existing `_resolve_known(account, row, plan)` path, which switches the product to the clicked plan and returns `Reuse(url)`. After a release, it sees `none`, claims anew and returns `Create`.
5. **Background recovery.** The `reconcile()` row query includes `OR (checkout_state = 'uncertain' AND checkout_ambiguous = 1)`. For each such row, after the forced sync, `_background_lookup` re-reads the row:
   - It returns without a lookup if the account is `_active`, the row is not ambiguous `uncertain`, the row is `_retryable`, or the row holds a live lease (`checkout_inflight_until > now`), which includes the 3-second pause.
   - It clears the row if it is `_reservation_expired`.
   - Otherwise it takes the lease in that short write transaction, then calls `_recover_lost(account, token, plan=None)` after the transaction closes.

   Without a plan, adopting stores the session and switches no product. A release only clears the reservation, so the background check never creates a session. `poll()` runs `reconcile()` every 900 seconds, so a background-only recovery can lag by up to 15 minutes.
6. **Throttle across processes.** The pause after a non-final outcome lives in the database, as the 3-second lease. Every web worker and the background check see it through the "live lease → `Pending`" check, so an account gets at most one lookup per 3 seconds across all processes. There is no in-memory throttle map. `_pending` stays true while the pause or the lease is live.

### Listing walk (`checkout_sessions`)

1. If billing is not configured, raise `BillingError("Billing provider error")`.
2. For page `N = 1, 2, …`, request `GET /checkouts/?sorting=-created_at&page=N&limit=100` through `self._request`. Each page must be a dict with a list `items` and an integer `pagination.max_page`; otherwise raise.
3. For every item, in order:
   - It must be a dict with a timezone-aware, parseable `created_at`, normalised to UTC; otherwise raise. Foreign items need this too, because the order check and the stop depend on it.
   - Its `created_at` must not be newer than the previous item's, across pages too; otherwise raise ("not newest first").
   - If `created < since`, stop the walk and return what has been kept. The item itself is not kept. `created == since` is kept.
   - Its reference is `external_customer_id`, falling back to `customer_external_id`. If the reference is missing or differs from `account`, skip the item without validating it further.
   - Otherwise validate it strictly: `id` matches `ORDER_ID`; status is one of `open`, `confirmed`, `succeeded`, `expired`, `failed`; an `open` session needs an https `url` and `expires_at`. A violation raises.
   - Drop an id already kept. Pages can shift when new sessions are created during the walk, which only repeats items and never skips them.
4. After the page's items, if `N >= max_page`, return what has been kept.
5. If `N == CHECKOUT_LIST_MAX_PAGES` (10, so at most 1,000 sessions newer than `since`), raise `BillingError`. The cap counts as a failed listing, never as an empty one.

Other accounts' items are never logged, stored or returned.

### Decision rules (`_recovery`)

Let `matching` be the sessions with `created >= started - CHECKOUT_CLOCK_ALLOWANCE`, where `started` is `checkout_started`.

1. Any session whose `account` differs from the requested account → `Unclear("unreadable")`. This is a safety net only: `checkout_sessions` never returns such sessions, so it means a broken contract.
2. Any `matching` session in `succeeded` or `confirmed` → `Paid(id of the newest such session)`.
3. Exactly one `matching` session in `open` → `Adopt`.
4. Two or more `matching` sessions in `open` → `Unclear("several_open")`.
5. `matching` has sessions, all of them are `expired` or `failed`, and at least one has `created >= started` → `Release`.
6. Otherwise, if `now >= lost_at + LOST_CHECKOUT_GRACE` → `Release`.
7. Otherwise → `Wait`.

The 24-hour plus 10-minute expiry in `_reservation_expired` is unchanged, and it is checked before any lookup.

## Files

| File | Owner | Change and reason |
| --- | --- | --- |
| `discover/billing.py` | Dev | `CheckoutSession`, `checkout_sessions(account, *, since)` with the walk above, `LOST_CHECKOUT_GRACE = 120`, `CHECKOUT_CLOCK_ALLOWANCE = 120`, `CHECKOUT_LIST_MAX_PAGES = 10`, and the comment above `CHECKOUT_MAX_LIFETIME`. |
| `discover/test_billing_checkout_sessions.py` | Dev | Walk, filter, order, cap and validation tests. |
| `discover/access.py` | Dev | `checkout_lost_at`, `LOOKUP_PAUSE`, `Lookup`, `_recovery`, `_recover_lost` (computes `since`), reconcile coverage, and the SQLite column at start-up. |
| `discover/migrations/0007_checkout_lost_at.sql` | Dev | `ALTER TABLE billing_access ADD COLUMN IF NOT EXISTS checkout_lost_at TEXT;`. PostgreSQL only. |
| `discover/test_access_state.py` | Dev (fake only) | `FakeBilling.checkout_sessions(self, account, *, since=None)` raises `BillingError`. No test case changes. |
| `discover/test_paid_access_http.py` | Dev (fake only) | `HttpBilling.checkout_sessions(self, account, *, since=None)` raises `BillingError`. No test case changes. |
| `discover/test_checkout_recovery.py` | Dev | Reservation-level recovery tests. |
| `discover/test_checkout_recovery_http.py` | Dev | Handler-level recovery tests. |
| `docs/adr/0014-recover-lost-polar-checkouts-by-listing.md` | Orchestrator | ADR. |
| `docs/HANDOFF.md` | Orchestrator | Payments row. |
| `docs/specs/DATA_MODEL.md` | Orchestrator | Migration 0007, `checkout_lost_at` and the lookup rule. |
| `docs/specs/ARCHITECTURE.md` | Orchestrator | The sentence about the 24-hour pending checkout. |

**SQLite start-up:** `Access.__init__` still runs the first statement of 0006. On SQLite it then opens a `BEGIN IMMEDIATE` transaction, reads `PRAGMA table_info(billing_access)` and, if the column is missing, runs `ALTER TABLE billing_access ADD COLUMN checkout_lost_at TEXT`. It catches `sqlite3.OperationalError` whose message contains `duplicate column name`. Migration 0007 uses PostgreSQL-only syntax and is never applied to SQLite.

**Release order:** migration 0007 must be applied before the new code is deployed. `EB_MANAGED_SCHEMA` and `require_current` enforce this for managed deployments. The PR description must state it.

**Existing tests:** the existing fakes' `checkout_sessions` raise `BillingError` and accept `since` as a keyword. `test_stale_creating_is_ambiguous_and_no_unverified_replay`, `test_rejected_retry_stays_uncertain_and_old_result_is_fenced` and the 2-hour and 22-hour steps in `test_billing_gate_http.py` therefore get a failed listing and `Pending`, which is what they assert. Because expiry is checked before the live lease, the step at 24 h plus 600 s still releases during a 3-second pause.

## Interfaces

```python
# discover/billing.py
LOST_CHECKOUT_GRACE = 120        # seconds after the ambiguous attempt ended
CHECKOUT_CLOCK_ALLOWANCE = 120   # seconds before checkout_started still counted
CHECKOUT_LIST_MAX_PAGES = 10     # pages of 100 walked before the listing counts as failed

@dataclass(frozen=True)
class CheckoutSession:
    id: str                       # ORDER_ID pattern
    status: str                   # "open" | "confirmed" | "succeeded" | "expired" | "failed"
    created: datetime             # timezone-aware UTC
    account: str                  # always equals the requested account
    url: str | None = field(default=None, repr=False)  # https only; required when status == "open"
    expires: str | None = None    # required when status == "open"

class Billing:
    def checkout_sessions(self, account: str, *, since: datetime) -> list[CheckoutSession]:
        """This account's checkout sessions created at or after `since` (timezone-aware),
        newest first, from the organisation-wide list sorted by -created_at.
        Other accounts' sessions and sessions without a reference are skipped.
        Raises BillingError("Billing provider error") if not configured, on any failed or
        malformed page, any item without a valid created_at, an order that is not newest
        first, a malformed own item, or after CHECKOUT_LIST_MAX_PAGES pages without
        reaching `since` or the last page."""
```

```python
# discover/access.py (private)
LOOKUP_PAUSE = timedelta(seconds=3)

@dataclass(frozen=True)
class Lookup:
    token: str

def _recovery(sessions, account, started, lost_at, now) -> Paid | Adopt | Release | Wait | Unclear: ...

class Access:
    def _recover_lost(self, account: str, token: str, plan: str | None) -> CheckoutDecision | None:
        """Runs with no write transaction open. Reads the row to compute since,
        lists, then writes under a token-fenced transaction. None means continue."""
```

- The public API of `access.py` is unchanged: `begin_checkout`, `finish_checkout`, `reconcile`, `pending` and `state`.
- Errors and logs: no new user-visible messages. The handler keeps `BILLING_FAILED` and `CHECKOUT_PENDING`. Each outcome logs one fixed event name: `billing_checkout_recovered_open`, `billing_checkout_recovered_paid`, `billing_checkout_released`, or `billing_checkout_recovery_unclear` with a reason code from `failed`, `unreadable` or `several_open`. Logs never contain session ids, URLs, account ids or Polar bodies.

## Risks and edge cases

- **Races.** The lease is taken on the caller's write connection. The pre-read and the listing run with no write transaction open. The final write re-reads the row under a new `BEGIN IMMEDIATE` and checks `checkout_token` plus `checkout_state = 'uncertain'`. A listing result from an old token is dropped (`Pending`). A crashed lookup's lease runs out after 60 seconds.
- **Nested connections.** No code path opens a second connection while `begin_checkout` or `reconcile` holds a write transaction.
- **Organisation-wide listing.**
  - Each lookup reads other customers' recent sessions. They are filtered out in memory and never logged, stored or returned.
  - The walk stops at the first session older than `since`. For a click shortly after the error, that is normally one page.
  - A background lookup up to 24 hours later reads at most 10 pages, because the cutoff stays at the reservation start. An organisation with more than 1,000 checkout sessions in that time gets a failed listing, so the 24-hour fallback applies. Raise the cap if that ever happens.
- **Order.** The early stop is safe only if Polar really returns newest first. Any out-of-order item makes the listing fail rather than stop early.
- **Page shifts.** New sessions created during the walk push items to later pages. That repeats items (dropped by id) and never skips them.
- **Late creation and slow creates.** A session created after an empty listing is caught by the next listing, and a release happens only after the grace period. The grace assumes that a lost create finishes, on our side and at Polar, within about the 60-second lease:
  - `_call` passes `timeout=20` per socket operation, not for the whole request.
  - If a create runs past the lease and Polar commits more than 2 minutes after the lease ended, a second live session is possible.

  This is very unlikely and is accepted. A follow-up Issue can enforce a total deadline on `create_checkout`.
- **Earlier attempts inside the clock allowance.**
  - Paid → paid wins.
  - Open → several open, so the account stays pending.
  - Expired or failed → never an immediate release by itself (rule 5 needs `created >= started`).
- **A paid session that never yields a subscription.** The reservation stays `completed`, and the account stays pending:
  - `_store_sync` clears `completed` only for an active subscription.
  - A paid checkout never expires.
  - `_reservation_expired` doesn't apply to `completed` rows.

  #298 already behaves this way. This change adds only a narrow path into it. No access is granted wrongly. This is accepted, and a follow-up Issue should cap it.
- **Retry window.** `POLAR_IDEMPOTENCY_WINDOW` stays 0. Tests that patch it to 3600 still take `Retry` first.
- **Throttle in tests.** After a non-final lookup, any call within 3 seconds, on any `Access` instance on the same database, returns `Pending` without listing.
- **Background lag.** Up to 900 seconds without a click.
- **Schema.** The column is nullable, with a fallback for older rows. Migration 0007 is applied before the deploy. `EB_PAYMENTS` is off in production.

## Verification

Times are relative to `checkout_lost_at` unless stated.

| # | Criterion | Check |
| --- | --- | --- |
| 1 | Organisation list, own sessions | Billing test: the query is exactly `sorting=-created_at`, `page=1`, `limit=100`, with no `external_customer_id`. A mixed page returns only the account's own sessions. Recovery test: lost acknowledgement, then `begin_checkout` lists exactly once, with `since = checkout_started - 120s`. |
| 2 | 2-minute match window | A session at `started - 119s` is adopted. One at `started - 121s` is ignored (the grace path). |
| 3 | Paid wins | Paid + open, paid + expired, two paid → `completed`, `Pending`, no create, `pending_checkout` true. |
| 4 | Adopt one open | `Reuse(url)`, product switched to the clicked plan, zero creates. |
| 5 | Only expired or failed | Created after `started` → released at `+10s`, and `Create`. A single failed session at `started - 60s` → `Pending` at `+10s`, released at `+120s`. |
| 6 | Absent plus grace | Empty at `+117s` → `Pending`. At `+120s` → `Create`. |
| 7 | Failure or several open | `BillingError` and two open → `Pending`, no create, lease now plus 3 s. The 24 h 10 min fallback still releases. |
| 8 | Foreign or missing reference | Billing test: a foreign item and an item without a reference are skipped, even if otherwise malformed (bad status, no URL). The result is the account's own session only. Recovery test: a listing of only foreign sessions (the fake returns `[]`) takes the grace path. The `_recovery` safety net returns `Unclear` if a foreign session is passed directly. |
| 9 | Pagination | Billing tests: page 2 fails → error. Two pages are walked until an item older than `since`, with no third request. An item out of order (within a page and across pages) → error. A full 10 pages without reaching `since` or the last page → error, with no 11th request. A duplicate id across pages appears once. |
| 10 | Background check | `reconcile()` adopts open, marks paid, releases at or after `+120s`, and stays pending on failure. It skips active, retryable and leased rows. |
| 11 | Stale token | A reservation swapped mid-listing → the old result is dropped and the new row is unchanged. |
| 12 | No access granted | After `Paid`, `allows()` stays false until a sync shows an active subscription. |
| 13 | Definite or known session | Zero listing calls. |
| 14 | Tests | All of the above. A throttled call leaves the lease unchanged. The full suite (`python -B -m unittest discover -s discover -t .`) and Ruff on the changed files pass. |
| 15 | Sandbox | Re-run after the fix with the steps below. Ids-free report. |

Sandbox steps for criterion 15:
1. Create a checkout for a fresh reference that has no Polar customer, and confirm that `checkout_sessions(<ref>, since=…)` returns it, open, with `created_at` parsed.
2. Confirm that a fresh unknown reference returns `[]`, while step 1's session sits inside the window.
3. Confirm that `succeeded` sessions of an existing reference parse.
4. Simulate a lost acknowledgement in a local run and confirm `Reuse`, with exactly one open session for the reference in Polar.
5. Confirm that an empty listing inside the grace period returns `Pending`.
6. Confirm that the walk made one request when `since` is recent.
