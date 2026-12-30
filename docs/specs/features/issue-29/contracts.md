# bb contracts for #29

Source: `bb` 0.52.1 on Windows, read-only calls on 2026-12-30, all with `--json`, plus installed `bb guide thread-messaging` text for write and queue-transition semantics not observed in read-only samples. Fixtures keep the observed shapes. Ids, titles and texts are replaced, and lists are shortened. Unknown fields are ignored.

| Command | Fixture | Fields read | On an unexpected shape |
| --- | --- | --- | --- |
| `thread list --project <id> --include-hidden --limit --offset` | `fixtures/thread-list.json` | bare array: `id`, `projectId`, `providerId`, `title` (may be null), `status`, `parentThreadId`, `archivedAt`, `deletedAt`, `hasPendingInteraction`, `activity.active*Count` | Not an array: project error. A row without `id` or `status`: skipped with an error. |
| `thread show <id>` | `fixtures/thread-show.json` | `thread.status`, `thread.providerId`, `thread.failedTurn.turnRequestId` | Error for that thread |
| `thread log <id> --all [--after-seq N]` | `fixtures/thread-log.json` | bare array: `seq`, `type`, `createdAt` (ms), `data.status`, `data.reason`, `data.item.type`, `data.item.text`, `data.senderThreadId`, `data.target.kind`, `data.input[].text` | Error for that thread; the cursor does not move |
| `thread queue list <id>` | `fixtures/queue-list.json` | bare array: `id`, `state`, `waitingOn.kind`, `content[].text` | Not an array: stall held, nothing sent. Missing or unknown `state` on a row (or a non-dict row): treated as `live` (holds stall, treated as pending delivery so nothing is duplicated). |
| `thread queue delete <id> <msg-id>` | none; write command | exit code only | Not called by the helper pass; terminal queue rows are kept (only handover cleanup deletes queued rows on a superseded chat) |
| `thread interactions list <id>` | none; returned `[]` | bare array, `status` | Anything but rows that are all `resolved` or `interrupted`: hold the send |
| `thread tell <id> --message-file -` | none; not sampled, sending is a write (documented in `bb guide thread-messaging`) | `delivery` (`"sent"` or `"queued"`), `messageSequence` (integer or `null`), `queuedMessage` (optional object) | Only `delivery == "sent"` with an integer `messageSequence` confirms dispatch immediately. `delivery == "queued"` is `pending`. Any other shape, `messageSequence: null`, non-zero exit, timeout or crash is `uncertain`; do not mark sent and do not remove waits — reconcile on the next tick from the target's log and queue. |

Observed in read-only samples:

- Thread `status`: `idle`, `active`, `error`. `starting` is already used by the watchdog. Other values are ignored.
- `turn/completed` `data.status`: `completed`, `failed`.
- A received `bb thread tell` appears in the target's log as `client/turn/requested` with its text in `data.input[].text` and, from an agent, `data.senderThreadId`.
- `data.target.kind`: `thread-start`, `new-turn`, `auto`, `steer`.
- The last `agentMessage` of the newest completed turn equals `thread output` (checked on one feature orchestrator with 30 turns, 29 of which had a message).
- Queue `state` observed: `scheduled`, `waiting`. `waitingOn.kind` observed: `time`, `plugin`.
- Interaction `status`, from `system/interaction/lifecycle` events: `pending`, `resolving`, `resolved`, `interrupted`.
- `--after-seq` works with `--all` and returns an empty array when nothing is new.

Documented in installed `bb guide thread-messaging` (not sampled live):

- `thread tell --json` reports `delivery` as `"sent"` or `"queued"`. A `sent` reply carries `messageSequence` (thread event sequence, or `null` when nothing was recorded, such as `/clear`). A `queued` reply carries `queuedMessage` (including `id`, `waitingOn`, and `sendAt`). Exit `0` therefore includes queued delivery and does not prove dispatch.
- Queue row `state` values: `queued`, `scheduled`, `waiting`, `failed_retrying`, `claimed` (all treated as `live`), and `failed_exhausted` (treated as `terminal`; automatic retries spent, will not dispatch without user action).
- Queue row `waitingOn.kind` values include `superseded` (treated as `terminal`; never sent automatically).
- `system/thread/interrupted` with `data.reason == "manual-stop"` follows the existing tested parser.
- A send from the script automation is assumed to appear in `thread log` like any other, without `senderThreadId`.
