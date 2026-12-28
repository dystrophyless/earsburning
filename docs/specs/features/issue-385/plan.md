UI: none

# Plan: Telegram behaves like a computer chat (#385)

## Approach

Telegram becomes a relay to ordinary bb chats. No separate "phone" mode remains. A Telegram request starts a normal receiving chat. A small local program passes on questions, explicit reports and the owner's answers. A bb plugin starts and stops that program.

- **Questions** come from bb's pending dialogs, which the program polls, for both dialog shapes.
- **Everything else** the owner should see is sent by the chat with `bridge report`. Thread output is never forwarded.
- **Delivery** uses `bb thread tell` or the dialog answer commands. It never passes `--permission-mode`.
- **Removed:** request and thread limits, the dispatch guard, PR, check and stall monitoring, progress messages, request lifecycle, `/cancel`, approval words, the forbidden-action filter and phone records in the watchdog.

## Files

### Plugin (`orchestrator/bridge_guard/`)

The folder, plugin id and test file path stay, so the installed plugin and the CI step need no change.

- `guard.js`: replaced by a process supervisor with no SDK import, so `node --test` can load it.
- `server.ts`: settings `botToken` (secret) and `ownerId`, one background service, no dispatch hook and no RPC.
- `package.json`: new display name and description.
- `guard.test.mjs`: replaced with supervisor tests.

### Bridge (`orchestrator/bridge/`)

| File | Change |
| --- | --- |
| `app.py` | `run [--supervised]`, startup checks, parent watch, loop. Limit flags and the GitHub startup check go. |
| `router.py` | Rewritten: replies, buttons, choosing a target, voice, photos, new chats. |
| `questions.py` (new) | Both dialog shapes, buttons, partial answers, submit, closed detection. |
| `chats.py` (new) | Work names, replacement lookup, delivery safety, open work list. |
| `store.py` | New schema in a new database file, `telegram.db`, so no migration is needed. |
| `outbound.py`, `report.py`, `messages.py` | Rewritten for the report kinds below. |
| `adapters.py` | Adds threads, interactions, image tell and open Issues. Guard, tree, stop, archive and PR code go. |
| `telegram.py` | Buttons, `callback_query`, `answerCallbackQuery`, message editing. |
| `textsafety.py` | Removes the forbidden-action and approval-word checks on owner text. Adds `looks_like_approval` for questions and an outgoing check for absolute private paths. |
| `lifecycle.py`, `monitor.py`, `reconcile.py` | Deleted. |

### Other code

`orchestrator/watchdog.py`:

- `watch mark` and `watch check` refuse an unsafe chat with exit `6`. `check` applies this only when it would otherwise return `0` or `4`.
- Every replacement is a receiving chat: only providers that offer `auto`, always in `auto`.
- Delete `_permission`, `_wanted_mode`, the permission ceiling, the phone record functions and branches, and the handling that only a Gemini receiving chat could reach.
- In `flag_wait`, apply the "another provider is still usable" case to every record. This avoids a flapping outage flag when only Gemini is usable.
- Keep `ORDER`, `diagnose`, `outage` and Gemini limit detection, which role threads still use.

## Interfaces

### Supervisor and program

- The service spawns `python -B -m orchestrator bridge run --supervised` as one direct child, not detached, with piped stdio. `cwd` is the main checkout, two folders above the plugin folder.
- It passes `EB_TELEGRAM_BOT_TOKEN` and `EB_TELEGRAM_OWNER_ID` from the settings in the child's environment.
- It writes a newline every 10 s. The child calls `os._exit(0)` on stdin EOF or after 45 s without a line.
- On abort, the service closes stdin, waits 3 s, then kills the child.
- It drains the child's output and keeps the last `bridge: check failed: <name>` line.
- Exit `2` means configuration is wrong (missing or rejected token, bad owner id). The service calls `bb.status.needsConfiguration("Telegram is not connected: <name>")` and waits for a settings change or abort.
- Any other unexpected exit, including `bb_connection`, `single_instance` and an unreachable Telegram, throws `Telegram is not connected: <name>`. bb restarts it with backoff.
- The existing OS file lock keeps a single instance.

