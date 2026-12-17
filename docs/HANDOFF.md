# Project handoff

Snapshot taken 17 December 2026 at 15:30 UTC+5. Base main was `a7100f1`. Submission cutoff is 23:59 UTC+5. Verify current state before acting.

## Resume in a new session

1. Read [PROJECT.md](PROJECT.md) and the root AGENTS.md. Run `git status -sb`, `git remote get-url origin` and `git log -1 --oneline`.
2. Check [open Issues](https://github.com/dystrophyless/earsburning/issues) and [PRs](https://github.com/dystrophyless/earsburning/pulls). Compare the assigned branch, remote head and CI. Read the latest PR body, follow-up comments and any `docs/specs/features/issue-N/` artifacts. Continue the existing Issue, branch and PR.
3. For a running job use [operator recovery](agents/PROCESS.md#recovery). Never resend a phone request or retry a pending external action just because the conversation ended. A policy change can invalidate a pinned run. Keep its original checkout and ledger until reconciled.

## Priorities and evidence

| Work | Last observed | Next action |
| --- | --- | --- |
| V1 | [PR #59](https://github.com/dystrophyless/earsburning/pull/59) for #58 is open. Product demand remains unproven. | Review PRD scope against the pilot and interview evidence. Keep outreach results anonymous. |
| Design | [#56](https://github.com/dystrophyless/earsburning/issues/56) in progress | Review live desktop and mobile states and record owner approval per feature before UI implementation. |
| DEV | The apex pilot health endpoint responded. Public DNS returned NXDOMAIN for dev, api, obs and grafana during the audit. | Platform owner should recheck DNS, TLS, isolated DEV and a successful GitHub deployment for the exact PR SHA. Review [#43](https://github.com/dystrophyless/earsburning/pull/43). |
| Phone | [#44](https://github.com/dystrophyless/earsburning/pull/44) is partial. [#51](https://github.com/dystrophyless/earsburning/issues/51) is the existing notification request. | Reconcile its run before another attempt. Verify one real phone request through QA, PR and DEV reply. Preserve sanitized evidence. |
| SDD | [#57](https://github.com/dystrophyless/earsburning/issues/57) integrates the scoped Dev and review changes of PRs #53 and #55 and replaces separate author sessions. | Coordinate merge order, reconcile phone changes and run integrated checks. An [offline exercise](agents/offline-trace.json) cannot establish live deployment or model costs. |
| Skills | [Inventory](agents/SKILLS_INVENTORY.md) groups frameworks. Four gstack outputs exist. Six bundled Superpowers workflows still need individual evidence. | Record source, purpose and demonstrated use per skill. Distinguish the two Python checks from bb coordination and MCP services. |

## Keep the snapshot current

The coordinator updates this file on material changes through a labeled Issue. Each workstream keeps its own PR or Issue current with head SHA, completed work, commands and results, blockers, owner decisions and the next safe action. Prefer newer verified evidence over this snapshot. Before submission check linked Issues, public history and secrets, defense files and the Moodle text file containing the public repository URL.
