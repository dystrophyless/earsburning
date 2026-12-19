UI: required

# Plan for #298: paid access with a free check

This plan builds the approved screens in `docs/specs/features/issue-298/ui-spec.md` (Status: Approved): **/feed routing**, `free-check-start`, `free-check-result` (Offer and Quiet variants), `free-check-rerun`, `saved-drafts`, `feed-frozen`, `billing-trial` and `trial-reminder-email`.

Criterion numbers are the 1-based checkboxes of `spec.md`. ADR 0012 records the access record. ADR 0013 records the free check.

## Approach

### 1. One access decision on the server

`discover/access.py` gives each account one of three modes:

- `open`: the payment switch is off.
- `active`: Polar reports a trial or plan whose access end has not passed.
- `restricted`: everything else.

Every gate reads this mode: the routes for decisions, AI drafts and product saves, and every polling path. The browser only displays it.

The switch is `EB_PAYMENTS=1`. Only `access.py` reads it, and it is off by default. While it is off, `polling_accounts()` returns `None`, which means "poll everyone", and all current paths are unchanged (criterion 1).

### 2. Access record synced only from Polar

`billing_access` holds one row per account. It is written only by `access.sync(account)`, from the Polar API's subscription list for the customer.

- **Webhooks.** A verified webhook yields only the customer reference. Its body is never applied. A forged or unsigned webhook changes nothing (criterion 28).
- **When sync runs:**
  - on `GET /api/billing`, at most every 3 s per account;
  - on `GET /api/access`, at most every 60 s, or every 3 s while a checkout is pending;
  - from a 15-minute reconcile job, for rows whose `access_until` has passed.
- **`access_until` by subscription status:**
  - `trialing`: `trial_end`.
  - `active` or `past_due`: `current_period_end` (criterion 23).
  - Cancelled at period end: `current_period_end`.
  - Revoked or ended: NULL (criterion 24).
- **Polar outage.** If Polar is down when `access_until` passes, reconcile extends access by 1 h and logs `billing_sync_failed`. A Polar error never grants access.
- **Duplicates.** Two active subscriptions for one customer emit `billing_duplicate_subscription`.

### 3. One phrase snapshot and the rerun digest

When a check starts, the server takes one snapshot:

- `terms`: `Store.feed(current)["terms"]`, with whitespace collapsed and case-folded duplicates removed.
- `description`: the confirmed profile's `description`, with whitespace collapsed.
- `communities` and `competitors`: from the confirmed profile.

Every collector uses this snapshot. Reddit channels come from a profile copy whose `phrases` are replaced by `terms`.

The digest is `sha256(json([description, sorted(casefolded terms)]))`. It does not include the product name.

- A rerun needs a digest that differs from the last successful check (criterion 7).
- A rename alone does not unlock a rerun. A phrase-only or description-only change does.
- A third check is refused (criterion 8).

### 4. Free check: a one-time 30-day backfill with separate storage

The check runs in a background thread of the web process, at most 2 at once per process. Window start is now − 30 days. It covers every configured source (criterion 3):

- **Hacker News, Stack Exchange and Lemmy:** the existing collectors over `terms`.
- **Reddit:** the read-only `reddit_window.read_window(transport, channels, since, now)`. It walks communities, phrases and `alternative to <competitor>` searches with `reddit_collect._walk`, from the newest page down to `since`.
  - It has no watermarks, interval skips, guards or `Health`, makes no database writes, and leaves the `collected_*` tables untouched.
  - Its transport is `MonidTransport(budget=Budget(db, clock))`, so it uses the shared daily budget.
  - A `first` or `partial` walk raises.
- **X, Threads and LinkedIn:** `social.MonidSearch` once per term.
- **G2:** `MonidSearch("g2", name)` once per competitor.

A failing source is retried once. If it still fails, the attempt is marked `failed` and is not counted (criterion 10). A `running` attempt older than 20 minutes counts as failed.

### 5. Scoring and selection

1. Request candidates come from `scoring.annotate`, capped at the 60 newest.
2. `FitCheck.check_items(store, product, items, attempts=3)` scores them, reusing `fit_matches`.
3. The attempt fails, uncounted, if the fit check is off or fewer than half the candidates are scored.
4. Only `checked` posts are kept. Every other post counts toward `unscored`.
5. The top 20 by percentage, then newest, are stored (criterion 4).
6. `qualifying` counts posts at 70% or higher. The outcome is `offer` when `qualifying` is at least 3, otherwise `quiet` (criteria 11 and 12).