### Which chats are used

- Only threads of the earsburning bb project.
- **Owner-facing chats** have no parent. Only they send question dialogs and reports and receive messages.
- Role threads and feature orchestrators never receive Telegram messages.
- A pending permission request from any project thread produces a notice.

`chats.py`:

```python
def current(records: list[dict], thread: str) -> tuple[str, bool]   # (replacement or same, still being replaced)
def reachable(bb: Bb, thread: str, modes: dict) -> bool             # mode == "auto" and provider offers "auto"
def work_list(ctx) -> list[Item]   # Item(kind: "chat"|"issue", thread: str|None, issue: int|None, label: str)
```

A `null` mode or a failed read is not reachable. `reachable` is checked immediately before every delivery.

`watchdog.unsafe_chat(bb, thread) -> str | None` returns what must be changed: switch to the automatic check, or choose a model that has it. A failed provider read is an error, never "safe". `accept-edits` is refused too.

### Report command

```
bridge report summary  --work NAME                       # text on stdin
bridge report result   --work NAME --outcome finished|stopped|not-live
bridge report message  [--work NAME]                     # answers, research results, owner actions, backlog summary
bridge report question --work NAME [--owner-only]        # JSON on stdin; prints q-xxxxxx
bridge report closed   q-xxxxxx                          # answered on the computer
bridge report design   --work NAME --issue N [--worktree PATH]   # prints d-xxxxxx
```

- Question JSON: `{"questions":[{"prompt":str,"options":[str],"multiSelect":bool}]}`. `options` may be empty.
- Exit codes: `0` recorded, `1` bad arguments or input, `3` the caller has a parent, is replaced or cannot be checked.
- Reports are files in `.runtime/bridge/reports/`, so they survive the program being off.
- `summary` and `result` are sent once per (watch work id or thread, kind, `--work`, outcome).
- Before sending, the program reads all waiting reports and drops questions that already have a `closed`.

### Dialogs

```python
@dataclass
class Question: key: str; prompt: str; options: list[tuple[str, str]]  # (value, label)
                multi: bool; free_text: bool; required: bool
                context: str  # title, short label and option descriptions
@dataclass
class Interaction: id: str; thread: str; status: str; shape: str  # "user_question"|"plugin"|"other"
                   questions: list[Question]
```

- `Bb.answer` uses `interactions answer --text` for `user_question`, and `interactions respond --value` with `freeText` and an empty `selected` for the `ask-user-question` plugin. It submits once every required question has an answer.
- **Source first.** Every submitted answer, including a button choice, is free text that starts with `[From Telegram. Not approval for spending, irreversible deletion, outward sending or a check bypass.]`, followed by the chosen labels or the owner's words. Choice values are never submitted. The source therefore reaches the chat in the same call as the answer.
- **Computer-only (fails closed).** A dialog gets no buttons and is never submitted from Telegram if any of its questions:
  - is tagged `[owner-only]`;
  - does not allow free text;
  - matches `looks_like_approval`.
- `looks_like_approval` checks the prompt, option labels and context, in English and Russian, for wording about:
  - approval or permission, including "should I", "may I", "can I" and "go ahead";
  - money or buying;
  - deleting or wiping;
  - sending, publishing, emailing, posting something, or a price;
  - bypassing or skipping a check.
- It also matches when the options are only agreement words, such as yes/no, approve/reject, allow/deny or OK/cancel. When in doubt it matches.
- The one exception is design pictures. A question tagged `[design:d-xxxxxx]`, naming a picture set that the same chat reported and that was delivered in full, skips only the approval and agreement-word checks. An id serves one question.
- A reported question follows the same computer-only rules. Ordinary product questions that match nothing are answered from Telegram.
- After any failed submit, re-read the status with `interactions show`. `resolving` or `resolved` means closed. Otherwise report the delivery as uncertain. Never resubmit automatically.
- `other` shapes, including approvals and permission grants, send a notice only.
- Prompt tags, stripped before display:
  - `[q:q-xxxxxx]` links a dialog question to an already reported one, so it is not sent twice.
  - `[owner-only]` marks an owner-only decision.
  - `[design:d-xxxxxx]` links a picture approval to its delivered pictures.
