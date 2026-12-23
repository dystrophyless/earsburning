UI: none

# Plan for #350

## Cause
`Health.failed` in `discover/reddit_sources.py` uses unqualified `failures` and `backoff_until` in its `ON CONFLICT DO UPDATE`. PostgreSQL rejects that statement every time, including the first insert. A zero limit, missing key or empty wallet all reach it through `Failover`. The exception escapes `collect`, so no due time is saved and the step repeats after 60 seconds. This comes from reading the code. The new PostgreSQL test must confirm it.

## Approach
1. **Fix the query:** use `collected_sources.failures+1` and `COALESCE(excluded.backoff_until, collected_sources.backoff_until)`. Both SQLite and PostgreSQL accept this.
2. **Say why a request failed:** `SourceFailure` gets a `cause` beside the existing `reason`.
3. **Remember one provider-wide hold:** store it as a second row, `monid:hold`, in the existing `collected_sources` table. The `monid` health row keeps its current behavior. No migration.
4. **Make transitions atomic:** one statement both detects and saves a change. Only the writer that made the change logs it.
5. **Gate the scheduler:** while a hold is active, make no collection attempt. When it is due, allow one check.
6. **Keep it quiet:** when Reddit is a source, neither the scheduler nor the startup key check writes per-request, per-channel, per-product or key-lookup warnings for these states.
7. **One key alarm a day:** the startup check and the scheduler share one persisted daily claim. The alarm event follows only a successful claim.

Manual `once`, the free check and social sources keep their current log lines.

## Files
| File | Change |
| --- | --- |
| `discover/reddit_sources.py` | Query fix, causes, `Hold`, `Failover` flags, daily claim, optional lookup warning |
| `discover/__main__.py` | Startup key check uses the persisted daily claim and runs once the database is ready |
| `discover/worker.py` | Pass the database to the startup key check |
| `discover/reddit_collect.py` | Scheduler gate and outcome recording, quiet cycle logs |
| `discover/test_reddit_pause.py` (new) | Pause, fault and startup behavior on SQLite |
| `discover/test_reddit_postgres.py` (new) | Reproduction, scheduler run and two-connection transitions on PostgreSQL |
| `.github/workflows/agent-checks.yml` | Add `discover.test_reddit_postgres` to the integration job |
| `docs/infra/RUNBOOKS.md` | New log lines and event behavior |
| `docs/HANDOFF.md` | Update the matching row, by the orchestrator at delivery |

## Shared interfaces

### `discover/reddit_sources.py`
**`SourceFailure(source, reason, message="", *, billed=None, cause=None)`**

| Raise site | `cause` |
| --- | --- |
| `Budget.reserve` refuses | `daily_limit` |
| Monid or provider answers 402 | `wallet_empty` |
| `MonidClient.run` has no key | `key_missing` |
| Monid or provider answers 401 or 403 | `key_rejected` |
| All other failures | `None` |

- `MonidTransport._run` and the final `Failover` error keep `cause`.
- A 401 or 403 from Monid itself also clears the cached secret, so the next check reads a rotated key.

**Key lookup warning**
- `monid_key(..., log_failure: bool = True)`. When false, a failed lookup is logged at debug level only. There is no process-local "already warned" marker.
- `MonidClient` has `log_lookup: bool = True`. When false, `run` calls `monid_key(log_failure=False)`. Otherwise it calls `monid_key()` as now.
- Setting `Failover.quiet_holds = True` also sets `log_lookup = False` on its Monid clients.
- So a scheduled lookup failure reaches the log only through the persisted `key_missing` transition.

**`Budget.claim(name: str) -> bool`**
- Returns `True` once per name per UTC day, using a zero-amount row in `collected_spend`. `alert` uses it too.
- `MonidTransport` with a budget emits `monid_key_rejected` only when `claim("key-alert")` succeeds. Without a budget it emits as now.
- If the claim raises a database error, no event is emitted. A warning on `discover.reddit` reports it: `monid key alert claim failed error=<exception type>`, with no error message, key or connection string.
- A failed claim records nothing, so the next successful claim emits the event.

