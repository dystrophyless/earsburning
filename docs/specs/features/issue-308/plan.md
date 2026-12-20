UI: none

# Plan for #308: recover lost Polar checkout sessions

## Approach

All recovery logic goes in the existing checkout reservation in `discover/access.py`. A new read-only listing call goes in `discover/billing.py`. The HTTP handler in `discover/__main__.py` stays unchanged. `begin_checkout` keeps returning the same decisions (`Create`, `Reuse`, `Pending`, `Active`), and `poll()` already calls `access.reconcile()`.

1. **Remember when the lost attempt ended.** Add the nullable column `checkout_lost_at` to `billing_access`. It is set in two places:
   - `finish_checkout` sets `checkout_lost_at = COALESCE(checkout_lost_at, now)` whenever it marks the row `uncertain` with `checkout_ambiguous = 1`. That covers `Ambiguous`, and `Definite` on an already ambiguous row.
   - The stale-`creating` conversion in `begin_checkout` sets it to the expired `checkout_inflight_until`.

   `_claim` and `_clear` reset it to NULL. If a row has `uncertain` with `checkout_ambiguous = 1` but no `checkout_lost_at`, the value is taken as `checkout_started + LEASE`.
2. **List the account's sessions in Polar.** Add `Billing.checkout_sessions(account)`. It reads `GET /checkouts/?external_customer_id=<account>&page=N&limit=100` and follows `pagination.max_page` until the last page, the same way `subscriptions()` does. It validates every item strictly. Any failed page or any malformed item raises `BillingError`.
3. **Decide with one pure function.** `_recovery(sessions, account, started, lost_at, now)` in `access.py` returns one of:
   - `Paid(id)`
   - `Adopt(session)`
   - `Release`
   - `Wait`
   - `Unclear(reason)`

   The rules below are applied in order.
4. **Run the lookup without nesting transactions.** `_retry_uncertain(conn, account, row, now)` keeps its existing order: live lease → `Pending`, retryable → `Retry`, past 24 hours plus 10 minutes → clear and return `None`. Then:
   - For an `uncertain` row with `checkout_ambiguous = 1`, it takes the lookup lease and returns a private sentinel `Lookup(token)`. The lease is `checkout_inflight_until = now + LEASE`, written on the caller's connection and guarded by token and state.
   - Any other row returns `Pending`, as before.

   `begin_checkout` handles `Lookup` after its `with self._connection(write=True)` block has exited, the same way it handles `_prepare_create`. It calls `_recover_lost(account, token, plan)`:
   1. Call `billing.checkout_sessions(account)` with no connection open.
   2. Open a new write transaction and re-read the row. If `checkout_token` or `checkout_state = 'uncertain'` has changed, return `Pending` and write nothing.
   3. Otherwise apply the decision, guarded by token and state.

   Results by outcome:
   - `Paid`: set `checkout_state = 'completed'` and `checkout_id`, clear the lease, return `Pending`.
   - `Adopt`: set `checkout_state = 'open'` with the session's id, URL and expiry, clear the lease, return `None`.
   - `Release`: `_clear`, which also clears the lease, return `None`.
   - `Wait`, `Unclear`, or a `BillingError` from the listing: set `checkout_inflight_until = now + LOOKUP_PAUSE` (3 seconds) and return `Pending`.

   `None` means "continue the `begin_checkout` loop". After an adoption, the next iteration sees `open` and goes through the existing `_resolve_known(account, row, plan)` path, which switches the product to the clicked plan and returns `Reuse(url)`. After a release, it sees `none`, claims anew and returns `Create`.
5. **Background recovery.** Extend the `reconcile()` row query with `OR (checkout_state = 'uncertain' AND checkout_ambiguous = 1)`. For each such row, after the forced sync, re-read the row. Skip the lookup if any of these holds:
   - the account is `_active`;
   - the row is `_retryable`;
   - the row holds a live lease (`checkout_inflight_until > now`), which includes the 3-second pause;
   - the row is no longer ambiguous and `uncertain`.

   Otherwise take the lease in a short write transaction, then call `_recover_lost(account, token, plan=None)` after that transaction closes. Without a plan, adopting stores the session and switches no product. A release only clears the reservation, so the background check never creates a session. `poll()` runs `reconcile()` every 900 seconds, so a background-only recovery can lag by up to 15 minutes. That is acceptable, because a click recovers within seconds.