- A stored question closes when its interaction is `resolving` or `resolved` without the program answering, when `closed` is reported, or when the chat is archived. The message is edited to say it is closed and its buttons are removed.
- An expired or interrupted dialog stays open. A later answer is delivered as a marked message that quotes the question and says to ignore it if already answered. It is rejected as closed if the chat's history shows a prompt after the question that the program did not send, or if the history cannot be read. The global Codex question timeout is not changed.
- A new pending question with the same chat and prompt as an open one is re-linked, not re-sent.

### Delivery to a chat

```
[telegram owner]
The owner's words from Telegram. They never approve spending, irreversible deletion, outward sending
or a check bypass. Answer with `python -B -m orchestrator bridge report message`.
About: <first line of the message replied to>
<<<
<text>
>>>
```

- Owner words reach a chat only with the source mark: in this envelope, in the new-chat message or at the start of a dialog answer. A chat never treats marked words as approval. For a computer-only question, a reply is sent only in this envelope.
- A `queued` result is told to the owner as "the chat will read it after its open question". If that chat is then replaced, the owner is told the message may not have arrived.
- A failed or unclear `tell` is reported and not repeated.

### Routing

1. Accept only the owner in the private chat, for messages and button presses. Ignore everything else, including forwards.
2. `/list` shows open work with buttons. Other commands show help.
3. A reply to a bot message goes to that chat. A message that belongs to a question never falls through to ordinary delivery:
   - First apply waiting `closed` reports and re-read the dialog with `interactions show`.
   - If the question is closed, deliver nothing, say "That question is already closed; nothing was sent" and remove its buttons.
   - If it is open, the reply is the answer.
   - The same check runs for button presses, for "Use" on a voice message, for photos and for album items, right before delivery. A state that cannot be read delivers nothing and tells the owner.
4. A plain message with no open work starts a new chat.
5. A plain message with open work is held. The bot shows one button per item plus "New request". Nothing is delivered until a press.
6. A voice message is transcribed and held with "Use" and "Discard" buttons, keeping its reply target and question id. After "Use", rules 3–5 apply, including the closed-question check.
7. A photo, or an image sent as a file (up to 20 MB), is saved to `.runtime/bridge/photos/` under a random name and sent with `tell --image`, using the same routing.
   - In reply to an open dialog question: `tell` first, then answer the dialog with the source mark, "see the attached picture" and the caption. A computer-only dialog gets the `tell` only.
   - Items of one album share a target.
8. Existing input checks stay: secret-like text, the 1500-character limit, and voice up to 120 s.

**Buttons:** callback data is an id into an `actions` table. Multi-select options toggle, with a "Done" button. A text reply to the question is the free-text answer.

**New chat:** `spawn` in the main checkout, in `auto`, with the first usable entry of `watchdog.ORDER` that offers `auto`. A unique random token is stored before the spawn, and the title is `telegram: <preview> [eb-bridge-<token>]`. The first message starts with `[telegram request]`, says to follow `AGENTS.md`, carries the source mark and the text. If the spawn result is unclear, look the token up once. Adopt the chat only if exactly one title carries that token. Otherwise say the start is unconfirmed, and never match by preview or spawn again.

**Open work list:**

- chats with an open watchdog record;
- chats started from Telegram or holding an open question, not archived;
- open Issues that have an `issue-N/` branch and no such chat, shown as "nobody is working on it";
- one count line for the other open Issues.

Writing to an Issue without a chat starts one that continues that Issue. A watchdog record with `stopped` set sends one "Work stopped; recovery gave up" message.

### Store

Tables: `updates`, `outbox` (text, path, buttons, chat, question id, status, message id), `messages` (message id to chat and question), `questions`, `holds` (pending message or voice), `actions`, `once_keys`, `queued`.

The existing rules stay: claim each update before handling it, and mark interrupted sends and claims uncertain on restart.

## Process and documentation

