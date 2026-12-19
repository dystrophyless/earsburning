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

## Revision for criteria 27–43

UI: none

### Approach

1. **Malformed verdict (27).** `ClaudeCli._parse` checks the verdict by structure. Any missing, null, non-string, unhashable, overlong or unknown verdict returns the fixed `"Agent returned an invalid verdict."`, which is added to `MALFORMED`. The existing compact repair path handles it.
2. **Private diagnostics (28–30).** The new `orchestrator/diagnostics.py` writes records made only of allowlisted values:
   - `where` from `OPERATIONS`;
   - `code` from `CODES`;
   - `error_type` from `ERROR_TYPES`, otherwise `"other"`;
   - a numeric `status`;
   - `detail` from `GITHUB_LABELS`.

   The private directory is set once with `configure`. Each failure is recorded exactly once, where it happens, through `record_once`, and wrappers keep the mark with `carry`. The log is owner-only on POSIX and on Windows; if that cannot be guaranteed, records go to stderr only.
3. **Preflight and authorization (31–33).** The new `orchestrator/preflight.py` runs the fixed list. The authorized account is `delivery.gate_login(root)`, read at runtime from the standing gate file; a missing or ambiguous value fails closed. Identity mismatches raise `delivery.Unauthorized`. The product HTTPS transport is rejected.
4. **Receipt codes (34).** `PhoneError` carries a fixed code. The new `receipt_reasons` table records it, and a `received` receipt moves to `error`.
5. **Public text (35–36).** A new `PUBLIC_BLOCK` pattern and a `USERINFO` pattern apply only to `_public` (Intake text), with a wider whitelist. `PRIVATE` and the SLO alert route guard are unchanged.
6. **Independent QA status (37–39).** The new optional `Delivery.attest(pr_url, sha)`:
   - `Unauthorized` or a PR or head mismatch gives `refused`;
   - it reads every page of existing statuses and posts at most once;
   - an operational error gives `failed`.

   The graph calls it after `publish` only for compact runs, and only when the delivery object has it. `publish` is unchanged.
7. **Preview lookup (40–41).** The existing `_preview` and `recheck` are unchanged. The new optional `Delivery.preview_for(sha)` finds the deployment for that exact SHA, and the new `Delivery.superseded(sha)` reports a later deployment of another SHA. The revised paths use them only when `recheck` returns no preview.
8. **Docs (42).**

### Files and why

**`orchestrator/backend.py`**
- In `_parse`, right after reading `verdict`, compute `valid = isinstance(verdict, str) and verdict in ALLOWED_VERDICTS[stage]`, with the `isinstance` test first so an unhashable value never reaches the set.
- If it is not valid, return `_result("fail", "Agent returned an invalid verdict.", tokens, cost)`.
- Remove the old `Invalid verdict {verdict!r}` branch.
- Add the new summary to `MALFORMED`.

**`orchestrator/graph.py`**
- In `deploy_dev`, keep `delivery.publish(proof, digest)` unchanged. Then:
  - If `state.get("compact")` is true, `callable(getattr(delivery, "attest", None))`, and the result has `pr_url` and `sha`, set `status = delivery.attest(pr_url, sha)`. Otherwise `status = "skipped"`.
  - Store `status` in `state["qa_status"]` and `state["pending"]["qa_status"]`.
  - `"refused"` returns `("escalate", "Independent QA status refused")`.
  - `"failed"` sets `dev_url=""` and returns `("await_dev", "Independent QA status not posted")`.
  - Otherwise, if `dev_url` is empty, `status` is `"posted"` or `"exists"`, and `callable(getattr(delivery, "preview_for", None))`, set `dev_url = delivery.preview_for(sha)`.
  - If `dev_url` is set and `callable(getattr(delivery, "superseded", None))`, store `state["dev_superseded"] = bool(delivery.superseded(sha))`.
  - Routing is otherwise unchanged.

**`orchestrator/reasons.py`**
- Add the escalate reason `"Independent QA status refused"` → `deploy_pending`.

