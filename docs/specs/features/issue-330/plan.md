UI: minor

## Approach

The check keeps its current structure: a snapshot, each source run in turn, then scoring and storing. Four changes:

1. **Page-level retry.** Each Reddit page and each social search term is one Monid run. When one fails with a temporary error, only that run is repeated, up to 2 more times. The retry wraps the Reddit transport and the per-term social lookup. Retries never sit inside `MonidClient.run`. That keeps each try going through `run_monid`, so every try reserves and settles the shared daily budget and is counted by `_MeteredMonid`.
2. **Partial Reddit reads.** The free-check window reader skips a channel that still fails and records it. It raises `WindowFailed` only when every channel fails, and by then every failed channel id is already recorded. The strict behavior stays for callers that do not opt in, which keeps existing tests valid.
3. **Partial checks.** `FreeChecks._collect` records a source that still fails, together with any Reddit channel ids the failure carries, then continues with the next source.
   - Free sources (`hn`, `stackexchange`, `lemmy`, and test collectors) keep the existing second try of the whole collector.
   - Monid sources (`reddit` and `social.PLATFORMS`) get no whole-collector retry, because page retries replace it and a second full run would buy the completed pages again.
   - The check fails with `source` only when no source completes.
4. **Storing and reporting.** The completed source labels replace `sources` on a successful row. A new nullable column `failed_sources` (a JSON list of labels) is stored, returned in the API as `failed_sources`, and emitted on `free_check_finished` together with `failed_channels`. `failed_channels` lists every failed Reddit channel on done and failed attempts, including when all of Reddit failed.

The UI needs no component change. The existing "Sources" line (`app/src/free-check-view.ts:37`, `FreeCheck.tsx:200`) already shows `result.sources`, which now holds only completed sources. Only the generated API types are refreshed.

## Files and why

| File | Change |
| --- | --- |
| `discover/reddit_window.py` | Adds `retry_page`, `PageRetry` and the opt-in partial mode for `read_window`. |
| `discover/free_check.py` | Changes the collectors, `SourceFailed`, `_collect`, `run`, `_finish`, `view`, the SQLite `_schema` column, and the event fields. |
| `discover/migrations/0008_free_check_failed_sources.sql` | `ALTER TABLE free_checks ADD COLUMN IF NOT EXISTS failed_sources TEXT;` for PostgreSQL. |
| `docs/specs/openapi.yaml` | Adds the optional `failed_sources` to `FreeCheck.result`. |
| `app/src/generated/openapi.ts` | Regenerated with `npm run gen:api` in `app/`. |
| `docs/specs/DATA_MODEL.md`, `docs/specs/ARCHITECTURE.md` | Document the new column and the partial-result rule (Dev). The criterion 5 evidence is added later by QA and the orchestrator. |
| `docs/HANDOFF.md` | Updates the #298/#314/#330 row with the live cost and the cleared pending item (QA and orchestrator). |
| New tests: `discover/test_free_check_resilience.py`, `discover/test_reddit_window_retry.py` | See Verification. |
| `docs/adr/0013-…md` status line, `docs/adr/0018-free-check-partial-results.md` | Already saved by the orchestrator. |

## Shared interfaces

**`discover/reddit_window.py`**

- `RETRY_WAITS = (2.0, 5.0)` are the seconds to wait before retry 1 and retry 2. `PAGE_RETRIES = len(RETRY_WAITS)`, which is 2.
- `NO_RETRY = frozenset({"budget", "key"})` lists the failure reasons that are never retried.
- `retry_page(call, *, sleep=time.sleep, clock=time.time, deadline=None)` returns `call()`.
  - It catches `OSError`, which includes `Unavailable` and `SourceFailure`. It re-raises at once when `getattr(error, "reason", None) in NO_RETRY`, when the retries are used up, or when `deadline is not None and clock() + wait >= deadline`. Otherwise it calls `sleep(wait)` and tries again.
  - It never catches other exceptions, such as a social `ValueError` parse failure.
  - Every try is a fresh call, so metering and budget happen per try.
- `class PageRetry` wraps a transport: `__init__(self, inner, *, sleep=time.sleep, clock=time.time, deadline=None)`.
  - `community(name, token=None)` and `search(query, token=None)` delegate through `retry_page` with the same arguments. The same token means the same page, so pages already read are never requested again.
  - `__getattr__` forwards `name`, `last_source`, `lagging` and the other attributes to `inner`.
  - The attribute `failed: list[str]` starts as `[]` and collects the channel ids that failed, such as `"community:SaaS"` or `"phrase:Calendar"`.
- `read_window(transport, channels, since, now)` keeps the same signature and return value (`list[dict]`).
  - Partial mode is on when `isinstance(getattr(transport, "failed", None), list)`. In that mode, a channel whose `_walk` status is not `"done"` is appended to `transport.failed`, its rows are dropped, and the read moves on.
  - In partial mode it reads every channel first. It raises `WindowFailed("every Reddit channel failed")` only when `channels` is non-empty and every channel failed. At that point `transport.failed` holds every channel id.
  - Without the attribute (the existing `Pages` fakes), it stays strict as today.
  - Posts that are gone are still removed across completed channels.