Inbox filters are never applied.

### 6. Attempts and results are separate

Each `free_checks` row is one numbered check (`seq` 1 or 2). Its `state` is its latest attempt.

- **Result:** the highest-seq row with `done`, with its own `drafts_used`.
- **Attempt:** the highest-seq row in any state.
- **Failed attempts** reuse their row.
- **During a running or failed rerun,** `GET /api/free-check` returns the first result and its counter, plus `attempt` set to `running` or `failed`. This also holds after a reload.
- **A successful rerun** makes seq 2 the result with `drafts_used` 0 (criterion 9).

### 7. Draft allowance: one account-scoped contract

`discover/free_check.py` owns this contract, and routes and tests use it verbatim:

| Function | Behavior |
|---|---|
| `reserve_draft(account, item) -> DraftReservation(check_id, drafts_used)` | One transaction. It resolves the account's current result, requires `item` in its items (otherwise `KeyError`), then runs `UPDATE free_checks SET drafts_used = drafts_used + 1 WHERE id = check_id AND account = ? AND drafts_used < 3`. No row changed means `FreeCheckRefused("draft_limit")`. |
| `release_draft(account, check_id) -> None` | `UPDATE … SET drafts_used = drafts_used - 1 WHERE id = check_id AND account = ? AND drafts_used > 0`. |
| `save_draft(account, check_id, item, text, kind) -> None` | At most 10,000 characters. The item must belong to that check of that account. |
| `draft_count(account, check_id) -> (drafts_used, current)` | `current` is false once `check_id` is no longer the current result. |

Route flow in restricted mode:

1. `r = reserve_draft(account, item)`.
2. Call the model.
3. On success: `save_draft(account, r.check_id, item, text, "ai")`, then respond `{text, check_id, drafts_used, current}`.
4. On `ModelError`: `release_draft(account, r.check_id)`, then respond 502.

A rerun that finishes mid-call never moves the charge, the saved draft or the refund to the new check. The 4th draft returns 403 `draft_limit` without a model call (criterion 5).

### 8. Freezing

- In restricted mode, decisions and drafts outside the current result return 403 `frozen` (criterion 21).
- Product and profile saves use `Store.setup(..., reset=False)` and start no collection.
- Polling skips accounts that are not entitled, in every collector (criterion 22).
- `/api/discover` stays readable (criterion 20).
- Accounts created before the switch have no row, so they are restricted (criterion 25).
- The first sync that sees access becomes active enqueues one refresh (criteria 16 and 22).

### 9. Checkout: one session per account, uncertainty resolved only by Polar

**One session for both plans.** An account has at most one live Polar checkout session, and it lists both plan products. Choosing a plan while a known session is open switches that session's selected product (Polar checkout update) and returns its URL. A second session is never created while one may be live.

**Trials.** The products carry no trial.

- An eligible account's session is created with a 7-day trial that requires a payment method (criterion 14).
- An ineligible account's session has no trial fields, or Polar's explicit trial-off field if products default to a trial, and is charged at once.
- Eligibility means no Polar subscription in any status ever had a trial, and local `had_trial` is 0 (criterion 15). It is read fresh before creation.
- If eligibility cannot be read, the claim returns to `none` without calling Polar, and the route returns 502.

**Reservation columns** in `billing_access`:

| Column | Meaning |
|---|---|
| `checkout_state` | `none`, `creating`, `open`, `uncertain` or `completed` |
| `checkout_token` | New per reservation. Every write to the reservation is conditioned on it. |
| `checkout_key` | `checkout/<account>/<checkout_token>`, stable for the reservation's life |
| `checkout_body` | The create body, reused unchanged by retries |
| `checkout_ambiguous` | 1 once any create request for this token had an ambiguous outcome |
| `checkout_inflight_until` | Lease for the one create request allowed at a time |
| `checkout_started` | When the reservation began |
| `checkout_id`, `checkout_url`, `checkout_expires` | The session Polar returned |
| `return_confirming_until` | The payment-return confirmation window. It is separate from the session lifetime. |

