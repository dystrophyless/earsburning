# Discover data model

This describes the managed PostgreSQL schema in [discover/migrations](../../discover/migrations). The local SQLite stores implement the development behavior. Production deploys use the PostgreSQL migrations and can set `EB_MANAGED_SCHEMA=1` to disable legacy runtime table creation.

| Migration | Table | Keys and content |
| --- | --- | --- |
| 0001 | `users` | Email primary key, unique internal account ID, password salt and hash, creation time. |
| 0001 | `sessions` | Token primary key, email and expiry. |
| 0001 | `login_failures` | Email and failure time for throttling. |
| 0001 | `email_codes` | Email primary key, code hash, expiry, attempts and last send time. |
| 0001 | `feeds` | Primary key `(account, product)`. Stores terms, cached items, collection state and check/success times. |
| 0001 | `setups` | Account primary key, points to the current product by name. |
| 0001 | `decisions` | Sequence primary key. Account, product, item, decision, saved time and optional reason. Index on `(account, product, item, seq)`. |
| 0001 | `product_facts` | Sequence primary key. Product key, fact kind, name, value, source and timestamps. Index on `(product, kind, name, seq)`. |
| 0001 | `profiles` | Account primary key. Product, URL, description, fact snapshot version and confirmation time. |
| 0001 | `post_scores` | Primary key `(account, product, id, basis, provider)`. Stores request/fit scores, matched terms and scoring time. |
| 0002 | `social_budget` | Primary key `(platform, day)`. Tracks usage and whether an alert was issued. |
| 0002 | `social_phrases` | Primary key `(platform, phrase)`. Shared scheduling timestamps and cached items. |
| 0002 | `source_status` | Source primary key, latest check/success times and error. |
| 0003 | `fit_matches` | Primary key `(account, product, post, post_digest, facts_digest, model, evaluator)`. Stores the summary for one input and evaluator version. |
| 0004 | `brand_competitors` | Account primary key and founder-edited competitor list. |
| 0006 | `billing_access` | Account primary key. One row per account, written only by the access sync from the Polar API: status, plan, subscription ID, trial and period ends, cancel-at-period-end, `access_until`, `had_trial`, amount and currency, last sync, and the ended plan or trial. It also holds the checkout reservation (see below). |
| 0006 | `free_checks` | Serial `id` primary key, unique `(account, seq)` with `seq` 1 or 2. Product, input digest, `state`, error, window, `sources` (completed sources on a successful row), terms, the stored top 20 items, `qualifying`, `unscored`, `outcome` (`offer` or `quiet`), `drafts_used` (0 to 3) and cost. |
| 0006 | `free_check_drafts` | Primary key `(account, check_id, item)`. Snapshot of the post, draft text, kind (`ai` or `own`) and update time. |
| 0006 | `trial_reminders` | Primary key `(subscription_id, trial_end)`. Account, state, attempts, first attempt, lease, send time, Resend email ID, `key_suffix` and error. |
| 0007 | `billing_access` | Adds the nullable `checkout_lost_at`, the end of the last ambiguous checkout create attempt. PostgreSQL uses migration 0007; SQLite adds the column at start-up. |
| 0008 | `signup_slots` | Serial `id` primary key and index on `(client, at)`. One slot per counted client key for a successful signup. The client key is an IPv4 address, an IPv6 `/64` prefix or the shared `unknown` key. Admission prunes slots outside the rolling hour. |
| 0008 | `signup_sessions` | `token_hash` primary key (the `sessions.token` of a signup session), `account` and `created`. Written in the signup transaction. Kept apart from `sessions` so the previous release's three-value session insert still works after a rollback. Cleanup accepts only proofs for sessions listed here. |
| 0009 | `free_checks` | Adds the nullable `failed_sources` column, a JSON list of source labels that failed (`NULL` reads as empty). PostgreSQL uses migration 0009; SQLite adds the column at start-up. |
| 0010 | `signup_enrollments` | `enrollment_id` primary key and unique `cookie_hash` (SHA-256 of the opaque `eb_signup` browser proof). Stores normalized email, `kind` (`new` or `existing`), `stage` (`code`, `password`, `consumed`, `revoked`), salted code hash bound to enrollment and email, 10-minute code expiry, attempt count, resend time, 15-minute post-verification password window (`verified_at`, `password_expires`), validated referral and UTM attribution, and pruning expiry (`expires_at`). |
| 0010 | `signup_start_slots` | Serial `id` primary key and index on `(client, at)`. Rolling-hour admission ledger for email-first signup starts per trusted client key (5/hour), separate from #302's `signup_slots` completion limit. |
| 0010 | `signup_email_sends` | Serial `id` primary key and index on `(email, at)`. Shared email send ledger across connections, initial starts, repeat starts, resends, private sign-in guidance and legacy verification sends (60-second wait, 5/rolling hour). |
| Migration runner | `discover_schema_migrations` | Version primary key. Tracks successfully applied numbered migrations. |

Account scope is enforced in the application. These migrations declare primary keys, uniqueness and enum checks. Their account and email relationships are logical and have no foreign key or row-level security clauses. Shared source scheduling and budgets use platform or source keys. Structured values such as cached items and match summaries are serialized into text columns.

