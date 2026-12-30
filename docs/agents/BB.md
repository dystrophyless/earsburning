# bb setup and role dispatch

## Checkout setup

Run once per checkout from the repository root, after reviewing a trusted
revision. Requirements: Python 3.11 to 3.13 as `python`, uv, Node 22, npm and
Git. gstack also needs Bun 1.4.2+.

```sh
python scripts/bootstrap.py            # verify, install gstack and MCP, smoke test
python scripts/bootstrap.py --offline  # verify tracked files only, no network
```

Use `--skip-codex` to leave `.codex/config.toml` untouched. Everything installs
into ignored directories inside the checkout. See [MCP](MCP.md) and
[local skills](LOCAL_SKILLS.md).

In [the Markdown process](PROCESS.md), only Dev and the Designer edit files as
child roles. Dev is limited to its task card. The Designer works in the Issue
worktree and is limited to the design files in its [role](team/designer.md).

## Role policy

[.bb/roles.json](../../.bb/roles.json) gives every child role a primary model
and an ordered `fallbacks` list of one or two models on distinct providers
(`claude-code`, `codex`, `acp-antigravity`). A SHA-256 pin in
[orchestrator/policy.py](../../orchestrator/policy.py) protects the file, so
any edit needs a reviewed change to both files.

Recommended session model order (not a child role in `.bb/roles.json`):
`codex/gpt-6.2-sol` (low), fallback `claude-code/claude-sonnet-5-6` (medium).
Receiving chats and feature orchestrators always use `auto`, never Antigravity.

| Role | Primary | Fallback 1 | Fallback 2 |
| --- | --- | --- | --- |
| Feature Planner (`pm`) | `claude-code/claude-sonnet-5-6` (high) | `acp-antigravity/gemini-helium` (xhigh) | `codex/gpt-6.2-sol` (xhigh) |
| Consistency Reviewer (`consistency_review`) | `codex/gpt-6.3-astra` (medium) | `acp-antigravity/gemini-4-neon` (medium) | `claude-code/claude-opus-5-6` (low) |
| Designer (`designer`) | `claude-code/claude-sonnet-5-6` (medium) | `acp-antigravity/gemini-helium` (high) | `codex/gpt-6.2-sol` (high) |
| Senior Designer (`designer_senior`) | `claude-code/claude-opus-5-6` (medium) | `acp-antigravity/gemini-helium` (xhigh) | `codex/gpt-6.2-sol` (xhigh) |
| Design Critic (`design_critic`) | `codex/gpt-6.3-astra` (medium) | `claude-code/claude-opus-5-6` (low) | `acp-antigravity/gemini-4-neon` (medium) |
| Dev (`dev`) | `acp-antigravity/gemini-helium` (high) | `claude-code/claude-sonnet-5-6` (medium) | `codex/gpt-6.2-sol` (high) |
| QA (`qa`) | `claude-code/claude-opus-5-6` (low) | `codex/gpt-6.3-astra` (medium) | `acp-antigravity/gemini-4-neon` (medium) |

On the primary route, a provider other than the PM's reviews the plan.
One planner thread writes the specification, plan and tasks in separate steps.
A fresh session checks engineering feasibility and consistency. A different
model reviews the Dev implementation and the Designer's output. The policy
check keeps the planner and reviewer, Designer and Design Critic, and Dev and
QA on different models across primary and every fallback route (for
`designer_senior` — automatic escalation when the owner is unsatisfied with
`designer` output or requests a redesign, as well as explicit owner requests —
primary differs from `design_critic` and `dispatch` enforces distinct models at
runtime). When the owner explicitly requests a specific
model in computer chat, `orchestrator dispatch` also accepts
`--owner-model <provider>/<model>:<reasoning>` while preserving all gates,
file scopes and paired model separation (never used autonomously or from
Telegram; recorded in the PR body).

For `UI: required`, the [design step](PROCESS.md#design-step) starts after
Issue creation and Issue worktree creation; the owner does not approve the
specification. The Designer works there and a fresh read-only Design Critic
reviews the result. Only `Owner pictures: yes` asks the owner to approve the
design; otherwise the orchestrator records `Approved by: team` after the Critic
passes (see [PROCESS.md](PROCESS.md)). The orchestrator commits the approved
design and sends the Issue worktree paths in every plan, tasks and revise
message.

```sh
python -B -m orchestrator roles     # validate the policy offline before starting roles
python -B -m orchestrator bb-check  # confirm every model and level in this bb environment
```

## Fallback

In [the chat process](PROCESS.md), check `bb pool status` before starting
roles. Try the role's primary setting first; if its provider is unavailable or
rate-limited, walk its ordered `fallbacks` list from first to last and record
any fallback used in the PR body.

- Any single provider outage (`claude-code`, `codex` or `acp-antigravity`) is
  absorbed without stopping work.
- Any simultaneous two-provider outage continues on the remaining provider
  (`claude-code`, `codex` or `acp-antigravity`) while preserving author/reviewer
  model separation across all six roles.
- For a failed child or a Gemini reply consisting only of a quota warning, run
  `python -B -m orchestrator watch diagnose <thread> [--resumed-at T]` and
  follow `wait` (reset under 30 minutes), `resume` (once), or `switch` (reset
  30 minutes or more away or unknown, or non-limit failure after 15 minutes)
  without asking the owner.
- When no allowed provider can start a helper, run
  `python -B -m orchestrator watch wait --providers <ids> --role <role> --for <key>`
  (using the dispatch name such as `dev-critical` or `plan-review-complex`,
  not the underscore config key) and end the turn — no self-message. Run
  `python -B -m orchestrator watch outage` first when all three providers are
  unavailable. Run `python -B -m orchestrator watch wait --clear --role <role> --for <key>`
  when starting or cancelling a launch that had a provider wait. See
  [Watchdog wake-ups](PROCESS.md#watchdog-wake-ups).
- Feature orchestrators are restored the same way by the receiving chat,
  using the main session model order above (always in `auto`, never
  Antigravity; `watch mark` and `watch check` exit `6` for an unsafe chat).
  Role threads keep `auto`, and `full` on Antigravity, also in Telegram work.
  See [Parallel features](PROCESS.md#parallel-features).

Never run a role in the orchestrator session or with project defaults. See
[recovery, marking and supersession](PROCESS.md#recovery-marking-and-supersession)
and [WATCHDOG.md](WATCHDOG.md).

## Skill discovery

Codex, Pi and ACP providers read the skills in `.agents/skills`. Claude Code
reads `.claude/skills`, so the repository tracks a thin entry there for each
project skill. The entry repeats the skill's name and description and points
to the single copy in `.agents/skills`. `python scripts/setup-skills.py`
rejects an entry that no longer matches its source, and
`python scripts/setup-skills.py --write-claude` regenerates them.

## Scope of live checks

The tests in [test_policy_tool.py](../../orchestrator/test_policy_tool.py) use
stubbed bb calls. `bb-check` reads only the live catalog (accepting models
whose catalog entry reports `reasoningDiscovery: "unknown"` with an empty
`supportedReasoningEfforts` list, such as `gemini-helium`). A real managed run
still depends on provider quotas. Check `bb pool status` before starting, and
keep the coordinator thin. It dispatches roles and reads their replies; it does
not do the role work itself.
