# Agent backend (`orchestrator/backend.py`)

In bb the runner automatically selects [the bb dispatcher](BB.md). The following settings apply outside bb only.

`ClaudeCli(worktree)` runs one graph stage as a fresh, headless Claude Code
process (`claude -p`) inside the issue's isolated worktree. The graph calls it
as:

```python
result = ClaudeCli(worktree)(stage, context, remaining_usd, remaining_tokens, timeout)
# {"verdict": "pass"|"fail"|"clarify"|"reject", "summary": str,
#  "tokens": int, "cost_usd": float, "fatal": bool}
```

`tokens` covers input, output, cache-creation and cache-read tokens.
`cost_usd` is the CLI's reported `total_cost_usd`.

The runner passes the per-role models and levels from
[.bb/roles.json](../../.bb/roles.json) through the `roles` argument. Without it,
the constructor falls back to `claude-opus-5-5` at `medium` for direct use and
tests. `command` swaps the CLI binary, for example to a fake CLI in tests.

## Stages

| Stage | Tools | Allowed verdicts | Summary contract |
| --- | --- | --- | --- |
| `intake` | Read, Glob, Grep | pass, clarify, reject | Reason for the decision, or the questions to ask, or the push-back |
| `pm` | Read, Glob, Grep | pass, fail | Exactly `## Goal`, `## Acceptance criteria`, `## Out of scope`, `## Constraints`. Each criterion on one `- [ ] ` line |
| `eng_review` | Read, Glob, Grep | pass, fail | Plan, risks, and tests that prove each criterion |
| `consistency_review` | Read, Glob, Grep | pass, fail | Return OK on clean pass or a JSON string of 1?5 findings (kind, ref, impact, fix). The graph derives pass, pass_with_notes or blocked from the findings. |
| `dev` | Read, Glob, Grep, Edit, Write | pass, fail | Files changed and the criteria they address |
| `qa` | Read, Glob, Grep | pass, fail | On pass: a JSON array of `{"criterion", "verdict": "PASS", "evidence"}`, one item per PM criterion, with the criterion text exactly as the PM wrote it minus the `- [ ] ` prefix |
| `incident` | none | pass | Exactly one of `db`, `deploy`, `upstream`, `unknown` |

`context` holds `issue`, which for `incident` is a sanitized incident export.
It also holds `outputs` (prior stage summaries, keyed by stage), `checks`
(command results, passed to QA only) and `attempt`. The issue and prior
outputs are wrapped as untrusted data in the prompt. The backend checks that a
QA pass and an incident summary have the right shape. Checking that each QA
item matches a PM criterion is left to the orchestrator's helpers.

## Isolation

- A new process for every call, with `--no-session-persistence`. Sessions are
  never resumed, so each stage is an independent agent.
- `--tools` and `--allowedTools` limit each stage to the tools in the table
  above. No stage gets a shell, web access or subagents. `--permission-mode
  dontAsk` with `--permission-prompts none` denies anything else.
- `--restricted` ignores user, project and local settings files. It also
  confines file tools to the worktree and protects git and settings files
  from writes.
- `--strict-mcp-config` with an empty `--mcp-config` loads no MCP servers.
  `--disable-slash-commands` turns off skills and commands.
- The child environment is built from an allowlist: OS basics plus
  `ANTHROPIC_API_KEY` and `CLAUDE_CODE_OAUTH_TOKEN` for the CLI's own sign-in.
  All other variables (`EB_*`, `BB_*`, `GH_*`, `GITHUB_*`, cloud and bot
  tokens) are dropped, and `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` is set.
- The prompt goes in through stdin. `--max-budget-usd` is set to the remaining
  dollar budget.

## Failing closed

Every failure returns `verdict: "fail"`. Raw CLI stdout, stderr or error text
never appears in the summary; only fixed messages and a sanitized error
subtype do.

`fatal: true` means the runner should escalate immediately instead of
retrying. It is set when:

- the budget is already used up, the stage is unknown, the worktree is
  missing, or the CLI cannot be found or started;
- the process times out, exits non-zero, prints output that isn't JSON, or
  reports an error;
- usage is missing, zero or invalid, or the cost is missing, non-finite or
  negative.

`fatal: false` with `fail` means the agent's own output was unusable: no
structured verdict, an empty summary, a verdict this stage may not return, a
malformed QA pass or incident cause, or more tokens used than remained. Spend
is still reported so the budget stays accurate.

## Known limits

- Isolation relies on Claude Code CLI flags (checked against version
  2.1.350). Upgrade the CLI only after re-checking `claude --help`.
- On Windows, call the native `claude.exe`. A `.cmd` shim would mangle the
  multi-line `--system-prompt` argument.
- The Dev Agent cannot run commands. The orchestrator runs the checks and
  passes their results to QA.

## Tests

```sh
python -m unittest discover -s orchestrator -t .
```

`orchestrator/test_backend.py` uses a fake CLI script and makes no live calls.