**`Failover`**

| Attribute | Meaning |
| --- | --- |
| `quiet_holds: bool = False` | Set by the scheduler. Failures with a `cause` are logged at debug level only. |
| `single_check: bool = False` | Set by the scheduler. Any failure stops that source for this instance. |
| `hold: str \| None` | Last `cause` seen in this instance. |
| `answered: bool` | At least one request succeeded. |
| `quiet: bool` (property) | `quiet_holds and hold is not None` |

**`Hold(db, clock)`**

| Method | Behavior |
| --- | --- |
| `current() -> (cause, until, limit) \| None` | Reads the `monid:hold` row. |
| `claim() -> bool` | One `UPDATE ... RETURNING`: if `until <= now`, moves it to `now + 3600` and returns `True`. |
| `enter(cause, until, limit)` | Saves the state. Logs only if this call inserted the row or changed its cause. |
| `clear(cause)` | `DELETE ... WHERE reason=cause RETURNING`. Logs only if this call deleted the row. |

`enter` runs in one transaction:
1. `INSERT ... ON CONFLICT(source) DO UPDATE ... WHERE collected_sources.reason <> excluded.reason RETURNING source`. A returned row means this writer made the transition.
2. Otherwise, update only the time, `backoff_until` and limit of the row with the same cause.
3. Log after the commit, and only for a returned row.

On PostgreSQL a second writer waits for the first, then sees the committed cause and gets no row.

The row uses these columns: `state` is `paused` or `fault`, `reason` is the cause, `failure` is the time, `backoff_until` is `until`, and `failures` holds the daily limit in micro-dollars. The docstring must say so, because `status` prints this row.

Causes are `limit_zero`, `daily_limit`, `wallet_empty`, `key_missing` and `key_rejected`. The logger is `discover.reddit`:

```
INFO    reddit provider paused reason=<limit_zero|daily_limit|wallet_empty> at=<epoch>
WARNING reddit provider key fault reason=<key_missing|key_rejected> at=<epoch>
INFO    reddit provider resumed previous=<cause> at=<epoch>
```

Database errors from `Hold` propagate to `Scheduler.run`, which logs them as a failed step, as now.

### `discover/__main__.py`
`check_tokens(names, environ, path=None)`:
- If `reddit` is a source, look up the key with `log_failure=False`.
- `source_secret_missing` is emitted as now.
- If `reddit` is a source, emit `monid_key_rejected` only when `Budget.claim("key-alert")` on the database at `path` succeeds. Create the spend table first.
- On a database error, emit no key event, log the same claim-failure warning and continue starting.
- Without `reddit`, behavior is unchanged.
- Pass `time.time` to `Budget` at call time, so tests can control the day.

Both callers pass the database after `migrate.require_current`. In `discover/__main__.py` the call moves below that line.

### `discover/reddit_collect.py`
`Scheduler.step` runs the gate only when a product is due:

| State | Action |
| --- | --- |
| Daily limit is 0 | `enter("limit_zero", 0, 0)`, return `idle`, build no transport. |
| No hold | Collect normally. |
| `daily_limit` hold and the limit is now higher than stored | Make it due, then claim and check. |
| Hold not yet due | Return `min(idle, until - now)`. |
| Hold due and `claim()` succeeds | Collect one check. |
| Hold due and `claim()` fails | Return `idle`. |

The scheduler sets `quiet_holds = True` on every transport and `single_check` for a check. After `collect`, in a `finally` block:

