# Specification for #350: Reddit scheduler AmbiguousColumn and pause logging

## Goal
The owner reads the production worker log to spot real faults. Today the Reddit scheduler fails about once a minute on PostgreSQL with `AmbiguousColumn`, so the log fills with the same warning and Reddit collection cannot work even once the provider is available. After this change, the scheduler records provider failures without a database error. While the provider is paused, it stays quiet except when that state changes. A lost or rejected provider key remains visible as a fault.

## Acceptance criteria
- [ ] The query that raises `AmbiguousColumn` on PostgreSQL is identified and qualified so the scheduler step runs without error.
- [ ] A PostgreSQL integration test reproduces the failure before the fix and passes after it.
- [ ] While the provider is paused, the scheduler logs at most one informational line per state change instead of a warning every minute.
- [ ] After release, the production worker log shows no `AmbiguousColumn` warnings for one hour.
- [ ] On PostgreSQL, the first and repeated provider failures are both saved, with the latest reason and a failure count that increases.
- [ ] The new PostgreSQL test runs in the pull request's PostgreSQL integration check and is not skipped there.
- [ ] With a daily spending limit of 0, repeated scheduler steps, several products and a restart send no provider request, raise no budget alarm and produce exactly one informational pause line with that reason.
- [ ] When the daily spending limit cannot fit the next request, the scheduler sends no further request that UTC day, logs one informational pause line, and resumes on the next UTC day with one informational line.
- [ ] When the provider answers that the wallet is empty, the scheduler logs one informational pause line. After that it sends at most one check request per hour across all products and restarts, and unsuccessful checks add no log line while the reason is unchanged.
- [ ] When an hourly check succeeds after an empty wallet, the scheduler logs one informational resume line and collects again without manual changes to the database.
- [ ] When the key is missing or cannot be read, no provider request is sent. The scheduler logs one warning when this state begins, not an informational pause, and does not repeat it every cycle or after a restart.
- [ ] When the provider rejects the key, the scheduler logs one warning when this state begins and sends at most one check request per hour.
- [ ] While the key is missing or rejected, the existing key alarm event is emitted at least once and at most once per UTC day.
- [ ] A change from one pause or key-fault reason to another logs one new line, and recovery from any of them logs one informational resume line.
- [ ] Timeouts, connection errors, rate limiting and unreadable answers are still reported as warnings and are not treated as a pause.
- [ ] Pausing and resuming keep all previously collected posts, and other collection sources continue as before.

## Out of scope
- Enabling or configuring a Reddit data provider.
- Discover search redesign.
- Funding the provider wallet, or changing the production spending limit, key or other deployment settings.
- A new pause switch.
- Quieting logs for the other paid social sources.
- Changing alarm definitions or notification routing.
- Changing how often a healthy provider is read or what it costs.

## Constraints
- **What "paused" means:** the daily spending limit is 0, the limit cannot fit the next request, or the provider reports an empty wallet. A missing, unreadable or rejected key is a fault: it is made quiet after the first warning, but never reported as a deliberate pause.
- **Scope of one state:** pause and fault state belongs to the provider as a whole, not to each product. It survives restarts.
- **Quiet means no per-cycle noise:** while the reason is unchanged, there are no repeated request, channel, product-cycle, key-lookup or scheduler-step messages. The alarm events allowed above and the existing once-a-day budget event do not count as scheduler lines. A spending limit of 0 raises no event.
- **Past failures:** the empty-wallet state could not have been saved in production before this fix, because saving it is what fails. The first run after release may therefore send one request to learn it. With an empty wallet the request is not charged.
- **Current behavior differs from the Issue text:** from reading the code, a zero limit or a missing key fails before any request, but an empty wallet fails only after a request reaches the provider. In that case production is probably sending an uncharged request about once a minute today. This has not been confirmed, because the production settings cannot be read.
- **Automatic resume:** after a wallet top-up or a restored key, collection may resume within one hour without further action. Approving this specification accepts that.
- **Testing:** use a stand-in provider and a controlled clock. No test or manual check sends a real provider request or spends money.
- **Compatibility:** local SQLite runs behave the same as PostgreSQL. No database migration. Existing tests stay unchanged.
- **Security:** keys and authorization headers never appear in logs.
- **Parallel work:** keep changes to what this Issue needs, because other Issues are in progress at the same time.
- **Delivery:** the pull request uses `Refs #350`. The Issue stays open until a release and a one-hour production log check.

Track: standard
UI class: none
