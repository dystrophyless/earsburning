### window-retry
- **Goal:** Add the page-level retry and the opt-in partial mode to the free-check Reddit window reader in `discover/reddit_window.py`. Keep the strict default.
  - Add `RETRY_WAITS = (2.0, 5.0)`, `PAGE_RETRIES = len(RETRY_WAITS)` and `NO_RETRY = frozenset({"budget", "key"})`.
  - Add `retry_page(call, *, sleep=time.sleep, clock=time.time, deadline=None)`. It returns `call()`. It catches only `OSError`, which includes `Unavailable` and `SourceFailure`, and re-raises at once in any of these cases:
    - `getattr(error, "reason", None) in NO_RETRY`;
    - 2 retries are already used;
    - `deadline is not None and clock() + wait >= deadline`.

    Otherwise it calls `sleep(wait)` with the next value of `RETRY_WAITS` and calls `call()` again. Other exceptions, such as `ValueError`, pass through untouched.
  - Add `class PageRetry(inner, *, sleep=time.sleep, clock=time.time, deadline=None)`. It sets `self.failed = []`. Its `community(name, token=None)` and `search(query, token=None)` call `inner.community`/`inner.search` with the same arguments through `retry_page`. Because the token is the same, a retry repeats only the failed page and never re-reads earlier pages. `__getattr__` forwards every other attribute (`name`, `last_source`, `lagging`, `last_lagging`, `supports_search`, …) to `inner`.
  - Change `read_window(transport, channels, since, now)` while keeping its signature and its `list[dict]` return value. Partial mode is on when `isinstance(getattr(transport, "failed", None), list)`.
    - In partial mode, a channel whose `_walk` status is not `"done"` gets its channel id (the first tuple element, for example `"community:SaaS"`) appended to `transport.failed`. Its rows are dropped and reading continues with the next channel.
    - In partial mode, it reads every channel first. It raises `WindowFailed("every Reddit channel failed")` only when `channels` is non-empty and every channel failed. At that point `transport.failed` holds every channel id in channel order.
    - Gone-post removal applies across the completed channels.
    - Without the attribute, behavior is exactly as today: the first channel that does not complete raises `WindowFailed`.
  - Write nothing to any database.
- **Files:** `discover/reddit_window.py`, `discover/test_reddit_window_retry.py`
- **Depends:** none
- **Criteria:** 1, 4, 6, 8, 9, 13, 17, 18
- **Tests:**
  - A page that fails once and then succeeds: the calls are `[(p, None), (p, "page2"), (p, "page2"), (p, "page3")…]` and the waits are `[2.0]`.
  - A page that fails 3 times gives exactly 3 calls with waits `[2.0, 5.0]`, and the channel id ends up in `failed` while the other channel's posts are returned.
  - A `budget` or `key` failure gives 1 call and no wait.
  - A deadline already reached gives 1 call and no wait.
  - In partial mode, all channels down raises `WindowFailed`, and `transport.failed` equals every channel id.
  - A transport without `failed` still raises on the first failed channel.
  - `collected_*` and `feeds` are unchanged after a partial read.

### free-check-partial
- **Goal:** Make `FreeChecks` keep completed sources, record failed sources and Reddit channels, and store, return and emit them. Use `retry_page`, `PageRetry` and the partial `read_window` from **window-retry**.
  - In `discover/free_check.py`:
    - Add `MONID_SOURCES = frozenset({"reddit", *social.PLATFORMS})` and `RETRY_MARGIN = 180`.
    - Add `@dataclass class Collected: posts: list; failed_channels: list` and `class NoSourceCompleted(RuntimeError)`.
    - Add `class SourceFailed(RuntimeError)` with `__init__(self, failed_channels)` that stores `self.failed_channels = list(failed_channels)`.
    - `default_collectors(path, source_names, *, se_source=None, lemmy_source=None, sleep=time.sleep, clock=time.time)`. The retry deadline is `now + STALE_AFTER - RETRY_MARGIN`, where `now` is the collector argument.
      - Reddit builds `PageRetry(MonidTransport(client=_MeteredMonid(usage), budget=budget), sleep=, clock=, deadline=)`. It still calls `reddit_window.read_window(transport, channels, since, now)` with exactly these 4 positional arguments, because an existing test patches it with a 4-argument fake.
      - On success it returns `Collected(posts, list(transport.failed))`. On any exception from `read_window`, including `WindowFailed` when every channel failed, it raises `SourceFailed(transport.failed) from failure`.
      - Social sources wrap each `lookup(platform, term)` in `retry_page(...)` with the same deadline. A term that still fails fails the platform.
      - Keep the retry outside `MonidClient.run`, so each try is metered by `_MeteredMonid` and settled by `run_monid` against the shared budget.
    - `_collect(row, settings, usage, report)`. `report` is filled in place with `completed` and `failed` (labels from `SOURCE_LABELS.get(name, name)`, in collector order) and `failed_channels` (Reddit channel ids).
      - On a completed `Collected`, extend `report["failed_channels"]` with its `failed_channels`.
      - On a source's final failure, extend `report["failed_channels"]` with `getattr(failure, "failed_channels", ())`.
      - Tries per source: 1 for names in `MONID_SOURCES`, otherwise 2 (whole-collector retry, as today).
      - Accept either a `Collected` or a plain iterable of posts.
      - A source that still fails is logged with `LOG.warning("Free check %s source %s failed (%s)", row["id"], name, type(failure).__name__)`. Log no content.
      - Raise `NoSourceCompleted` when collectors exist and none completed. `report` is already complete by then.
      - Keep the 30-day cut, the deduplication and the per-source `usage[name] = dict(calls=0, micro_usd=0)` structure unchanged.
    - In `run`, create `report = dict(completed=[], failed=[], failed_channels=[])` next to `cost` and pass it to `_finish` on every path, including `error="source"`.
    - `_finish(check_id, started, error, cost, result=None, report=None)`:
      - On success, set `sources` to the JSON of `report["completed"]` and `failed_sources` to the JSON of `report["failed"]`.
      - On failure with a report, set `failed_sources` and leave `sources` unchanged.
      - Emit `free_check_finished` with the existing kwargs plus `failed_sources=report["failed"]` and `failed_channels=report["failed_channels"]`, as empty lists when there is no report.
    - In `view()`, set `result["failed_sources"] = json.loads(row["failed_sources"] or "[]")`.
    - In `_schema` (SQLite), after the CREATE, run `ALTER TABLE free_checks ADD COLUMN failed_sources TEXT` when `PRAGMA table_info(free_checks)` lacks it.
    - Quota, rerun, stale and scoring rules are unchanged. A partial success counts like a full success. All sources failing gives `error="source"`, no fit-check call, cost logged and no check used up. Scoring failure gives `"scoring"`.
  - Add the PostgreSQL migration `discover/migrations/0009_free_check_failed_sources.sql` containing `ALTER TABLE free_checks ADD COLUMN IF NOT EXISTS failed_sources TEXT;` with a one-line comment.
  - After rebasing onto #302, add `"0009_free_check_failed_sources.sql"` to the PostgreSQL-only migration skip set in `discover/test_purge_accounts.py` (`SQLitePurgeTests.create_schema`).
  - Existing tests in `test_free_check_run.py` and `test_reddit_window.py` must pass unchanged.