| Outcome | Action |
| --- | --- |
| `transport.hold` is set | `enter` it. `until` is the next UTC midnight for `daily_limit`, otherwise `now + 3600`. |
| No cause, a request answered, and this was a check | `clear(cause_seen_before_the_check)` |
| No cause, nothing answered (timeout, connection, rate limit, unreadable) | Change nothing. No new hold is created. An existing hold keeps its cause, and its next check stays at the time `claim` set. |
| Stub transport without these attributes | Change nothing. |

`collect` and `_fail` skip `reddit channel skipped` and `reddit cycle failed` when `getattr(transport, "quiet", False)` is true. Product status is still written.

## Risks and edge cases
- **Two overlapping workers:** each transition is logged once. Before any hold exists, both may send one first request. After that, `claim` allows one check per hour in total.
- **Startup event:** `source_secret_missing` is a separate startup event and is still emitted on every start. The daily limit applies to the key alarm, `monid_key_rejected`.
- **Failed claim:** the key alarm is delayed until the next successful claim, at the next hourly check or restart. The warning can repeat at those points while the database keeps failing.
- **Social sources:** if any are enabled, their own key events and lookup warnings repeat as now. They are out of scope.
- **AWS error type:** the scheduled and startup Reddit paths no longer show it at warning level. The manual `once` command still does.
- **Shared daily claim:** the startup check, free check, manual command and scheduler share one key event per day.
- **Partly funded wallet:** an hourly check may collect a few pages and then get 402 again. It stays paused without a new line.
- **Daily limit:** after one refusal the pause lasts until midnight UTC, even if a cheaper search would fit. Raising the limit ends it at once.
- **Shared files:** other Issues may touch `discover/__main__.py` and `discover/worker.py`, so those edits stay at a few lines.
- **Info lines:** they are confirmed visible only in the production worker, which logs at INFO level.
- **Other PostgreSQL errors:** the broken statement may hide later ones. The PostgreSQL test runs a successful cycle too.

## Verification
All tests use a stand-in provider and a controlled clock. No real provider request is made.

| # | Criterion | How it is verified |
| --- | --- | --- |
| 1 | Query fixed | PostgreSQL test runs a failing scheduler step without error. |
| 2 | Fails before, passes after | Run the new PostgreSQL test against the unfixed source (`AmbiguousColumn`), then against the fix. Record both in the PR. |
| 3 | One line per state change | Capture log records over repeated steps. On PostgreSQL, two connections racing on entry, change and clear give one line each. |
| 4 | Production log | Manual one-hour check after release; PR uses `Refs #350`. |
| 5 | Failures counted | PostgreSQL: two failures give count 2 and the latest reason. |
| 6 | Runs in CI | PR integration log lists the test with no skip. |
| 7 | Limit 0 | Several products, repeated steps, new scheduler: no request, no event, one line. |
| 8 | Limit reached | Small limit, advance past midnight UTC: no request before, one resume after. |
| 9 | Empty wallet | 402 answers: one request, then one per hour across products and a new scheduler. |
| 10 | Resume | Switch to success: one resume line and posts stored. |
| 11 | Missing key | Real startup plus scheduler with a failing lookup, repeated with `_KEYS` cleared as a restart: no request and one warning in total. |
| 12 | Rejected key | 401 answers: one warning, one request per hour. |
| 13 | Key event | Real startup plus scheduler across several restarts and two UTC days: one event per day. A failed claim, at startup and in collection, gives a warning and no event; the next successful claim emits it once. |
| 14 | Changes and recovery | Wallet, then limit 0, then key, then success. |
| 15 | Transient failures | They warn, create no hold, and leave an existing hold and its next check time unchanged. |
| 16 | Posts kept | Collect, pause, resume: earlier posts remain. Existing tests for other sources stay unchanged and pass. |

Also run `python -B -m unittest discover -s discover -t .`. A local PostgreSQL run uses the Docker command in `discover/test_postgres.py`. The new test uses `postgres_path` from `discover/test_signup_slots.py`, so it fails instead of skipping when integration is required.

No ADR needed: the change reuses the existing provider-health table and failover chain.

