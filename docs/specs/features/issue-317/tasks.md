### text-rules
- Goal: Create the `orchestrator.bridge` package with the text rules and every fixed Telegram reply. Follow plan.md "Text rules (`bridge/textsafety.py`)" exactly.
  - `textsafety.py` provides `check_input(raw) -> "too_long"|"unsafe"|None`, `has_secret`, `is_forbidden_action`, `is_approval` and `is_confirmation`.
  - `messages.py` provides `STOP_REASONS` (the ten stop reasons in plan.md) and `text(key: str, **fields) -> str` for every key listed there.
  - Fields: `accepted(day, number, preview)`; `voice_confirm(text)`; `issue_created(url)`, `pr_opened(url)`, `checks_passed(url)`, `checks_failed(url)`, `merged(url)`, `closed(url)`; `stopped(reason)`, which maps a code to a fixed phrase; `design_caption(index, total, name)`. All other keys take no fields.
  - `voice_confirm` says to reply "yes" or "да". `approval_hint` says to reply "approve" or "одобряю". `unrelated` says to send it after this request ends or after `/cancel`. `not_ready`, `request_ended`, `voice_expired` and `stale_reply` say the message was not delivered and can be sent again. `cancel_pending` says stopping is not yet confirmed; `cancel_stuck` says to check the computer and send `/cancel` again.
  - Rules: Python 3.11+, standard library only, Ruff 0.14.14, small functions. Replies never include file paths or internal errors.
- Files: orchestrator/bridge/__init__.py, orchestrator/bridge/textsafety.py, orchestrator/bridge/messages.py, orchestrator/test_bridge_safety.py
- Depends: none
- Criteria: 8, 9, 11, 12, 24, 26, 27, 28, 29, 30, 31, 32, 53
- Tests: a table with every string and category named in criteria 26–32; 1,500 against 1,501 characters including trailing line breaks; English and Russian forbidden actions, plus harmless "merge sort" prose; approval and confirmation are whole-message only; every message key renders.

### telegram-client
- Goal: Write the Telegram Bot API client in `orchestrator/bridge/telegram.py`, following plan.md "Telegram (`bridge/telegram.py`)".
  - Use `urllib` behind an injectable `transport(url, body, headers, timeout) -> (status, bytes)`.
  - `send_file` uses `sendDocument` with multipart. `download` uses `getFile` and enforces `max_bytes`.
  - `split_text` counts UTF-16 units, prefers line boundaries and never splits a character. Joining the parts gives the input back.
  - Errors are fixed text raised `from None`, so neither the token nor a response body appears.
  - Wait out one definite 429 (`retry_after`, at most 60 s). Never repeat any other send.
  - Do not create `bridge/__init__.py`; the text-rules task owns it. Rules: Python 3.11+, standard library only, Ruff 0.14.14, no network in tests.
- Files: orchestrator/bridge/telegram.py, orchestrator/test_bridge_telegram.py
- Depends: none
- Criteria: 8, 14, 35
- Tests: splitting keeps order and content, including emoji; failures hide the token; one 429 retry and no retry otherwise; oversized download refused.

### watchdog-phone-records
- Goal: Teach `orchestrator/watchdog.py` about phone records, following plan.md "Watchdog".
  - Add `mark_phone(store, project, thread) -> work` (under the store lock; sets `record["phone"] = True`; reuses a record that already belongs to the thread).
  - Add `phone_record(store, work) -> dict|None`, `phone_owner(store, thread) -> work|None` (only the current chat of an open phone record, with no pending replacement) and an idempotent `close_phone(store, work)`.
  - A closed record is never handed over, resumed or replaced.
  - `watch done` without `--issue` leaves a phone record open and prints that the bridge closes it.
  - Handover of a phone record considers only providers whose permission modes include `auto`, spawns with `auto`, and waits as in an outage when none is usable.
  - The replacement message for a phone record also says to follow the "Phone requests" section of `docs/agents/PROCESS.md`.
  - Other records behave as before. Do not modify existing tests; they must pass.
- Files: orchestrator/watchdog.py, orchestrator/test_bridge_watchdog.py
- Depends: none
- Criteria: 39, 49, 50, 53
- Tests: mark is idempotent; `done` keeps a phone record; handover skips Antigravity and spawns in `auto`; no usable `auto` provider waits; a closed phone record is not restarted.

