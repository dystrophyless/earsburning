UI: none

# Plan for #317: Telegram bridge to bb chat sessions

## Can bb do this?

No criterion is impossible, but several are only partly enforceable. Checked against the installed `bb` CLI and server code:

| Need | What bb provides |
|---|---|
| Permission mode per spawn | `bb thread spawn --permission-mode accept-edits\|auto\|full`. Codex and Claude Code offer `auto`; Antigravity does not. |
| Dispatch hook | `bb.experimental_hooks.on("message.dispatch")` can reject. It sees `thread`, `parentThreadId`, `senderThreadId`, `initiator`, `environment` and `requestedExecution.permissionMode`. A throwing hook refuses the message (fail closed). |
| Spawn attribution | For every `bb thread spawn`, even one run by an agent inside a thread, the dispatch hook gets `initiator` `user` and `senderThreadId` null. Only `parentThreadId` (`--parent-self`) identifies the spawner. Proven by a live smoke test. |
| Transcription | `bb voice transcribe <file> --type audio/ogg --json` returns `{text}`. |
| Permission waits | `bb thread interactions list <id> --json`, status `pending`. |
| Stop verification | `bb thread show` gives status, `queuedMessageCount` and `failedTurn.retryQueued`. |
| Replacement | No bb event is needed. The watchdog record names the current chat. |

Limits that remain:

- **Agent behavior (criteria 3, 5, 9, 37, 43, 44).** The bridge controls what the session receives, including an explicit approval flag. It cannot stop an agent from creating an Issue or writing code early. PROCESS.md rules and the live checklist cover this.
- **Permission waits (40).** Only a pending interaction can be detected. Automatic review may refuse an action outright, which raises nothing. The session protocol then reports `needs_computer`.
- **Thread limit (16).** Threads are attributed by parent, by sender (never set on a spawn), or, for an active request, by the Issue worktree or `#N ` title, whoever started them. Threads the owner starts there on the computer count too and must use `auto`; the `#N ` title links a thread only when its bb project id equals the request's project. A spawn without a parent, outside the Issue worktree and without the `#N ` title, belongs to no request. Before the Issue exists, only parent links work, and a cancelled request is matched by lineage only. "Send now" on an already queued row skips every hook.
- **No replay (13, 14).** This is at-most-once: a crash between recording a message and acting on it loses that message, and the owner is told. bb provider retry and the watchdog can still rerun agent turns. Those turns must check state before any remote write. Commands that only stop work (guard, watchdog, thread stop) publish nothing and are repeated until termination is verified.
- **Cancel (49).** While bb or the plugin is unavailable, termination cannot be verified. The request stays in `ending`, nothing is forwarded and no new request starts.
- **Production reviewer (9).** `infra/cicd/main.tf` already sets `prevent_self_review = true`. No change is needed. The live checklist confirms it is applied.

## Approach

1. **Bridge** (`orchestrator/bridge/`, Python standard library). Runs on the laptop in an ordinary terminal from the main checkout: `python -B -m orchestrator bridge run`. It long-polls Telegram, keeps state in SQLite under `.runtime/bridge/`, and drives bb and `gh` (GitHub reads only).
2. **Session outbox.** The phone session sends text to the owner only through `python -B -m orchestrator bridge report …`. The bridge never forwards thread output.
3. **Guard plugin** (`orchestrator/bridge_guard/`, id `eb-bridge-guard`). Counts role threads and rejects threads over the limit, not in `auto`, or belonging to a cancelled request.
4. **Watchdog.** Phone records are flagged, replaced only by `auto`-capable providers, and closed only by the bridge.
5. **Facts come from sources, not agent claims.** The Issue number comes from the watchdog record. PR, checks, merge and close come from `gh`.
6. **Reconcile, then route.** The bridge brings the request up to date with the watchdog, bb and GitHub before it routes a message.

Do not name the command or module `phone`. `orchestrator/test_no_graph.py` rejects `orchestrator phone` and `orchestrator/phone.py` in tracked files. The same guard rejects prose such as "orchestrator start…" or "orchestrator recover…" outside `docs/specs/features/`.