- Why the mode lives on the transport and not on a keyword argument: `test_default_collectors_share_snapshot_and_cover_configured_sources` patches `read_window` with a fake that takes exactly four positional arguments. `test_first_and_partial_failure_abort_the_window_without_writes` requires the strict default. This design keeps both tests unchanged.

**`discover/free_check.py`**

- `MONID_SOURCES = frozenset({"reddit", *social.PLATFORMS})`.
- `RETRY_MARGIN = 180`. The retry deadline is `now + STALE_AFTER - RETRY_MARGIN`. Here `now` is the collector's `now` argument, the window end, which equals `started`. Past the deadline, a failure is final at once.
- `@dataclass class Collected: posts: list; failed_channels: list[str]`. A collector may return this or any iterable of posts, as today.
- `class SourceFailed(RuntimeError)` has `__init__(self, failed_channels)` and stores `self.failed_channels = list(failed_channels)`. A collector raises it to say "this source failed" and pass along the channel ids that failed.
- `default_collectors(path, source_names, *, se_source=None, lemmy_source=None, sleep=time.sleep, clock=time.time)`:
  - **reddit:** `transport = PageRetry(MonidTransport(...), sleep=sleep, clock=clock, deadline=...)`, then `posts = reddit_window.read_window(transport, channels, since, now)` with exactly these 4 positional arguments.
    - On success it returns `Collected(posts, list(transport.failed))`.
    - On any exception from `read_window`, including `WindowFailed` when every channel failed, it raises `SourceFailed(transport.failed) from failure`. The failed channel ids are never lost.
  - **social:** each `lookup(platform, term)` call goes through `retry_page(...)` with the same deadline. Any term that still fails makes the whole platform fail. Partial terms are out of scope, and social failures carry no channel ids.
- `_collect(row, settings, usage, report) -> list[dict]`:
  - `report` is a dict filled in place: `report["completed"]` and `report["failed"]` hold source labels from `SOURCE_LABELS`, in collector order, and `report["failed_channels"]` holds Reddit channel ids.
  - On a completed `Collected`, it extends `report["failed_channels"]` with `failed_channels`.
  - On a source's final failure, it extends `report["failed_channels"]` with `getattr(failure, "failed_channels", ())`.
  - Tries per source: 1 for names in `MONID_SOURCES`, 2 otherwise.
  - A source that still fails is logged as `LOG.warning("Free check %s source %s failed (%s)", check_id, name, type(failure).__name__)`. No content is logged.
  - When `report["completed"]` is empty and collectors exist, it raises `NoSourceCompleted(RuntimeError)`, so `run` ends with `error="source"` and the fit check is never called. `report` already holds every failed source and channel.
  - An empty collector set behaves as today: no posts, and the check succeeds.
- In `run`, `report = dict(completed=[], failed=[], failed_channels=[])` is created next to `cost` and passed to `_finish` on every path, including a source failure.
- `_finish(check_id, started, error, cost, result=None, report=None)`:
  - On success, the UPDATE sets `sources=json(report["completed"])` and `failed_sources=json(report["failed"])`.
  - On failure, it sets `failed_sources` (when a report exists) and leaves `sources` unchanged.
  - The event becomes `events.emit("free_check_finished", check_id, state, error, applied, cost, failed_sources=report["failed"], failed_channels=report["failed_channels"])`, with empty lists when there is no report (the stale and fit-off paths). The per-source `cost` structure is unchanged.
- `view`: `result["failed_sources"] = json.loads(row["failed_sources"] or "[]")`. Old rows read as `[]`.
- `_schema` (SQLite): after `CREATE TABLE`, if `failed_sources` is missing from `PRAGMA table_info(free_checks)`, it runs `ALTER TABLE free_checks ADD COLUMN failed_sources TEXT`. This follows the `access.py` `checkout_lost_at` pattern.

**API (`docs/specs/openapi.yaml`)**

- `FreeCheck.result.failed_sources`: `type: array`, `items: string`, not in `required`. It is described as "Source labels that failed in this check. Empty when every source completed. `sources` lists only completed sources."
- The field is additive and optional, so existing app fixtures still type-check.

## Error behavior

| Situation | Outcome |
| --- | --- |
| A page fails, then a retry succeeds | The channel continues. Every try is counted in `calls`/`micro_usd` and settled against the budget. |
| A page fails 3 times, or hits `budget`/`key`, or a failure comes past the deadline | Only that channel fails. Completed channels are kept, and the channel id goes to `failed_channels`. |
| Every Reddit channel fails | Reddit is listed in `failed_sources`, and every channel id goes to `failed_channels`. The check continues with the other sources. |
| A free source fails twice | It is listed in `failed_sources`. The check continues. |
| No source completes | `state=failed`, `error=source`, cost logged, `failed_sources` and `failed_channels` emitted, no fit-check call, `checks_used` unchanged, the previous result still shown. |
| Some sources complete, but scoring fails or the fit check is off | `error=scoring`, collection cost logged. |
| Stale attempt | Unchanged: `source`. |