### guard-plugin
- Goal: Build the bb plugin `eb-bridge-guard` that limits role threads, following plan.md "Guard plugin", including its serialization contract. Read the `bb-plugin-authoring` skill. Do not install the plugin on this machine.
  - `package.json`: name `bb-plugin-eb-bridge-guard`, `type: module`, `bb.server: ./server.ts`, name, description, icon, `skills: []`, engines, no runtime dependencies.
  - `guard.js` exports pure `apply(state, method, payload) -> {state, result}` and `decide(state, ctx) -> {state, decision}`, plus `createGuard(kv) -> {dispatch(ctx), rpc(method, payload)}`.
  - `ctx = {threadId, title, parentThreadId, senderThreadId, initiator, permissionMode, environmentPath}`; `decision` is `{action:"proceed"}` or `{action:"reject", message}`.
  - `createGuard` runs every dispatch and RPC through one promise queue: read KV, apply, await write, then answer. Nothing is allowed before the write succeeds. A failed write rejects a tree thread. A failed job does not break the queue.
  - RPC methods and the six-step decision order are in plan.md. `end {token, cancelled, released}`: `cancelled: true` keeps a tombstone (last 20), `false` deletes; unknown tokens succeed.
  - Title tags are `[eb-bridge-<token>]` and `[eb-<work>-`. The `#<issue> ` title and worktree links count only when `initiator` is not `user`. Compare paths with `/` separators, ignoring case on drive paths.
  - `server.ts` wires `bb.experimental_hooks.on("message.dispatch")`, the RPC methods (hand-written Standard Schema, no zod) and `bb.storage.kv` into one `createGuard`. The handler never throws: on error it rejects known tree threads and lets others proceed.
  - Add `- run: node --test orchestrator/bridge_guard/guard.test.mjs` to the `verify` job in the workflow. Change nothing else there.
- Files: orchestrator/bridge_guard/package.json, orchestrator/bridge_guard/server.ts, orchestrator/bridge_guard/guard.js, orchestrator/bridge_guard/guard.test.mjs, .github/workflows/agent-checks.yml
- Depends: none
- Criteria: 16, 20, 39, 49, 53
- Tests: concurrent first dispatches at the last slot with a slow fake KV allow exactly one; state saved before the decision resolves; write failure rejects; concurrent `end` and dispatch; counted once; attribution by parent, sender and title; unrelated threads proceed; non-`auto` rejected; cancelled tree rejects everything, and after release still rejects a new replacement thread.

### bridge-state
- Goal: Write SQLite state and the session report command, following plan.md "State (`bridge/store.py`)" and "Report command (`bridge/report.py`)".
  - `Store(path)` has the dataclasses and methods listed there. `create_request` raises `ActiveRequest` while one is not ended. `requests_on(day)` counts every created request.
  - `consume_report`, `queue_once` and `end_request` are each one transaction: everything is written or nothing.
  - Commit a claim before returning. `recover()` turns unfinished claims and `sending` rows into uncertain ones and never replays them. Never add a column for rejected content.
  - `report.py`: `main(argv, *, state_dir=None, watch_dir=None, thread=None) -> int`, `pending(state_dir) -> list[tuple[Path, dict]]` in id order, and `remove(path)`. The file name and the `id` field are the same stable id. Defaults: `watchdog.main_checkout()/".runtime"/"bridge"`, `watchdog.default_state_dir()`, `BB_THREAD_ID`.
  - Ownership uses `watchdog.phone_owner`: exit 3 if not owner, 1 on bad arguments or missing text. Read stdin as UTF-8 bytes. `stopped` needs `--reason` from `messages.STOP_REASONS`.
  - If `textsafety.has_secret(text)`, write the report with empty text and `blocked: true`.
  - Rules: Python 3.11+, standard library only, Ruff 0.14.14, offline tests in temporary folders.
