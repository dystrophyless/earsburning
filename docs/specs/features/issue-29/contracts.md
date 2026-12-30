# bb contracts for #29

Source: `bb` 0.52.1 on Windows, read-only calls on 2026-12-30, all with `--json`. Fixtures keep the observed shapes. Ids, titles and texts are replaced, and lists are shortened. Unknown fields are ignored.

| Command | Fixture | Fields read | On an unexpected shape |
| --- | --- | --- | --- |
| `thread list --project <id> --include-hidden --limit --offset` | `fixtures/thread-list.json` | bare array: `id`, `projectId`, `providerId`, `title` (may be null), `status`, `parentThreadId`, `archivedAt`, `deletedAt`, `updatedAt`, `statusChangedAt`, `hasPendingInteraction`, `activity.active*Count` | Not an array: project error. A row without `id` or `status`: skipped with an error. |
| `thread show <id>` | `fixtures/thread-show.json` | `thread.status`, `thread.providerId`, `thread.failedTurn.turnRequestId`, `thread.updatedAt` | Error for that thread |
| `thread log <id> --all [--after-seq N]` | `fixtures/thread-log.json` | bare array: `seq`, `type`, `createdAt` (ms), `data.status`, `data.reason`, `data.item.type`, `data.item.text` | Error for that thread |
| `thread queue list <id>` | `fixtures/queue-list.json` | bare array; any row means a queued message | Not an array: no stall report |
| `thread output <id>` | `fixtures/thread-output.json` | `output` string holding the status block | Not a string: error. No status line: no readable status. |
| `thread interactions list <id>` | none; returned `[]` | bare array; `status` | Anything other than `[]` or rows that are all `resolved` or `interrupted`: hold the send |

Observed values:

- Thread `status`: `idle`, `active`, `error`. `starting` is already used by the watchdog. Other values are ignored.
- `turn/completed` `data.status`: `completed`, `failed`.
- Queue `state`: `scheduled`, `waiting`. `waitingOn.kind`: `time`, `plugin`.
- Interaction `status`, from `system/interaction/lifecycle` log events: `pending`, `resolving`, `resolved`, `interrupted`.
- `--after-seq` works together with `--all` and returns an empty array when nothing is new.

`system/thread/interrupted` with `data.reason == "manual-stop"` was not in today's samples. The row in the fixture follows the existing tested parser.
