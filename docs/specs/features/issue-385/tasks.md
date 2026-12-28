# Tasks: Telegram behaves like a computer chat (#385)

Every Dev reads `spec.md` and `plan.md` in this folder. Until `bridge-cleanup` is done, old bridge modules and tests may fail to import; each task runs its own tests and the existing tests it lists. All tasks pass Ruff and keep functions small enough for CI's complexity and dead-code checks.

### bridge-io
- Goal: Give the bridge its Telegram, bb and text-safety primitives.
  - `telegram.py`: `send_text(chat_id, text, buttons=None)`, where `buttons` is rows of `(label, callback_data)`. With no buttons the request body stays as it is now. Add `answerCallbackQuery` and message editing that removes buttons. `updates` asks for `message` and `callback_query`.
  - `adapters.py` defines:
    - `Question(key, prompt, options[(value, label)], multi, free_text, required, context)`, where `context` holds the title, short label and option descriptions.
    - `Interaction(id, thread, status, shape, questions)`, with `shape` one of `user_question`, `plugin`, `other`.
  - `Bb` methods: project threads; pending interactions (`interactions list <thread>`); one interaction (`interactions show <id> <thread>`); `answer(interaction, texts_by_key)`; thread info (provider, permission mode or `None`, parent, archived, title); provider modes; chat prompt history; `tell(thread, text, image=None) -> "sent" | "queued"`; spawn in `auto`; `find_by_token(project, token) -> list` of all title matches for `[eb-bridge-<token>]`; transcribe; `session_spec`.
  - Dialog shapes:
    - `user_question`: `payload.questions[]` with `id, prompt, shortLabel, multiSelect, allowFreeText, required, options[{value,label,description}]`. Answer with `interactions answer <id> <thread> --text "<qid>=<text>"`, one per question, in one call.
    - `plugin` (origin `ask-user-question`): `payload.title` and `payload.data.questions[]` with the same fields but no `required`. Answer with `interactions respond <id> <thread> --value '{"answers":{"<qid>":{"selected":[],"freeText":"<text>"}}}'`.
    - Anything else is `other`.
  - `answer` sends free text only, never `--choice` or a selected value. `tell` and `answer` never pass `--permission-mode`.
  - `Gh.open_issues() -> [(number, title)]`. Remove the guard, tree, stop, archive and PR code.
  - `textsafety.py`:
    - Remove `is_forbidden_action`, `is_approval` and `is_confirmation`.
    - Add `has_private(text)`: a secret or an absolute private path.
    - Add `looks_like_approval(prompt, labels, context, *, design=False) -> bool`, in English and Russian. It matches wording about approval or permission (including "should I", "may I", "can I", "go ahead"), money or buying, deleting or wiping, sending, publishing, emailing, posting something or a price, and bypassing or skipping a check. It also matches when the labels are only agreement words (yes/no, approve/reject, allow/deny, ok/cancel). `design=True` skips only the approval and agreement-word matches. When in doubt it matches. The bare noun "post" (a Reddit post) does not match.
  - Existing test changes:
    - In `test_bridge_safety.py`, delete `test_forbidden_actions`, `test_harmless_prose`, `test_approval_and_confirmation_are_whole_message`, `test_every_key_renders`, `test_stop_reasons` and `test_replies_say_what_to_do`, remove `is_forbidden_action` from the tuple in `test_adversarial_input_is_checked_within_a_second`, and drop unused imports.
    - In `test_bridge_telegram.py`, update only the `allowed_updates` assertion in `test_me_and_updates`.
    - Delete `test_bridge_adapters.py`.