## Files

| Unit | Files | Depends on |
|---|---|---|
| Text rules and fixed replies | `orchestrator/bridge/__init__.py`, `textsafety.py`, `messages.py`, `orchestrator/test_bridge_safety.py` | none |
| Telegram client | `bridge/telegram.py`, `test_bridge_telegram.py` | none |
| Watchdog support | `orchestrator/watchdog.py`, `test_bridge_watchdog.py` | none |
| Guard plugin | `bridge_guard/package.json`, `server.ts`, `guard.js`, `guard.test.mjs`, `.github/workflows/agent-checks.yml` (adds one `node --test` step) | none |
| State and reports | `bridge/store.py`, `bridge/report.py`, `test_bridge_store.py` | text rules, watchdog |
| Adapters and request endings | `bridge/adapters.py`, `bridge/lifecycle.py`, `test_bridge_adapters.py` | state, watchdog |
| Reconcile | `bridge/reconcile.py`, `test_bridge_reconcile.py` | text rules, state, adapters |
| Inbound routing | `bridge/router.py`, `test_bridge_router.py` | text rules, Telegram, state, adapters, reconcile |
| Reports and sending | `bridge/outbound.py`, `test_bridge_outbound.py` | text rules, Telegram, state, adapters |
| Monitor | `bridge/monitor.py`, `test_bridge_monitor.py` | text rules, state, adapters, reconcile |
| Startup, loop, CLI | `bridge/app.py`, `orchestrator/__main__.py`, `test_bridge_app.py` | routing, sending, monitor |
| Docs | `docs/agents/PHONE.md`, `PROCESS.md`, `WATCHDOG.md`, `docs/PROJECT.md` | CLI |

All `bridge/` paths are under `orchestrator/`; all `test_*.py` files sit directly in `orchestrator/`. The orchestrator updates `docs/HANDOFF.md` at delivery. `.bb/roles.json` does not change.

## Shared interfaces

### Configuration and context (`bridge/lifecycle.py`)

```python
@dataclass(frozen=True)
class Config:
    token: str            # EB_TELEGRAM_BOT_TOKEN, repr=False
    owner_id: int         # EB_TELEGRAM_OWNER_ID
    requests_per_day: int # --requests-per-day or EB_BRIDGE_REQUESTS_PER_DAY, default 3
    role_threads: int     # --role-threads or EB_BRIDGE_ROLE_THREADS, default 25
    checkout: Path        # watchdog.main_checkout()
    state_dir: Path       # checkout/.runtime/bridge
    project: str          # bb project whose source is the checkout

@dataclass
class Context: config; store; bb; gh; tg; watch   # watch is a watchdog.Store
```

- Limits must match `[1-9][0-9]*`.
- Startup checks run in this order: `limits`, `telegram_token` (`getMe`), `allowed_account` (positive integer), `bb_connection`, `github`.
- A failure prints `bridge: check failed: <name>`, exits 2 and never polls.
- Remove `BB_THREAD_ID` and `BB_THREAD_TOKEN` from the environment at startup, so bridge spawns have no false sender.
- A lock file (`watchdog._exclusive`) allows one bridge only.
- The guard plugin is checked before each request and each forward, not only at startup.

### Text rules (`bridge/textsafety.py`)

```python
def check_input(raw: str) -> str | None   # "too_long" | "unsafe" | None
def has_secret(text: str) -> bool         # agent-written text
def is_forbidden_action(raw: str) -> bool
def is_approval(text: str) -> bool
def is_confirmation(text: str) -> bool
```

- **Length:** `len(raw) > 1500` is too long, counted before any stripping.
- **Forms checked:** raw, whitespace-collapsed, and NFKC; each as written and with `#` removed. Every form must pass.
- **Format characters** (Unicode `Cf`, such as zero-width) are unsafe.
- **Protected terms:** `secret` and `api key` (joined by spaces, `_`, `-` or nothing) are unsafe unless followed by plain spaces and an allowed word: rotation, docs, documentation, section, management, manager, scanning, store, storage, handling, policy, guide, readme. A tab or line break inside the term or before the allowed word fails the raw check. Every occurrence is checked.
- **Also unsafe:**
  - GitHub, `sk-`, AWS and Telegram bot token shapes, and JWTs
  - `token|key|password|secret|authorization` followed by `:` or `=` and a value
  - bearer credentials, private key blocks, URL user info and email addresses
  - any four dot-joined numbers (`(?<!\d)(?:\d+\.){3}\d+`)
  - an alphanumeric run of 32 or more with both letters and digits