- Files: orchestrator/bridge/store.py, orchestrator/bridge/report.py, orchestrator/test_bridge_store.py
- Depends: text-rules, watchdog-phone-records
- Criteria: 13, 14, 15, 20, 33, 34
- Tests: duplicate update ignored after reopen; interrupted claim and send never replayed; a failure inside `consume_report` leaves no rows, id or request change; a failure inside `end_request` leaves the request not ended and no reply row; a repeated id changes nothing; second active request refused, including while `ending`; secret text never reaches disk; non-owner report refused.

### bridge-adapters
- Goal: Write the bb and GitHub wrappers and request endings, following plan.md "Adapters (`bridge/adapters.py`)", "Configuration and context" and "Endings (`bridge/lifecycle.py`)".
  - `adapters.py`: `Bb(call=None)` with the default `watchdog._default_bb` and the listed methods; catch `watchdog.CALL_ERRORS`. Send prompts and messages on stdin (`--prompt-file -`, `--message-file -`). RPC input goes in a temporary file.
  - `state()` reads status, `queuedMessageCount` and `failedTurn.retryQueued`. A deleted thread counts as archived. Manual stop is an idle thread whose latest `turn/started` or `system/thread/interrupted` event is an interruption with `data.reason == "manual-stop"`.
  - `pending` returns `(id, payload.kind)` for interactions with status `pending`. `tree` returns child ids without the root. `session_spec` excludes providers without `auto`.
  - `Gh(call=None)`: `authenticated()` and `find_pr(issue)`, with `ended_at` as epoch seconds of merge or close, else 0. Only read commands. Export `REPOSITORY_URL = "https://github.com/dystrophyless/earsburning"`.
  - `lifecycle.py`: `Config` (token `repr=False`), `Context`, `has_pr`, `ending`, `finish`, `drive`, `stop_work`, exactly as in plan.md.
  - `ending` is persisted before the first external step. The request ends only after guard, watchdog record and every thread are verified. These stop commands may repeat; nothing else is retried.
  - `drive` passes the ending reply to `store.end_request`, never queues it separately. `stop_work` queues its announcement before saving `ending`.
- Files: orchestrator/bridge/adapters.py, orchestrator/bridge/lifecycle.py, orchestrator/test_bridge_adapters.py
- Depends: bridge-state, watchdog-phone-records
- Criteria: 14, 39, 47, 48, 49, 53
- Tests: a failure at each of guard end, watchdog close, thread stop, queue deletion, verification and release leaves the request `ending` and refuses a new one; a later `drive` ends it and replies once; for `cancelled` and `start_failed`, a crash before the terminal transaction and one after it, each followed by a reopened store, give exactly one reply; stop with and without a PR, and unknown PR state; PR matched only for `issue-N/` onto `main`; session choice skips non-`auto` providers.

### request-reconcile
- Goal: Write `reconcile.py`: `reconcile(ctx, now) -> Facts(ready, reachable, stop_reason, pr)`, following plan.md "Reconcile (`bridge/reconcile.py`)" in its order.
  - It is the only place that discovers Issue, PR, merge, close, replacement and session stops.
  - Merge or close is handled before stop checks. A pending handover or a failed bb or `gh` read gives `ready=False`.
  - Endings go through `lifecycle.finish`, `drive` and `stop_work`. One-time messages use `store.queue_once`.
  - A replaced session updates `request.thread` and calls `guard bind`, keeping `awaiting` and `artifact`.
  - Facts come from `watchdog.phone_record`, `ctx.bb` and `ctx.gh`, never from agent text. Python 3.11+, offline tests.
- Files: orchestrator/bridge/reconcile.py, orchestrator/test_bridge_reconcile.py
- Depends: text-rules, bridge-state, bridge-adapters
- Criteria: 7, 13, 45, 46, 47, 48, 50, 53
- Tests: merge and close while the bridge was off; merge wins over an archived session; replacement followed and pending handover not ready; each stop cause before and after a PR; read failure not ready; each progress message once.

