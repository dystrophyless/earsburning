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
The bb 0.52.0 command guide lists `spawn`, `create` and `new` as aliases.
Apply the same role launch check to all three and to `thread fork` with a
first prompt. A fork without a prompt starts idle. Help requests and the
documented `feature: ` orchestrator exception remain available.
Only skip literal text for a proven top-level data consumer. This includes
quoted input for bb and cat, GitHub PR and issue bodies from stdin, and
a quoted cat substitution directly in the GitHub body argument. Keep the
consumer, subsequent commands and executable Python input visible to the
guards. Stop removing literal text on encountering an ambiguous context,
including groups, functions, loops and pipelines feeding a shell.

The hooks are a safety net against an agent's accidental mistakes, not a
security boundary (owner decision, 29 December 2026). Ordinary command forms,
including a `cd dir &&` or variable prefix, a file redirection for cat and a
pipe into head or tail, must be judged correctly. Commands deliberately
disguised to slip past the text checks are out of scope and do not fail
criterion 4.

A command the parser cannot read is blocked only when the remaining text shows a
complete guarded command: a role launch, git push, a PR merge or ready, or the
merge API call. Incidental words such as thread or ready pass. A failure while
verifying a readable command still blocks. This supersedes the requirement above
to prove the shell context before an unreadable command may pass. Acceptance is
the regression suite and its command matrix; other shell grammar is follow-up
work unless it breaks one of these rules. A message that quotes a complete
guarded command in an unrecognized form can still be blocked.

For read-only roles, criterion 4 covers the file tools, shell redirection and
ordinary writing commands, including their usual spellings (owner decision,
30 December 2026: a missed one blocks the merge). Package installs and test
runs stay allowed because reviewers need them. A script can write anything, so
the pre-merge audit also rejects a worktree with uncommitted changes.

For criterion 4, measure the configured hook processes with `BB_THREAD_ID`
set and synthetic Windows transcript paths, session and tool IDs, permission
mode and cwd. Include git status, git branch --show-current, git log piped to
head, Python unit tests with and without stderr duplication and a tail pipeline,
a directory listing with stderr redirected to the null device, a search for
content and a non-Dev Stop. Time just the hook including process startup.
Interleave at least 20 fresh launches per case and provider. Report each
median and maximum. Target 50 ms, with a 75 ms acceptance limit per median.
Individual outliers are diagnostic.

A pending dispatch prevents audit success. The local reservation identifies
its parent so that the orchestrator can still investigate an uncertain launch.
Unknown children remain read-only until their role is recorded. Verify the
actual child and retry state before resolving a reservation or starting a replacement.