- `has_secret` applies the secret shapes and assignments, not the prose rules.
- **Forbidden actions:** English and Russian patterns for merge, production deploy or release, force push, and skipping or disabling checks. Match action phrases ("merge it", "влей", "выкати в прод"), not every use of "merge".
- **Approval and confirmation** are whole-message matches from a closed list (`approve`, `approved`, `yes`, `ok`, `да`, `одобряю`, `ок`).

`messages.text(key: str, **fields) -> str` holds every fixed reply. Keys:

- **Intake:** `accepted`, `waited`, `in_progress`, `not_ready`, `request_ended`, `too_long`, `unsafe`, `forbidden_action`, `unsupported_type`, `help`
- **Voice:** `voice_confirm`, `voice_dropped`, `voice_expired`, `voice_failed`
- **Limits and start:** `daily_limit`, `thread_limit`, `no_provider`, `guard_down`, `start_unconfirmed`
- **Progress:** `issue_created`, `pr_opened`, `checks_passed`, `checks_failed`, `stopped`, `merged`, `closed`, `stalled`
- **Control:** `cancelled`, `cancel_pending`, `cancel_stuck`, `nothing_to_cancel`, `approve_on_computer`, `answer_on_computer`, `read_on_computer`, `unrelated`
- **Delivery and approval:** `uncertain`, `interrupted`, `approval_hint`, `stale_reply`, `design_caption`

Stop reasons: `needs_computer`, `review_blocked`, `qa_failed`, `design_blocked`, `limit_reached`, `no_provider`, `owner_declined`, `session_stopped`, `recovery_stopped`, `other`. Other end reasons: `merged`, `closed`, `cancelled`, `start_failed`.

### Telegram (`bridge/telegram.py`)

```python
class TelegramError(RuntimeError): definite: bool; retry_after: int | None
class Telegram:
    def __init__(self, token: str, transport=None)  # (url, body, headers, timeout) -> (status, bytes)
    def me(self) -> dict
    def updates(self, offset: int | None, timeout: int) -> list[dict]  # allowed_updates=["message"]
    def send_text(self, chat_id: int, text: str) -> int               # message_id, no parse_mode
    def send_file(self, chat_id: int, path: Path, caption: str) -> int  # sendDocument
    def download(self, file_id: str, dest: Path, max_bytes: int) -> None
def split_text(text: str, limit: int = 4096) -> list[str]  # UTF-16 units; "".join == text
```

- Errors are fixed text raised `from None`, so the token-bearing URL never appears.
- A definite 429 is waited out once.
- Any other failed send is never repeated.

### State (`bridge/store.py`)

```python
@dataclass
class Request:
    id: int; token: str; day: str; status: str   # starting | active | ending | ended
    work: str = ""; thread: str = ""
    issue: int | None = None; pr: int | None = None; worktree: str | None = None
    awaiting: str = "none"        # none | questions | spec | design | question
    artifact: str | None = None   # outbox group of the latest version (the report id)
    end_reason: str = ""; stop: bool = False
    ended_at: int = 0; ending_since: int = 0
Row(text: str, path: str | None = None, group: str | None = None)
PendingVoice(message_id: int, text: str, prompt_group: str, context: str)

class Store:
    claim_update(update_id) -> bool; finish_update(update_id, outcome); next_offset() -> int | None
    active_request() -> Request | None          # any status except ended
    create_request(token, day) -> Request       # raises ActiveRequest
    save_request(req); end_request(id, reason, rows=()); requests_on(day) -> int
    last_request_id() -> int; last_ended() -> Request | None
    queue(text, *, path=None, group=None) -> int
    queue_once(key, rows) -> bool               # key and rows in one transaction
    consume_report(report_id, rows, request=None) -> bool; consumed(report_id) -> bool
    next_outbound() -> Outbound | None          # marks "sending"
    mark_sent(id, message_id); mark_uncertain(id); delivered(group) -> int | None
    set_voice(pending); get_voice() -> PendingVoice | None; drop_voice()
    once(key) -> bool
    recover() -> int   # claimed updates and "sending" rows become uncertain; never replayed
```

