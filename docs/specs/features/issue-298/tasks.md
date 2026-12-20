# Tasks for #298

Criteria are the 1-based checkboxes in `spec.md`. Screen IDs come from the approved `ui-spec.md`. Interfaces, state machines and tables are as written in `plan.md`.

**Parallel waves** (at most three at once):

| Wave | Tasks |
|---|---|
| 1 | `access-core`, `free-check-engine`, `ds-post-modes` |
| 2 | `polling-gate`, `trial-reminder`, `app-access-routing` |
| 3 | `server-routes`, `app-free-check`, `app-billing-trial` |
| 4 | `contract-docs` |

**Rules for every task:**

- Never modify existing tests. New tests go only in the files listed on the card.
- With `EB_PAYMENTS` unset, behavior equals today's.
- Polar and Resend errors use fixed messages and never expose tokens or provider bodies.
- Repository text names roles only.

### access-core
- **Goal:** Build the access record synced only from Polar (ADR 0014), the checkout state machine and the payment-return confirmation from plan.md §9.
- **Migration:** `discover/migrations/0006_paid_access.sql` creates the four tables exactly as plan.md lists them.
- **`discover/access.py`:**
  - `payments_on(environ)`.
  - `Access(path, billing, environ, clock)` creates `billing_access` on SQLite and provides:
    - `state(account)`;
    - `sync(account, force=False) -> bool`, which is True when access became active, clears `return_confirming_until` and `completed` once access is seen, and emits the duplicate alert;
    - `allows(account)`;
    - `polling_accounts() -> set | None`;
    - `trial_eligible(account)`, which raises `BillingError` when Polar fails;
    - `mark_return(account)`, which sets `return_confirming_until = now + 15 min` unless the account is active;
    - `pending(account)`, which is true while confirming, in `creating`, in `completed`, or in `uncertain` past the retry window;
    - `reconcile()`.
  - `begin_checkout(account, plan) -> CheckoutDecision` returns exactly one of:
    - `Create(token, body, key, trial)`: the atomic claim from `none`, refused while confirming. If eligibility fails, it returns to `none` without calling Polar.
    - `Retry(token, body, key)`: `uncertain`, inside `POLAR_IDEMPOTENCY_WINDOW − 5 min`, after atomically taking the in-flight lease for that token.
    - `Reuse(url)`: `open`, and Polar reports `open`, after `billing.select_checkout_product`. This applies whatever the reservation's age or confirmation state.
    - `Pending`: while confirming, `creating`, `completed`, `uncertain` outside the retry window but before `CHECKOUT_MAX_LIFETIME + 10 min`, a busy lease, or an unreadable status.
    - `Active`.
  - `begin_checkout` also handles these transitions:
    - `open` + `expired`/`failed` → `none` → a new claim.
    - `open` + `succeeded`/`confirmed` → `completed`.
    - `uncertain` past `checkout_started + CHECKOUT_MAX_LIFETIME + 10 min` → `none` → a new claim.
    - Stale `creating` → `uncertain` with `checkout_ambiguous=1`.
  - `finish_checkout(account, token, outcome) -> bool` writes only `WHERE account=? AND checkout_token=?` and returns False when the token is stale. The outcomes:
    - `Created(id, url, expires)` → `open`.
    - `Definite` → `none` if `checkout_ambiguous=0`, otherwise stays `uncertain`.
    - `Ambiguous` → `uncertain` and sets `checkout_ambiguous=1`.
- **`discover/billing.py`:**
  - `subscriptions(account)`.
  - `create_checkout(body, idempotency_key)` returns `Created` or raises `CheckoutDefinite` or `CheckoutAmbiguous`. Timeouts, network errors and 5xx responses are ambiguous.
  - `checkout_body(plan, account, email, return_url, trial)` lists both plans with the selected plan. It adds a 7-day trial only if `trial` is true; otherwise it sends no trial or an explicit trial-off.
  - `checkout_status(id)`, `select_checkout_product(id, plan)`, `portal_url(account)`.
  - `webhook(headers, raw) -> (status, customer_external_id | None)`.
  - The constants `POLAR_IDEMPOTENCY_WINDOW` and `CHECKOUT_MAX_LIFETIME` are measured in the sandbox and documented. Dev stops if a per-session 7-day trial that requires a card is impossible.