6. **Throttle across processes.** The pause after a non-final outcome lives in the database, as the 3-second lease. Every web worker and the background check see it through the existing "live lease → `Pending`" check, so an account gets at most one lookup per 3 seconds across all processes. There is no in-memory throttle map. `_pending` stays true while the pause or the lease is live, so the user sees the same pending state.

### Decision rules (`_recovery`)

Let `matching` be the sessions with `created >= started - CHECKOUT_CLOCK_ALLOWANCE`, where `started` is `checkout_started`.

1. Any session whose `account` differs from the requested account → `Unclear("unreadable")`. Unknown statuses and bad fields are rejected earlier, in `checkout_sessions`, as `BillingError`.
2. Any `matching` session in `succeeded` or `confirmed` → `Paid(id of the newest such session)`.
3. Exactly one `matching` session in `open` → `Adopt`.
4. Two or more `matching` sessions in `open` → `Unclear("several_open")`.
5. `matching` has sessions, all of them are `expired` or `failed`, and at least one has `created >= started` → `Release`.
6. No session matched by rules 2 to 5 (none matching, or only expired or failed sessions created before `started`), and `now >= lost_at + LOST_CHECKOUT_GRACE` → `Release`.
7. Otherwise → `Wait`.

The 24-hour plus 10-minute expiry in `_reservation_expired` is unchanged, and it is still checked before any lookup.

## Files

| File | Owner | Change and reason |
| --- | --- | --- |
| `discover/billing.py` | Dev | Add `CheckoutSession`, `checkout_sessions(account)`, `LOST_CHECKOUT_GRACE = 120` and `CHECKOUT_CLOCK_ALLOWANCE = 120`. Update the comment above `CHECKOUT_MAX_LIFETIME`. |
| `discover/test_billing_checkout_sessions.py` (new) | Dev | Parsing, pagination and validation tests. |
| `discover/access.py` | Dev | `checkout_lost_at`, `LOOKUP_PAUSE`, `Lookup`, `_recovery`, `_recover_lost`, reconcile coverage, and the SQLite column at start-up. |
| `discover/migrations/0007_checkout_lost_at.sql` (new) | Dev | `ALTER TABLE billing_access ADD COLUMN IF NOT EXISTS checkout_lost_at TEXT;`. PostgreSQL only, applied by `discover/migrate.py`. |
| `discover/test_access_state.py` | Dev (fake only) | Give `FakeBilling` the method `checkout_sessions(account)`, which raises `BillingError("Billing provider unavailable")`. `CheckoutBilling` in `test_checkout_reservation.py` inherits it. No test case or assertion changes. |
| `discover/test_paid_access_http.py` | Dev (fake only) | Give `HttpBilling` the same override, so it never reaches the real network through `Billing._request`. `test_billing_gate_http.py` inherits it through `PaidCase`. No test case or assertion changes. |
| `discover/test_checkout_recovery.py` (new) | Dev | Reservation-level recovery tests. |
| `discover/test_checkout_recovery_http.py` (new) | Dev | Handler-level recovery tests. |
| `docs/adr/0014-recover-lost-polar-checkouts-by-listing.md` | Orchestrator | ADR. |
| `docs/HANDOFF.md` | Orchestrator | Payments row. |
| `docs/specs/DATA_MODEL.md` | Orchestrator | Migration 0007, `checkout_lost_at` and the lookup rule. |
| `docs/specs/ARCHITECTURE.md` | Orchestrator | The sentence about the 24-hour pending checkout. |

**SQLite start-up:** `Access.__init__` still runs the first statement of 0006. On SQLite it then opens a `BEGIN IMMEDIATE` transaction, reads `PRAGMA table_info(billing_access)` and, if the column is missing, runs `ALTER TABLE billing_access ADD COLUMN checkout_lost_at TEXT`. It also catches `sqlite3.OperationalError` whose message contains `duplicate column name`, so two instances or processes starting on one file don't fail. Migration 0007 uses PostgreSQL-only syntax and is never applied to SQLite.

**Release order:** migration 0007 must be applied before the new code is deployed. Code on the old schema would fail every reservation write. `EB_MANAGED_SCHEMA` and `require_current` already enforce this order for managed deployments. The PR description must state it.