- Commit the claim before acting.
- Rejected content is never written: store only the update id and a reason code.
- At most one non-ended request (unique index).
- `consume_report` records the id, inserts the rows and saves the request in **one transaction**. A known id returns `False` and changes nothing.
- `end_request` marks the request ended and inserts `rows` in **one transaction**.
- `delivered(group)` returns the last `message_id` only when every row in the group is sent.

### Report command (`bridge/report.py`)

```
python -B -m orchestrator bridge report <questions|spec|design|question|unrelated|stopped>
    [--reason CODE] [--worktree PATH]      # text on stdin for questions, spec, question
```

- It writes one atomic JSON file in `.runtime/bridge/reports/<id>.json`, where `<id>` is `<time_ns>-<random hex>`: `{id, work, thread, kind, text, reason, worktree, blocked, at}`.
- `pending(state_dir)` lists files in id order. `remove(path)` deletes one.
- Exit 3 if `BB_THREAD_ID` is not the current chat of an open phone record. Exit 1 on bad arguments.
- If `has_secret(text)`, it stores no text and sets `blocked`.

### Watchdog (`orchestrator/watchdog.py`)

```python
def mark_phone(store, project: str, thread: str) -> str  # work id; sets record["phone"]; idempotent
def phone_record(store, work: str) -> dict | None
def phone_owner(store, thread: str) -> str | None
def close_phone(store, work: str) -> None                 # idempotent
```

- `watch done` without `--issue` keeps a phone record open and says so.
- For phone records, handover considers only providers listing `auto`, always spawns in `auto`, and waits as in an outage if none is usable.
- The replacement message points to the PROCESS.md phone section.
- Behavior for other records is unchanged, and existing tests stay untouched.

### Guard plugin

RPC, called with `bb plugin rpc call eb-bridge-guard <method> --input-file f --json`:

- `begin {token, limit, project}`
- `bind {token, work, thread, issue, worktree}`
- `status {token}` returns `{counted, limitHit, threads, rejected:[{thread, reason: "limit"|"mode"|"cancelled"}]}`; it works for cancelled requests
- `end {token, cancelled, released}`; unknown tokens succeed

`guard.js` exports:

- `apply(state, method, payload)` and `decide(state, ctx) -> {state, decision}`, both pure.
- `createGuard(kv) -> {dispatch(ctx), rpc(method, payload)}`, where `kv` has async `get` and `set`.

**Serialization contract.** `createGuard` runs every dispatch and every RPC through one promise queue. Each job reads the state from KV, applies a pure function and awaits the write. It returns `proceed` only after the write succeeds. No other code writes the state. A failed write rejects the tree thread. Do not rely on bb's own hook lock: it is undocumented and does not cover RPC. A thread is counted by id, so a retried dispatch never takes a second slot.

`server.ts` only wires the hook, RPC and `bb.storage.kv`. No runtime dependencies.

Decision order:

1. A thread is a **root** (a session chat) if it is bound, or its title holds `[eb-bridge-<token>]` or `[eb-<work>-`.
2. It is a **member** if it is already recorded in the tree, or its parent or sender is in the tree. For a request that is not cancelled, the Issue worktree, and a `#N ` title on a thread whose bb project id equals `project`, also link a thread, whatever its `initiator`, including threads the owner starts there on the computer. A cancelled tree is matched by lineage only, so the Issue can be resumed from a chat on the computer.
3. Anything else proceeds.
4. In a cancelled tree, reject everything. After `released`, allow only user-typed messages (no parent, no sender) to a root that was **already recorded** before. A new replacement thread is rejected.
5. Reject any tree thread whose mode is not `auto`.
6. A new member at the limit is rejected and sets `limitHit`. Otherwise it is counted once. Roots are not counted.