- **Files:** `discover/migrations/0006_paid_access.sql`, `discover/access.py`, `discover/billing.py`, `discover/test_access_state.py`, `discover/test_billing_trial.py`, `discover/test_checkout_reservation.py`
- **Depends:** none
- **Criteria:** 14, 15, 16, 23, 24, 25, 28
- **Tests:**
  - **Access record:**
    - Mode and `access_until` for every subscription state.
    - An account with no row is restricted.
    - The outage extension never grants access.
    - Eligibility is false after any old trial.
    - A Polar failure keeps `none` with no create.
    - Trial fields are present only when eligible.
    - A forged webhook returns 401, and a valid one yields only the customer ID.
  - **Checkout reservation:**
    - Two concurrent requests produce one `Create`.
    - A definite first failure returns to `none`.
    - Ambiguous, then a `Retry` inside the window that the fake replays: `Retry` carries the same token and key and ends `open` with the same session.
    - **Lost acknowledgement, then a rejected retry:** ambiguous, then `Retry` raises `CheckoutDefinite`. The state stays `uncertain`. `begin_checkout` returns `Pending` until `CHECKOUT_MAX_LIFETIME + 10 min`, then `Create` with a new token.
    - **Stale result:** reservation A goes `uncertain`, ages past the lifetime and is replaced by reservation B. A's late `finish_checkout(token_A, Created(...))` returns False and B's row is unchanged.
    - Two concurrent `Retry` attempts: only one takes the lease, and the other gets `Pending`.
    - An `open` session older than 15 minutes, with Polar reporting `open`, returns `Reuse` and never `Create`.
    - `expired` leads to a new `Create`. `succeeded` leads to `Pending` until access.
  - **Return confirmation:**
    - While confirming, `begin_checkout` returns `Pending` and `pending()` is true.
    - When confirmation expires while Polar still reports the session `open`, the next request returns `Reuse`, and the fake Polar records no create.
    - Access clears confirmation.

### free-check-engine
- **Goal:** Build the one-time 30-day free check (ADR 0013), with one snapshot, separate attempts and results, and the account-scoped draft contract from plan.md §7.
- **`discover/free_check.py`** creates `free_checks` and `free_check_drafts` on SQLite with the migration's columns, and provides:
  - `snapshot(store, profile)` and `digest(snapshot)`, which exclude the product name.
  - `FreeChecks(path, collectors, fit_check, clock, runner, limit=2)` with:
    - `start(account, store, profile)`, raising `FreeCheckRefused` with code `running`, `rerun_unavailable`, `checks_used` or `profile_required`;
    - `run(check_id)`, which retries a source once, applies the 30-day cut, the 60-candidate cap, `check_items(attempts=3)` and the at-least-half rule, keeps the top 20, sets the outcome, and logs cost and `free_check_finished`;
    - `view(account)`, which returns the `attempt` and `result` body, where a stale run reads as failed;
    - `summary(account, digest)`.
  - The draft contract, verbatim from plan.md §7:
    - `reserve_draft(account, item) -> DraftReservation(check_id, drafts_used)`;
    - `release_draft(account, check_id)`;
    - `save_draft(account, check_id, item, text, kind)`;
    - `draft_count(account, check_id) -> (drafts_used, current)`;
    - `drafts(account)`.
  - `default_collectors(path, source_names)` as in plan.md §4.
- **`discover/reddit_window.py`:** `read_window(transport, channels, since, now)`. It is read-only, uses `reddit_collect._walk` with the guard off, raises `WindowFailed` on a `first` or `partial` walk, and opens no database.
- **`discover/fit_cache.py`:** `FitCheck.check_items(store, product, items, attempts)`.
- **Files:** `discover/free_check.py`, `discover/reddit_window.py`, `discover/fit_cache.py`, `discover/test_free_check_run.py`, `discover/test_free_check_rules.py`, `discover/test_free_check_drafts.py`, `discover/test_reddit_window.py`
- **Depends:** none
- **Criteria:** 3, 4, 5, 7, 8, 9, 10, 11, 12, 27
- **Tests:**
  - Every collector receives the same `terms`, including the Reddit competitor channel and G2 per competitor. The 30-day cut applies.
  - The `collected_*` tables are unchanged on a populated store, and a failing channel raises.
  - 20 of 35 are kept, and the outcome thresholds hold.
  - Source and scoring failures are not counted.
  - A rename is refused. Phrase-only and description-only changes are allowed. A third check is refused.
  - A failed rerun keeps the first result, also from a fresh instance. A successful rerun resets the counter and keeps old drafts.
  - Draft contract:
    - 4 concurrent reservations yield 3 successes.
    - Reserve, then a rerun finishes, then save and count with the old `check_id`: the draft is under the old check, `current: false`, and the new check has `drafts_used = 0`.
    - Reserve, then a rerun finishes, then release with the old `check_id`: the old count drops and the new count stays 0.
    - Account B calling with account A's check raises `KeyError`.

