# bb contracts for #29

Source: `bb` 0.52.1 on Windows, read-only calls on 2026-12-30, all with `--json`. Fixtures keep the observed shapes. Ids, titles and texts are replaced, and lists are shortened. Unknown fields are ignored.

| Command | Fixture | Fields read | On an unexpected shape |
| --- | --- | --- | --- |
| `thread list --project <id> --include-hidden --limit --offset` | `fixtures/thread-list.json` | bare array: `id`, `projectId`, `providerId`, `title` (may be null), `status`, `parentThreadId`, `archivedAt`, `deletedAt`, `hasPendingInteraction`, `activity.active*Count` | Not an array: project error. A row without `id` or `status`: skipped with an error. |
| `thread show <id>` | `fixtures/thread-show.json` | `thread.status`, `thread.providerId`, `thread.failedTurn.turnRequestId` | Error for that thread |
| `thread log <id> --all [--after-seq N]` | `fixtures/thread-log.json` | bare array: `seq`, `type`, `createdAt` (ms), `data.status`, `data.reason`, `data.item.type`, `data.item.text`, `data.senderThreadId`, `data.target.kind`, `data.input[].text` | Error for that thread; the cursor does not move |
| `thread queue list <id>` | `fixtures/queue-list.json` | bare array, `content[].text`; any row means a queued message | Not an array: stall held, nothing sent |
| `thread interactions list <id>` | none; returned `[]` | bare array, `status` | Anything but rows that are all `resolved` or `interrupted`: hold the send |
| `thread tell <id> --message-file -` | none; not sampled, sending is a write | exit code only | Non-zero, timeout or crash: outcome unknown, settled by the target's log and queue |

Observed:

- Thread `status`: `idle`, `active`, `error`. `starting` is already used by the watchdog. Other values are ignored.
- `turn/completed` `data.status`: `completed`, `failed`.
- A received `bb thread tell` appears in the target's log as `client/turn/requested` with its text in `data.input[].text` and, from an agent, `data.senderThreadId`.
- `data.target.kind`: `thread-start`, `new-turn`, `auto`, `steer`.
- The last `agentMessage` of the newest completed turn equals `thread output` (checked on one feature orchestrator with 30 turns, 29 of which had a message).
- Queue `state`: `scheduled`, `waiting`. `waitingOn.kind`: `time`, `plugin`.
- Interaction `status`, from `system/interaction/lifecycle` events: `pending`, `resolving`, `resolved`, `interrupted`.
- `--after-seq` works with `--all` and returns an empty array when nothing is new.

Not sampled: `system/thread/interrupted` with `data.reason == "manual-stop"` follows the existing tested parser. A send from the script automation is assumed to appear like any other, without `senderThreadId`.