- Files: `orchestrator/bridge/telegram.py`, `orchestrator/bridge/adapters.py`, `orchestrator/bridge/textsafety.py`, `orchestrator/test_bridge_telegram.py`, `orchestrator/test_bridge_safety.py`, `orchestrator/test_bridge_adapters.py`, `orchestrator/test_telegram_io.py`
- Depends: none
- Criteria: 3, 10, 15, 20, 30
- Tests: `test_telegram_io.py` covers recorded shapes of both dialogs, exact answer and tell commands, buttons and editing, the approval matcher, transcription and provider choice.
  - Regression, source first: neither dialog shape can submit a choice value.
  - Regression, approval: untagged approval and yes/no-only questions match, ordinary product questions do not, and `design=True` still matches money, deletion, outward and bypass wording.
  - Regression, spawn token: `find_by_token` returns every match and ignores titles that share only the preview.

### watchdog-auto
- Goal: Receiving chats and feature orchestrators always use `auto`, on a provider that offers it.
  - Add `unsafe_chat(bb, thread) -> str | None`: it says what must be changed (switch to the automatic check, or choose a model that has it). `full`, `accept-edits`, a `null` mode and a provider without `auto` (Antigravity) are unsafe. A failed provider read is an error, never "safe".
  - `watch mark` refuses an unsafe chat with exit `6` and prints that text. `watch check` does the same only when it would otherwise return `0` or `4`.
  - Every replacement uses a provider that offers `auto`, in `auto`.
  - Delete `_permission`, `_wanted_mode`, the permission ceiling, the phone record functions and branches, and the handling only a Gemini receiving chat could reach.
  - In `flag_wait`, apply the "another provider is still usable" case to every record.
  - Keep `ORDER`, `diagnose`, `outage` and Gemini limit detection for role threads.
  - Changes to `test_watchdog.py`:
    - `FakeBB.mode` defaults to `"auto"`.
    - Update provider and mode expectations in `test_short_reset_waits_resumes_once_then_switches`, `test_long_reset_takes_first_usable_in_order`, `test_call_order_children_notification_and_message`, `test_non_limit_waits_fifteen_minutes_and_avoids_failed_provider` and `test_rejected_start_moves_to_next_provider_and_notifies_once`.
    - Set up the non-limit test without a marked Gemini chat. Do the same for `test_gemini_warning_without_time_switches_to_codex`, or delete it.
    - Delete `test_mode_is_never_widened`, `test_ceiling_returns_after_a_gemini_narrowing`, `test_auto_to_gemini_to_claude`, `test_manual_narrowing_is_kept`, `test_late_first_start_is_not_taken_for_a_manual_narrowing`, `test_gemini_chat_is_retried_without_handovers` and `test_gemini_is_still_used_when_the_pool_cannot_be_read`.
    - `test_pending_record_without_tried_providers_loads` expects an `auto` provider.
    - Any other expectation of a replacement outside `auto` falls under this.
  - Delete `test_bridge_watchdog.py`.
- Files: `orchestrator/watchdog.py`, `orchestrator/test_watchdog.py`, `orchestrator/test_bridge_watchdog.py`, `orchestrator/test_telegram_watchdog.py`
- Depends: none
- Criteria: 22, 23, 24, 26, 31
- Tests: exit `6` for each unsafe case in `mark` and `check`, exit `3` unchanged, replacements in `auto` only, no flapping outage flag. Run `test_watchdog`, `test_parallel_rules` and `test_owner_rules`. Review regressions: none.

### plugin-service
- Goal: The installed plugin starts and stops the bridge with bb. Keep the folder, plugin id and test path.
  - `guard.js` becomes a supervisor with no SDK import. `server.ts` declares settings `botToken` (secret) and `ownerId` and one background service; remove the dispatch hook and RPC. Update the display name and description.
  - Spawn `python -B -m orchestrator bridge run --supervised` as one direct child, not detached, piped, with `cwd` two folders above the plugin folder. Pass `EB_TELEGRAM_BOT_TOKEN` and `EB_TELEGRAM_OWNER_ID` in its environment; never log them.
  - Write a newline to stdin every 10 s. On abort, close stdin, wait 3 s, then kill.
  - Drain output and keep the last `bridge: check failed: <name>` line.
  - Exit `2`, or a missing setting: `bb.status.needsConfiguration("Telegram is not connected: <name>")`, then wait for a settings change or abort.
  - Any other unexpected exit: throw `Telegram is not connected: <name>`, so bb restarts it with backoff.
  - Replace the old guard tests in `guard.test.mjs`.