**States:**

| State | Meaning |
|---|---|
| `none` | No session may be live. |
| `creating` | A create request is in flight. |
| `open` | A known session that Polar has returned. |
| `uncertain` | A session may exist, but its ID is unknown. |
| `completed` | Polar reported the session `succeeded` or `confirmed`, and access sync is pending. |

**Transitions.** Every write is `… WHERE account = ? AND checkout_token = ?`. A result carrying an old token changes nothing, and the route answers 409 `pending` instead of returning that result's URL.

1. **Claim.** After inserting the row if it is missing, run `UPDATE … SET checkout_state='creating', checkout_token=<new>, checkout_key=…, checkout_body=…, checkout_ambiguous=0, checkout_started=now, checkout_inflight_until=now+60s WHERE account=? AND checkout_state='none' AND <not active> AND NOT <confirming>`. Only the request that changed the row calls Polar. This gives `Create(token, body, key)`.
2. **Created** (a session ID and URL came back) → `open`, and the URL is returned.
3. **Definite failure** (a 4xx proving nothing was created):
   - when `checkout_ambiguous = 0` → `none`, and the route returns 502;
   - when `checkout_ambiguous = 1` → stays `uncertain`, and the route returns 502. An earlier ambiguous request may have created a session, and a rejected retry does not prove otherwise.
4. **Ambiguous failure** (timeout, network error or 5xx) → `uncertain`, with `checkout_ambiguous=1`. The route returns 502. `checkout_started`, `checkout_key` and `checkout_body` are kept.
5. **From `uncertain`, a request is handled as follows:**
   - If now < `checkout_started + POLAR_IDEMPOTENCY_WINDOW − 5 min` and the in-flight lease is free, the server atomically takes the lease (`UPDATE … SET checkout_inflight_until=now+60s WHERE account=? AND checkout_token=? AND checkout_inflight_until < now`). This gives `Retry(token, body, key)`, sent with the same body and key. Polar replays the original session if it exists. A created result goes to `open`. Any failure stays `uncertain`.
   - Otherwise, while now < `checkout_started + CHECKOUT_MAX_LIFETIME + 10 min`, the result is `Pending` and nothing is sent.
   - After that time, Polar's maximum session lifetime guarantees that any session created for this token has expired. This is the only proof of absence available without an ID. The state becomes `none`, and step 1 may claim with a new token.
6. **From `open`,** the server reads Polar's status:
   - `open` → switch the product → `Reuse(url)`. This happens however old the reservation is and whether or not confirmation is running, so a live session is never replaced.
   - `expired` or `failed` → `none`, then step 1.
   - `succeeded` or `confirmed` → `completed` → `Pending`.
   - An unreadable status → `Pending`.
7. **`completed`** returns to `none` when sync sees access, which makes the account active, or when Polar shows the subscription never started.
8. **A stale `creating`** (the lease has expired and no outcome was recorded) → `uncertain`, with `checkout_ambiguous=1`.

**Payment-return confirmation.** This follows ui-spec `billing-trial`.

- When the app opens `/billing?paid=1`, it calls `POST /api/billing/return`. The server sets `return_confirming_until = now + 15 min` unless the account is already active, and clears it once sync sees access. The value only restricts actions, so it may come from the client.
- `pending` is true while confirming, in `creating`, in `completed`, and in `uncertain` once the retry window has passed.
- While `pending`, both plan buttons are disabled with the pending reason, and `POST /api/billing/checkout` returns 409 `pending` without calling Polar.
- When confirmation ends without access, the buttons are enabled again. The next request follows the transitions above: a still-live `open` session is reused, never replaced, and only `none` can create.

**Verified in the Polar sandbox, recorded as constants in `billing.py`:**

- `POLAR_IDEMPOTENCY_WINDOW`: Polar honors `Idempotency-Key` on checkout creation; Dev measures the replay window.
- `CHECKOUT_MAX_LIFETIME`: the maximum session lifetime.
- Updating a session to switch its product.
- The trial and trial-off fields, and the card requirement.

If idempotency keys are not honored, `POLAR_IDEMPOTENCY_WINDOW` is 0 and `uncertain` simply waits out `CHECKOUT_MAX_LIFETIME`. If a per-session 7-day trial that requires a card is impossible, Dev stops and the owner decides.