**`orchestrator/diagnostics.py` (new)**
- **`OPERATIONS`** (frozenset):
  - `telegram:getUpdates`, `telegram:sendMessage`, `telegram:getFile`, `telegram:download`, `telegram:other`;
  - `openrouter:transcribe`;
  - `github:user`, `github:issues`, `github:issue`, `github:pulls`, `github:pull`, `github:statuses`, `github:deployments`, `github:deployment_statuses`, `github:check_runs`, `github:git_ref`, `github:repo`, `github:attest`, `github:other`;
  - `git:fetch`, `git:push`, `git:ls-remote`, `git:rev-parse`, `git:worktree`, `git:status`, `git:commit`, `git:other`;
  - `ssh:auth`, `docker:inspect`, `docker:run`, `gitleaks:scan`, `command:other`;
  - `preflight:<check>` for the 8 checks;
  - `dispatch`;
  - `cli:phone`, `cli:start`, `cli:resume`, `cli:trace`, `cli:retire`, `cli:recover`, `cli:alert`, `cli:proof`, `cli:roles`, `cli:bb-check`, `cli:other`.
- **`CODES`** (frozenset):
  - `failed`, `exception`, `unauthorized`;
  - the 8 preflight checks;
  - the 9 receipt codes;
  - the attest checks `pr_url`, `state`, `draft`, `base`, `head_repo`, `head_ref`, `head_sha`, `branch_ref`.
- **`ERROR_TYPES`** (frozenset):
  - built-in and standard-library types: `RuntimeError`, `ValueError`, `KeyError`, `TypeError`, `IndexError`, `AttributeError`, `OSError`, `PermissionError`, `FileNotFoundError`, `TimeoutError`, `ConnectionError`, `UnicodeError`, `JSONDecodeError`, `CalledProcessError`, `TimeoutExpired`, `SubprocessError`, `HTTPException`, `Error`, `IntegrityError`, `OperationalError`;
  - project types: `PhoneError`, `PreflightError`, `Unauthorized`, `ProviderLimit`.
  - Any other class name is recorded as `"other"`.
- **`GITHUB_LABELS`** is `("Not Found", "Bad credentials", "Requires authentication", "Resource not accessible by integration", "Must have push access", "Validation Failed", "API rate limit exceeded", "Server Error", "other")`.
- **`github_detail(stderr: bytes) -> (int | None, str)`** returns the first `HTTP (\d{3})` match and the first label found as a substring, otherwise `"other"`.
- **`operation(args) -> str`** always returns a member of `OPERATIONS`.
  - For `gh api`, strip the `repos/<repo>/` prefix and the query, then match:
    - `^user$` → `github:user`
    - `^issues$` → `github:issues`
    - `^issues/\d+$` → `github:issue`
    - `^pulls$` → `github:pulls`
    - `^pulls/\d+$` → `github:pull`
    - `^statuses/[0-9a-f]{40}$` and `^commits/[0-9a-f]{40}/statuses$` → `github:statuses`
    - `^deployments$` → `github:deployments`
    - `^deployments/\d+/statuses$` → `github:deployment_statuses`
    - `^commits/[0-9a-f]{40}/check-runs$` → `github:check_runs`
    - `^git/ref/heads/.+$` → `github:git_ref`
    - empty → `github:repo`
    - anything else → `github:other`
  - For `git`, map the allowlisted subcommand, otherwise `git:other`.
  - `ssh` → `ssh:auth`. `docker image inspect` → `docker:inspect`. `docker run` → `docker:run`. `gitleaks` → `gitleaks:scan`. Anything else → `command:other`.
- **`configure(state_dir)`** sets the default directory.
- **`record(where, code, *, error_type=None, status=None, detail=None, state_dir=None) -> Path | None`:**
  - `where` not in `OPERATIONS` and `code` not in `CODES` become `"invalid"`.
  - An `error_type` not in `ERROR_TYPES` becomes `"other"`.
  - `status` must be an int from 100 to 599.
  - `detail` must be in `GITHUB_LABELS`.
  - Anything else is dropped. Add a UTC ISO `time`.
  - Write the JSON line to stderr once.
  - Append it to `(state_dir or configured)/diagnostics.log` only if `_private` is true. If the file would exceed 1 MiB, drop the oldest lines and rewrite through a private temporary file with `os.replace`.
  - Swallow internal errors.