### ds-post-modes
- **Goal:** Add the design-system support for the approved `free-check-result` and `feed-frozen` card behavior.
- **`post-mode.ts`:**
  - `actionsFor(mode)`: `full` keeps today's actions; `restricted` has no Skip, Replied, Restore or Undo; `readonly` has a read-only editor with Cancel and Copy & open only.
  - `copyConfirmation(mode, platform)`: outside `full`, it is `Copied. Paste your reply on {platform}.` with no Replied.
- **`FeedPost`:** the props `mode`, `aiBlocked` and `notice`, linked with `aria-describedby`. The read-only editor label is `Your reply (read only)`.
- **`Notice`:** `heading?: "h2"`, focusable with `tabIndex={-1}`.
- **Files:** `design-system/src/discover/post-mode.ts`, `design-system/src/discover/FeedPost.tsx`, `design-system/src/ui/Notice.tsx`, `design-system/tests/post-mode.test.mjs`
- **Depends:** none
- **Criteria:** 5, 21
- **Tests:** `actionsFor` and `copyConfirmation` for all three modes.

### polling-gate
- **Goal:** Stop every collector for excluded accounts, both phrases and competitor channels, and keep frozen accounts' posts on save.
- **Changes:**
  - `Scheduler._profiles` skips excluded accounts. `collect()` and `_walk` stay unchanged.
  - `saved_phrases` and `saved_competitors` filter through `access.py`.
  - `worker.collect()` returns early for excluded accounts.
  - `Store.setup(product, phrases, reset=True)`.
- **Files:** `discover/reddit_collect.py`, `discover/social_schedule.py`, `discover/worker.py`, `discover/feed.py`, `discover/test_polling_gate.py`
- **Depends:** access-core
- **Criteria:** 1, 6, 22
- **Tests:**
  - Switch off: everyone is collected.
  - A restricted account is excluded from phrases, competitors (Reddit and G2), the Reddit profile and worker jobs.
  - An account that becomes active is included again with its product kept.
  - `reset=False` keeps items and decisions.

### trial-reminder
- **Goal:** Send the approved `trial-reminder-email` exactly once per subscription and trial end, as in plan.md §10.
- **`discover/mailer.py`:**
  - `send_message(email, subject, text, html, idempotency_key=None) -> email_id`, with the same key on every retry, raising `MailDefinite` or `MailAmbiguous`.
  - `find_sent(email, subject, since) -> email_id | None`, raising `MailLookupUnavailable`.
  - `FakeMailer` simulates acceptance, lost acknowledgements, key dedupe within a window, and the listing.
  - `trial_reminder_message(...)` with escaped HTML.
  - Dev confirms the Resend header, window and listing filters from public docs.
- **`discover/trial_reminder.py`:** creates `trial_reminders` on SQLite. `send_due(access, auth_path, mailer, app_url, clock)` performs:
  1. create;
  2. lease claim;
  3. revalidate;
  4. set `first_attempt_at` once;
  5. send with key `.../<key_suffix>` only inside `first_attempt_at + 23 h`;
  6. apply the outcomes;
  7. reconcile `uncertain` through `find_sent`.
- **Files:** `discover/mailer.py`, `discover/trial_reminder.py`, `discover/test_trial_reminder.py`, `discover/test_trial_reminder_recovery.py`
- **Depends:** access-core
- **Criteria:** 17, 18
- **Tests:**
  - One email at T−48h with the plan, amount and date. Two runs and two instances still send one.
  - No email after a cancellation, including a cancellation between claim and send.
  - A crash after the claim is resent once after the lease.
  - A lost acknowledgement inside the window: the same-key retry records one email.
  - A lost acknowledgement plus a 25 h outage, with no blind send:
    - listing finds the email → `sent`, one email;
    - listing unavailable → `uncertain`, alert, no email;
    - listing confirms absence → one email with the new suffix.
  - A definite failure is retried.
  - HTML is escaped.

### app-access-routing
- **Goal:** Add the app contract and the approved **/feed routing**.
- **`api.ts`:**
  - Types: `Access`, `FreeCheckView` (`attempt` and `result`), `SavedDraft`, the reply-draft response with `check_id`, `drafts_used` and `current`, and the new billing fields.
  - Calls: `access()`, `startFreeCheck()`, `freeCheck()`, `savedDrafts()`, `saveDraft(checkId, item, text)`, `billingReturned()` (`POST /api/billing/return`), `billingPortal()`.
  - `ApiError.code`.