**Existing tests:** the existing fakes gain `checkout_sessions`, which raises `BillingError`. Two existing tests now reach the lookup:
- `test_stale_creating_is_ambiguous_and_no_unverified_replay`
- `test_rejected_retry_stays_uncertain_and_old_result_is_fenced`, at 24 h plus 599 s

So do the 2-hour and 22-hour steps in `test_billing_gate_http.py`. All of them get a failed listing and therefore `Pending`, exactly what they assert.

The failed listing leaves a 3-second pause. In `test_rejected_retry...`, the next step is 1 second later at 24 h plus 600 s, while the pause is still live. That step must still release, so `_retry_uncertain` checks `_reservation_expired` before the live-lease check, but only for a lease that is a lookup pause. Implement it like this:
- Check expiry first whenever the row is ambiguous `uncertain` and `_reservation_expired` holds.
- A create attempt in flight never sits on an ambiguous `uncertain` row past 24 hours, because `Retry` is impossible with window 0, so this ordering is safe.

A default of `[]` would release early and break these tests, so the default must raise.

## Interfaces

```python
# discover/billing.py
LOST_CHECKOUT_GRACE = 120        # seconds after the ambiguous attempt ended
CHECKOUT_CLOCK_ALLOWANCE = 120   # seconds before checkout_started still counted

@dataclass(frozen=True)
class CheckoutSession:
    id: str                       # ORDER_ID pattern
    status: str                   # "open" | "confirmed" | "succeeded" | "expired" | "failed"
    created: datetime             # timezone-aware UTC
    account: str                  # the session's external customer reference
    url: str | None = field(default=None, repr=False)  # https only; required when status == "open"
    expires: str | None = None    # required when status == "open"

class Billing:
    def checkout_sessions(self, account: str) -> list[CheckoutSession]:
        """Every checkout session Polar lists for this account reference, all pages.
        Raises BillingError("Billing provider error") on any failed page, non-dict body,
        missing items or integer pagination.max_page, unknown status, bad id,
        unparseable created_at, missing account reference, or an open session without
        an https url and expires_at. Raises BillingError if not configured."""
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
        """Runs with no connection open. None means continue the begin_checkout loop."""
```

- Account reference field: read the item's `external_customer_id`, falling back to `customer_external_id`. The sandbox check confirms which one Polar returns. A missing reference raises `BillingError`. A reference different from `account` is returned as-is, and `_recovery` turns it into `Unclear`.
- The public API of `access.py` is unchanged: `begin_checkout`, `finish_checkout`, `reconcile`, `pending` and `state`.
- Errors and logs: no new user-visible messages. The handler keeps `BILLING_FAILED` and `CHECKOUT_PENDING`. Each outcome logs one fixed event name: `billing_checkout_recovered_open`, `billing_checkout_recovered_paid`, `billing_checkout_released`, or `billing_checkout_recovery_unclear` with a reason code from `failed`, `unreadable` or `several_open`. Logs never contain session ids, URLs, account ids or Polar bodies.

## Risks and edge cases

- **Races.** The lease is taken on the caller's write connection. The listing runs with no connection open. The final write re-reads the row under a new `BEGIN IMMEDIATE` and checks `checkout_token` plus `checkout_state = 'uncertain'`. A listing result from an old token is dropped (`Pending`). A concurrent click or the background check sees the live lease and returns `Pending`. If a process crashes mid-lookup, the lease runs out after 60 seconds.
- **Nested connections.** No code path opens a second connection while `begin_checkout` or `reconcile` holds a write transaction.
- **Late creation and slow creates.** A session created after an empty listing is caught by the next listing, and a release happens only after the grace period. The grace assumes that a lost create request has finished, on our side and at Polar, within about the 60-second lease. Two things can break that assumption:
  - `_call` passes `timeout=20` to `urlopen`, and that limit applies to each socket operation, not to the whole request. A response that trickles in slowly could keep the create running past the lease.
  - The stale-`creating` path then sets `lost_at` to the lease expiry. If Polar commits the session more than 2 minutes after that, a release could allow a second live session.

  This is very unlikely and is accepted for #308. A follow-up Issue can enforce a total deadline on `create_checkout`.