- **`_private(path) -> bool`:**
  - **POSIX:** `os.open(..., 0o600)` and verify `st_mode & 0o077 == 0`.
  - **Windows:** on creation, run `icacls <path> /inheritance:r /grant:r <USERDOMAIN>\<USERNAME>:(F)` as a list of arguments. Verify that `icacls <path>` lists only that principal.
  - On failure, delete the file and return `False`.
- **Marks:** `mark`, `marked`, `carry(source, target)`, and `record_once(error, where, code, **kw)`. `record_once` takes `error_type` from `type(error).__name__` unless one is given, and records and marks unless the error is already marked.
- **`default_dir()`** returns the repository `.runs`.

**`orchestrator/delivery.py`**
- **`command`:** on a non-accepted return code, build the existing `RuntimeError` and call `record_once(err, operation(args), "failed", status, detail)`. For `gh`, status and detail come from `github_detail(stderr)`. Then raise it. Output is never echoed.
- **`class Unauthorized(RuntimeError)`** has a `check` attribute: `gate_login`, `transport`, `agent_login`, `api_login`, `ssh_login`, `commit_identity` or `origin`.
- **`gate_login(root) -> str | None`:** exactly one `status["creator"]["login"] != "<login>"` match in `infra/standing/deploy.py`, where the login matches `[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?`. Otherwise `None`.
- **`verify_identity(cwd, repo)`:** the unchanged body of `Delivery._identity`, which now calls it.
- **`verify_authorized(root)`:**
  - Raises `Unauthorized(check)` on any mismatch: product transport, a missing gate login, an `EB_AGENT_LOGIN` that differs from the gate login, a `gh api user` login that differs, an SSH greeting for another login, a different commit identity, or a different origin.
  - A `require` mismatch inside the extracted checks becomes `Unauthorized` through `carry`.
  - A `command` exit failure propagates as the marked operational `RuntimeError`.
- **`Delivery.attest(pr_url, sha) -> str`:**
  - An invalid `pr_url` or `sha` records `github:attest` / `pr_url` and returns `"refused"`.
  - `verify_authorized`: `Unauthorized` gives `record_once(e, "github:attest", "unauthorized")` and returns `"refused"`.
  - Re-read `pulls/{n}` and `git/ref/heads/{branch}`. A miss on `state`, `draft`, `base`, `head_repo`, `head_ref`, `head_sha` or `branch_ref` records that code and returns `"refused"`.
  - Read all pages of `commits/{sha}/statuses?per_page=100` with `--paginate --slurp`, flattened. A `success` with context `earsburning/independent-qa` created by the gate login gives `"exists"`.
  - Otherwise POST `statuses/{sha}` with exactly `{"state": "success", "context": "earsburning/independent-qa", "description": "Graph QA passed on this exact commit"}` and return `"posted"`.
  - Any other `RuntimeError`, `ValueError` or `KeyError` gives `record_once(e, "github:attest", "failed")` and returns `"failed"`.
  - No POST on refused or failed paths. Never raise.
- **`Delivery.preview_for(sha) -> str` (new; `_preview` is unchanged):**
  - Return `""` unless `EB_DEV_URL` matches the same rule `_preview` uses.
  - Query `deployments?environment=dev&sha={sha}&per_page=10` and take the highest-id row with a matching `sha` and environment `dev`.
  - Read `deployments/{id}/statuses?per_page=1`. Return the URL only for `success` with `environment_url == EB_DEV_URL`, otherwise `""`.
- **`Delivery.superseded(sha) -> bool`:** true when `deployments?environment=dev&per_page=1` returns a row with a different SHA and a higher id than the row `preview_for` found for `sha`. A failed read returns `False`.
- `_preview`, `recheck` and `publish` keep their exact behavior and signatures and never post a status.