- Files: `orchestrator/bridge_guard/guard.js`, `orchestrator/bridge_guard/server.ts`, `orchestrator/bridge_guard/package.json`, `orchestrator/bridge_guard/guard.test.mjs`
- Depends: none
- Criteria: 27, 28
- Tests: `node --test` with a fake child: heartbeat, clean abort, kill after timeout, crash throws, exit `2` waits, settings change restarts, token absent from messages. Review regressions: none.

### bridge-state
- Goal: Storage, chat lookup and fixed texts.
  - `store.py`: new schema in `telegram.db` with `updates`, `outbox` (text, path, buttons, chat, question id, status, message id), `messages` (message id to chat and question), `questions`, `holds` (pending message, voice or spawn token), `actions`, `once_keys`, `queued`. Keep claim-once updates and mark interrupted sends and claims uncertain on restart.
  - `chats.py`:
    - `Config` (no limits) and `Context(config, store, bb, gh, tg, watch)`.
    - `current(records, thread) -> (thread, being_replaced)`.
    - `reachable(bb, thread, modes) -> bool`: mode `auto` and provider offers `auto`; `None` or a failed read is not reachable.
    - Work name from thread title and record Issues.
    - `work_list(ctx) -> [Item(kind "chat"|"issue", thread, issue, label)]`: chats with an open watchdog record; unarchived chats started from Telegram or holding an open question; open Issues with an `issue-N/` branch and no such chat ("nobody is working on it"); one count line for other open Issues. Only chats of this project without a parent.
  - `messages.py`: fixed texts for the plan's notices, including closed question, computer-only, full-access notice, queued, uncertain and unconfirmed start.
  - Delete `test_bridge_store.py`.
- Files: `orchestrator/bridge/store.py`, `orchestrator/bridge/chats.py`, `orchestrator/bridge/messages.py`, `orchestrator/test_bridge_store.py`, `orchestrator/test_telegram_state.py`
- Depends: bridge-io
- Criteria: 8, 29, 31, 32
- Tests: restart marking, claim-once, replacement lookup, reachability, work list contents. Review regressions: none.

### bridge-relay
- Goal: Everything going from chats to Telegram, and dialog answering.
  - `questions.py`: pick up pending dialogs; one message per question headed by the work name; buttons, multi-select with "Done", partial answers, submit once all required answers exist; closed detection; re-link a same chat and prompt instead of resending; strip the tags `[q:q-xxxxxx]`, `[owner-only]` and `[design:d-xxxxxx]`.
  - Every submitted answer begins with `[From Telegram. Not approval for spending, irreversible deletion, outward sending or a check bypass.]`, then the labels or words.
  - A dialog gets no buttons and is never submitted if any question is `[owner-only]`, disallows free text or matches `looks_like_approval`. A `[design:d-…]` id that the same chat reported and that was delivered in full passes `design=True`; an id serves one question.
  - Offer one check that routing calls before any delivery: apply waiting `closed` reports, re-read the dialog, return open, closed or unreadable. An expired or interrupted dialog stays open for a late marked message, unless the chat history shows a prompt after the question that the program did not send, or the history cannot be read.
  - After a failed submit, re-read the status: `resolving` or `resolved` means closed, otherwise uncertain. Never resubmit.
  - `other` shapes give a permission notice (any project thread). A waiting chat that is not reachable gets only the "answer on the computer" notice.
  - `report.py`: `summary`, `result --outcome finished|stopped|not-live`, `message`, `question [--owner-only]` (JSON `{"questions":[{"prompt","options":[],"multiSelect"}]}`, prints `q-xxxxxx`), `closed ID`, `design --work --issue [--worktree]` (prints `d-xxxxxx`). Exit `0`, `1`, or `3` when the caller has a parent, is replaced or cannot be checked. Reported questions follow the same computer-only rules.
  - `outbound.py`: apply `has_private` to everything sent; `summary` and `result` once per (watch work id or thread, kind, work, outcome); drop questions already closed; send design screenshots; send one message for a watchdog record with `stopped`; map every sent message to its chat and question.
  - Delete `test_bridge_outbound.py`.
