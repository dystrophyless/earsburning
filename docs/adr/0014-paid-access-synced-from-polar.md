# ADR 0014. Paid access comes from a local record synced only from the Polar API

Status: Proposed. Issue #298.

## Context
#298 gates the feed, AI drafts and polling on an active Polar trial or plan. Today nothing is gated, `/api/billing` reads Polar orders on every request, and the webhook only authenticates and acknowledges (#238, #255). Gating must be checked by every collector on every cycle for every account, which cannot call Polar each time. Polar outages must not freeze a known paying account or grant new access. Webhook bodies arrive from the internet.

## Decision
Keep one `billing_access` row per account, written only by `access.sync(account)`, which reads the account's subscriptions from the Polar API. Verified webhooks, billing page loads, the access endpoint (rate limited) and a 15-minute reconcile job trigger a sync; webhook payload fields are never applied. Access lasts until `access_until` (trial end or current period end). When Polar is unreachable after `access_until`, extend by one hour and log, never grant. Every gate (routes and collectors) asks `access.py`, and the `EB_PAYMENTS` switch turns all gates off.

## Alternatives
- Call Polar on every gated request and collector cycle: too slow, exceeds API limits and freezes everyone during an outage.
- Apply webhook payloads directly: faster, but trusts the delivered body and is sensitive to ordering and replay.
- Polar customer state only through orders (today): cannot express trials, cancellation at period end or past-due grace.

## Consequences
Access checks are one local query. A new table and migration 0006 are required. Access can lag Polar by up to the sync interval, which the pending-checkout state covers. All processes must share `EB_PAYMENTS`. Changing the gate means changing `access.py` only.