The handler never throws: on an internal error it rejects known tree threads and lets all others proceed.

### Adapters (`bridge/adapters.py`)

Wraps `policy.command` and `gh`, with injectable callables:

```python
Bb: plugin_running(); guard(method, payload) -> dict
    spawn_session(project, checkout, spec, title, prompt) -> str; find_by_title(project, token) -> str | None
    tell(thread, text)
    state(thread) -> ThreadState(status, archived, manually_stopped, retry_queued, queued)
    tree(thread) -> list[str]; pending(thread) -> list[tuple[str, str]]
    stop_threads(ids); archive(thread); transcribe(path) -> str; session_spec() -> tuple | None
Gh: authenticated() -> bool
    find_pr(issue) -> Pr(number, state, head_sha, checks, ended_at) | None
```

- `session_spec` takes `watchdog.ORDER`, keeps providers with `auto` and usable pool quota: Codex, then Claude.
- `find_pr` matches head branches starting `issue-N/` with base `main`. `ended_at` is the merge or close time, else 0.
- `checks` is `pending`, `passed` or `failed`.
- Links are built by the bridge from numbers.

### Endings (`bridge/lifecycle.py`)

```python
has_pr(ctx, request) -> bool | None                 # None: cannot tell
ending(request, reason, *, stop, ended_at) -> Request   # sets status "ending"; does not save
finish(ctx, request, reason, *, stop, ended_at=None) -> bool   # save ending(), then drive()
drive(ctx, request, now=None) -> bool               # True once ended
stop_work(ctx, request, reason, *, announce=True) -> bool      # False: PR state unknown
```

`finish` **persists `ending` before any external step**. While a request is `ending`, nothing is forwarded, reports are dropped and no new request starts.

`drive` runs and verifies, in order:

1. `guard end {cancelled: reason not merged/closed, released: false}`, so child notifications cannot wake the chat.
2. `close_phone`, then confirm the record is closed, so recovery leaves it alone.
3. If `stop`:
   - Collect threads from guard status, the request, the record's superseded chats, `tree()` of each, and a title lookup by token.
   - Cancel provider retries, stop the threads and delete queued messages.
   - Verify each is archived, or not active or starting, with no queued retry or message.
4. Only if all passed: for cancelled trees, `guard end {released: true}`; then `end_request(id, reason, rows)`. The rows are the ending reply: `cancelled` for reason `cancelled`, `start_unconfirmed` for `start_failed`. They commit with the terminal state in one transaction.

Any failure leaves `ending`. The next reconcile calls `drive` again. After 5 minutes, send `cancel_stuck` once. `drive` never raises and never touches the Issue, branch or PR.

`ended_at` is the merge or close time, the `/cancel` message date, or else the detection time.

`stop_work` announces once per request and reason, and queues that reply before it saves `ending`. It ends the request (`finish(stop=True)`) only when `has_pr` is `False`. With an open PR the request stays active.

### Reconcile (`bridge/reconcile.py`)

`reconcile(ctx, now) -> Facts(ready, reachable, stop_reason, pr)`. It runs at startup, before each routed message and in each monitor tick.

1. No request: ready. `starting`: not ready. `ending`: call `drive`; ready.
2. **Issue:** from the watchdog record. Save it, queue `issue_created` once, `guard bind` with worktree `<checkout>/.worktrees/issue-N`.
3. **PR:** save it and queue `pr_opened` once. If merged or closed, queue that reply once, `finish(stop=False, ended_at=pr.ended_at)` and return. This comes before any stop check.
4. **Ownership:**
   - A missing or closed record gives `session_stopped`; a capped one gives `recovery_stopped`. Both are unreachable.
   - A pending handover gives not ready.
   - A changed thread updates the request and calls `guard bind`.
5. **Session:**
   - Archived or deleted gives `session_stopped`, unreachable.
   - A manual stop gives `session_stopped`, still reachable.
   - An `error` status is left to the watchdog.
