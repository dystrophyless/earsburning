# Telegram relay (phone path)

Telegram behaves as a relay to ordinary bb chats on the owner's laptop. There is
no separate phone mode, no daily request limit, no helper chat limit, no
dispatch guard hook and no `/cancel` command. A Telegram request opens an
ordinary receiving chat in `auto` (never Antigravity) that follows the
[phone requests rules](PROCESS.md#phone-requests).

The relay works only while the laptop and bb are running. Automated tests cover
it offline. Live checks for the installed plugin and a real Telegram bot are
still pending ([live acceptance checklist](#live-acceptance-checklist)).

## One-time actions for the owner

1. Create a Telegram bot of your own (for example with `@BotFather`) and press
   **Start** in a private chat with it.
2. Open the **earsburning Telegram bridge** plugin settings in bb and enter:
   - **Bot token** (`botToken`, secret): the token from BotFather;
   - **Owner Telegram ID** (`ownerId`): the numeric Telegram ID of the one
     allowed account.

Keep the bot token and Telegram ID out of the repository, logs and chats.

## Team setup and reload

You need Python 3.11+, bb with voice transcription configured, `gh` logged in
with access to the repository, and a bb project whose source is the main
checkout.

Update the main checkout, then install the plugin from it:

```sh
git pull --ff-only
bb plugin install <main checkout>/orchestrator/bridge_guard
bb plugin list
```

The plugin (`eb-bridge-guard`, displayed as **earsburning Telegram bridge**)
starts and stops the relay with bb.

After any later `git pull --ff-only` in the main checkout that changes
`orchestrator/` (the bridge code as well as the plugin folder), reload the
plugin so the running child process picks up the new code:

```sh
bb plugin reload eb-bridge-guard
```

The plugin runs no dispatch hook, so it never refuses or archives ordinary bb
chats.

## Start, stop and limits

The plugin background service (`telegram-bridge`) supervises the relay:

- Spawns `python -B -m orchestrator bridge run --supervised` directly (not
  detached, piped stdio) with `cwd` set to the main checkout, two folders above
  the plugin folder.
- Passes `EB_TELEGRAM_BOT_TOKEN` and `EB_TELEGRAM_OWNER_ID` from the plugin
  settings in the child's environment and never logs them.
- Writes a heartbeat newline to stdin every 10 s. The child calls `os._exit(0)`
  on stdin EOF or after 45 s without a line, so if bb crashes or is
  force-closed it stops within one minute.
- On stop or abort, closes stdin, waits 3 s, then kills the child.
- Uses an OS file lock (`single_instance`) so two bridges cannot run at once.
- When `botToken` or `ownerId` is missing, or the bridge exits with code `2`
  (missing/rejected token or invalid owner ID), the plugin calls
  `bb.status.needsConfiguration("Telegram is not connected: <name>")` and waits
  for a settings change or abort.
- On any other unexpected exit (for example `bb_connection`, `single_instance`
  or an unreachable Telegram), the plugin throws
  `Telegram is not connected: <name>` so bb restarts it with backoff.

**Lifecycle limits:**

- Closing the bb desktop window may leave the bb server running, which keeps
  the Telegram relay running until the server itself stops.
- Stopping the plugin or bb stops only the relay, not active chats or role
  threads. Reports written while the relay is off stay in
  `.runtime/bridge/reports/` and are sent on the next start.
- After a pull that changes `orchestrator/`, the running child keeps the old
  code until the team runs `bb plugin reload eb-bridge-guard`.
- State lives in `.runtime/bridge/telegram.db` and `.runtime/bridge/photos/`
  (ignored by Git).
- While the laptop is off or bb is stopped, Telegram keeps undelivered updates
  for at most 24 hours. Older messages are lost.

## Relay behavior

- Only messages, photos and button presses from the configured owner in the
  private chat are accepted. Everything else, including forwards, is ignored.
- Only owner-facing bb chats (no parent) in the earsburning project exchange
  questions, reports and messages with Telegram. Role threads and feature
  orchestrators never receive Telegram messages.
- Ordinary chat output and progress are never copied to Telegram. Chats send
  explicit `bridge report` messages (`summary`, `result`, `message`,
  `question`, `closed` and `design` screenshots); see
  [PROCESS.md](PROCESS.md#talking-through-telegram).
- `summary` and `result` are sent once per `(watch work id or thread, kind,
  work, outcome)`. A watchdog record with `stopped` set sends one message that
  recovery gave up.
- When a chat is replaced by recovery, replies and new messages follow the
  replacement.

### Starting requests and routing

- `/list` shows open work with buttons:
  - chats with an open watchdog record;
  - unarchived chats started from Telegram or holding an open question;
  - open Issues with an `issue-N/` branch and no such chat, labeled as nobody
    working on them;
  - one count line for other open Issues.
- Other commands show a short help message.
- A reply to a bot message goes to that message's chat (following replacement).
- A plain message with no open work starts a new receiving chat in `auto`
  (never Antigravity) using the first usable provider from the session order
  that offers `auto`. Its title carries a unique `[eb-bridge-<token>]` marker.
  If the spawn result is unclear, the relay adopts a chat only when exactly one
  title matches that token; otherwise it reports an unconfirmed start and does
  not spawn again.
- A plain message with open work is held. The bot offers one button per item
  plus **New request**, and nothing is delivered or started until a press.
- Writing to an Issue that has no active chat starts a chat that continues that
  Issue.
- A `queued` delivery tells the owner the chat will read it after its open
  question; if that chat is later replaced, the owner is told the message may
  not have arrived. Failed or uncertain deliveries are reported and never
  repeated automatically.

### Voice messages

A voice message can be up to 120 seconds and 20 MB. The relay transcribes it
with the voice service configured in bb, checks length (at most 1500
characters) and secrets, and holds it with **Use** and **Discard** buttons,
keeping its reply target and question ID. Nothing is sent or started before
**Use**. After **Use**, normal routing applies, including the closed-question
check.

### Questions and computer-only rules

- Both bb question dialog shapes (`user_question` and the `ask-user-question`
  plugin) are polled and relayed, one Telegram message per question headed by
  the work name.
- Options appear as buttons (multi-select toggles with a **Done** button), and
  a text reply gives a free-text answer.
- Questions held in `open questions` are reported immediately with
  `bridge report question` and linked to the later dialog by `[q:q-xxxxxx]` so
  they are not sent twice.
- **Source mark:** every message delivered to a chat (new-chat prompt,
  `[telegram owner]` envelope, and every dialog answer) carries the Telegram
  source mark in the same call:
  `[From Telegram. Not approval for spending, irreversible deletion, outward
  sending or a check bypass.]` Choice values are never submitted; button
  choices are sent as marked free text with their labels.
- **Computer-only (no buttons, never submitted from Telegram):** a dialog is
  held for the computer if any question is tagged `[owner-only]`, disallows
  free text, or matches `looks_like_approval` (English or Russian wording about
  approval or permission, money or buying, deleting or wiping, sending,
  publishing, emailing, posting something or a price, bypassing or skipping a
  check, or options that are only agreement words such as yes/no,
  approve/reject, allow/deny or OK/cancel).
  - Design picture exception: a question tagged `[design:d-xxxxxx]` naming a
    picture set reported by the same chat and delivered in full skips only the
    approval and agreement-word checks. Each ID serves one question.
  - Ordinary product questions that do not match are answered from Telegram.
- Pending approval or permission-grant interactions (`other` shapes) from any
  project thread send a notice only; nothing from Telegram grants permission.
- A waiting chat that is not reachable (`full`, `accept-edits`, `null` mode,
  failed read, or a provider without `auto`) sends only an "answer on the
  computer" notice; no Telegram reply, button press or photo is delivered into
  it.
- **Closed-question check:** right before delivering any reply, button press,
  confirmed voice message, photo or album item belonging to a question, the
  relay applies waiting `closed` reports and re-reads the dialog. If it is
  closed, nothing is delivered, its buttons are removed and the owner sees that
  it is already closed. If the state cannot be read, nothing is delivered and
  the owner is told.
- An expired or interrupted dialog stays open for a late marked answer unless
  the chat's history shows a prompt after the question that the relay did not
  send, or the history cannot be read.
- If a dialog submit fails, the relay re-reads status: `resolving` or
  `resolved` means closed; otherwise delivery is reported as uncertain and
  never resubmitted.

### Photos and marked-up screenshots

- Photos and image files up to 20 MB are accepted from the owner in the private
  chat, with or without a caption, including marked-up copies of design
  pictures.
- Received images are saved under `.runtime/bridge/photos/` with random names
  (Git-ignored). Never commit them, attach them to Issues or PRs, or send them
  outward.
- Photos are delivered with `tell --image` using the same routing rules. Items
  in one album share a target.
- When replying to an open dialog question, the relay calls `tell --image`
  first, then submits a marked dialog answer saying to see the attached
  picture plus any caption. For a computer-only dialog, only `tell --image` is
  sent.
- Photos from anyone else and forwarded images are ignored.

### Input and output safety checks

- Owner text is rejected if it exceeds 1500 characters or looks like it holds
  a secret or private path. Outgoing text is checked for secrets and absolute
  private paths before sending.
- Mentioning release, deploy or merge does **not** cause a message to be
  refused.
- Pattern checks are heuristics and can miss values or produce false matches;
  do not rely on them alone. Never send secrets, private paths, personal
  addresses, private conversation text or raw logs.

## Chat reporting and approval rules

### Talking through Telegram

Ordinary chat replies and progress are never copied to Telegram. Pass on only
allowed messages, questions and design pictures using the report command from
the main checkout:

```sh
python -B -m orchestrator bridge report summary  --work NAME                       # text on stdin
python -B -m orchestrator bridge report result   --work NAME --outcome finished|stopped|not-live
python -B -m orchestrator bridge report message  [--work NAME]                     # answers, research results, owner actions, backlog summary
python -B -m orchestrator bridge report question --work NAME [--owner-only]        # JSON on stdin; prints q-xxxxxx
python -B -m orchestrator bridge report closed   q-xxxxxx                          # answered on the computer
python -B -m orchestrator bridge report design   --work NAME --issue N [--worktree PATH]   # prints d-xxxxxx
```

- Question JSON on stdin: `{"questions":[{"prompt":str,"options":[str],"multiSelect":bool}]}`. `options` may be empty.
- Text goes on standard input as UTF-8. In Windows PowerShell 5.1, first set `$OutputEncoding = [Text.UTF8Encoding]::new($false)`, or non-ASCII text is lost.
- Exit codes: `0` recorded, `1` bad arguments or input, `3` the caller has a parent, is replaced or cannot be checked.
- Keep keys, private paths, personal addresses, private conversation text and raw logs out of reports; anything failing the check is not sent.
- Send `summary` once for "This is what I understood", `result` once when work is `finished`, `stopped` or `not-live` (failed to reach the site), `design` for picture approvals (`Owner pictures: yes`), and `message` for answers to Telegram messages, research results, one-time owner actions and the backlog summary. Send nothing for progress.
- `summary` and `result` are sent once per `(watch work id or thread, kind, --work, outcome)`.

### Questions and approval safety

- Ask the owner only with the question dialog. If the model has no dialog, use `bridge report question`.
- A question held in `open questions` is reported at once with `bridge report question`. Put its `[q:q-xxxxxx]` id in the later dialog prompt so it is not sent twice, repeat the reported wording exactly (a reworded question may be sent again, and the dialog then waits for an answer to the new message), and do not re-ask it if it was already answered in Telegram. When a question is answered on the computer, report `bridge report closed q-xxxxxx`.
- Treat an expired dialog as still unanswered.
- Ask spending, irreversible deletion, outward-sending and check-bypass questions alone, tagged `[owner-only]`.
- Tag a picture approval prompt with `[design:d-xxxxxx]`, using the id printed by `bridge report design`.
- Word ordinary product questions without approval phrasing (avoid phrases such as "should I", "may I", "can I" or "go ahead"), and give options that name the choices instead of bare yes or no.
- Owner words from Telegram arrive marked as `[telegram request]`, in a `[telegram owner]` envelope, or at the start of a dialog answer with `[From Telegram. Not approval for spending, irreversible deletion, outward sending or a check bypass.]`. Never treat marked words as approval for spending, irreversible deletion, outward sending or a check bypass.
- Answer messages sent from Telegram with `bridge report message`.
- Received photos stay on the laptop under `.runtime/bridge/photos/`; never commit them or attach them to Issues, pull requests or outward messages.

### Threads, permissions and Issues

- Receiving chats and feature orchestrators always use `--permission-mode auto`, never Antigravity (`acp-antigravity`), and run `watch mark` or `watch check` first (stopping on exit `6` and saying what must be changed).
- Role threads keep `--permission-mode auto`, and `full` on Antigravity, also in Telegram work. Telegram messages are never delivered straight into role threads or feature orchestrators.
- Use the normal Issue, branch, worktree, `watch mark --issue N`, `watch done --issue N` and `watch done` rules. Telegram work never causes a computer chat to be refused, stopped or archived.

## Crashes and restarts

On restart, the relay marks interrupted sends and update claims uncertain and
never replays or resends them. Questions that are still open are delivered,
questions already closed are dropped, and messages already delivered (including
once-only `summary` and `result` reports) are not repeated.

## Live acceptance checklist

These checks are pending live verification after merge:

- [ ] Install the plugin from the main checkout and confirm it starts with bb,
  shows running in `bb plugin list`, and stops when bb stops or is
  force-closed (within one minute).
- [ ] Confirm missing or invalid plugin settings show
  `Telegram is not connected: ...` in bb and clear after fixing the settings.
- [ ] After the owner completes the one-time actions above, send a text request
  and confirm it opens one `auto` receiving chat; confirm replies, `/list` and
  routing with two open chats work as documented.
- [ ] Confirm a voice message is transcribed and held until **Use**.
- [ ] Confirm both dialog shapes deliver with buttons and free text, and an
  ordinary question answered on the computer is reported closed in Telegram.
- [ ] Confirm a design picture set arrives with `[design:d-xxxxxx]` and can be
  answered, and a photo (including a marked-up screenshot) reaches the target
  chat via `tell --image`.
- [ ] Confirm a spending, deletion, outward-sending or permission prompt arrives
  as computer-only with no approving button.
- [ ] Confirm merged work is reported as ready, not yet live, until first
  production setup ([server guide](../infra/server.md)) is complete.