### 10. Trial reminder: bounded idempotent retries and reconciliation

Table: `trial_reminders(subscription_id, trial_end, account, state, attempts, first_attempt_at, lease_until, sent_at, email_id, key_suffix, error)`, with primary key `(subscription_id, trial_end)`. A job in the 15-minute poll loop processes it.

1. **Create.** Insert `pending` rows, ignoring conflicts, for `trialing` subscriptions that are not cancelled at period end and whose `trial_end` is within the next 48 h.
2. **Claim with a lease.** `UPDATE … SET state='sending', lease_until=now+10min, attempts=attempts+1 WHERE key=? AND (state='pending' OR (state='sending' AND lease_until < now))`.
3. **Revalidate before every attempt.** `access.sync(account, force=True)`. If the subscription is no longer `trialing`, is cancelled at period end, or has a different `trial_end`, the row becomes `skipped` (criterion 18).
4. **Send.**
   - `first_attempt_at` is written once, before the first send.
   - The key is `trial-reminder/<subscription_id>/<trial_end>/<key_suffix>` and stays the same across retries.
   - Blind retries only happen while now < `first_attempt_at + RESEND_IDEMPOTENCY_WINDOW − 1 h`, which is 23 h for the 24 h window in Resend's documentation.
5. **Outcomes:**

   | Outcome | Next state |
   |---|---|
   | Accepted | `sent`, storing `email_id` |
   | Definite refusal, and no attempt for this suffix was ambiguous | `pending` |
   | Ambiguous failure inside the window | Stays `sending`, and is retried after the lease expires |
   | Ambiguous failure past the window, or a definite refusal after an ambiguous attempt | `uncertain` |
   | `trial_end` passed | `expired`, emitting `trial_reminder_expired` |

6. **Reconciling `uncertain`.** `find_sent(email, subject, since=first_attempt_at)` uses Resend's listing.
   - Email found → `sent`.
   - Confirmed absent → `key_suffix + 1`, reset `first_attempt_at`, back to `pending` with revalidation.
   - Listing unavailable → stays `uncertain`, emits `trial_reminder_uncertain`, and nothing is sent.

   This gives exactly one email (criterion 17). Plan, amount and date come from the synced subscription. The address comes from `users`.

7. **Docs check.** Dev confirms the idempotency header, its window and the listing filters from Resend's public docs. If no listing can prove absence, `uncertain` only raises the alert.

### 11. Cost

Each attempt logs `free_check_finished`, with Monid calls and units per source and fit tokens.

## Files and why

| File | Change |
|---|---|
| `discover/migrations/0006_paid_access.sql` (new) | The tables `billing_access`, `free_checks`, `free_check_drafts` and `trial_reminders` |
| `discover/access.py` (new) | Mode, sync, polling filter, eligibility, the checkout state machine, return confirmation, reconcile |
| `discover/billing.py` | `subscriptions`; `create_checkout(body, idempotency_key)` with classified failures; `checkout_body`, `checkout_status`, `select_checkout_product`, `portal_url`; `webhook` returns the customer ID; the verified constants |
| `discover/free_check.py` (new) | Snapshot, digest, attempts and results, collectors, selection, the draft contract |
| `discover/reddit_window.py` (new) | Read-only Reddit backfill |
| `discover/fit_cache.py` | `check_items` |
| `discover/trial_reminder.py` (new) | Reminder delivery |
| `discover/mailer.py` | `send_message(…, idempotency_key)`, `find_sent`, `trial_reminder_message` |
| `discover/reddit_collect.py`, `discover/social_schedule.py`, `discover/worker.py` | Polling filter |
| `discover/feed.py` | `setup(…, reset=True)` |
| `discover/__main__.py` | Routes, gates, jobs, `/feed/drafts` |
| `design-system/src/discover/FeedPost.tsx`, `post-mode.ts`, `design-system/src/ui/Notice.tsx` | Post modes, the notice `h2` |
| `app/src/api.ts`, `feed-access.ts`, `router.ts`, `App.tsx` | Contract and routing |
| `app/src/screens/Feed.tsx`, `FreeCheck.tsx`, `SavedDrafts.tsx`, `free-check-view.ts`, `app.css` | Free-check and frozen screens |
| `app/src/screens/Billing.tsx`, `billing-state.ts`, `billing-trial.css`, `Onboarding.tsx`, `Product.tsx` | Billing and onboarding |
| `docs/specs/openapi.yaml`, `DATA_MODEL.md`, `ARCHITECTURE.md`, `docs/HANDOFF.md` | Contract and state |

