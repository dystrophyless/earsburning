UI: none
### Files and why
- `orchestrator/phone.py`: add `budget_report(state_dir) -> str` (pure read-only formatter) and a `/budget` branch in `_handle`, reached only after `_request` has accepted the sender (owner, private chat, not forwarded, not a bot) and before Intake. `_handle` gains keyword-only `state_dir=None`, passed from `poll`. The branch sends one `_send` reply, marks the receipt status `budget` and returns; any other text keeps the current Intake path.
- `orchestrator/test_phone_budget.py` (new): regression tests driving `phone.poll` with patched `_telegram`, `_gh`, `_project`, agent and runner over a temp state dir.
- `docs/agents/PHONE.md`: document the command and the Intake exception.

### Data flow
1. Select `issue` from `receipts` where `issue IS NOT NULL` ordered by `id DESC` limit 1 in the phone database. None or no `state_dir` -> `No task budget recorded yet.`
2. Path `<state_dir>/issue-<N>.sqlite3`; if missing -> `Budget data unavailable.` Otherwise open `file:<path>?mode=ro` with `uri=True`, read run id 1 state JSON and trace events in rowid order, then close.
3. Sum per known stage in fixed order; ignore other stages. An event is unknown when `tokens` is not an int >= 0, `cost_usd` is not a finite number >= 0, or `usage_unknown` is true; unknown events add only their valid parts.
4. Reply lines: Issue URL `https://github.com/{repository()}/issues/{N}`; `<Label>: <t> tokens, $<c:.6f>` plus `, usage partly unknown`; `Total: <state tokens> tokens` plus ` (incomplete)`; `Budget estimate: $x` or `Cost: $x` with 6 decimals.
5. Catch `sqlite3.Error`, `ValueError`, `KeyError`, `TypeError`, `OSError` -> `Budget data unavailable.`

### Risks and edge cases
- `graph.Journal` would create tables and change bytes; the read-only URI avoids that. Tests compare journal bytes before and after.
- Booleans are ints in Python; reject `bool` for tokens explicitly.
- NaN or infinite cost must count as unknown and never print.
- Corrupt journal or state JSON must not stop polling.
- Exact match only: `/budget please` and voice messages keep the Intake path.
- Privacy: never interpolate `reason`, `summary`, titles or URLs from the journal.