**`orchestrator/preflight.py` (new)**
- **`CHECKS`** is `("check_image", "tools", "roles", "agent_identity", "github_account", "ssh_account", "clean_checkout", "baseline")`.
- **`PreflightError(check)`.**
- **`run(root, mode, *, baseline, seconds, call=delivery.command, which=shutil.which)`:** each check runs in a `try`. On failure: `err = carry(inner, PreflightError(name))`, then `record_once(err, f"preflight:{name}", name)`, then raise.
  - `check_image`: `EB_CHECK_IMAGE` is set and `docker image inspect` succeeds. Never pull.
  - `tools`: docker and gitleaks are on PATH.
  - `roles`: the bb catalog, or `claude` on PATH when `bb.live_routes()` is set.
  - `agent_identity`: `trusted_identity()`, plus `gate_login(root)` equals `EB_AGENT_LOGIN`.
  - `github_account`: the `gh api user` login equals the gate login.
  - `ssh_account`: not the product transport, and `verify_identity` passes.
  - `clean_checkout`: `git status --porcelain` is empty.
  - `baseline`, only with `baseline=True`: fetch `main`, require `HEAD == origin/main`, then `checks.verify` with every exit code 0.
- No agent call and no GitHub write.

**`orchestrator/phone.py`**
- **Public-text check.**
  - `PRIVATE` stays byte-identical, so the SLO alert route guard (`if PRIVATE.search(event["route"])`) is unchanged.
  - New `PUBLIC_BLOCK` holds: `gh[pousr]_`, `github_pat_`, `sk-[A-Za-z0-9_-]{8,}`, `AKIA[0-9A-Z]{16}`, `\d{6,}:[\w-]{20,}`, `bearer\s+\S+`, `-----BEGIN`, email addresses, IPv4 addresses, and `(?<![\w-])(?=[A-Za-z0-9]*\d)(?=[A-Za-z0-9]*[A-Za-z])[A-Za-z0-9]{32,}(?![\w-])`.
  - New `USERINFO = (?i)(?:\b[a-z][a-z0-9+.\-]*:)?//[^/\s?#]*@`.
  - `_public` uses `PUBLIC_BLOCK`, `USERINFO` and `graph.SECRET` instead of `PRIVATE`. It keeps the `\w` requirement and the 1,500-character limit. Its whitelist adds `# " \` [ ] @ = & *`.
  - `_public` is used only for Intake request text and the Intake summary.
- **Receipt codes.**
  - `PhoneError(message, code=None)`.
  - `RECEIPT_CODES` holds the nine codes, set at the raise sites:
    - invalid update ID → `invalid_update`
    - unsafe text → `unsafe_text`
    - voice errors → `voice_failed`
    - pending-Intake mismatch → `intake_conflict`
    - clean checkout and project lookup errors → `intake_failed`
    - `_gh` failure → `github_failed`
    - `_create_issue` verification failure → `issue_unverified`
    - dispatch halt → `dispatch_halted`
  - A missing code falls back to `dispatch_halted`.
  - `receipt_reasons (id INTEGER PRIMARY KEY, code TEXT)`.
  - `_fail(db, uid, code)` records the code and moves a `received` receipt to `error`. `_handle` calls it before each `PhoneError` reply, and with `intake_failed` for the Intake "stopped" and "limit" replies.
- **Diagnostics.**
  - `poll` calls `diagnostics.configure(state_dir)`.
  - `_telegram` calls `record_once(err, "telegram:<known method or other>", "failed", status=…)`. The file download uses `telegram:download`.
  - `_gh` calls `record_once(err, operation(("gh", "api", *args)), "failed", status, detail)`.
  - Voice transcription calls `record_once(err, "openrouter:transcribe", "voice_failed", status=…)`.
  - Conversions to `PhoneError` use `carry`.
  - `_handle` calls `record_once(exc, "dispatch", code)` for a `PhoneError` with a failure code (`voice_failed`, `intake_failed`, `github_failed`, `issue_unverified`, `preflight_failed`, `dispatch_halted`), and code `exception` otherwise.
  - Never pass exception text, bodies, owner text or transcripts.