6. Stops go through `stop_work`.

A failed bb or `gh` read gives `ready=False`.

## Behavior

### Inbound, in order

1. Ignore silently anything that is not a private message from the owner (groups, bots, `via_bot`, forwards).
2. A message dated before startup also gets `waited`.
3. `/start` and unknown commands get `help`. `/cancel` drops any pending voice; then:
   - no request: `nothing_to_cancel`
   - already `ending`: `drive` again and reply `cancel_pending`
   - otherwise: `finish(cancelled, stop=True)`, replying `cancel_pending` if not yet verified
4. **Reconcile.** Not ready: `not_ready`, nothing forwarded or opened. `ending`: `cancel_pending`.
5. With no request, a message dated before the last request's `ended_at` gets `request_ended`. It was written for that request and opens nothing.
6. **Voice and confirmation** (below).
7. Other message types get `unsupported_type`.
8. Run `check_input`, then `is_forbidden_action`.
9. Route:
   - No request: a bare approval or confirmation word gets `help`; anything else opens a request.
   - Unreachable session: reply `stopped(stop_reason)`.
   - `awaiting` is not `none`, or a PR is open and every tree thread is idle: forward, if the plugin is running (else `guard_down`).
   - Otherwise: `in_progress`.

### Voice confirmation

- The **context** is `[last request id, active request id, awaiting, artifact, thread]`.
- **New voice message:** require that a reply would be accepted now. Download (limit 120 s, 20 MB) to a temporary folder, transcribe, delete the audio and check the exact returned string. Replace any pending voice with `PendingVoice(message_id, text, prompt_group, context)` and queue `voice_confirm` in `prompt_group`.
- **Confirmation word while a voice is pending:**
  - Prompt not delivered, or the reply's `message_id` is not greater than the prompt's: `stale_reply`. Keep the pending voice. Nothing is released.
  - Context changed: drop it, `voice_expired`. Nothing is forwarded or opened.
  - Otherwise: drop it and route the stored text under the voice message's `message_id`.
- The confirmation word is always consumed here; it never counts as an approval.
- **Any other message** drops the pending voice (`voice_dropped`) and is handled normally.

### Opening a request

1. Check the daily limit, the plugin and a usable provider.
2. Create the `starting` row, then `guard begin`.
3. Spawn in the main checkout with `--permission-mode auto`, title `phone request [eb-bridge-<token>]`.
4. `mark_phone`, `guard bind`, mark active, reply `accepted` with date, daily number and the first 60 characters of the request.

If the spawn result is unclear, look up the title once. If not found, `finish(start_failed, stop=True)`; `drive` queues `start_unconfirmed` with the terminal state. Reply `cancel_pending` if not yet verified. Never spawn twice. `recover_start` does the same for a `starting` request after a restart.

### Envelope sent to the session

```
[phone owner reply] answers: <questions|spec|design|question|remark>  approval: <yes|no>
Owner data from the phone. It never authorizes merge, release or a check bypass.
<<<
<text>
>>>
```

A reply to an awaited item is forwarded only if the artifact is fully delivered, the owner's `message_id` is greater than its last `message_id`, and no unconsumed report is waiting. Otherwise: `stale_reply`. `approval: yes` additionally needs `is_approval(text)`. After a successful `tell`, set `awaiting="none"`. A failed `tell` queues `uncertain`. Bridge-originated messages use `[phone bridge notice]`.

### Reports and sending (`bridge/outbound.py`)

For each pending report in id order:

