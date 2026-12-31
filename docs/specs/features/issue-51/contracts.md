# bb thread and environment contracts for Issue #51

## Installed lookup evidence

Verified on installed bb **0.52.1** with read-only commands and the existing `policy.command` wrapper. From the main checkout, `bb thread show <BB_THREAD_ID> --json` resolved the executing thread and embedded its Issue #51 environment with `BB_PROJECT_ID` and `BB_ENVIRONMENT_ID` unset. `bb environment show <thread.environmentId> --json` agreed on the environment ID, project, host, and path. The path was the Issue worktree’s Git top-level directory and differed from the process checkout. The local value in `BB_DATA_DIR/host-id` matched `hostId`.

`bb environment list --project <id> --host <id> --status ready --limit 200 --offset 0 --json` returned a bare array and one canonical match for the Issue worktree. A smaller first page did not contain it. The installed spawn help advertises `--environment <id-or-path>` and `id`, `projectId`, and `environmentId` in its JSON result. No child was spawned for this recording.

Use the sanitized projection below as `fixtures/thread-environment.json`. IDs, title, and path are placeholders. The response envelopes and consumed field types match the observations. Tests substitute temporary checkout paths and generated test IDs.

```json
{
  "threadShow": {
    "thread": {
      "id": "thr_example",
      "projectId": "project-example",
      "environmentId": "environment-example",
      "providerId": "codex",
      "title": "Example thread",
      "status": "active",
      "archivedAt": null
    },
    "executionOptions": {
      "model": "gpt-6.2-sol"
    },
    "environment": {
      "id": "environment-example",
      "projectId": "project-example",
      "hostId": "host-example",
      "path": "C:/fixture/issue-51",
      "isGitRepo": true,
      "isWorktree": true,
      "status": "ready"
    }
  },
  "environmentShow": {
    "id": "environment-example",
    "projectId": "project-example",
    "hostId": "host-example",
    "path": "C:/fixture/issue-51",
    "isGitRepo": true,
    "isWorktree": true,
    "status": "ready"
  }
}
```

## Fields and failure behavior

| Source | Exact fields and use |
| --- | --- |
| `thread show` | `$.thread.id` must equal `BB_THREAD_ID` or the explicitly requested run ID. `$.thread.projectId` and `$.thread.environmentId` must match the embedded environment and, for a component run, its ledger. `$.thread.providerId`, `$.thread.title`, and `$.executionOptions.model` corroborate recorded author metadata. Identity fields are nonempty strings. |
| Embedded environment | `$.environment.id`, `$.environment.projectId`, `$.environment.hostId`, and `$.environment.path` are strings. Require the ID and project joins, local host, and an existing absolute path resolving to the local Git root. `$.environment.status` must be `ready` for active component authorization. `$.environment.isGitRepo` and `$.environment.isWorktree` were observed as `true` on this worktree. Check the Git root locally. |
| `environment list` | A bare array. Consume `$[*].id`, `$[*].projectId`, `$[*].hostId`, `$[*].path`, and `$[*].status`. Resolve one ready local row with the exact canonical Issue path over the complete bounded result. |
| `environment show` | Direct object. Consume `$.id`, `$.projectId`, `$.hostId`, `$.path`, and `$.status`. Confirm the selected dispatch row and local root before reservation and spawn. |
| Local host | Read the single host ID from the installed `BB_DATA_DIR/host-id` used by the bb launcher. An unavailable or malformed local binding cannot authorize a component call. |
| Errors | Nonexistent thread and environment lookups exited `1` and returned `$.ok: false` with `$.error.code` of `thread_not_found` or `environment_not_found`, respectively. Treat nonzero exit, timeout, malformed JSON, missing or null required metadata, or mismatched fields as unresolved. If a success payload includes `$.ok`, require boolean `true`. Omit unrelated CLI fields from tests and do not print credentials or raw local payloads. |

`BB_THREAD_ID` is the role lookup key. The launcher’s normal connection settings remain available to the CLI. The test from a second checkout must supply only that production identity and ordinary CLI transport, with no injected role, scope, project ID, or environment ID. Test the actual configured hook entrypoints and substitute recorded results only at the external CLI boundary.

## Completion evidence

Reuse the sanitized idle and unarchived response from bb 0.52.0. [Issue #4 raw fixture](../issue-4/fixtures/thread-show.json) · [Issue #4 contract](../issue-4/contracts.md)

For `DONE`, require `$.thread.status` equal to `"idle"`, plus `$.thread.archivedAt` equal to `null` or a positive integer timestamp. Exclude booleans from the timestamp case. The installed lookup observed `"active"` on the current thread. An archived sample on 0.52.1 returned a positive integer timestamp with status `"error"`, confirming that archival and run status are independent. That sample does not qualify for `DONE`. Preserve the existing cleanup rules and their separate queue, retry, and archival postconditions.

Derive the positive idle case from Issue #4 and attach the new environment binding. Label idle with a timestamp, malformed or missing fields, mismatched identity, and other unobserved variants as synthetic. Exercise observed `active` and archived `error` as completion failures. Leave ownership active when completion cannot be confirmed.

The next `component-gates` and `component-dispatch` cards must name this contract, `fixtures/thread-environment.json`, and `docs/specs/features/issue-4/fixtures/thread-show.json`, with the exact paths consumed for each operation.