- **Preflight.** `poll(..., preflight=None)` and `_handle(..., preflight=None)`: call it immediately before `_create_issue`. On `PreflightError` as `e`, send `f"Preflight failed: {e.check}. No Issue was created. Fix the runner and send the request again."`, call `_fail(..., "preflight_failed")` and make no Issue call.
- **Superseded preview.** `_final` adds `"DEV may now serve a newer revision."` after the preview line when `result.get("dev_superseded") is True`.

**`orchestrator/__main__.py`**
- **`main()`:** call `diagnostics.configure(RUNS)` first.
- **`phone`:** call `preflight.run(..., baseline=True)` before `phone.poll`. On `PreflightError`, exit with `SystemExit(f"Preflight failed: {e.check}. Private diagnostic in .runs/diagnostics.log.")`. Pass `preflight=lambda: preflight.run(..., baseline=False)` to `poll`.
- **`live()`:** at `await_dev` and on a preview recheck, keep calling `delivery.recheck(pr_url, sha)` as now. If it returns `""`, use `url = delivery.preview_for(sha)`. When a URL is found, set `state["dev_superseded"] = delivery.superseded(sha)`. Never call `attest`. `report()` adds `qa_status` and `dev_superseded`.
- **Error exit:** call `record_once(error, "cli:<known command or other>", "exception")`, then print `"Stopped ({type}). Check prerequisites and private trace. Private diagnostic in .runs/diagnostics.log."`. The existing pass-through messages stay, and raw text never reaches stdout.

**`docs/agents/PHONE.md`**
- **Quick start:**
  - the preflight list and when it runs;
  - the GitHub API account and the SSH transport must both be the authorized AI workflow account (the one the standing DEV gate accepts);
  - the product HTTPS transport is not supported for phone runs;
  - a dirty runner checkout stops Intake in bb mode;
  - private diagnostics (fixed vocabulary, owner-only, stderr fallback);
  - use short commit SHAs.
- **Public-text section:** URLs with credentials are rejected.
- **Receipt reason codes table.**
- **Independent QA status section.**
- **Stop code table:** add `Independent QA status refused` → `deploy_pending`.
- **Live checklist:**
  - a preflight step;
  - a step 7 note on a refused or failed QA status;
  - resuming a stuck receipt after the environment is fixed: inspect the receipt and the `phone-update-<id>` marker, then `python -m orchestrator resume ISSUE`;
  - the superseded line.
- No account names or absolute paths.

**Test files.** Every existing test is preserved and no test file that exists on this branch is changed. That includes tests on `main` and tests added earlier on this branch, such as `test_dev_preview.py`, `test_pm_compact.py`, `test_reasons.py` and `test_phone_e2e.py`. New assertions go only in new modules:
- `test_cli_verdicts.py`
- `test_graph_attest.py`
- `test_diagnostics.py`
- `test_attest.py`
- `test_preview_for.py`
- `test_preflight.py`
- `test_public_text.py`
- `test_receipt_codes.py`
- `test_phone_diagnostics.py`
- `test_cli_diagnostics.py`
- `test_phone_doc.py`

### Shared interfaces

- `backend.MALFORMED` now also contains `"Agent returned an invalid verdict."`.
- `diagnostics`:
  - `OPERATIONS`, `CODES`, `ERROR_TYPES` and `GITHUB_LABELS`
  - `operation(args) -> str`
  - `github_detail(stderr) -> (int | None, str)`
  - `configure(state_dir)`
  - `record(where, code, *, error_type=None, status=None, detail=None, state_dir=None)`
  - `record_once(error, where, code, **kw)`
  - `mark`, `marked`, `carry`
  - `default_dir()`
- `delivery`:
  - `Unauthorized(check)`
  - `gate_login(root)`
  - `verify_identity(cwd, repo)`
  - `verify_authorized(root)`
- `Delivery`:
  - `attest(pr_url, sha) -> "posted" | "exists" | "refused" | "failed"`
  - `preview_for(sha) -> str`
  - `superseded(sha) -> bool`
  - `_preview`, `recheck` and `publish` are unchanged.