- **`feed-access.ts`:** `feedView` and `links`.
- **Router:** `/feed/drafts`.
- **Files:** `app/src/api.ts`, `app/src/feed-access.ts`, `app/src/router.ts`, `app/src/App.tsx`, `app/tests/feed-access.test.mjs`
- **Depends:** none in code, but it runs in wave 2.
- **Criteria:** 20, 25
- **Tests:** every routing row and override, the fallback, and the link conditions.

### server-routes
- **Goal:** Wire the plan's routes, gates and jobs, using only the module contracts above.
- **Routes:**
  - `GET /api/access`.
  - `POST` and `GET /api/free-check`.
  - `GET` and `PUT /api/free-check/drafts`, where PUT calls `save_draft(account, check_id, item, text, "own")`.
  - `POST /api/billing/return` → `access.mark_return(account)` → 204.
  - `POST /api/billing/portal`.
  - All return 401 without a session and use only the session account.
- **Gates:**
  - Decisions return 403 `frozen`.
  - Reply draft in restricted mode: `reserve_draft(account, item)`, then the model, then `save_draft(account, r.check_id, …)` and `draft_count(account, r.check_id)`, or `release_draft(account, r.check_id)` and 502 on `ModelError`. `draft_limit` and `KeyError` map to 403.
  - Restricted saves use `reset=False` and start no collection.
- **Polling:** `refresh_all` filters accounts. A newly active account is enqueued once. The poll loop runs `reconcile` and `send_due`.
- **Billing:**
  - `GET /api/billing` syncs.
  - Checkout acts on `begin_checkout`:
    - `Create(token, body, key, …)` or `Retry(token, body, key)`: call `billing.create_checkout(body, key)`, then `finish_checkout(account, token, outcome)`. If that returns False (stale token), respond 409 `pending` and never return the URL. Otherwise respond with the URL, or 502 for any failure.
    - `Reuse` returns the URL.
    - `Pending` and `Active` return 409.
  - The webhook syncs.
