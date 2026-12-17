# Project handoff

Snapshot taken 17 December 2026 after merge of #71 (main `2ab75cf`). Submission cutoff is 23:59 UTC+5. Verify current state before acting.

## Resume in a new session

1. Read [PROJECT.md](PROJECT.md) and the root AGENTS.md. Run `git status -sb`, `git remote get-url origin` and `git log -1 --oneline`.
2. Check [open Issues](https://github.com/dystrophyless/earsburning/issues) and [PRs](https://github.com/dystrophyless/earsburning/pulls). Compare the assigned branch, remote head and CI. Read the latest PR body, follow-up comments and any `docs/specs/features/issue-N/` artifacts. Continue the existing Issue, branch and PR.
3. For a running job use [operator recovery](agents/GRAPH.md#recovery). Never resend a phone request or retry a pending external action just because the conversation ended. A policy change can invalidate a pinned run. Keep its original checkout and ledger until reconciled.

## Priorities and evidence

Merged on main: PR #44 phone Intake, #59 PRD V1, #60 SDD and handoff, #63 opt-in MCP without bundled Superpowers, #64 disposable DEV preview, #66, #69 Discover Ask HN feed, #71 Codex evidence and reviewer sources.

| Work | Last observed | Next action |
| --- | --- | --- |
| V1 | [PRD](specs/PRD.md) revised in #97: a feed of requests with a fit check per post, all sources in the code enabled. Product demand remains unproven. | Review scope against pilot and interview evidence. Keep outreach results anonymous. |
| Design | [#56](https://github.com/dystrophyless/earsburning/issues/56) in progress in a separate thread. | Record owner approval per feature before UI implementation. |
| DEV | No permanent DEV. The #62 preview was verified, then removed. See the [DEV contract](agents/DEV_CONTRACT.md). | Platform owner builds a scoped deployment workflow for environment `dev` and the exact PR SHA. |
| Pilot | [#35](https://github.com/dystrophyless/earsburning/issues/35) and [#36](https://github.com/dystrophyless/earsburning/issues/36) open. Domain is earsburning.app, agreed with the instructor. | Close from [pilot evidence](infra/pilot.md) after review. |
| Economics | [#41](https://github.com/dystrophyless/earsburning/issues/41) open. | Document unit economics and changelog. |
| Graph and phone | Umbrella Issues [#37](https://github.com/dystrophyless/earsburning/issues/37) and [#40](https://github.com/dystrophyless/earsburning/issues/40) stay open. [#52](https://github.com/dystrophyless/earsburning/issues/52) and [#54](https://github.com/dystrophyless/earsburning/issues/54) were folded into #60 and PRs #53 and #55 closed. In progress: [#72](https://github.com/dystrophyless/earsburning/issues/72) cost per token class and Claude fallback, [#73](https://github.com/dystrophyless/earsburning/issues/73) product checks in suite and CI, [#74](https://github.com/dystrophyless/earsburning/issues/74) CI results, [#51](https://github.com/dystrophyless/earsburning/issues/51) progress notifications. | Review and merge those PRs. Then rerun [#68](https://github.com/dystrophyless/earsburning/issues/68) `/budget` (stopped at engineering review before #71). Reconcile each run before retrying. |
| Skills | [Inventory](agents/SKILLS_INVENTORY.md) groups frameworks. Superpowers is removed. | Record source, purpose and demonstrated use per skill. |

Live-run evidence (private ledgers stay out of Git): the #51 run stopped `budget_exhausted` at PM after 438,849 tokens, a flat estimate of $4.39. The #68 run used 42k tokens at Intake on Claude Sonnet and 299k at PM on Claude Opus, which passed, then stopped at engineering review for missing Codex model evidence, fixed by #71. No live run has yet reached Dev, a PR or CI, so costs per stage beyond PM are unmeasured.

## Keep the snapshot current

The orchestrator updates the matching row in the PR of each change that alters project state, as [the process](agents/PROCESS.md) requires. A full refresh goes through its own labeled Issue. Each workstream keeps its own PR or Issue current with head SHA, completed work, commands and results, blockers, owner decisions and the next safe action. Prefer newer verified evidence over this snapshot. Before submission check linked Issues, public history and secrets, defense files and the Moodle text file containing the public repository URL.
