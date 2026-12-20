# Free check resilience to page and source failures (#330)

Owner approved this specification on 2026-12-20.

## Goal
A founder without a plan runs the free check to see whether their communities and sources contain posts worth replying to. Today one Monid page that ends badly, or one free source that is down, fails the whole check. The founder sees no result, and the Monid spend already made is wasted. In the live run for #314, all four real attempts failed this way.

After this change, the free check rides out single page failures and keeps going when individual sources or Reddit channels fail. The founder gets a result built from what completed, the result says which sources it covers, and the failed sources are recorded for operators. A check fails only when nothing usable was collected or scoring cannot run.

## Acceptance criteria
- [ ] 1. One failed Monid page is retried at page level (bounded, without re-reading completed pages) before the channel counts as failed.
- [ ] 2. A source that still fails does not fail the whole check. The result is built from the sources that completed, and the failed sources are listed in the result and in free_check_finished.
- [ ] 3. The check fails only when no source completes or scoring cannot run. The cost is still logged.
- [ ] 4. Tests cover a transient page failure that recovers, a source that stays down while others succeed, and all sources down.
- [ ] 5. One real free check with the production source list on a busy community completes, and its logged cost is compared with the $0.10 estimate (closes the open item of #314).
- [ ] A failed Monid page is retried at most 2 more times, with a short wait between tries. A page that fails all 3 tries makes its channel count as failed, and the pages that channel already read are not requested again.
- [ ] Every page try, including failed retries, is added to the check's logged Monid calls and spend.
- [ ] When some Reddit channels (communities, phrase searches or competitor searches) fail and at least one completes, posts from the completed channels are kept. The failed channels are recorded with the check, and Reddit counts as a completed source.
- [ ] Reddit counts as a failed source only when every one of its channels fails.
- [ ] A free source that fails (for example Lemmy reporting itself unavailable) is still tried a second time before it counts as failed. The check then continues with the remaining sources.
- [ ] In a partial result, the "Sources" line on the result screen and the stored result list only the sources that completed. A failed source never appears there.
- [ ] The free-check API response includes the failed sources for the shown result. That list is empty when every source completed. This is documented in the API contract.
- [ ] `free_check_finished` includes the failed sources, and the failed Reddit channels when there are any, for both done and failed attempts.
- [ ] A partial result counts as a normal successful check. The founder's remaining checks and rerun follow the same rules as a fully successful check.
- [ ] When every source fails, the attempt ends as failed with error `source`. No fit-check spend occurs, the Monid spend is logged, a previous successful result stays visible, and the failed attempt does not use up a check.
- [ ] When sources complete but scoring cannot run, the attempt ends as failed with error `scoring`, and the collection cost is logged.
- [ ] A check where every source completes produces the same result as before this change, with an empty failed-sources list.
- [ ] Free checks still write nothing to polling state: no watermarks, health state, `feeds` snapshot or `collected_*` tables.
- [ ] ADR 0013 is updated to replace "any channel failure fails the attempt" with page retries, keeping completed channels, and partial results.
- [ ] The QA run for criterion 5 uses the #314 synthetic profile (r/SaaS, r/startups) with all 8 production sources and real Monid and OpenRouter keys. It records the logged Monid and fit-check cost next to the $0.10 estimate. The run passes if the check completes. There is no hard cost limit, and real spend stays within about $0.10.

## Out of scope
- Any new visual element on the free-check screen, such as a warning, badge, icon, banner or layout change. The only screen change is which sources the existing "Sources" text lists.
- Changes to the free-check quota, rerun rules or pricing.
- A separate spend cap per check beyond the existing shared daily Monid budget.
- Changes to scheduled polling, `reddit_collect.collect()` or paid-feed behavior.
- Fixing the cause of Monid runs that end without completing.
- Re-running or backfilling the failed attempts from #314.

## Constraints
- Keep the strict separation from polling state required by ADR 0013. The window reader stays read-only.
- Retries spend the shared daily Monid budget and must respect it. A budget refusal counts as a failure and is not retried as a transient one.
- Retry waits must keep a check well inside the existing stale-attempt timeout. An attempt that goes stale still ends as failed with error `source`.
- The failed-sources list uses the same source labels as the existing `sources` field. API changes are additive and backward compatible, and the generated client types are updated with the contract.
- Logs and events record source names, channel identifiers, counts and costs only. They never record post content, API keys or account secrets.
- The real run needs owner-approved spend of up to about $0.10. Keys stay out of files, logs and the PR.
- Repository documents use role names only.

Track: standard
UI class: minor
