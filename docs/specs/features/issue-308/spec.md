## Goal

A customer pays for earsburning through Polar. Sometimes a request to create a checkout session fails in an unclear way: a timeout, a network error or a 5xx response. We call that create ambiguous, because Polar may or may not have created the session. Polar ignores `Idempotency-Key`, so retrying could create a second live session. Today the server therefore keeps that account's checkout pending for the full 24-hour session lifetime plus 10 minutes, and one transient Polar error can block a paying customer for a day.

After an ambiguous create, the server lists the organisation's recent Polar checkout sessions, newest first, and keeps only the sessions whose own account reference equals the account. Polar's `external_customer_id` list filter is not used, because it only matches sessions whose Polar customer already exists, and a first checkout has no customer yet. The server does this on the customer's next Subscribe click and in the existing background check for pending accounts. If the lost request created a session, the server adopts it. If Polar confirms that no live session exists, the server releases the reservation. The customer is no longer blocked for 24 hours by one transient error, and a second live session is still never created.

## Acceptance criteria

- [ ] After an ambiguous create, the next checkout request lists the organisation's Polar checkout sessions newest first and keeps only those whose own account reference equals the requesting account. The `external_customer_id` list filter is not used, because it misses sessions whose Polar customer does not exist yet.
- [ ] A session matches the reservation if Polar says it was created no earlier than 2 minutes before the reservation started. A session created more than 2 minutes before the reservation started is ignored.
- [ ] If any matching session has `succeeded` or `confirmed`, the reservation becomes `completed` and the user sees the pending confirmation state. Paid wins, even when the listing also contains `open`, `expired` or `failed` sessions or several paid sessions. No new session is created.
- [ ] If no matching session is paid and exactly one matching session is `open`, it becomes the reservation's session. The user is sent to it, and no new session is created. It is handled like any reused open session, including the existing switch to the plan the user picked on this click.
- [ ] If every matching session is `expired` or `failed` and at least one of them was created at or after the reservation started, the reservation is released immediately without waiting for the grace period, and one new session may be created. Otherwise the grace rule applies.
- [ ] If the listing succeeds and shows no matching session, the reservation is released only after a 2-minute grace period, counted from the end of the ambiguous create attempt, so a session created late is not missed. During the grace period the reservation stays pending, the user sees the existing pending state, and nothing is created. A listing after the grace period that still shows no matching session releases the reservation, and one new session may be created.
- [ ] If the listing fails or is ambiguous (several matching `open` sessions and no paid session, or an unreadable response), the reservation stays pending, nothing is created and no session is adopted. The current 24-hour fallback still applies.
- [ ] Sessions whose account reference differs from the requesting account, or that have no account reference, are ignored. They are never adopted, never count as matching, and do not make the listing unreadable.
- [ ] A listing spread across several pages is read until the first session older than the match window or the last page, whichever comes first. If any page fails or is unreadable, the sessions are not ordered newest first, or the walk reaches its page limit before either point, the whole listing counts as failed.
- [ ] The existing background check for pending accounts runs the same lookup for an account whose reservation came from an ambiguous create. It reaches the same outcomes without a Subscribe click: adopt open, adopt completed, release or stay pending.
- [ ] A result from an older reservation token never overwrites a newer reservation.
- [ ] The lookup never grants feed access. Access still comes only from the Polar subscription sync.
- [ ] A reservation whose create attempt ended definitely (Polar rejected it before creating a session), or that already holds a known session, does not run the lookup and behaves as before.
- [ ] Tests cover a lost acknowledgement followed by each listing outcome: adopt open, adopt completed, paid mixed with open, confirmed absent before and after the grace period, only expired or failed sessions, listing failure, several open sessions, a session just inside and just outside the 2-minute allowance, a foreign account reference, a failure on a later page, a listing that stops at the match window, a listing out of order, the page limit, a stale reservation token and recovery through the background check.
- [ ] The behavior is checked against the Polar sandbox and recorded in the PR.

## Out of scope

- Changing trial rules, prices or eligibility.
- Webhook handling, which #298 already limits to triggering a sync.
- Cancelling or expiring extra open sessions in Polar.
- New screens, copy or states in the UI.
- Changing the 24-hour fallback for failed or ambiguous listings.
- Turning on `EB_PAYMENTS` in production.

## Constraints

- Builds on #298 (PR #300) and its paid-access ADR, "paid access synced from Polar" (`docs/adr/0012-paid-access-synced-from-polar.md` on current `main`). Record the decision as a new ADR or an amendment that follows ADR rules.
- Polar remains the source of truth. A Polar error never grants access and never creates a second session.
- Must be done before `EB_PAYMENTS` is turned on in production.
- Every write remains conditional on the current reservation token, so concurrent requests and the background check cannot race each other into a second session.
- Lookups respect the existing limits on how often an account is synced, so repeated clicks do not flood Polar.
- The listing walk is bounded. Hitting the bound counts as a failed listing, never as an empty one.
- Sessions of other accounts seen during the walk are discarded in memory. They are never logged, stored or returned.
- Errors keep the fixed messages already used. Polar responses, tokens and session URLs never appear in logs or pages.
- The sandbox check uses only the sandbox token. Recorded evidence contains no tokens, customer email addresses or session URLs.
- UI: none.
