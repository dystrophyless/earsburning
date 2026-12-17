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

## Role policy

[.bb/roles.json](../../.bb/roles.json) assigns one provider, model and reasoning
level to every role. A SHA-256 pin in
[orchestrator/bb.py](../../orchestrator/bb.py) protects it, so any edit needs a
reviewed change to both files. Dev and QA must use different models.

| Role | Model | Reasoning |
| --- | --- | --- |
| Intake | Claude Haiku 5.5 | low |
| PM | Claude Opus 5.5 | medium |
| Architect (`eng_review`) | Claude Opus 5.5 | medium |
| Dev | Claude Sonnet 5.5 | medium |
| QA | Claude Opus 5.5 | high |
| Incident | Claude Sonnet 5.5 | medium |

```sh
python -m orchestrator roles     # validate the policy offline
python -m orchestrator bb-check  # confirm every model and level in this bb environment
```

## Enforcement

Inside bb, the runner dispatches each stage to a new child thread with the
pinned settings. It rejects the result and stops the run if any of the
following is true:

- the policy does not match its pin
- the model or reasoning level is not in the bb catalog
- the child reports different execution options, provider, model or checkout
- the turn does not carry the dispatch's unique marker
- the provider does not report the model it ran, or reports a different one

Providers report the model but not the reasoning level. The level is backed by
bb's recorded execution options only.

The runner never falls back to another model.

Set `EB_BB_USD_PER_MTOK` to a positive planning rate before `start`. bb
reports tokens but no invoice, so the budget uses this rate as an estimate.

Outside bb, the runner uses the [headless backend](BACKEND.md) with the same
per-role models and levels. It refuses to start if any role is pinned to a
provider other than `claude-code`.

## Skill discovery

bb lists the project skills in `.agents/skills` for Codex, Pi and ACP
providers. Claude Code does not discover them automatically. The graph runs
the two project validators directly, and a Claude session can read a skill
file by path as [local skills](LOCAL_SKILLS.md) describes.

## Scope of live checks

The tests in [test_bb.py](../../orchestrator/test_bb.py) use stubbed bb calls.
`bb-check` reads only the live catalog. A real managed run still depends on
provider quotas. Check `bb pool status` before starting, and keep the
coordinator thin. It dispatches roles and reads their verdicts; it does not
do the role work itself.
