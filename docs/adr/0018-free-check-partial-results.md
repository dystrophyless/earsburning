# ADR 0018. A free check keeps completed sources and channels after bounded page retries

Status: Proposed. Issue #330. Supersedes the failure handling of ADR 0013.

## Context
ADR 0013 made any Reddit channel failure fail the attempt, and the check retried a whole collector once before failing the whole check. On 20 December 2026 (#314), four real free checks on main failed with `error=source`. Monid runs sometimes end with a status other than COMPLETED. One bad page out of about 60 for r/SaaS over 30 days, or one unavailable free source such as Lemmy, lost the check. $0.0168 of Monid spend was wasted, about $0.0003 per page, and the founder saw nothing.

## Decision
- Retry a failed Monid run (one Reddit page or one social search term) up to 2 more times, waiting 2 s and then 5 s. Do not retry `budget` or `key` failures, and start no retry within 3 minutes of the stale timeout. Each try goes through the shared daily budget and the per-attempt cost log.
- In the free-check window reader, a Reddit channel that still fails is recorded and skipped, and the completed channels are kept. Reddit fails only when every channel fails. The reader without this opt-in stays strict.
- Monid sources get no whole-collector retry. Free sources keep one more try.
- A source that still fails is recorded and the check continues. The attempt fails with `source` only when no source completes, and with `scoring` when scoring cannot run.
- A successful row stores only the completed sources in `sources`, and the failed ones in a new `failed_sources` column (migration 0008). The API returns `failed_sources`. `free_check_finished` carries `failed_sources` and `failed_channels`.
- A partial result counts as a normal successful check.
- All other decisions of ADR 0013 stay unchanged: the snapshot, no polling-state writes, `free_checks`/`free_check_drafts`, the drafts bound to the check, and the rule that a failed attempt does not count.

## Alternatives
- **Keep the strict rule and only retry the whole collector more often.** Each retry buys the completed pages again, and one persistent page still loses the check.
- **Retry inside `MonidClient.run`.** Failed tries would escape the shared budget settlement.
- **Fail Reddit as a whole on any channel failure.** One bad search drops r/SaaS and r/startups.
- **Store failed sources inside the cost JSON.** This mixes billing data with result data and needs no migration, but the API would read it from the cost log.

## Consequences
A founder gets a result in most transient outages, with fewer posts when sources are missing, and the Sources line says what was searched. A partial check uses up the free check just like a full one. A check can spend up to three times the cost of a failing page. Migration 0008 must be applied before deploy. Mark ADR 0013 `Superseded by 0018`.