## Shared interfaces

### `GET /api/access`

Returns 401 without a session and reports only the session account.

```json
{ "payments": true, "mode": "open|active|restricted", "plan": "starter|pro|null",
  "status": "trialing|active|past_due|canceled|null", "access_until": "ISO|null",
  "trial_eligible": true, "pending_checkout": false, "provider_error": false,
  "ended": {"plan": "starter", "kind": "trial|plan", "date": "ISO"},
  "saved_posts": true, "has_profile": true,
  "free_check": {"attempt": "none|running|failed|done", "checks_used": 0,
                 "rerun": "unavailable|available|used", "drafts_used": 0, "saved_drafts": 0} }
```

### `POST /api/free-check`

Takes an empty body and returns 202 with the `free_check` object. Errors:

- 401 without a session.
- 409 with one of `not_restricted`, `profile_required`, `running`, `rerun_unavailable` or `checks_used`.
- 503 `unavailable`.

### `GET /api/free-check`

Returns 404 when the account has no check. Otherwise:

```json
{ "attempt": {"check_id": 2, "seq": 2, "state": "running|failed|done", "started": "...", "error": "source|scoring|null"},
  "result": {"check_id": 1, "seq": 1, "finished": "...", "window": {"start": "...", "end": "..."},
             "sources": ["Reddit"], "terms": ["..."], "items": ["FeedItem with match, at most 20"],
             "qualifying": 0, "unscored": 0, "outcome": "offer|quiet", "drafts_used": 0} }
```

### Free-check drafts

- `GET /api/free-check/drafts` returns `[{check_id, item, post: {title, url, platform, posted, match}, text, kind: "ai|own", updated}]`.
- `PUT /api/free-check/drafts` takes `{check_id, item, text}` and calls `save_draft(account, check_id, item, text, "own")`. It returns 204, 403 `frozen` unless restricted, or 404 for a check or item that is not the caller's.

### Changed routes

- **`POST /api/discover/reply/draft`** keeps its contract. In restricted mode it returns `{text, check_id, drafts_used, current}`, or:
  - 403 `draft_limit`: `You've used your 3 free AI drafts.`
  - 403 `frozen`: `Your feed is paused. Choose a plan to make changes.`
  - 502 after `release_draft`.
- **`POST /api/discover/decisions`** returns 403 `frozen` in restricted mode.
- **`GET /api/billing`** adds `subscription` (`{status, plan, trial_end, current_period_end, cancel_at_period_end, amount, currency}`), `trial_eligible`, `pending` and `provider_error`.
- **`POST /api/billing/checkout`** returns 200 `{url}`, or 409 `pending`, 409 `active`, 502 (failures never release an ambiguous reservation) or 400.

### New billing routes

- **`POST /api/billing/return`** starts payment-return confirmation for the session account. It returns 204 with no body, 401 without a session, and is ignored for active accounts.
- **`POST /api/billing/portal`** returns `{url}`, or 502 `We couldn't open your subscription settings. Try again in a moment.`
- **`POST /api/billing/webhook`** keeps its checks, then syncs the returned customer ID.

### Tables

SQLite tables are created by their owning modules, and PostgreSQL by migration 0006.

- `billing_access(account PK, status, plan, subscription_id, trial_end, period_end, cancel_at_period_end INT, access_until, had_trial INT, amount INT, currency, synced, ended_kind, ended_at, checkout_state TEXT DEFAULT 'none', checkout_token, checkout_key, checkout_plan, checkout_trial INT, checkout_body, checkout_ambiguous INT DEFAULT 0, checkout_inflight_until, checkout_started, checkout_id, checkout_url, checkout_expires, return_confirming_until)`
- `free_checks(id PK, account, seq INT CHECK (seq IN (1,2)), product, digest, state, error, started, finished, window_start, window_end, sources, terms, items, qualifying INT, unscored INT, outcome, drafts_used INT DEFAULT 0, cost, UNIQUE(account, seq))`
- `free_check_drafts(account, check_id, item, post, text, kind, updated, PRIMARY KEY(account, check_id, item))`
- `trial_reminders(subscription_id, trial_end, account, state, attempts INT DEFAULT 0, first_attempt_at, lease_until, sent_at, email_id, key_suffix INT DEFAULT 0, error, PRIMARY KEY(subscription_id, trial_end))`

