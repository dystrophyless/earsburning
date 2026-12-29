# Role and hook contracts for #4

The thread fixture is a projection of `bb thread show <id> --json` from bb 0.52.0.
Thread and project IDs are replaced. The status and provider belong to `thread`.
The model comes from `executionOptions`, which describes the configured next turn.
It cannot prove which model ran every historical turn. Require a completed thread
with matching metadata and a separate unambiguous verdict from `bb thread output`.
The latter returns a JSON object with an `output` string. Local reads of
`provider-retry status` and `thread queue list` returned `{"retries":[]}` and `[]`
respectively. Recheck those postconditions and archival status after cleanup.
Unknown outcomes stop replacement. Tests simulate destructive responses.

The input examples are synthetic, stripped to fields used by the command handlers.
The [Codex protocol](https://learn.chatgpt.com/docs/hooks) passes patch text
in `tool_input.command`. The [Claude Code protocol](https://code.claude.com/docs/en/hooks)
provides a project directory and exit status 2 for blocking commands.
Antigravity examples cover the local adapter shape, with no claim of live provider enforcement.
The tests invoke the configured commands from a nested directory.
For the startup benchmark, pass a complete synthetic PreToolUse request with a
Windows transcript path, session and tool IDs, permission mode, cwd and a normal
command. Include git status, a Python unit test command and a git log pipeline
to exercise both simple and compound reads. Time fresh processes with the configured interpreter
flags and report the median and maximum separately for each provider.

A pending dispatch prevents audit success. The local reservation identifies
its parent so that the orchestrator can still investigate an uncertain launch.
Unknown children remain read-only until their role is recorded. Verify the
actual child and retry state before resolving a reservation or starting a replacement.