Transactions that create account-owned rows hold the user row before writing, immediately after any database write lock they take. The hold applies in the database that contains `users`. Deployments serving users must keep users and their data in one database. Classify each new account-owned table in [discover/account_guard.py](../../discover/account_guard.py). The live-check cleanup tool refuses split layouts and databases with unclassified tables. Login-throttling rows are exempt from the account hold because they can be written for any email address.

The decision write checks that the item belongs to the current account/product feed. It appends a row when the decision or reason changes. An identical retry returns the existing timestamp. The feed reads the row with the greatest sequence for each item. The decision values are `pass`, `watch`, `ready` and `replied`. Only `pass` accepts a reason.

Confirmed profile facts use a versioned product key derived from account and profile version. The profile row selects the active snapshot. Fit summaries include both the post and facts digests so changed inputs do not reuse an old evaluation.

## Paid access (#298)

Design: [ADR 0014](../adr/0014-paid-access-synced-from-polar.md) and [ADR 0013](../adr/0013-free-check-separate-backfill.md). The SQLite stores create these tables in their owning modules, and PostgreSQL uses migration 0006. Accounts created before the payment switch have no `billing_access` row and are restricted.

**Access record.** Only `access.sync` writes the status columns, from the Polar subscription list. A webhook supplies only the customer reference. `access_until` is `trial_end` for `trialing`, and `current_period_end` for `active`, `past_due` and cancelled-at-period-end. It is NULL for revoked or ended subscriptions. `had_trial` is set once a subscription has had a trial.

**Checkout reservation.** The same row holds at most one live Polar session per account. Every write is conditioned on `checkout_token`, so a result carrying an old token changes nothing.

| `checkout_state` | Meaning |
| --- | --- |
| `none` | No session may be live. |
| `creating` | One create request is in flight, under the `checkout_inflight_until` lease. |
| `open` | Polar returned a session (`checkout_id`, `checkout_url`, `checkout_expires`). |
| `uncertain` | A session may exist and its ID is unknown. |
| `completed` | Polar reported the session `succeeded` or `confirmed`. The state returns to `none` once sync sees access. |

- `checkout_key` is `checkout/<account>/<checkout_token>` and `checkout_body` is the create body. Both stay unchanged for retries of one token.
- `checkout_ambiguous` becomes 1 once any create for the token had an ambiguous outcome (timeout, network error or 5xx). Then a definite 4xx on a retry leaves the state `uncertain`, because it does not prove that no session exists. Without an ID, the server walks the organisation's Polar checkout sessions newest first and keeps those whose own `external_customer_id` equals the account, on the next checkout request and in the background reconcile ([ADR 0017](../adr/0017-recover-lost-polar-checkouts-by-listing.md)). A matching paid session marks the reservation `completed`, exactly one matching open session is adopted, and confirmed absence releases it after a 2-minute grace counted from `checkout_lost_at`. A failed or ambiguous listing leaves a 3-second lookup pause in `checkout_inflight_until` and keeps the state `uncertain`. If no listing settles it, absence is proven only after `CHECKOUT_MAX_LIFETIME` plus 10 minutes.
- A stale `creating` (lease expired, no outcome) becomes `uncertain` with `checkout_ambiguous` 1.
- `return_confirming_until` is set for 15 minutes by `POST /api/billing/return` and cleared when sync sees access. It only restricts actions and is separate from the session lifetime.

**Free check.** `seq` 1 is the first check and `seq` 2 the single allowed rerun. `state` is that row's latest attempt. A failed attempt reuses its row and is not counted. The current result is the highest-`seq` row in `done`. A `running` row older than 20 minutes counts as failed. On a successful row, `sources` holds the completed source labels. `failed_sources` is a nullable JSON list of source labels that failed, and `NULL` reads as empty. A successful rerun makes `seq` 2 the result with `drafts_used` 0, while earlier drafts stay listed under their own `check_id`. The `digest` hashes the description and the sorted, case-folded terms, so a rename alone does not unlock a rerun. Draft allowance changes only through guarded updates (`drafts_used < 3` to reserve, `> 0` to release).

**Trial reminders.** States: `pending`, `sending` (leased for 10 minutes), `sent`, `skipped` (subscription changed or cancelled), `uncertain` (an ambiguous send could not be reconciled) and `expired` (`trial_end` passed). Blind retries use the same Resend idempotency key only until 23 hours after `first_attempt_at`, inside Resend's 24-hour idempotency window. After that, `uncertain` rows are checked against Resend's email listing. A confirmed absence increments `key_suffix` and starts a new window. An unavailable listing keeps the row `uncertain` and raises the alert.

## Migration and verification

Run managed migrations before serving traffic that depends on new tables. [The migration runner](../../discover/migrate.py) applies numbered migrations under the database write lock and records applied versions. Apply migration 0006 before turning on the payment switch, migration 0009 before deploying partial free checks, and migration 0010 before enabling email-first signup. [PostgreSQL tests](../../discover/test_postgres.py) and [migration coverage](../../discover/test_fit_cache_migration.py) use an isolated `EB_TEST_DATABASE_URL`. A staging backup/restore drill and deployment verification establish operational behavior separately from local unit tests.
