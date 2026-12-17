# Project skills in a fresh clone or fork

Run these commands from the checkout that contains this document. They work independently of the original repository owner.

```sh
python scripts/setup-skills.py
python -B -m unittest orchestrator.test_local_skills
```

The default command verifies the tracked files with Python 3.11+ and no network, plugins or model calls. The tests repeat this from a temporary copy with an empty home and executable search path. They also exercise missing and damaged references. The two project helpers run directly from [eb-groom-issue](../../.agents/skills/eb-groom-issue/SKILL.md) and [eb-qa-evidence](../../.agents/skills/eb-qa-evidence/SKILL.md).

## Select one workflow when relevant

Codex reads project skills from `.agents/skills/`. Claude Code finds them through the tracked entries in `.claude/skills/`, which point back to `.agents/skills/`. Any other client can read the linked file directly from this checkout and resolve references relative to it. Follow the repository's role permissions and Issue policy. Never give an agent broader access just to run an example from upstream.

| Situation | Local Superpowers entry |
|---|---|
| Independent work with disjoint file ownership | [Parallel dispatch](../../.agents/skills/dispatching-parallel-agents/SKILL.md) |
| Behavior change or regression | [Test-driven development](../../.agents/skills/test-driven-development/SKILL.md) |
| Unexpected failure | [Systematic debugging](../../.agents/skills/systematic-debugging/SKILL.md) |
| Independent review request | [Requesting code review](../../.agents/skills/requesting-code-review/SKILL.md) |
| Reproducing and resolving review findings | [Receiving code review](../../.agents/skills/receiving-code-review/SKILL.md) |
| Final verification | [Verification before completion](../../.agents/skills/verification-before-completion/SKILL.md) |

These six entries belong to one [Superpowers release](https://github.com/obra/superpowers/tree/v7.1.0/skills). The [lock](../../scripts/skills-lock.json) records the upstream tree and SHA-256 of the unmodified Markdown, supporting examples and [MIT license](../../.agents/skills/superpowers-LICENSE). Verification normalizes CRLF to LF. Only the selected workflows are bundled. No plugin startup hook runs, and the orchestration graph does not inject all six documents into every prompt.

## Product reviews on demand

The four product reviews belong to one [gstack release](https://github.com/garrytan/gstack/tree/be20e6f4fc329c3b0be59cb9243e42aad029c3fc). Their generated runtime requires Git, Bash, Node 22, Bun 1.4.2+ and network access at installation. Use Git for Windows with Git Bash on Windows. Run once in each checkout where the product lead needs reviews.

```sh
python scripts/setup-skills.py --gstack
python scripts/setup-skills.py --verify-gstack
```

The installer verifies the pinned source in `.claude/skills/gstack`, requests the additional design review absent from the default core pack and skips browser downloads. Its temporary home and registration state live under ignored `.runs/gstack-home/`. Generated skills live under ignored `.agents/skills/gstack-*/`. The verification command checks the source revision, runtime version, launcher and local review sections without installing anything. Run it again after a move or a pull. Update the installer and the lock together for a new release.

Start a fresh session after setup. Select exactly the relevant local file in `.agents/skills/gstack-<name>/SKILL.md` using `office-hours`, `plan-ceo-review`, `plan-design-review` or `plan-eng-review` for `<name>`. In a shell running the product workflows, set `GSTACK_ROOT` to the absolute path of `.agents/skills/gstack` and `GSTACK_STATE_ROOT` to the absolute path of `.runs/gstack-home/.gstack` to keep local state there. If verification fails, inspect the local installation before use. Avoid falling back to a personal skill installation.

Runtime setup does not provision accounts, credentials, bb provider access, phone integration or deployment permissions. The repository's [delivery constraints](DELIVERY.md) still apply.