## Risks and edge cases

- **Run time against the 20-minute stale limit.** About 120 Reddit pages plus social runs can take minutes because of Monid polling. Retries add at most 7 s per failed page and stop at the deadline. The normal paging time is not bounded by this change. If the live run goes stale, QA reports it as a new finding and does not raise the timeout.
- **Deterministic `unreadable` failures**, such as a bad token, are retried twice. The worst cost is about $0.0006 per channel. This is accepted for simplicity.
- **Retry inside `MonidClient.run`** would settle only the final try against the budget. That is why it is avoided.
- **Strict mode and partial mode both in `read_window`.** Tests must cover both. Partial mode must not drop `gone` handling.
- **Failed channel ids lost on an exception.** The Reddit collector converts every exception into `SourceFailed(transport.failed)`, and `_collect` reads `failed_channels` from the exception. Tests cover the done and failed attempts where all of Reddit fails.
- **SQLite databases created before the change** need the ALTER guard. PostgreSQL needs migration 0008 applied before deploy, which HANDOFF notes.
- **Labels or ids in events.** Channel ids contain the founder's phrases and competitor names. The spec allows channel identifiers, and the same strings are already stored in `terms`.

## Verification per criterion

- **Spec criteria 1 and 6 (page retry, at most 2 more tries, no re-reads):** `test_reddit_window_retry.py`. A fake transport fails page 2 once and then answers. The calls are `[(p, None), (p, "page2"), (p, "page2"), …]`: page 1 is never requested again, and the waits are `[2.0]`. A page that fails 3 times gives exactly 3 calls, waits `[2.0, 5.0]`, and the channel lands in `failed`. `budget` and `key` give 1 call. A deadline already reached gives 1 call.
- **Criterion 7 (every try metered):** a resilience test with `MonidClient.run` patched to fail once (billed 300) and then succeed. The source's `calls` and `micro_usd` include both tries, and `collected_spend` matches.
- **Criteria 8 and 9 (partial and all-failed Reddit):**
  - A `read_window` test with a `PageRetry`-like transport: one channel down returns the other's posts and `failed == [id]`, and all channels down raises `WindowFailed` with `transport.failed` holding every channel id.
  - A free-check test confirms that Reddit with one failed channel appears in `sources`.
- **Criteria 2, 10 and 11 (source down, others succeed):** `test_free_check_resilience.py`. `hn` succeeds and `lemmy` raises twice. The result is `done`, `sources == ["Hacker News"]`, `failed_sources == ["Lemmy"]`, and Lemmy was called 2 times.
- **Criteria 12 and 13 (API and event):**
  - The same tests assert `view()["result"]["failed_sources"]` and the event kwargs `failed_sources` and `failed_channels`.
  - Every Reddit channel down with `hn` succeeding: `done`, `failed_sources == ["Reddit"]`, and `failed_channels` lists every channel id.
  - Every Reddit channel down with `hn` also down: `error == "source"`, `failed_sources == ["Hacker News", "Reddit"]`, and `failed_channels` lists every channel id.
  - Run `python -m openapi_spec_validator docs/specs/openapi.yaml`, `python -B docs/specs/check_openapi.py`, and the app build with the regenerated types.
- **Criterion 14 (quota):** after a partial success, `summary()["checks_used"] == 1`, and the rerun rules are the same as after a full success.
- **Criteria 3 and 15 (all sources down):** every collector raises. The test asserts `error == "source"`, that the fit check was never called, that cost is in the row and the event, that `checks_used == 0`, and that an earlier successful result is still shown.
- **Criterion 16 (scoring):** sources complete and the fit check returns too few checked items, giving `error == "scoring"` with cost logged.
- **Criterion 17 (no regression):** the existing `test_free_check_run.py` and `test_reddit_window.py` pass unchanged. The all-success test asserts `failed_sources == []` and `failed_channels == []`.
- **Criterion 18 (no polling writes):** the resilience tests compare the `collected_*` dump and the `feeds` before and after, reusing the `polling_rows` approach.
- **Criterion 4:** covered by the test files above.
- **Criterion 19 (ADR):** ADR 0018 is saved and ADR 0013's status line is changed.
- **Criteria 5 and 20 (live run):** QA runs one real free check on the PR branch with `EB_PAYMENTS=1`, `--fit-check`, real Monid and OpenRouter keys, the #314 synthetic profile (r/SaaS, r/startups) and all 8 sources. It passes if `state=done`. QA records `free_check_finished` cost (Monid per source, fit) and the failed sources/channels next to the $0.10 estimate in HANDOFF and ARCHITECTURE. Spend stays within the owner's approval of about $0.10. Stop and report if the Monid daily-budget reading suggests it would go beyond that.
- **Full suite:** `ruff check --isolated discover` and `python -B -m unittest discover -s discover -t .`. Migration 0008 is applied twice on PostgreSQL with no change on the second run, if an isolated database is available.