- **Other:** `/feed/drafts` goes in `ROUTES`. If the fit check is off, the free check returns 503.
- **Files:** `discover/__main__.py`, `discover/test_paid_access_http.py`, `discover/test_free_check_http.py`, `discover/test_billing_gate_http.py`, `discover/test_web.py` (only add `/feed/drafts` to the expected `ROUTES` set, as #238 did for the billing routes)
- **Depends:** access-core, free-check-engine, polling-gate, trial-reminder
- **Criteria:** 1, 2, 5, 6, 13, 16, 19, 20, 21, 24, 25, 26, 27, 28
- **Tests:**
  - **Switch and access:**
    - Switch off: today's behavior.
    - A legacy account can start a check.
    - Every new route returns 401 without a session.
  - **Drafts:**
    - The 4th draft returns 403 with no model call.
    - A concurrent rerun during completion returns the old `check_id` with `current: false`. A model failure refunds the old check and leaves the new one at 0.
    - Frozen decisions and drafts return 403 with rows unchanged.
    - A restricted save keeps posts and starts no collection.
  - **Checkout:**
    - After a quiet result, it is a trial.
    - Two concurrent checkouts make one create.
    - An ambiguous create returns 502, and the next request reuses the key and returns the same URL.
    - An ambiguous create followed by a rejected retry returns 502, then 409 `pending` until the lifetime has passed.
    - A stale-token result returns 409 and does not overwrite.
    - After `POST /api/billing/return`, checkout returns 409 `pending` and Polar is not called.
    - When confirmation expires while the session is still open, checkout returns the same URL with no create.
  - **Access and isolation:**
    - A trialing account is unlimited and refreshed.
    - Billing shows the trial end.
    - A revoked subscription freezes the account, and no refund route exists.
    - Cross-account requests return 404 or only the caller's own data.
    - A forged webhook returns 401. A webhook body is ignored in favor of the Polar read.

### app-free-check
- **Goal:** Build these approved screens with exact copy, states, keyboard behavior and the 360 px layout: `free-check-start` (except the onboarding label), `free-check-result` (Offer and Quiet), `free-check-rerun` (except the Product line), `saved-drafts`, `feed-frozen` and the /feed routing switch.
- **`Feed.tsx`:**
  - Routes by `feedView`.
  - The frozen view uses `mode="readonly"`, the `h2` banner and `Not checking for new posts.`, and does not poll.
  - The copy announcement uses the new text.
  - A 403 rolls back and shows a toast.
- **`FreeCheck.tsx`:**
  - Start, running (polls every 4 s) and failed states.
  - The result comes from `result`. A failed rerun keeps the first result and counter, with the error notice.
  - A response with `current: false` updates only the saved-drafts count.
  - Counter; `mode="restricted"` with `aiBlocked` and `notice`; Offer and Quiet with the eligibility forms; the unscored line; the empty state.
  - The rerun dialog and bottom sheet sit above the navigation and the safe area, with the navigation inert.
  - Focus moves to the outcome `h2`.
  - The user's own text is saved through `saveDraft(checkId, …)`, debounced by 600 ms.
- **`SavedDrafts.tsx`:** the list, its states and copy.
- **Files:** `app/src/screens/Feed.tsx`, `app/src/screens/FreeCheck.tsx`, `app/src/screens/SavedDrafts.tsx`, `app/src/free-check-view.ts`, `app/src/app.css`, `app/tests/free-check-view.test.mjs`
- **Depends:** ds-post-modes, app-access-routing
- **Criteria:** 2, 4, 5, 9, 10, 11, 12, 20, 21
- **Tests:** `free-check-view.ts` covers:
  - Offer and Quiet copy for both eligibility forms;
  - the rerun line only while available;
  - the counter and the 3-of-3 reason;
  - the unscored line;
  - rerun state from `attempt` and `result`, including a failed rerun;
  - `current: false`;
  - the frozen banner rows.

  `npm run build` passes.

### app-billing-trial
- **Goal:** Build the approved `billing-trial` screen, the onboarding label `Save and continue to free check`, and the Product status line.
- **`/billing/plans`:**
  - Trial lines and `Start free trial` with its full `aria-label`, or the ineligible note.
  - While `pending_checkout` is true, which includes the 15-minute payment-return confirmation, both plan buttons are disabled. The reason is `We're confirming your subscription. This may take a moment.`, and the page re-checks every 3 s for up to 60 s.
  - When pending ends without access, the buttons are enabled again, and choosing a plan returns the same live session if one is open.
  - The buttons fit at 360 px.
- **`/billing`:**
  - On `?paid=1`, call `api.billingReturned()` first, then show the pending notice.
  - Show success only once access is reported. After 60 s, show the still-confirming notice with `Check again`.
  - A Polar outage keeps a known plan.
  - Card states and `Manage subscription` as in the ui-spec.
- **Styling:** dark theme uses the light primary key. Styles go in `billing-trial.css`.
- **Files:** `app/src/screens/Billing.tsx`, `app/src/billing-state.ts`, `app/src/billing-trial.css`, `app/src/screens/Onboarding.tsx`, `app/src/screens/Product.tsx`, `app/tests/billing-state.test.mjs`
- **Depends:** app-access-routing
- **Criteria:** 13, 14, 15, 19, 23
- **Tests:** `billing-state.ts` covers:
  - card states, eligibility copy and labels;
  - both plan buttons disabled whenever `pending_checkout` is true, including right after a return;
  - pending, then confirmed, then the 60 s timeout;
  - buttons enabled again once `pending_checkout` turns false;
  - a checkout 502 leaving the buttons enabled;
  - a known plan kept on a Polar error.

  `npm run build` passes.

### contract-docs
- **Goal:** Document the contract and state:
  - **`openapi.yaml`:** all routes, fields and codes, including `POST /api/billing/return`, `attempt`/`result`, `check_id` and `current`.
  - **`DATA_MODEL.md`:** the four tables, the checkout states with `checkout_ambiguous`, tokens and return confirmation, and the reminder states.
  - **`ARCHITECTURE.md`:** the access gate, free check, Reddit window, checkout state machine and reminder delivery, citing ADRs 0014 and 0013.
  - **`HANDOFF.md`, V1 app row:**
    - the switch;
    - the Polar sandbox setup and its measured constants;
    - the `trial_reminder_uncertain` and `billing_duplicate_subscription` alerts for the Product & Growth Lead;
    - the refund runbook.
- **Files:** `docs/specs/openapi.yaml`, `docs/specs/DATA_MODEL.md`, `docs/specs/ARCHITECTURE.md`, `docs/HANDOFF.md`
- **Depends:** server-routes
- **Criteria:** 1, 26
- **Tests:** none new. The OpenAPI validator and route parity check pass.
