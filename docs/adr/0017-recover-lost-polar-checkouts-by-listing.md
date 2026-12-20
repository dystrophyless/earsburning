# ADR 0017. Recover an ambiguous Polar checkout create by listing recent checkout sessions

Status: Proposed. Issue #308.

## Context
ADR 0014 makes Polar the source of truth for paid access, and #298 added a durable checkout reservation so an account never holds two live checkout sessions. Live sandbox checks on 20 December 2026 showed:
- Polar ignores `Idempotency-Key` on `POST /v1/checkouts/`. The same key created a second session.
- Checkout sessions live exactly 24 hours.

So #298 kept an account pending for 24 hours plus 10 minutes after any ambiguous create (timeout, network error, 5xx). One transient error could block a paying customer for a day.

A second sandbox check during #308 tested `GET /v1/checkouts/?external_customer_id=<account>` against a real open session:
- The filter matches through Polar's customer record. A session whose Polar customer does not exist yet, the normal case for a first checkout, is not returned.
- `query=<account>` also matched nothing.
- `customer_external_id`, `external_id` and their array forms were ignored and returned every session.

The session itself carries our reference in `external_customer_id` (and `customer_external_id`). The list accepts `sorting=-created_at`.

## Decision
After an ambiguous create, the server walks the organisation's checkout list, newest first, 100 per page. It keeps only the sessions whose own reference equals the account; others, and sessions without a reference, are skipped in memory and never logged or stored. The walk stops at the first session created before the reservation start minus a 2-minute clock allowance, or at the last page. It fails if:
- a page fails or is malformed;
- an item lacks a valid creation time;
- the order is not newest first;
- one of the account's own sessions is malformed;
- 10 pages pass without reaching either stop.

It runs on the next checkout request and in the existing background reconcile (every 15 minutes), under the reservation lease, with no database transaction open. After a lookup that settles nothing, the lease becomes a 3-second pause, so all processes together make at most one lookup per account every 3 seconds.

A session matches if Polar created it no earlier than 2 minutes before the reservation started. The rules:
1. Any matching paid session (`succeeded` or `confirmed`) marks the reservation completed. Paid wins.
2. Otherwise exactly one matching open session is adopted.
3. If every matching session is expired or failed and at least one was created at or after the reservation started, the reservation is released immediately.
4. Otherwise, the reservation is released only once 2 minutes have passed since the ambiguous attempt ended.
5. A failed listing or several open sessions keep the reservation pending. The 24-hour plus 10-minute fallback still applies.

Every write is fenced by the reservation token. The lookup never grants access; access still comes only from the subscription sync.

## Alternatives
- Wait out the 24-hour session lifetime (the #298 behaviour): safe, but blocks paying customers for a day after one transient error.
- Retry the create with the same `Idempotency-Key`: Polar ignores the key, so this creates duplicate live sessions.
- Filter the list by `external_customer_id`: first planned, rejected after the sandbox showed it misses sessions without a Polar customer, which would make every first-checkout recovery wait out the 24-hour fallback.
- Other query parameters (`query`, `customer_external_id`, `external_id`, array forms): matched nothing or were ignored.
- Read the whole list without a cutoff: unbounded work as the organisation grows.
- Look up the session by a unique value in the checkout metadata: not shown to be filterable in the API.
- Expire extra open sessions in Polar and keep one: needs a write to Polar on an uncertain state and was left out of scope by the owner.
- Throttle lookups in memory per process: does not hold across web workers and the background job, and grows without bound.

## Consequences
- After a transient error, a customer who clicks again is usually unblocked or sent to their existing session within seconds, or within 2 minutes when no session was created. Without a click, recovery can take up to 15 minutes.
- Each lookup reads other customers' recent checkout sessions from Polar. They stay in memory for the duration of the call and are never logged, stored or returned.
- A click shortly after the error normally needs one page. An organisation with more than 1,000 checkout sessions since the reservation started gets a failed listing and falls back to 24 hours, until the page cap is raised.
- Recovery depends on Polar sorting by `-created_at` and keeping our reference on each session. If either changes, listings fail and the 24-hour fallback applies again. If Polar later filters correctly on the session's reference, the walk can switch to that filter.
- The reservation needs one more column, `checkout_lost_at`. It is added by PostgreSQL migration 0007, which must be applied before the code is deployed; SQLite adds the column at start-up.
- The grace period assumes that a lost create finishes within about the 60-second lease. The 20-second HTTP timeout applies per socket operation. A create that commits at Polar more than 2 minutes after the lease ended could lead to a second live session. This is accepted as very unlikely; a total deadline on the create call would close it.
- A paid session inside the 2-minute allowance marks the reservation completed, even one from an earlier attempt. If no active subscription follows, the reservation stays completed and the account stays pending, as #298 already behaves for completed reservations. No access is granted wrongly. This is accepted for #308, and a follow-up Issue should cap it.