## Risks and edge cases

- **Polar sandbox facts are not yet confirmed:** the idempotency window, session lifetime, product switching, trial and trial-off fields, card requirement, checkout status, customer sessions and the one-subscription setting.
  - Without idempotency, `uncertain` waits out the session lifetime while showing the pending notice.
  - Without a per-session trial that requires a card, Dev stops.
- **Resend facts are not yet confirmed:** the idempotency window and the listing. Without a listing, `uncertain` reminders only raise the alert.
- **Shared Monid budget.** Backfills spend it. When it is spent, attempts fail and are not counted.
- **Strict source failure** keeps the "every source" promise honest.
- **Accounts without a profile** go to onboarding.
- **Concurrency.** Uniqueness, draft reservations, checkout tokens and leases, and reminder leases are all enforced in the database.
- **One switch for every process.** Production switch-on is out of scope.

## Verification by criterion

| # | Check |
|---|---|
| 1 | Switch-off suites; `/api/access` reports `open`. |
| 2, 26 | Start works; every new route and checkout return 401 without a session. |
| 3 | One snapshot across all sources, including Reddit competitor channels and G2 per competitor; the 30-day cut; Reddit polling state unchanged; a failing channel fails the attempt. |
| 4 | 20 of 35, in order. |
| 5 | The 4th draft returns 403 with no model call. During a concurrent rerun, completion is charged and saved under the old `check_id` with `current: false`, and a model failure refunds the old check while the new one stays at 0. |
| 6 | No collector runs after the check. |
| 7, 8 | Rename refused; phrase-only and description-only changes allowed; third check refused. |
| 9 | Replacement and counter reset; old drafts listed. |
| 10 | Failures are not counted; a failed rerun keeps the first result after a reload. |
| 11, 12 | Thresholds; Quiet fields; browser copy. |
| 13 | Checkout after a quiet result is a trial. |
| 14, 15 | See the checkout tests below, plus sandbox evidence of an eligible trial that requires a card and an immediate charge for a previously trialed account. |
| 16 | A trialing account is unlimited and polled. |
| 17, 18 | Exactly one email across runs, replicas, a crash after the claim, a lost acknowledgement inside the window, and a lost acknowledgement followed by a 25 h outage for each listing outcome. None after a cancellation. |
| 19 | Billing fields; card states. |
| 20, 21 | The frozen feed is readable; decisions and drafts return 403; rows unchanged. |
| 22 | Excluded from polling while frozen, included again afterwards. |
| 23 | Access until `period_end`. |
| 24 | Revoked subscription freezes the account; no refund route. |
| 25 | A legacy account is restricted. |
| 27 | Cross-account requests return 404 or only the caller's own data. |
| 28 | A forged webhook returns 401; the body is ignored in favor of the Polar read. |

The checkout tests for criteria 14 and 15:

- Trial fields only when eligible.
- Concurrent requests make one create.
- A lost acknowledgement followed by a retry inside the window reuses the key and returns the same session.
- A lost acknowledgement followed by a rejected retry stays `uncertain` until `CHECKOUT_MAX_LIFETIME + 10 min`, and only then allows a new create.
- A stale result with an old token does not overwrite a newer reservation.
- An `open` session is reused after 15 minutes and after confirmation ends.
- Both buttons are disabled and checkout is refused during return confirmation, and no create happens when confirmation expires while the session is still `open`.

Also run Ruff, the Python suites, `node --test` in `app` and `design-system`, the OpenAPI validator and route parity, and browser QA of every ui-spec screen at 1440 px and 360 px in both themes.

## ADRs

- [ADR 0012](../../../adr/0012-paid-access-synced-from-polar.md): paid access comes from a local record synced only from the Polar API.
- [ADR 0013](../../../adr/0013-free-check-separate-backfill.md): the free check is a one-time 30-day backfill stored apart from the polled feed.