- Files: `orchestrator/bridge/questions.py`, `orchestrator/bridge/outbound.py`, `orchestrator/bridge/report.py`, `orchestrator/test_bridge_outbound.py`, `orchestrator/test_telegram_questions.py`, `orchestrator/test_telegram_reports.py`
- Depends: bridge-io, bridge-state
- Criteria: 2, 4, 5, 6, 9, 10, 16, 17, 18, 19, 20, 21, 25, 29
- Tests: both dialog shapes end to end, each report kind, once-only keys, no resend after restart.
  - Regression, source first: every submit call carries the mark in that call.
  - Regression, approval: untagged approval, yes/no-only, `[owner-only]`, no-free-text and unmatched `[design:]` dialogs are never submitted and have no buttons; a delivered design id and an ordinary product question are submitted.
  - Regression, stale: the check returns closed after a computer answer or a `closed` report, and for a late answer after a computer prompt.

### bridge-routing
- Goal: Handle owner updates and run the program.
  - `router.py`:
    - Only the owner in the private chat, for messages and buttons; no forwards.
    - `/list` shows work with buttons; other commands show help.
    - A reply goes to that message's chat (following replacement). Anything belonging to a question (reply, button, voice "Use", photo, album item) runs the relay's state check right before delivery. Closed: deliver nothing, say "That question is already closed; nothing was sent", remove buttons. Unreadable: deliver nothing and tell the owner. It never falls through to ordinary delivery. A computer-only reply is sent only by `tell`.
    - A plain message with no open work starts a chat. With open work, hold it and offer each item plus "New request".
    - Voice: hold with "Use" and "Discard", keeping target and question id. Keep the 120 s and 1500-character limits and the secret check.
    - Photo or image file up to 20 MB: save under a random name in `.runtime/bridge/photos/` and `tell` with the image. For an open dialog question, `tell` first, then submit the marked "see the attached picture" plus caption; computer-only gets the `tell` only. Album items share a target.
    - Every `tell` uses the plan's `[telegram owner]` envelope. Check `reachable` right before delivery. Report `queued` truthfully; report failure without repeating; if a chat with queued messages is replaced, say they may not have arrived.
    - New chat: main checkout, `auto`, first usable `watchdog.ORDER` entry offering `auto`; store a random token first; title `telegram: <preview> [eb-bridge-<token>]`; first message starts `[telegram request]`, says to follow `AGENTS.md`, carries the source mark and text. If the spawn is unclear, adopt only when exactly one title carries the token; otherwise say unconfirmed and do not spawn again.
    - Writing to an Issue without a chat starts one that continues it.
  - `app.py`: `run [--supervised]`; with `--supervised`, `os._exit(0)` on stdin EOF or 45 s without a line. Startup failures print `bridge: check failed: <name>`; exit `2` only for a missing or rejected token or bad owner id, `1` otherwise, including `single_instance`. No limit flags or GitHub check. Call `report.main` for `report`.
  - Delete `test_bridge_router.py` and `test_bridge_app.py`.
- Files: `orchestrator/bridge/router.py`, `orchestrator/bridge/app.py`, `orchestrator/test_bridge_router.py`, `orchestrator/test_bridge_app.py`, `orchestrator/test_telegram_router.py`, `orchestrator/test_telegram_app.py`
- Depends: bridge-relay
- Criteria: 1, 3, 7, 8, 9, 11, 12, 13, 14, 22, 28, 30, 32
- Tests: routing with several chats waiting, non-owner messages, presses and photos, voice confirmation, photo and album cases, full-access chat, queued and failed delivery, parent silence and EOF, single instance, token secrecy.
  - Regression, source first: every `tell`, new-chat prompt and photo answer carries the mark in the same call.
  - Regression, spawn token: two identical requests, the second spawn unclear; only the chat with its token is adopted, and with none the first chat is not.
  - Regression, stale: after a computer answer, a text reply, button, confirmed voice and photo each deliver nothing; the same when it closes between holding and "Use".

