# EarsBurning skill inventory

## External skills

The [installer](../../scripts/install-gstack.sh) pins [garrytan/gstack v1.110.3.0](https://github.com/garrytan/gstack/tree/be20e6f4fc329c3b0be59cb9243e42aad029c3fc).
The #37 checkout exposed 13 local entry points under `.agents/skills/`.
The names below link to their upstream instructions. The setup and verification commands are in [CONTRIBUTING.md](../../CONTRIBUTING.md#project-local-gstack-for-codex).

**10 external skills have usage evidence across the linked branches.** Four gstack reviews cover product work and six Superpowers workflows cover the engineering bootstrap. A linked review on a PR records usage even while the PR awaits merge. To count another skill, add a link to the actual run, findings or generated artifact and identify the associated Issue.

| Upstream skill | Use in EarsBurning | Evidence |
|---|---|---|
| [office-hours](https://github.com/garrytan/gstack/blob/v1.110.3.0/office-hours/SKILL.md) | Pressure-test demand for recurring monitoring | [#5 memo](../memos/earsburning.md) and [study outcome](../product/office-hours.md) |
| [plan-ceo-review](https://github.com/garrytan/gstack/blob/v1.110.3.0/plan-ceo-review/SKILL.md) | Narrow Discover and separate proposed features from validated demand | [PR #32](https://github.com/dystrophyless/earsburning/pull/32), [decisions D1–D13](https://github.com/dystrophyless/earsburning/blob/15a1dec23c69246544961c53c81408abe67eaa75/docs/product/ceo-review.md) |
| [plan-design-review](https://github.com/garrytan/gstack/blob/v1.110.3.0/plan-design-review/SKILL.md) | Review interaction states and disclosure | [PR #33](https://github.com/dystrophyless/earsburning/pull/33), [design review](https://github.com/dystrophyless/earsburning/blob/d18a175bb7fda4ef2dc1c62259089ad2ea7f023e/docs/product/design-review.md) |
| [plan-eng-review](https://github.com/garrytan/gstack/blob/v1.110.3.0/plan-eng-review/SKILL.md) | Assess data flow, failure modes and external source access | [PR #33](https://github.com/dystrophyless/earsburning/pull/33), [engineering review](https://github.com/dystrophyless/earsburning/blob/d18a175bb7fda4ef2dc1c62259089ad2ea7f023e/docs/product/eng-review.md) |

### Superpowers 7.1.0

Installed in the development environment as a Codex plugin. The six local SKILL.md Git blob IDs were matched against the upstream v7.1.0 tree. These workflows guided the bootstrap team. They are independent of the restricted headless sessions. See the [review and verification record](bootstrap-review.md) for reproductions and scope.

| Upstream skill | Use under [Issue 37](https://github.com/dystrophyless/earsburning/issues/37) |
|---|---|
| [receiving-code-review](https://github.com/obra/superpowers/blob/v7.1.0/skills/receiving-code-review/SKILL.md) | Verified a reviewer?s malformed JSON example locally and kept identity checks while moving expected values to local settings. |
| [requesting-code-review](https://github.com/obra/superpowers/blob/v7.1.0/skills/requesting-code-review/SKILL.md) | Requested a fresh read-only assessment of the changes from `3377b06` through `2f24d2f` with concrete acceptance boundaries. |
| [test-driven-development](https://github.com/obra/superpowers/blob/v7.1.0/skills/test-driven-development/SKILL.md) | Reproduced four failures in [graph tests](../../orchestrator/test_graph.py) before fixing the decision paths. |
| [systematic-debugging](https://github.com/obra/superpowers/blob/v7.1.0/skills/systematic-debugging/SKILL.md) | Traced valid evidence from JSON input through redaction to a missing closing delimiter. Changed the order of validation and redaction. |
| [dispatching-parallel-agents](https://github.com/obra/superpowers/blob/v7.1.0/skills/dispatching-parallel-agents/SKILL.md) | Assigned the [CI workflow](../../.github/workflows/agent-checks.yml) and [isolated verifier](../../orchestrator/Verifier.Dockerfile) to separate workers and checked them together. |
| [verification-before-completion](https://github.com/obra/superpowers/blob/v7.1.0/skills/verification-before-completion/SKILL.md) | Reran the offline suite, graph proof and policy tests before publishing. See [PR checks](https://github.com/dystrophyless/earsburning/pull/39/checks). |

### Installed with no usage evidence counted

| Upstream skill | Intended purpose |
|---|---|
| [gstack](https://github.com/garrytan/gstack/blob/v1.110.3.0/SKILL.md) | Select a workflow |
| [autoplan](https://github.com/garrytan/gstack/blob/v1.110.3.0/autoplan/SKILL.md) | Coordinate plan reviews |
| [careful](https://github.com/garrytan/gstack/blob/v1.110.3.0/careful/SKILL.md) | Warn about destructive commands |
| [freeze](https://github.com/garrytan/gstack/blob/v1.110.3.0/freeze/SKILL.md) | Limit edit scope |
| [unfreeze](https://github.com/garrytan/gstack/blob/v1.110.3.0/unfreeze/SKILL.md) | End a scoped editing session |
| [review](https://github.com/garrytan/gstack/blob/v1.110.3.0/review/SKILL.md) | Inspect a diff before merge |
| [qa](https://github.com/garrytan/gstack/blob/v1.110.3.0/qa/SKILL.md) | Exercise browser workflows |
| [gstack-ship](https://github.com/garrytan/gstack/blob/v1.110.3.0/ship/SKILL.md) | Prepare a release under the project PR rules |
| [gstack-upgrade](https://github.com/garrytan/gstack/blob/v1.110.3.0/gstack-upgrade/SKILL.md) | Upgrade the pinned installation in a dedicated Issue |

## Original team skills

Both helpers run offline on Python 3.11+ and use the standard library. The [graph](../../orchestrator/graph.py) checks successful PM and QA outputs through the same functions as the standalone scripts. QA binds its report to the 64-character worktree digest before commit or a 40-character PR head SHA. Neither helper writes to GitHub.

| Skill | Handoff | Local exercise under [#37](https://github.com/dystrophyless/earsburning/issues/37) |
|---|---|---|
| [eb-groom-issue](../../.agents/skills/eb-groom-issue/SKILL.md) | PM exports the exact acceptance checklist | After grooming, the helper returned all five criteria from the live #37 Issue. |
| [eb-qa-evidence](../../.agents/skills/eb-qa-evidence/SKILL.md) | QA checks coverage, tested SHA and process exits | A pre-implementation report against base `3377b06` marked all five criteria pending verification. The helper returned exit 1 despite passing skill tests. This exercise made no claim of live acceptance. |

Reproduce the synthetic success, stale commit, missing evidence, duplicate checks and failure cases with [the CLI tests](../../orchestrator/test_skills.py).

```sh
python -B -m unittest discover -s orchestrator -p test_skills.py -v
```