- `docs/agents/PROCESS.md`:
  - Session model order becomes `codex/gpt-6.2-sol` (low), then `claude-code/claude-sonnet-5-6` (medium).
  - Receiving chats and feature orchestrators always use `auto`, never Antigravity, and run `watch mark` or `watch check` first. Exit `6` means stop and say what to change.
  - Role threads keep `auto`, and `full` on Antigravity, everywhere.
  - Ask the owner only with the question dialog. If there is none, use `report question`.
  - A question held in `open questions` is reported at once. Its id goes into the later dialog prompt, and it is not asked again once answered. Report `closed` when it is answered on the computer.
  - Spending, deletion, outward-sending and check-bypass questions are asked alone, tagged `[owner-only]`.
  - A picture approval carries `[design:d-xxxxxx]`. Words marked as from Telegram are never approval for the decisions above.
  - Word ordinary product questions without approval phrasing, and give options that name the choices, not bare yes or no.
  - Send `summary`, `result`, `design` pictures and `message` reports. Nothing for progress.
  - Treat an expired dialog as still unanswered.
  - Replace the content of "## Phone requests" with the Telegram rules and remove the pause note. Keep the heading, which an existing test uses.
  - In the check step, say that only `done` or `cancelled` runs `watch done --issue N`, and `waiting` stays recorded.
- Rewrite `docs/agents/PHONE.md`: behaviour, limits of the lifecycle, settings, and reload of the plugin after a pull that changes `orchestrator/`.
- Update `AGENTS.md`, `.bb/AGENTS.md`, the `eb-workflow` skill, `docs/agents/BB.md`, `docs/agents/WATCHDOG.md` (no "main chat in full", no phone records) and the two `docs/HANDOFF.md` rows.
- Update `docs/PROJECT.md`: remove "paused until #385" and describe the Telegram relay, in both mentions of the phone path.
- **Owner one-time list:** create the bot and press Start; enter the bot token and numeric Telegram ID in the plugin settings in bb. The team installs or reloads the plugin.

## Changes to existing tests

All new tests go in new files (`test_telegram_*.py`, plus the replaced `guard.test.mjs`). These changes remove only behaviour the criteria remove.

- **Delete:** `test_bridge_router.py`, `test_bridge_store.py`, `test_bridge_app.py`, `test_bridge_outbound.py`, `test_bridge_adapters.py`, `test_bridge_monitor.py`, `test_bridge_reconcile.py`, `test_bridge_watchdog.py` and the old guard tests. New tests must re-cover what survives: single instance, claim-once, no resend, token secrecy, transcription and provider choice.
- `test_bridge_safety.py`:
  - delete `test_forbidden_actions`, `test_harmless_prose`, `test_approval_and_confirmation_are_whole_message`, `test_every_key_renders`, `test_stop_reasons` and `test_replies_say_what_to_do`;
  - remove `is_forbidden_action` from the tuple in `test_adversarial_input_is_checked_within_a_second`.
- `test_bridge_telegram.py`: the `allowed_updates` assertion in `test_me_and_updates`.
- `test_watchdog_rules.py`: remove the Gemini entry from `MODEL_ORDER`.
- `test_watchdog.py`:
  - change the `FakeBB.mode` default to `"auto"`;
  - update provider and mode expectations in `test_short_reset_waits_resumes_once_then_switches`, `test_long_reset_takes_first_usable_in_order`, `test_call_order_children_notification_and_message`, `test_non_limit_waits_fifteen_minutes_and_avoids_failed_provider` and `test_rejected_start_moves_to_next_provider_and_notifies_once`;
  - set up `test_gemini_warning_without_time_switches_to_codex` and `test_non_limit_…` without marking a Gemini chat, or delete the former;
  - delete `test_mode_is_never_widened`, `test_ceiling_returns_after_a_gemini_narrowing`, `test_auto_to_gemini_to_claude`, `test_manual_narrowing_is_kept`, `test_late_first_start_is_not_taken_for_a_manual_narrowing`, `test_gemini_chat_is_retried_without_handovers` and `test_gemini_is_still_used_when_the_pool_cannot_be_read`;
  - update `test_pending_record_without_tried_providers_loads` to expect an `auto` provider.
  - Any other assertion that expects a replacement without `auto` falls under this item.

## Risks and edge cases