### inbound-router
- Goal: Write `router.py`: `handle(ctx, update, *, started_at) -> outcome code`, and `recover_start(ctx)`.
  - Follow plan.md "Inbound, in order", "Voice confirmation", "Opening a request" and "Envelope sent to the session".
  - `handle` calls `reconcile(ctx, now)` before any voice, confirmation or routing step, so a message never reaches an ended or replaced session.
  - Only queue replies into the outbox; never send directly.
  - The session prompt carries the request as tagged owner data and says to act as the orchestrator under the "Phone requests" section of `docs/agents/PROCESS.md`.
  - A confirmation is released only with a delivered prompt, a greater `message_id` and an identical context. It is never treated as an approval.
  - "Waiting report" means a file from `report.pending` whose id is not `store.consumed`.
  - `/cancel` calls `finish(..., "cancelled", stop=True, ended_at=<message date>)`.
  - `recover_start` adopts a `starting` request found by title, or finishes it as `start_failed`. Never spawn again.
  - `lifecycle.drive` queues `cancelled` and `start_unconfirmed` with the terminal state; the router never queues them.
  - Outcome codes hold no message content.
- Files: orchestrator/bridge/router.py, orchestrator/test_bridge_router.py
- Depends: text-rules, telegram-client, bridge-state, bridge-adapters, request-reconcile
- Criteria: 1, 2, 3, 4, 6, 9, 10, 11, 12, 13, 15, 16, 20, 21, 22, 23, 24, 25, 33, 36, 39, 41, 49, 53
- Tests: allowlist; one spawn and accepted reply; busy and limit replies; queued message after a merge opens nothing if older than the merge and never reaches the old session; queued message goes only to the replacement; "yes" before the prompt releases nothing and a later "yes" works; confirmation across a new request or artifact expires; voice reject and failure; approval flag and stale reply; rejected text absent from the database; `/cancel`, including while `ending`.

### outbound-delivery
- Goal: Write `outbound.py`: `deliver_reports(ctx)` and `drain(ctx)`, following plan.md "Reports and sending".
  - Process `report.pending` in order. For each: build all rows and the request change, call `store.consume_report` once, then `report.remove`. An already consumed id only removes the file.
  - Reports for another `work` or a request that is not active are removed unsent.
  - The artifact group is the report id. Split text with `telegram.split_text`; end `spec` and `design` groups with `approval_hint`.
  - Design files: `png` and `jpg`, sorted, captioned with `design_caption` (a neutral name if `has_secret(name)`), at most 50 MB, resolved inside `<checkout>/.worktrees/`.
  - Recheck `has_secret` on the full text and each part.
  - A `questions`, `spec`, `design` or `question` report that cannot be delivered in full queues `read_on_computer` and sets `artifact=None`, `awaiting="none"`, all in that one `consume_report`.
  - `stopped`: use `lifecycle.has_pr` (unknown leaves the file), `lifecycle.ending` for the no-PR case inside the same `consume_report`, then `lifecycle.drive`.
  - `drain` sends to `config.owner_id`, then `mark_sent`. On `TelegramError`, `mark_uncertain` and queue `uncertain` once; a failed `uncertain` notice queues nothing.
- Files: orchestrator/bridge/outbound.py, orchestrator/test_bridge_outbound.py
- Depends: text-rules, telegram-client, bridge-state, bridge-adapters
- Criteria: 4, 5, 14, 34, 35, 36, 37, 38, 43, 44, 53
- Tests: crash before the transaction delivers once after restart; crash after it, before file removal, adds nothing; long specification in order; partial delivery not approvable; all screenshots sent and a revised set replaces the target; outside path refused; secret text not sent; each undeliverable revision (blocked, secret, outside path, empty, incomplete or oversized screenshots) clears the previous approval target; failed send not repeated; `stopped` with unknown PR state is kept.

### work-monitor
- Goal: Write `monitor.py`: `Monitor(ctx).tick(now)`, following plan.md "Monitor".
  - Call `reconcile(ctx, now)` first. Stop there if there is no request, it is `ending`, or facts are not ready. Do not repeat reconcile's Issue, PR, merge or stop logic.
  - Checks: report once per head SHA after two equal non-pending results at least 60 s apart. On failure, tell the idle session once with a `[phone bridge notice]` to fix the same branch without bypassing checks.
  - Guard: archive each rejected thread. On `limitHit`, send `thread_limit`, then `stop_work(..., "limit_reached", announce=False)`. If the plugin is not running, send `guard_down`, stop all tree threads, then `stop_work(..., "other", announce=False)`.
  - Interactions of the session and its children: one `approve_on_computer`, or `answer_on_computer` for `user_question`. Never resolve them.
  - Stall: idle, no PR, `awaiting` none and no report for 30 minutes sends `stalled`.
  - One-time messages use `store.queue_once` and fixed templates only.