- **Earlier attempts inside the clock allowance.** A session from a previous reservation created less than 2 minutes before `started` still matches:
  - paid → paid wins;
  - open → several open, so the account stays pending (the safe side);
  - expired or failed → it never triggers an immediate release by itself. Rule 5 needs at least one session created at or after `started`, so the grace rule applies instead.
- **A paid session that never yields a subscription.** If a matching session is `succeeded` or `confirmed` but the subscription sync never finds an active subscription, the reservation stays `completed`:
  - `_store_sync` clears `completed` only when a subscription is active.
  - A paid checkout never becomes `expired` or `failed`, so `_resolve_known` won't clear it.
  - `_reservation_expired` doesn't apply to `completed` rows.

  The account stays pending until someone steps in. #298 already behaves this way for `completed`. This change only adds one narrow path into it: a paid session inside the 2-minute allowance. No access is granted wrongly. This is accepted for #308. A follow-up Issue should cap how long a `completed` reservation can stay pending.
- **Retry window.** `POLAR_IDEMPOTENCY_WINDOW` stays 0, so `Retry` never fires in production. Tests that patch it to 3600 still take `Retry` first.
- **Throttle in tests.** After a non-final lookup, any call within 3 seconds, on any `Access` instance on the same database, returns `Pending` without listing. Boundary tests advance by at least 3 seconds between lookups.
- **Background lag.** Recovery without a click can take up to 900 seconds, the `poll()` interval.
- **Schema.** The column is nullable, with a fallback for older rows. Migration 0007 must be applied before deploying the code. `EB_PAYMENTS` is off in production.

## Verification

Times are relative to `checkout_lost_at` unless stated.

| # | Criterion | Check |
| --- | --- | --- |
| 1 | Lookup on the next request | Recovery test: lost acknowledgement, then `begin_checkout` calls `checkout_sessions("account")` exactly once. Billing test: the URL contains `external_customer_id=account`. |
| 2 | 2-minute match window | A session at `started - 119s` is adopted. A session at `started - 121s` alone is ignored and takes the grace path. |
| 3 | Paid wins | Listings with paid + open, paid + expired, and two paid → `completed`, `Pending`, no create, `state()["pending_checkout"]` true. |
| 4 | Adopt one open | → `Reuse(url)`, `select_checkout_product` called with the clicked plan, zero creates, row `open` with the session id. |
| 5 | Only expired or failed | Sessions created after `started`, at `+10s` → released, and the same call returns `Create`. A single failed session at `started - 60s` → `Pending` at `+10s`, then released at `+120s`. |
| 6 | Absent plus grace | An empty listing at `+117s` → `Pending`, no create. At `+120s` (3 s later) → `Create`. |
| 7 | Failure or several open | `BillingError` and two open sessions → `Pending`, no create, lease set to now plus 3 s. At 24 h 10 min after `checkout_started`, the reservation still releases. |
| 8 | Foreign reference | One session for `other` → `Pending`, nothing adopted. |
| 9 | Pagination | Billing tests: page 2 fails → `BillingError`. Two good pages → sessions from both. |
| 10 | Background check | `reconcile()` with no click adopts open, marks paid, releases at or after `+120s`, and stays pending on failure. It skips active, retryable and leased rows (zero listing calls). |
| 11 | Stale token | The listing fake clears the reservation and claims a new one during the call. The old result is dropped and the new row is unchanged. |
| 12 | No access granted | After `Paid`, `allows("account")` stays false until a sync returns an active subscription. |
| 13 | Definite or known session | A definite first failure clears with zero listing calls. An `open` row uses `checkout_status`, not the listing. |
| 14 | Tests | The new test files cover every listed outcome. A call 1 second after a `Wait`, on the same instance or on `self.other`, doesn't list and leaves `checkout_inflight_until` unchanged. The existing suites still pass with the extended fakes: `python -B -m unittest discover -s discover -t .`, plus Ruff on the changed files. |
| 15 | Sandbox | Dev runs the steps below with the sandbox token and reports ids-free results for the PR. |

Sandbox steps for criterion 15:
1. Create a checkout for a fresh test reference, list it, and confirm the account-reference field name and that `created_at` parses.
2. Confirm that an unknown reference returns `[]`.
3. Confirm the listed status of an expired session.
4. Simulate a lost acknowledgement in a local run and confirm that the next click adopts the session, with exactly one open session in Polar.
5. Confirm that an empty listing inside the grace period returns `Pending`.