- The graph and `live()` detect `attest`, `preview_for` and `superseded` with `callable(getattr(delivery, name, None))`.
- `preflight`: `CHECKS`, `PreflightError(check)`, `run(...)`.
- `phone`:
  - `PhoneError(message, code=None)`, `RECEIPT_CODES`, `_fail`
  - `poll(..., preflight=None)` and `_handle(..., preflight=None)`
  - `PUBLIC_BLOCK` and `USERINFO`
  - `PRIVATE` is unchanged.
- State keys `qa_status` and `dev_superseded` are optional.
- **Invariants checked by tests:**
  - `set(preflight.CHECKS) <= diagnostics.CODES`
  - `set(phone.RECEIPT_CODES) <= diagnostics.CODES`
  - every `preflight:<check>` operation is in `OPERATIONS`

### Risks and edge cases

- **Trust boundary.** Automated attestation is limited to phone runs, the gate-accepted SSH account and the exact reviewed head SHA. Production stays human-gated. See ADR 0011.
- **Gate-file coupling.** If the gate file changes its comparison format, `gate_login` returns `None`, and preflight and `attest` fail closed with `refused`.
- **Draft PRs.** The graph never changes a PR's draft state. A draft PR gives `refused` and a `deploy_pending` stop.
- **Status before CI.** If the status is posted before CI finishes, the gate fails at that moment. It also runs on `workflow_run` completion and finds the status then.
- **Two preview lookups.** The old `_preview` (latest deployment only) and `preview_for` (by SHA) coexist. The revised paths use `preview_for` only when `recheck` returns nothing, so the old contract and its tests still hold.
- **Diagnostics lose detail by design.** Unknown endpoints and exception types show as `other`.
- **Windows `icacls`** depends on `USERDOMAIN` and `USERNAME`. A failure falls back to stderr only.
- **Full commit SHAs** (40 hex characters) are still rejected as random strings in Intake text. The SLO route guard keeps its stricter `PRIVATE` pattern.
- **Pagination cost.** A long status history costs several API pages per `attest`. This happens once per phone run.

### Verification per criterion

Criterion numbers count the spec's acceptance bullets from the top. 27–42 are the revision bullets, and 43 is the drafted bullet above.

- **27** "In compact mode, a Claude CLI PM reply whose structured verdict is missing, null or not allowed…" — `test_cli_verdicts.py`:
  - The real `_parse` returns the fixed result for a missing verdict, `null`, a 200-character string, a list, a dict, `123` and an unknown string. Tokens and cost are kept.
  - A compact graph run fed those results repairs once and continues on a valid reply. Twice gives `Malformed PM reply` (`malformed_reply`) and no new full pass.
- **28** "Any failure that stops the listener, a run dispatch, a Telegram call or a GitHub call writes one private diagnostic record…" — `test_diagnostics.py` and `test_phone_diagnostics.py`. Each complete path gives exactly one stderr line and one log line: a Telegram 502, a `gh` `HTTP 404 Not Found` during Issue creation that is caught again at dispatch, and a voice HTTP failure.
- **29** "Diagnostic records never contain the bot token, GitHub or provider credentials, secret-like strings…" — `test_diagnostics.py`:
  - `where` and `code` values such as `sk-abcdefgh`, `ghp_abcdefghij`, `hello` and `password123` become `invalid`.
  - An exception class dynamically named `ghp_abcdefghij`, `hello` or an owner word is recorded as `error_type: "other"` in both stderr and the log.
  - A non-label `detail` is dropped.
  - `test_phone_diagnostics.py`: a failure carrying a token, owner text, a transcript and a body leaves none of them in either destination.
  - Owner-only access is checked on POSIX through the mode and on Windows through a stubbed `icacls`. A failed verify gives stderr only and no file.