- Files: orchestrator/bridge/monitor.py, orchestrator/test_bridge_monitor.py
- Depends: text-rules, bridge-state, bridge-adapters, request-reconcile
- Criteria: 7, 8, 16, 40, 42, 53
- Tests: failed check notifies once per SHA; limit and missing plugin before and after a PR; rejected thread archived; one notice per interaction; nothing while `ending` or not ready.

### bridge-app
- Goal: Write `app.py` (`main(argv) -> int`) and wire `python -B -m orchestrator bridge run|report` in `orchestrator/__main__.py`, importing the bridge lazily. `report` delegates to `report.main`. Follow plan.md "Configuration and context" and "Startup and loop".
  - Read the two environment variables and limits. Build `lifecycle.Config` and `Context`. Run the startup checks in order; on failure print `bridge: check failed: <name>`, exit 2 and never poll.
  - Remove `BB_THREAD_ID` and `BB_THREAD_TOKEN`. Allow one instance with `watchdog._exclusive`. Warn if the guard plugin is not running.
  - On startup: `store.recover()` (queue `interrupted` once if anything was interrupted), `router.recover_start`, then `reconcile`, all before the first poll.
  - Loop: `tg.updates(store.next_offset(), 20)`; for each, `claim_update`, `router.handle`, `finish_update`; then `Monitor.tick`, `outbound.deliver_reports`, `outbound.drain`.
  - A failed update or loop step prints a fixed line without message content or token, and the loop continues with a short pause. It never re-handles a claimed update. Ctrl+C exits cleanly.
- Files: orchestrator/bridge/app.py, orchestrator/__main__.py, orchestrator/test_bridge_app.py
- Depends: inbound-router, outbound-delivery, work-monitor
- Criteria: 13, 14, 17, 18, 20, 36, 45, 50
- Tests: each invalid limit and failed check exits before polling; end to end with fakes: PR merged while off with queued messages, and a session replaced while off with a queued reply, never reach the obsolete session; after a delivered specification and then a blocked revision, a following "approve" sends no `approval: yes` and the old version stays unapproved; updates handled once and in order before reports; restart does not replay; errors print no token.

### bridge-docs
- Goal: Document the finished phone path. Read the code under `orchestrator/bridge/` and `orchestrator/bridge_guard/` and match it.
  - `PHONE.md`: replace the whole content. Cover laptop setup (`EB_TELEGRAM_BOT_TOKEN`, `EB_TELEGRAM_OWNER_ID`, limits, `git pull`, `bb plugin install <main checkout>/orchestrator/bridge_guard`), start and stop, message flow, voice confirmation, `/cancel` and its unconfirmed state, limits, fixed replies, when a message must be sent again, the 24-hour Telegram retention limit and what can be lost after a crash.
  - Its live acceptance checklist includes the smoke tests in plan.md "Risks", an OGG transcription, a real permission wait, and confirming that production self-review is blocked (`infra/cicd/main.tf`).
  - `PROCESS.md`: add a `## Phone requests` section with every bullet of plan.md "PROCESS.md phone section". Also say: the session implements nothing; no Issue before `approval: yes`; no plan or code before design approval; design is reviewed from screenshots only; a revised specification or design needs new approval; the request stays marked active until merge, close, `/cancel` or a stop before a PR.
  - `WATCHDOG.md`: a short paragraph on phone records. `PROJECT.md`: update the phone path status, keeping live acceptance marked as pending.
  - Use role names only and write "earsburning". Keep text that existing tests expect. `test_no_graph.py` forbids "orchestrator" directly followed by words such as start, resume, recover, alert or phone.
- Files: docs/agents/PHONE.md, docs/agents/PROCESS.md, docs/agents/WATCHDOG.md, docs/PROJECT.md
- Depends: bridge-app
- Criteria: 3, 5, 9, 19, 37, 38, 41, 42, 43, 44, 51, 52
- Tests: no new tests; document review, and the existing `orchestrator` tests pass.
