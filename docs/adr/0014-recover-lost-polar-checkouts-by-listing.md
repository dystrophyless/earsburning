# ADR 0014. Recover an ambiguous Polar checkout create by listing the account's sessions

Status: Proposed. Issue #308.

## Context
ADR 0012 makes Polar the source of truth for paid access, and #298 added a durable checkout reservation so an account never holds two live checkout sessions. Live sandbox checks on 20 December 2026 showed:
- Polar ignores `Idempotency-Key` on `POST /v1/checkouts/`. The same key created a second session.
- Checkout sessions live exactly 24 hours.
- `GET /v1/checkouts/?external_customer_id=<account>` returns only that account's sessions, and an empty list for an unknown reference.

So #298 kept an account pending for 24 hours plus 10 minutes after any ambiguous create (timeout, network error, 5xx). One transient error could block a paying customer for a day.

## Decision
After an ambiguous create, the server lists the account's checkout sessions by `external_customer_id`. It does this on the next checkout request and in the existing background reconcile, which runs every 15 minutes. The lookup runs under the reservation lease with no database transaction open. After a lookup that settles nothing, the lease becomes a 3-second pause, so every process together makes at most one lookup per account every 3 seconds. The server reads all pages and treats any failed page, unknown status or foreign account reference as a failed listing.

A session matches if Polar created it no earlier than 2 minutes before the reservation started; this allowance absorbs clock skew. The rules:
1. Any matching paid session (`succeeded` or `confirmed`) marks the reservation completed. Paid wins.
2. Otherwise exactly one matching open session is adopted.
3. If every matching session is expired or failed and at least one was created at or after the reservation started, the reservation is released immediately.
4. Otherwise, the reservation is released only once 2 minutes have passed since the ambiguous attempt ended. That covers no matching session at all, and only expired or failed sessions from before the reservation started.
5. A failed listing or several open sessions keep the reservation pending. The 24-hour plus 10-minute fallback still applies.

Every write is fenced by the reservation token. The lookup never grants access; access still comes only from the subscription sync.

## Alternatives
- Wait out the 24-hour session lifetime (the #298 behaviour): safe, but blocks paying customers for a day after one transient error.
- Retry the create with the same `Idempotency-Key`: Polar ignores the key, so this creates duplicate live sessions.
- Look up the session by a unique value in the checkout metadata: not confirmed to be filterable in the API, while the `external_customer_id` filter was verified in the sandbox.
- Expire extra open sessions in Polar and keep one: needs a write to Polar on an uncertain state and was left out of scope by the owner.
- Throttle lookups in memory per process: does not hold across web workers and the background job, and grows without bound.

## Consequences
- After a transient error, a customer who clicks again is usually unblocked or sent to their existing session within seconds, or within 2 minutes when no session was created. Without a click, recovery can take up to one reconcile interval (15 minutes).
- The reservation needs one more column, `checkout_lost_at`. It is added by PostgreSQL migration 0007, which must be applied before the code is deployed; SQLite adds the column at start-up.
- Recovery depends on Polar keeping the `external_customer_id` filter on the checkout list. If Polar drops it, listings become unreadable and the 24-hour fallback applies again.
- The grace period assumes that a lost create request finishes within about the 60-second reservation lease. The HTTP timeout of 20 seconds applies to each socket operation, not to the whole request. If a create keeps running long after the lease and Polar commits the session more than 2 minutes after the lease ended, a release could allow a second live session. This is accepted as very unlikely. A total deadline on the create call would close it.
- A paid session inside the 2-minute allowance marks the reservation completed, even one from an earlier attempt. If the subscription sync then never finds an active subscription, the reservation stays completed and the account stays pending: a paid checkout never expires, the sync clears `completed` only for an active subscription, and the 24-hour fallback does not apply to completed rows. #298 already behaves this way for completed reservations, and this decision adds only this narrow path into it. No access is granted wrongly. This is accepted for #308. A follow-up Issue should cap how long a completed reservation can stay pending.