- **30** "When a command exits on an error, it still prints a fixed message, and that message names where the private diagnostic was written…" — `test_cli_diagnostics.py`: a subprocess run with a forced error prints the fixed message naming `.runs/diagnostics.log`, with no raw text on stdout and exactly one record in each destination.
- **31** "Before Telegram polling starts, the phone listener checks every prerequisite a run needs…" — `test_preflight.py`: each check fails in turn and is named, and both command and non-command failures give exactly one record in each destination. `test_cli_diagnostics.py`: `phone` exits before `poll`.
- **32** "Before each Issue creation, the listener repeats every preflight check except the baseline verification…" — `test_receipt_codes.py`: a failing preflight stub in `_handle` sends the fixed reply, makes no Issue POST and records `preflight_failed`.
- **33** "A negative case reproduces #266: with the check image setting missing, or with the SSH transport account different…" — `test_preflight.py` covers a missing `EB_CHECK_IMAGE`, an SSH greeting for another login, `product-https`, an agent login that differs from the gate login, and a missing or ambiguous gate login. `test_receipt_codes.py` runs the first two through `_handle` and confirms that no Issue is created.
- **34** "Every Telegram update that ends in an error reply records a reason code from the fixed receipt list…" — `test_receipt_codes.py`: each error path records its code. No receipt stays at `received`, and a `running` receipt is kept.
- **35** "Ordinary technical requests pass the public-text check…" — `test_public_text.py`: `#266`, quotes, backticks, `[ ]`, `https://example.org/a`, `@reviewer`, a 30-character identifier, `1234567`, "token" in prose and `[sound effect]` all pass.
- **36** "Secret patterns still fail the public-text check: GitHub tokens, `sk-` API keys…" — `test_public_text.py`:
  - Through `_handle`, each secret pattern and each of `https://credential@example.com/path`, `https://a:b@example.com`, `https://user%40x@example.com/p`, `HTTPS://A:B@X.ORG` and `//tok@example.com/x` is rejected with no Issue POST.
  - `PRIVATE` is unchanged and still rejects SLO routes with long identifiers, `@` or `://`.
- **37** "After the graph's own QA passes and the PR is published, the graph posts one success commit status…" — `test_attest.py`: through the real `verify_authorized`, one POST with the fixed body. `test_graph_attest.py`: compact runs call `attest` once. Non-compact runs and two-argument `publish` fixtures never call it, and `proof()` is unchanged.
- **38** "The status is never posted in these cases: the PR is closed or a draft…" — `test_attest.py`:
  - Through the real `verify_authorized`, these give `refused`, no POST and one `unauthorized` record: a wrong API login, a wrong SSH login, `product-https`, an agent login that differs from the gate login, and a missing gate login.
  - PR mismatches give `refused` with their code.
  - A `gh api user` exit failure gives `failed`.
  - `test_graph_attest.py`: `refused` gives `escalate` with code `deploy_pending`.
- **39** "The status is posted at most once per head SHA…" — `test_attest.py`: an authorized success on page 2 of the statuses gives `exists` with no POST, and a POST error gives `failed` with one record in each destination. `test_graph_attest.py`: `failed` gives `await_dev`. `test_cli_diagnostics.py`: a `live()` resume never calls `attest`.
- **40** "The preview check finds the DEV deployment for the PR head SHA even when a later deployment of another SHA is the latest one…" — `test_preview_for.py`: `preview_for` finds our SHA behind a later deployment of another SHA, and counts only with `success` at the configured origin. `test_graph_attest.py` and `test_cli_diagnostics.py`: the revised paths call `preview_for` only when `recheck` returns `""`. The existing `test_dev_preview.py` call sequence still passes unchanged.
- **41** "When a later deployment of a different SHA exists, the preview reply adds a fixed line…" — `test_preview_for.py`: `superseded` is true or false as expected. `test_receipt_codes.py`: `_final` adds the line only when `dev_superseded` is true.
- **42** "The Quick start and the live-run checklist state three things without naming personal accounts or local paths…" — `test_phone_doc.py`.
- **43** (the drafted bullet) "The revision changes no existing test file…" — the `AGENTS.md` commands pass, and the branch diff shows changes only to non-test files and to the new test modules listed above.