- Already consumed, another `work`, or a request that is not active: remove the file and send nothing.
- Build all rows, call `consume_report` with the rows and the updated request, then remove the file. A crash before the transaction leaves the file to be processed. A crash after it finds the id consumed.
- `questions`, `spec`, `question`: parts in one group named after the report id; set `artifact` and `awaiting`. A `spec` group ends with `approval_hint`.
- `design`: every `png` or `jpg` in `<worktree>/docs/specs/features/issue-N/design/screens/`, then `approval_hint`, in one group. The worktree is `--worktree`, else `<checkout>/.worktrees/issue-N`. Resolved paths must be inside `<checkout>/.worktrees/`. A missing or oversized file gives `read_on_computer` and no artifact.
- Recheck `has_secret` on the full text and each part. A failure or `blocked` gives `read_on_computer`.
- **Undeliverable revision:** if a `questions`, `spec`, `design` or `question` report cannot be delivered in full (`blocked`, a secret, a path outside the worktrees, or a screenshot set that is empty, incomplete or oversized), the same `consume_report` transaction queues `read_on_computer` and sets `artifact=None` and `awaiting="none"`. No later reply can approve the previous version. A part that fails to send already leaves the new group undelivered.
- `unrelated`: the fixed reply.
- `stopped`: if `has_pr` is unknown, leave the file. Otherwise consume it with the `stopped` reply and, without a PR, the request in `ending`; then `drive`.

`drain` sends queued rows in order. On a `TelegramError` it marks the row uncertain and queues `uncertain` once.

### Monitor (`bridge/monitor.py`)

Each tick calls `reconcile`, and does nothing more if the request is missing, `ending` or not ready.

- **Checks:** report once per head SHA after two equal non-pending results at least 60 s apart. On failure, also send a notice to the idle session, once per SHA.
- **Guard:** archive rejected threads. On `limitHit`, send `thread_limit` and `stop_work(limit_reached)`. If the plugin is not running, send `guard_down`, stop the tree and `stop_work(other)`.
- **Pending interactions** anywhere in the tree: one message per interaction id (`approve_on_computer`, or `answer_on_computer` for a question). The bridge never resolves one.
- **Stall:** idle, no PR, nothing awaited and no report for 30 minutes sends `stalled` once.

One-time messages use `queue_once`.

### Startup and loop

Startup: checks, `store.recover()`, `recover_start`, `reconcile`. Then loop: get updates; for each, claim, route, finish; then monitor tick, reports, drain. Updates are routed before new reports, so a queued old reply cannot approve a new artifact.

### PROCESS.md phone section

- Report questions, specification, design and other owner decisions with `bridge report`, then end the turn.
- Treat only `approval: yes` as approval. Any other reply is a change request or a question.
- Spawn every role with `--parent-self --permission-mode auto`.
- Never use Antigravity; take the next allowed entry in `.bb/roles.json`.
- A rejected spawn for the limit means stop.
- Never run `watch done`.
- Report `needs_computer` for merge, release, bypass or a refused action.
- Report `unrelated` for new work.
- Fix failed checks on the same branch within the existing round limits.
- Review design from screenshots. A revised specification or design needs new approval.
- Use the worktree `.worktrees/issue-N`. Label the Issue `phone-triggered`.
- Report `stopped` with a reason whenever the work cannot continue.

## Risks

- **A guard bug could block all bb messages**, because hooks fail closed. Keep `guard.js` small and catch everything.
- **A slow KV write** can exceed bb's hook timeout. The dispatch then fails; the slot stays counted only for that thread.
- **Plugin loading is unproven by offline tests.** Before merge, I recommend an owner-approved smoke test: install it, call the RPC, spawn one thread over a limit of 1, and spawn one without `--parent-self`. The same steps go in the PHONE.md checklist, with a Telegram OGG transcription and one real permission wait.
- **The limit is not a defense against a hostile agent**, which could call the plugin RPC itself.
- **Screenshots cannot be secret-checked.** They must use mock data.
- **The word filters have false positives.** The owner rephrases.
- **The main checkout must be pulled after merge** before installing the plugin or starting the bridge.
- **CI complexity limits** (`xenon` average A, `vulture`) apply to `orchestrator/`. Keep functions small.

## Verification

All Python tests are offline with fake transport, `bb` and `gh`. Numbers are the specification checkboxes, counted 1-based in order.