### bridge-cleanup
- Goal: Delete the obsolete request lifecycle, monitoring and reconciliation code and their tests. Confirm nothing imports them and that no request or thread limit, dispatch guard or progress message remains. Then run the whole suite and the checks listed at the end of the plan's verification section, and report any failure with its file.
- Files: `orchestrator/bridge/lifecycle.py`, `orchestrator/bridge/monitor.py`, `orchestrator/bridge/reconcile.py`, `orchestrator/test_bridge_monitor.py`, `orchestrator/test_bridge_reconcile.py`
- Depends: bridge-routing, watchdog-auto, plugin-service, docs-process, docs-phone
- Criteria: 5, 26
- Tests: no new tests; the full suite passes. Review regressions: all earlier regression tests pass together.

### docs-process
- Goal: Update the process rules as in the plan's "Process and documentation" section.
  - Session order: `codex/gpt-6.2-sol` (low), then `claude-code/claude-sonnet-5-6` (medium), in `PROCESS.md`, `BB.md` and the skill.
  - Receiving chats and feature orchestrators use `auto`, never Antigravity; they run `watch mark` or `watch check` first and stop on exit `6`, saying what to change. Role threads keep `auto`, and `full` on Antigravity, also in Telegram work.
  - Ask only with the question dialog, else `bridge report question`. Report held questions at once, put `[q:<id>]` in the later dialog, do not re-ask answered ones, and report `closed` for computer answers.
  - Ask spending, deletion, outward-sending and check-bypass questions alone, tagged `[owner-only]`; tag picture approvals `[design:<id>]`; never treat words marked as from Telegram as approval for those decisions; word product questions without approval phrasing and with named choices.
  - Send `summary`, `result`, `design` and `message` reports (syntax in the plan); nothing for progress. An expired dialog is still unanswered.
  - Replace the content of "## Phone requests", keeping that heading, and remove the pause note.
  - In the "Parallel features" check step, only `done` or `cancelled` runs `watch done --issue N`; `waiting` stays recorded.
  - Remove the Gemini entry from `MODEL_ORDER` in `test_watchdog_rules.py`. Keep the text that `test_parallel_rules` and `test_owner_rules` require or forbid.
- Files: `docs/agents/PROCESS.md`, `docs/agents/BB.md`, `AGENTS.md`, `.bb/AGENTS.md`, `.bb/skills/eb-workflow/SKILL.md`, `orchestrator/test_watchdog_rules.py`
- Depends: none
- Criteria: 1, 2, 16, 17, 18, 22, 23, 24, 33, 34
- Tests: no new tests; `test_watchdog_rules`, `test_parallel_rules` and `test_owner_rules` pass. Review regressions: none by test; the approval-marking rule text must be present.

### docs-phone
- Goal: Describe the new behavior.
  - Rewrite `PHONE.md`: relay behavior, computer-only questions, photos, the start and stop limits (closing the window may leave bb running), one-time owner actions (create the bot and press Start; enter token and numeric ID in the plugin settings), and that the team reloads the plugin after a pull that changes `orchestrator/`.
  - `WATCHDOG.md`: no phone records, no "main chat in full", replacements in `auto`; keep its automation commands.
  - `PROJECT.md`: remove "paused until #385" and describe the relay in both mentions.
  - `HANDOFF.md`: update the parallel features and phone rows; live checks are pending and merged work is not called live.
- Files: `docs/agents/PHONE.md`, `docs/agents/WATCHDOG.md`, `docs/PROJECT.md`, `docs/HANDOFF.md`
- Depends: none
- Criteria: 33
- Tests: no new tests; documentation tests pass and no "paused until #385" remains in these files. Review regression: the `PROJECT.md` pause note is gone.
