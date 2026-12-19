UI: none

## Approach

All changes stay in `orchestrator/**` and `docs/agents/PHONE.md`. The fixes target four failure modes from past runs.

1. **Spend overruns (#51, #88).** The graph checks the allowance before each turn, not only after it.
2. **Malformed PM replies (#88 `JSONDecodeError`).** A phone run gets one repair turn instead of an escalation from the exception.
3. **Oversized plans (#51, #129).** Intake asks the owner to split big requests. Phone runs use a compact PM mode with at most 3 task cards and at most 2 full PM passes.
4. **Stops the owner cannot diagnose.** A stop sends one fixed message with a reason code, the Issue link and the per-stage budget.

The DEV deployment stays an external dependency. The existing head-SHA verification is kept and covered by new tests. A pending deploy produces a fixed "DEV deployment pending" message.

**Compatibility rule.** Every new behavior is opt-in. Either it reads new `Budget` fields that default to 0, or it reads a `compact` state flag that only the phone Intake handoff sets. Old ledgers, `start`/`resume`/`retire`/`recover`, `proof` and all existing tests behave exactly as before. This is required because existing tests pin the current behavior:
- `test_pm_steps` expects `Malformed PM {step}` escalation.
- `test_bb_cost` expects `json.JSONDecodeError` to be raised by `BbAgent`.
- `test_phone` expects `"Stopped at QA: needs human review."` from a `_Progress` that has no Issue context.
- `test_phone` expects the `progress` key set `{"accepted","intake","qa:1"}` and a final send with wait 40.

## Files and why

**`orchestrator/graph.py`**
- `Budget` gains `turn_tokens: int = 0`, `turn_usd: float = 0.0` (per-turn minimum), `turn_max_tokens: int = 0` and `turn_max_usd: float = 0.0` (the most one turn may spend on a provider with no spend cap).
  - `__post_init__` also rejects values that are negative, non-finite or of the wrong type.
  - It also rejects `turn_tokens > tokens`, `turn_usd > usd`, `turn_max_tokens > tokens` and `turn_max_usd > usd`, all with `ValueError("Invalid run limits")`. Without this check, a setting that refuses every turn would look valid at startup.
  - `asdict` stores the new fields in `state["limits"]`. Older ledgers without them load with the defaults.
- New `turn_refused(budget, agent, tokens, usd) -> str | None`.
  - Returns `"Below the per-turn minimum"` when `tokens < max(1, budget.turn_tokens)` or `usd < max(0.0001, budget.turn_usd)`.
  - Returns `"Below one uncapped turn"` when `getattr(agent, "caps_spend", True)` is false and `tokens < budget.turn_max_tokens` or `usd < budget.turn_max_usd`.
  - Called before every agent call: in `step` (replacing the bare `tokens <= 0 or usd < 0.0001` check, which is equivalent when the fields are 0), before each step and each repair in `pm_turns`, and in `wave`.
  - In `wave` the minimum applies to each task's share. For an uncapped provider the batch is cut to the first `n` ready tasks that the remaining allowance covers at one `turn_max` each, where `n >= 1`. If even one is not covered, the run ends `budget_exhausted` with that reason. The agent is never called.
- Overruns keep the existing terminal path (`"Provider exceeded allowance, output discarded"`). `budget_exhausted` is terminal, so the stage is never retried. The trace event already records the real tokens and dollars.
- **Compact mode** applies when `state.get("compact") is True`.
  - **Pass cap.** `state["pm_passes"]` counts full PM passes: a `pm_turns` call that starts with no `pm_accepted`. Before a third full pass the run returns `("escalate", "PM retry limit reached")`. Task-only repairs are not counted. Overflow retries and review-blocker reruns are counted.
  - **Task size.** After `tasks.parse`, more than 3 tasks or any task `goal` over 1,000 characters raises `ValueError` inside the existing `try`. That reuses the current task-repair path, which already allows one free repair and then counts against retries.
  - **Malformed replies.** In `pm_turns` the agent call is wrapped. A reply counts as malformed when the agent raises `json.JSONDecodeError`, or raises `RuntimeError` with one of bb's fixed shape messages (`Invalid role verdict`, `Invalid summary`, `Missing bb verdict`). It also counts when the result's summary is one of `backend.MALFORMED` (the ClaudeCli fixed texts for a missing or invalid structured verdict or an empty summary), or when `accept_spec`/`accept_plan` raises `ValueError`.
    - Known usage from the exception (`bb.failed_usage`, priced with `bb.price` in bb mode) is charged to the state and to the step record, with `usage_unknown` marked.
    - The first malformed reply for a step sets `record["repair"] = True` and reruns the same step once. The context gets `repair=True`, and `backend.build_prompt` turns that into a fixed instruction.
    - A second malformed reply returns `("escalate", "Malformed PM reply")`.
    - In non-compact mode the code path is unchanged: exceptions propagate and `ValueError` still gives `Malformed PM {name}`.

**`orchestrator/backend.py`**
- `ClaudeCli.caps_spend = True`. It already passes `--max-budget-usd` capped at the remaining allowance. A new test pins the argv value.
- `MALFORMED`: a frozenset of the fixed summaries `_parse` uses for an unparseable or invalid structured reply.
- `build_prompt`:
  - Intake rule: if the request would need more than about 3 task cards, or changes cloud resources, DNS, deployment workflows or secrets, return clarify with a summary that starts `SPLIT ` and asks the owner to split or move it.
  - When `context.get("compact")`: "at most 3 task cards, task goals under 1,000 characters, keep criteria verbatim".
  - When `context.get("repair")`: "Your previous reply could not be parsed or missed required parts. Return only the requested PM step in the required JSON."

**`orchestrator/bb.py`**
- `BbAgent.caps_spend = False`, because a bb thread has no per-call spend cap. No other change, so `checked_answer` still raises as the existing tests expect.

**`orchestrator/reasons.py` (new)**
- `CODES`: the 11 codes from the spec.
- `reason_code(stage, target, reason) -> str` is deterministic and checks the first match in this order:
  - target `budget_exhausted` → `budget_exhausted`
  - target `rejected` → `declined`
  - target `clarify` → `request_too_large` if the reason is `"Request too large"`, otherwise `needs_clarification`. This also covers `"Issue changed during review"`, `"PM omitted an original criterion"` and `"Possible duplicate"`.
  - target `await_dev` → `deploy_pending`
  - target `escalate`, depending on the reason:
    - starts with `"PM output too long"` → `output_overflow`
    - contains `"Malformed"`, or is `"Invalid consistency review"` or ends with `"stopped: JSONDecodeError"` → `malformed_reply`
    - is `"Consistency blockers need human review"` → `review_blocked`
    - at stage `qa`, or starts with `"CI failed"` → `qa_failed`
    - contains `"retry limit"` (case-insensitive) or is `"Invalid task plan"` → `retry_limit`
    - anything else → `interrupted`
- **Explicit unmapped list.** These stops map to `interrupted` and are pinned by the tests:
  - `"Sensitive planner output"`
  - `"Read-only role changed the workspace"`
  - `"Routing or metering changed"`
  - `"Missing consistency review"`
  - `"No runnable task"`
  - `"A task outgrew one context window"`
  - `"Task <id> changed files it does not own"`
  - `"<stage> stopped: <non-JSON exception>"`
  - `None`
- Pure function with no I/O. The return value is always in `CODES`.

**`orchestrator/phone.py`**
- **Split requests.** In `_intake`, a summary that starts with `SPLIT ` forces `stage = "clarify"` whatever the verdict was, the same way duplicate detection does. It sets `event["reason"] = "Request too large"`, strips the prefix for the owner reply and never creates an Issue. The 3-round limit still applies.
- **Compact flag.** On approval (`stage == "pm"`), `state["compact"] = True` is set before the handoff. `Journal.start` copies the prior state, so the run inherits it.
- **Budget lines.** Refactor `budget_report` into `_budget_lines(state_dir, number) -> list[str]` plus the existing wrapper, so `/budget` output is unchanged.
- **New `_last_event(state_dir, number) -> dict | None`.** Reads the journal `issue-N.sqlite3` read-only, the same way `budget_report` does. Returns the last trace event's `stage`, `target` and `reason`, or `None` if the journal is missing or unreadable.
- **Stop context.** `_Progress` gains `issue` and `state_dir`, both `None` by default.
  - Without them, behavior is unchanged, which keeps `ProgressTests` intact.
  - With them, which `_handle` sets after creating the Issue, a stop event is not sent and nothing is claimed in `progress`. It is recorded in memory as `self.stopped = (stage, target, reason_code(stage, target, reason))`.
- **New `_final(number, result, progress, state_dir) -> str`.** Fixed labels, numbers, validated URLs and codes only. `_report` itself is unchanged.
  - **Stop stage** (`result["stage"]` in `STOPPED`):
    - Take `stage`, `target` and `code` from `progress.stopped`.
    - If that is missing (for example the callback failed), use `target = result["stage"]`, and take `stage` and `reason` from `_last_event`. Compute the code with `reason_code`.
    - If the journal is also unreadable, use no stage and `reason_code(None, target, None)`.
    - Text: `"Stopped at {LABELS[stage]}: {STOPPED[target]}."`, or `"Stopped: {STOPPED[target]}."` when the stage is unknown or not in `LABELS`. Then `"Reason: {code}"`, the Issue URL, then `_budget_lines`.
  - **`await_dev`:** `_report(...)`, then `"DEV deployment pending. Operator checklist step 7 in docs/agents/PHONE.md."`, then `_budget_lines`.
  - **`await_human`:** `_report(...)`, then `_budget_lines`.
- **One send.**
  - `_handle` keeps its existing sequence: receipt `report_pending`, then `_send(token, owner, text)` with the default wait of 40, then `reported` or `await_dev`. Only the text changes, from `_report(...)` to `_final(...)`.
  - `_previews` keeps its conditional claim `UPDATE ... SET status='report_pending' WHERE id=? AND status='await_dev'`, then `_send`, then `reported`. It sends `_final(number, result, None, state_dir)`, so it needs a `state_dir` argument that `poll` passes.
  - No new `progress` keys and no new table.
- **Why there is never a second send (criterion 24):**
  - `_handle` runs at most once per Telegram update ID, because `receipts` is claimed with `INSERT OR IGNORE` before any side effect. A restarted listener ignores the update, whatever status it had reached.
  - A preview is sent only by the single winner of the conditional `UPDATE`.
  - The CLI `resume` never sends Telegram messages.
  - The in-memory `progress.stopped` sends nothing itself.
  - A crash between `report_pending` and the send leaves the receipt for manual reconciliation. It is never resent. This is the existing behavior.
- **Interrupted runs.** `progress.interrupted()` keeps its existing text. When the Issue is known, it adds `"Reason: interrupted"`, the Issue URL and the budget lines.

**`orchestrator/__main__.py`**
- `phone`:
  - `--tokens` defaults to 1,000,000 and `--usd` to 5.0, no longer required. Each can be overridden on its own.
  - New options `--turn-tokens` (default 25,000), `--turn-usd` (0.25), `--turn-max-tokens` (250,000) and `--turn-max-usd` (1.0).
- `start` gets the same four options with default 0, so runs that are not phone runs behave as before.
- `alert` gets no new options. The shared `Budget` build reads the turn fields with `getattr(args, "<name>", 0)`, so `alert` gets 0 and never raises `AttributeError`.
- `Budget` is built and validated before `phone.poll`. An invalid value raises `ValueError`, which becomes the existing `SystemExit`, and polling never starts. Invalid includes zero, negative, `nan`, `inf`, and a turn value above the run limit, such as `--usd 0.5` with the default `--turn-max-usd 1.0`. `argparse` already rejects text that is not a number.

**`docs/agents/PHONE.md`**
- New sections:
  - **Quick start:** prerequisites, secrets and environment, the start command with default limits, first text and voice request, the meaning of each reply, `/budget`, how to stop.
  - **Phone run limits:** run defaults, per-turn minimum, uncapped turn maximum, the rule that turn values may not exceed the run limits (with the defaults the smallest valid run limits are `--usd 1` and `--tokens 250000`, unless the turn options are lowered too), and overrun behavior.
  - **Compact planning and request size.**
  - **Stop messages and reason codes:** a table of the 11 codes, an "unmapped" row explaining that the stops listed under `reasons.py` above are shown as `interrupted` and need operator review, a note that `Issue changed during review` shows as `needs_clarification`, and the fallback format `"Stopped: …"`.
  - **DEV deployment pending.**
  - **Live acceptance checklist:** numbered steps covering AWS and DEV prerequisites owned by the Platform, SRE & Load Lead, the exact message to send, the expected replies per stage, the artifacts to collect and redaction rules. Step 7 is the DEV-pending step.
- The Verification section names the offline end-to-end tests.
- Role names only.

**New tests** (new files only, offline):
- `test_phone_e2e.py`
- `test_turn_budget.py`
- `test_pm_compact.py`
- `test_reasons.py`
- `test_phone_stop.py`
- `test_phone_limits.py`
- `test_dev_preview.py`

## Shared interfaces

- `graph.Budget(tokens, usd, retries=2, seconds=300, turn_tokens=0, turn_usd=0.0, turn_max_tokens=0, turn_max_usd=0.0)` raises `ValueError("Invalid run limits")`, including when a turn value exceeds the run limit.
- `graph.turn_refused(budget, agent, tokens: int, usd: float) -> str | None`.
- Agent attribute `caps_spend: bool`, read with `getattr(agent, "caps_spend", True)`.
- `state["compact"]: bool` and `state["pm_passes"]: int`, both optional.
- PM context keys `compact: bool` and `repair: bool`.
- `backend.MALFORMED: frozenset[str]`.
- `reasons.CODES: tuple[str, ...]` and `reasons.reason_code(stage: str | None, target: str, reason: str | None) -> str`.
- `phone._budget_lines(state_dir: Path | None, number: int) -> list[str]`.
- `phone._last_event(state_dir: Path | None, number: int) -> dict | None`.
- `phone._final(number: int, result: dict, progress: _Progress | None, state_dir: Path | None) -> str`.
- `phone._previews(db, token, owner, recheck, state_dir=None)`.
- Intake reply contract: a summary prefix `SPLIT ` means clarify with the reason `"Request too large"`.

## Risks and edge cases

- An uncapped provider can still overrun within one turn. The guard only refuses to start a turn when the allowance cannot cover the configured maximum. The overrun then ends the run at once and the real amount is reported. The turn-maximum defaults are planning values the owner can tune. They are not derived from measured runs.
- The split rule depends on the Intake model's judgment. Tests prove the plumbing (no Issue, no PM spend), not live accuracy.
- Charging usage from a caught `JSONDecodeError` must not double-count with `finish_node`. The exception is consumed inside `pm_turns`, so `finish_node` never sees it.
- A Telegram failure on the final send loses that message, because the receipt was already moved to `report_pending`. This is the existing at-most-once choice. The owner can still use `/budget`, and the operator reconciles the receipt.
- `_budget_lines` and `_last_event` read the journal after `graph.run` has saved it. In the `_handle` flow the final message is built after `run_issue` returns, so the journal is complete.
- Unmapped escalations are shown as `interrupted`. The list is explicit in the tests and in `PHONE.md`. New graph reasons should be added to `reason_code`, its tests and the table.
- The `"Stopped at …"` first line keeps its existing wording, so older notification tests and owner habits still match.

## Verification per criterion

1. Doc review of the Quick start order. `test_phone_limits` asserts that the documented command and defaults match the CLI.
2. `test_phone_e2e` text path:
   - Drives `phone._handle` with the Telegram transport, `_gh`, `repository`, `check_origin`, `verify_product` and `_project` patched, so the real `_create_issue` runs. Uses a scripted agent, and `run_issue` runs the real `graph.run` with a fixture delivery and journal in a temporary state directory.
   - Asserts the posted Issue payload labels `{"ai-agent","phone-triggered"}`, the stage order and one final message containing the preview URL, the PR URL, `QA PASS` and the budget lines.
3. `test_phone_e2e` voice path: the same flow with the Telegram file download and the transcription HTTP call patched to return a scripted transcript.
4. `test_turn_budget`: below the minimum on tokens, then on dollars. The run ends `budget_exhausted` with zero agent calls.
5. `test_turn_budget`: the `ClaudeCli.build_argv` `--max-budget-usd` value is at most the remaining allowance.
6. `test_turn_budget`: an agent with `caps_spend=False` and remaining allowance below `turn_max` is never called. The wave batch is cut.
7. `test_turn_budget`: an overrun turn ends the run `budget_exhausted`, its output is not stored, and the trace event holds the real amounts. `test_phone_stop` shows them in the stop message's budget lines.
8. `test_turn_budget`: a scripted #88 run (PM spends past the limit) gives one PM call, then `budget_exhausted`.
9. `test_phone_limits`: `main()` with patched argv and `phone.poll` uses 1,000,000 tokens and $5. `--tokens` and `--usd` each override independently.
10. `test_phone_limits`: zero, negative, `nan`, non-numeric values and `--usd 0.5` with the default turn maximum never call `poll`. `test_turn_budget` also covers `Budget` rejecting turn values above the run limits.
11. `test_phone_e2e` and `test_phone_stop`: a scripted Intake `SPLIT` reply for a large request means no Issue POST and no PM call.
12. Same as 11 with an infrastructure request. `test_pm_compact` asserts the Intake prompt text contains the infrastructure rule.
13. A short request passes Intake unchanged and the Issue is created.
14. `test_pm_compact`: 4 task cards, or a goal over 1,000 characters, is rejected in compact mode. 3 cards with verbatim criteria are accepted. In non-compact mode 4 cards are still accepted.
15. `test_pm_compact`: one `JSONDecodeError`, then a valid reply, continues the run with exactly 2 calls for that step.
16. `test_pm_compact`: two malformed replies give `escalate` with the reason `"Malformed PM reply"`, and there is no third call. A bb-style `JSONDecodeError` carrying `known_tokens` is charged. `test_reasons` maps the reason to `malformed_reply`.
17. `test_pm_compact`: two failed full passes give `"PM retry limit reached"` and never start a third pass. `test_reasons` maps it to `retry_limit`.
18. `test_pm_compact`: a scripted #68 run where the reviewer returns `OK` goes to `dev` with no escalation.
19. `test_dev_preview`: `Delivery._preview` with `_api` stubbed returns the URL only for a matching SHA, a `success` state and the configured origin.
20. `test_phone_stop`: an `await_dev` result gives the "DEV deployment pending" message naming step 7, with no preview URL.
21. `test_dev_preview`: an older SHA, a different origin or a `failure` state gives `""`, and `_previews` sends nothing.
22. `test_phone_stop`:
    - The stop message contains the stage, outcome, code, Issue URL and budget lines.
    - With no `progress.stopped`, the fallback uses the last journal event.
    - With an unreadable journal, it sends `"Stopped: …"` with a code.
    - `test_reasons` pins the explicit unmapped list and the `Issue changed during review` → `needs_clarification` case.
23. `test_phone_stop` and `test_phone_e2e`: a scripted summary containing `sk-…` and arbitrary text appears in no sent message.
24. `test_phone_stop`:
    - Redelivering the same update to `_handle` and to a fresh `poll` on the same database sends nothing more.
    - A second `_previews` pass after `reported` sends nothing.
    - The `progress` table gets no `final` or `preview` keys.
25. Doc review of the checklist contents.
26. Run the full commands from `AGENTS.md`: the ruff check, unittest discovery (including the unchanged `test_phone` key-set and wait assertions), `python -B -m orchestrator proof` and the node test.
