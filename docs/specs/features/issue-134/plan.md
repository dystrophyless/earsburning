UI: none
### Files to change and why
- `orchestrator/graph.py`: in `step()`, the PM pass branch (around line 450) currently escalates with "PM specification exceeds the storage limit". Replace that with a bounded retry. Add `PM_LIMIT = 12000` and a small helper `pm_overflow(state, budget, n)`. Run the check right after the over-budget check (line 428) and the fatal check (line 431), and before the common `summary = SECRET.sub(...)[:12000]` slice. That way the decision uses the unsliced combined summary from `pm_turns`, and no oversize text is ever stored or reviewed. With `n = len(result["summary"])`:
  - If `n <= 12000`, nothing changes. Exactly 12000 continues.
  - If `state["retries"] >= budget.retries`, return `("escalate", f"PM output too long: {n} > 12000 characters; retry limit reached")`.
  - If no allowance remains (`budget.tokens - state["tokens"] <= 0` or `budget.usd - state["cost_usd"] < 0.0001`), return `("budget_exhausted", f"PM output too long: {n} > 12000 characters; no remaining allowance")`.
  - Otherwise do `state["retries"] += 1`, set `outputs["implementation_plan"]` to guidance under 500 characters, and return `("pm", f"PM output too long: {n} > 12000 characters")`. The guidance holds only n, the limit and generic rules: keep every criterion verbatim, shorten the goal, plan and task goals, and do not truncate.
  - `pm_turns` already pops `pm_accepted`, so all three turns rerun. On overflow paths, `outputs["pm"]`, `plan`, `tasks`, `review_blockers` and `plan_repaired` are left alone. The existing per-event charge in `finish_node` stays as it is, and nothing is reset or refunded.
  - Remove the old length check at line 450.
- `orchestrator/recovery.py` (new): add `recover_overflow(journal)`, which uses only `load`, `history` and `save`. Checks run in this order:
  1. A pending node raises `ValueError`. This comes before idempotence, so it also covers a PM claim saved after a recovery.
  2. Idempotence: if `stage == "pm"` and the last event is `stage == "recover"`, return without writing.
  3. Otherwise require all of these: `stage == "escalate"`; `summary` exactly the legacy reason; a last event with `stage == "pm"`, `target == "escalate"` and that reason; `retries < limits["retries"]`; tokens remaining; and at least 0.0001 USD remaining.

  Any other state raises `ValueError`, and the journal is not written. On accept, set `stage = "pm"` and the summary "Recovered PM overflow", write generic guidance to `outputs["implementation_plan"]`, and call `journal.save(state, event)`. The event has its own id, `stage = "recover"`, `target = "pm"`, `started`/`ended`, a reason, and `tokens = 0`, `cost_usd = 0`. It has no `execution` and no thread. Retries, tokens, cost_usd, checks, threads and earlier events stay unchanged.
- `orchestrator/__main__.py`: add `recover` to the subcommands that take `issue`, sharing the `trace`/`retire` branch. A missing ledger raises "Missing run". On success it prints the same state/events/pending report. The operator then runs `resume`.
- `docs/agents/PROCESS.md`: add `python -m orchestrator recover ISSUE` to the command list next to `retire`. Add a step saying it applies only to the legacy PM overflow escalation, that it refuses pending work, exhausted retries or budget and any other escalation, that it keeps charges and history, and that `resume` follows it. Use role names only.
- New tests: `orchestrator/test_pm_overflow.py` and `orchestrator/test_pm_recovery.py`. Both use temp journals and scripted agents, and make no network calls.

### Risks and edge cases
- The boundary is measured before redaction and slicing. 12000 passes; 12001 retries.
- A provider overshoot still returns the existing "output discarded" reason first. An invalid verdict, or a fail verdict at any size, still uses the existing fail path.
- The overflow retry shares the counter with the PM/QA fail retries and with task-plan repair, so the total number of attempts stays bounded.
- The legacy reason never recorded the length, so recovery guidance cannot quote it. New escalations caused by the retry limit always have exhausted retries and never match the legacy reason, so recovery refuses them.
- `run()` raises on a pending node, so recovery must not retire that node either. A concurrent writer is caught by the `revision` check in `Journal.save`.
- History readers (`trace`, `proof`, bb `execution` aggregation per PM record) ignore the new `recover` stage. No code iterates events expecting execution data, so bb verification stays consistent.
- If review blockers are present after a recovery, the next PM attempt still receives them, which matches the current behaviour.