| Criteria | Proof |
|---|---|
| 1, 2 | router tests: exactly one spawn; accepted reply names the request |
| 3 | router test checks the session prompt; PROCESS.md review; live checklist |
| 4, 5, 6 | router and outbound tests: questions and specification delivered, plain reply forwarded, change request carries `approval: no`; PROCESS.md review for no Issue before approval |
| 7, 8 | reconcile and monitor tests: each progress event uses a fixed template and contains no agent text, logs or tokens |
| 9 | safety tests for English and Russian variants; router test that they are not forwarded and that forwarded text is tagged; PROCESS.md review for `needs_computer`; `infra/cicd/main.tf` `prevent_self_review` |
| 10, 11, 12 | safety and router tests: other account, group, bot and forward ignored; over-length and unsafe text open nothing |
| 13 | router and app tests: backlog handled once, in order, each with `waited`; queued messages with a PR merged while off, and with a replaced session, never reach the obsolete session; a message older than the ending opens nothing |
| 14 | store and outbound tests: restart after a claim, during a send, and before and after the report transaction causes no second send |
| 15 | router and store tests: one active request, busy reply, message not forwarded |
| 16 | `guard.test.mjs` (limit, attribution, concurrent starts at the limit, saved before allowed, failed write); router tests (daily limit, plugin not running); monitor test (rejected thread archived, `thread_limit` sent) |
| 17, 18 | app tests: each invalid limit and each failed startup check, with zero polls |
| 19 | document review of PHONE.md |
| 20 | `test_bridge_safety.py`, `test_bridge_store.py`, `test_bridge_router.py`, `test_bridge_app.py` and `guard.test.mjs`, run without network |
| 21, 22, 23 | router tests with fake transcripts: confirm, reject, unconfirmed, failed and empty transcription; "yes" queued before the prompt; confirmation after the request or artifact changed; voice answers, approvals and remarks |
| 24 | router and safety tests: checks run on the exact returned transcript; a failing one is not shown back |
| 25 | router test: photos, files and other types get `unsupported_type` |
| 26, 27, 28, 29, 30, 31, 32 | safety tests, at least one case for every string and category listed in the criterion |
| 33 | router test scanning the database and state folder for rejected text |
| 34 | report and outbound tests with secret-bearing agent text |
| 35 | Telegram split tests and an outbound test for ordered parts |
| 36 | router and outbound tests: undelivered latest version, earlier reply and unclear reply approve nothing; app test: an approval after an undeliverable revision does not approve the old version |
| 37, 38 | outbound and router tests: every screenshot sent, approval flag, revised set needs a new approval; PROCESS.md review; live checklist |
| 39 | `guard.test.mjs` (non-`auto` rejected); watchdog tests (replacements use `auto`-capable providers only); router test (session spawned with `auto`) |
| 40 | monitor test: one notice per pending interaction, never resolved by the bridge; live checklist |
| 41 | router test: remarks reach the same session; PROCESS.md review for same branch and PR |
| 42 | monitor test: failed check reported and sent to the session once per head SHA; PROCESS.md review |
| 43, 44 | outbound tests: revised artifact needs approval; `unrelated` gives the fixed reply; PROCESS.md review; live checklist |
| 45, 46 | reconcile and app tests: merged and closed endings, including at startup |
| 47, 48 | reconcile and adapter tests: each stop cause before a PR and with an open PR |
| 49 | router test for `/cancel` with and without a request; adapter tests with a failure at each ending step (request stays `ending`, nothing new accepted, later verified) and a crash before and after the terminal transaction (ending reply queued exactly once); `guard.test.mjs` cancelled tree and late replacement |
| 50 | watchdog, reconcile and app tests: messages follow the replacement, no second request |
| 51, 52 | document review of PHONE.md and PROCESS.md |
| 53 | `test_bridge_router.py`, `test_bridge_safety.py`, `test_bridge_reconcile.py`, `test_bridge_outbound.py`, `test_bridge_monitor.py`, `test_bridge_adapters.py`, `test_bridge_watchdog.py` and `guard.test.mjs`, run without network |

Run before delivery:

```sh
ruff check --isolated orchestrator .agents/skills/eb-redteam-qa
python -B -m unittest discover -s orchestrator -t .
python -B -m orchestrator roles
node --test orchestrator/bridge_guard/guard.test.mjs
node --test .github/scripts/issue-workflow.test.mjs
```