- **Files:** `discover/free_check.py`, `discover/migrations/0009_free_check_failed_sources.sql`, `discover/test_free_check_resilience.py`, `discover/test_purge_accounts.py`
- **Depends:** window-retry
- **Criteria:** 1, 2, 3, 4, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18
- **Tests:**
  - `hn` succeeds and `lemmy` fails twice: `done`, `sources == ["Hacker News"]`, `failed_sources == ["Lemmy"]`, Lemmy called 2 times, and the event carries `failed_sources`.
  - Default Reddit collector with `MonidClient.run` patched so that one page fails once (billed 300) and then succeeds: the check completes, and Reddit's `calls`/`micro_usd` and `collected_spend` include both tries.
  - Reddit with one channel down for good: Reddit is in `sources`, the event's `failed_channels == [that id]`, and its posts come from the other channel.
  - Every Reddit channel down while `hn` succeeds: `done`, `failed_sources == ["Reddit"]`, and the event's `failed_channels` equals every channel id.
  - Every Reddit channel down and `hn` down: `error == "source"`, the event's `failed_sources == ["Hacker News", "Reddit"]`, and `failed_channels` equals every channel id.
  - All collectors fail: `error == "source"`, the fit check is never called, cost is in the row and the event, `failed_sources` lists all, `checks_used == 0`, and an earlier result is still shown.
  - Partial success: `checks_used == 1`, and the rerun rules are the same as after a full success.
  - Sources complete but too few items are scored: `error == "scoring"` with collection cost logged.
  - Full success: `failed_sources == []` and `failed_channels == []`.
  - A SQLite database created without the column gets it added once on construction.
  - `collected_*` and `feeds` are unchanged after a partial check.

### contract-and-docs
- **Goal:** Document the new field and the partial-result rule.
  - In `docs/specs/openapi.yaml`, add `failed_sources` to `FreeCheck.result`: `type: array` with `items: {type: string}`, NOT in `required`. Description: "Source labels that failed in this check. Empty when every source completed. `sources` lists only completed sources." Also extend the description of `sources` to say it lists the completed sources.
  - Regenerate `app/src/generated/openapi.ts` with `npm run gen:api` in `app/`. Change no app component. The existing "Sources" line already renders `result.sources`.
  - In `docs/specs/DATA_MODEL.md`, add the nullable `failed_sources` column of `free_checks` (a JSON list of labels; NULL reads as empty), migration 0009, and that `sources` holds completed sources on a successful row.
  - In `docs/specs/ARCHITECTURE.md`, update the "Paid access and the free check (#298)" section:
    - the page retries (2 more tries, 2 s/5 s, no retry for budget/key or near the stale limit);
    - keeping completed Reddit channels and sources;
    - failure only when no source completes, or `scoring`;
    - `failed_sources`/`failed_channels` on `free_check_finished` for done and failed attempts, including when all of Reddit failed;
    - a link to ADR 0020.

    Do not add live-cost evidence and do not edit the verification paragraph about #330. Use role names only.
- **Files:** `docs/specs/openapi.yaml`, `app/src/generated/openapi.ts`, `docs/specs/DATA_MODEL.md`, `docs/specs/ARCHITECTURE.md`
- **Depends:** none
- **Criteria:** 11, 12, 13
- **Tests:** No new tests. Run `python -m openapi_spec_validator docs/specs/openapi.yaml`, `python -B docs/specs/check_openapi.py`, and the app type check and build with the regenerated types.

**Coverage notes:**
- Criterion 19 is already done: ADR 0020 is saved and ADR 0013's status line is updated.
- Criteria 5 and 20 (the live run and its cost evidence in HANDOFF/ARCHITECTURE) belong to QA and the orchestrator, not to Dev cards.