- **A chat writes a question as plain text** and reports nothing: it does not reach Telegram. The rules require the dialog or `report question`. No text guessing is attempted.
- **Approval wording can be missed.** The word check is not proof. The source mark inside every answer, and the rule never to treat it as approval, cover what it misses.
- **False matches:** an ordinary question that uses such wording must be answered on the computer.
- **bb window and server:** closing the window may leave the server, and Telegram, running.
- **Stale code:** the child keeps old code after a pull until the plugin reloads.
- **Token:** processes of the same Windows user can read the plugin's secret file. Agents must not.
- **Recovery** of a receiving chat waits if neither Codex nor Claude is usable.
- **Unproven, so check early and handle defensively:**
  - `hasPendingInteraction` is true for Codex plugin dialogs. If not, list interactions of recently updated chats.
  - The status an expired dialog gets.
  - Dialog commands work without a thread token.
  - How a delivered message appears to the chat.
  - Chat history tells the program's messages from others. If it does not, late answers to expired dialogs are rejected.
  - The plugin folder resolves to the checkout. If not, add a `checkout` setting.
  - The status text is visible in bb and clears after settings are fixed.
  - `python` and `bb` are found from the bb server's environment.

## Verification

"Tests" means new offline tests with a fake bb and a fake Telegram. Numbers follow the order of the criteria in the specification.

| Criteria | How verified |
| --- | --- |
| 1, 13 | Tests: two requests spawn two `auto` chats; with no work none asks; with work nothing is sent before a choice. Regression: of two identical requests, the second spawn is unclear; only the chat with its token is adopted, and with none the first chat is not. |
| 2, 16, 17 | Tests for each report kind, once-only keys and design screenshots. Rule text reviewed. |
| 3, 20, 25 | Tests: non-owner messages and presses; a full-access chat gets only a notice. Regression: every call that carries owner words has the source mark in that same call, and no choice value is submitted. Untagged approval, yes/no-only, `[owner-only]`, no-free-text and unmatched `[design:]` dialogs have no buttons and are never submitted. A delivered design id and an ordinary product question are submitted. |
| 4, 6, 7, 10, 19 | Tests with recorded shapes of both dialogs: header, buttons, free text, several questions, multi-select, reply routing with several chats waiting. |
| 5 | Tests show no other outgoing path. |
| 8, 32 | Tests for the list and an Issue without a chat. |
| 9 | Regression: after the question is closed on the computer, a text reply, button, confirmed voice and photo each deliver nothing and say it is closed. The same when it closes between holding and "Use", and for a late answer after a computer prompt. |
| 11, 12 | Tests: photo and image file, caption, album, dialog reply order, non-owner photo, save path under the ignored `.runtime/`. |
| 14, 15 | Tests: nothing before "Use"; release, deploy and merge wording is delivered. |
| 18 | Tests for a reported question and its linked dialog. Rule text reviewed. |
| 21 | Tests: approval and permission-grant interactions give a notice only. |
| 22, 23 | Watchdog tests: exit `6` for `full`, `accept-edits`, unknown mode and Antigravity; replacements in `auto`. |
| 24 | Test and review: role policy unchanged; no rule or hook restricts role threads. |
| 26 | Search shows the limits, guard hook and monitor are gone. |
| 27, 28 | `guard.test.mjs`: abort, kill, crash, configuration exit. Python tests: EOF, silence, lock. Live bb part is pending. |
| 29, 30 | Tests: restart with open and closed questions, expired dialog, failed and queued delivery. |
| 31 | Tests: replies and new messages reach the replacement chat. |
| 33, 34 | Review of the documents, including `docs/PROJECT.md`; no "paused until #385" remains outside history and ADRs; existing documentation tests pass. |

**Provable only after merge (`pending live`):** 27 and 28 in the installed plugin (bb start, quit, force-close, visible status), and the real-bot path for 2, 4, 10 and 11 (needs the owner's one-time action).

Checks before handoff: Ruff, `python -B -m unittest discover -s orchestrator -t .`, `node --test orchestrator/bridge_guard/guard.test.mjs`, `python -B -m orchestrator roles`, and CI's complexity and dead-code checks.
