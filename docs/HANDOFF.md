# Project handoff

Snapshot taken 18 December 2026 after merge of #170 for #166 (main `9ee5fab`). An earlier snapshot recorded a submission cutoff of 23:59 UTC+5. Confirm the current deadline. Verify current state before acting.

## Resume in a new session

1. Read [PROJECT.md](PROJECT.md) and the root AGENTS.md. Run `git status -sb`, `git remote get-url origin` and `git log -1 --oneline`.
2. Check [open Issues](https://github.com/dystrophyless/earsburning/issues) and [PRs](https://github.com/dystrophyless/earsburning/pulls). Compare the assigned branch, remote head and CI. Read the latest PR body, follow-up comments and any `docs/specs/features/issue-N/` artifacts. Continue the existing Issue, branch and PR.
3. A feature request from the owner follows [the engineering process](agents/PROCESS.md): the chat session orchestrates role threads. For a running job on the Python graph use [operator recovery](agents/GRAPH.md#recovery). Never resend a phone request or retry a pending external action just because the conversation ended. A policy change can invalidate a pinned run. Keep its original checkout and ledger until reconciled.

## Merged since the previous snapshot

- **Discover V1:** scope set to a request feed with a fit check per post (#97, PR #142). Merged:
  - Reddit retrieval and a server Reddit monitor (#115, #125);
  - Threads and X search through official APIs (#123);
  - product setup after sign-in (#121) and email one-time codes (#128);
  - model-drafted product profile onboarding (#143), URL-first with AI reply drafts on OpenRouter in [#218](https://github.com/dystrophyless/earsburning/issues/218) (set the DEV `earsburning/dev/openrouter-key` value and apply `infra/standing` after merge);
  - collection from profile communities, phrases and competitors (#155);
  - pass reasons (#156);
  - account isolation (#99) and dated product facts (#98).
- **Research:** Reddit API access terms and cost (#154). Decision-model pilot on labeled pairs (#149).
- **Engineering graph:**
  - CI and per-stage cost evidence (#72, #73, #74);
  - Telegram progress and `/budget` (#51, #68, #88);
  - PM task repair and verdict handling (#82, #90);
  - planner split into specification, plan and task turns (#110);
  - PM overflow retry (#134);
  - planner, review and Dev handoff repairs (#138).
- **Engineering process:** chat sessions orchestrate Markdown role threads instead of the Python graph (#166, [ADR 0002](adr/0002-markdown-orchestrator.md)).
- **DEV:** standing Discover DEV infrastructure merged with `Refs #164` (PR #172).
- **Repository:** root README (#132) and the lowercase product name (#136).

## Priorities and evidence

| Work | Last observed | Next action |
| --- | --- | --- |
| V1 feed | [PRD](specs/PRD.md) scoped in #97. Issue #97 is still open after PR #142 merged. Open PRs: #157 for [#144](https://github.com/dystrophyless/earsburning/issues/144) buyer requirements and card fit, #169 for [#145](https://github.com/dystrophyless/earsburning/issues/145) scoring and ranking, #148 for [#147](https://github.com/dystrophyless/earsburning/issues/147) fit check approach in the PRD. | Review and merge #148 before #157 and #169. Close #97 if PR #142 fully covered it. |
| V1 app | [#152](https://github.com/dystrophyless/earsburning/issues/152) app shell in PR #160: `app/` (React, Vite, TypeScript on the design system) with sign-in, emailed code, sidebar, feed with decisions, product, settings and password change; the server hands out `app/dist`. The old page stays at `/classic` because only it has profile onboarding (#143) and pass reasons (#156). The match badge reads "Not checked yet": #145 returns a verdict without a percentage. [#96](https://github.com/dystrophyless/earsburning/issues/96) architecture and OpenAPI baseline is open. Backlog #100 to #107 and #112 is open. #102, #104, #105 and #106 are deferred. | Owner chose percentages: finish [#144](https://github.com/dystrophyless/earsburning/issues/144) so the API returns checked requirements and a percent, then pass them to the cards. Move profile onboarding and pass reasons into the app and remove `/classic`. Add an `app/` build to CI and to the DEV release (#164). |
| Threads and X | [#192](https://github.com/dystrophyless/earsburning/issues/192) code merged in PR #193: scheduled collection with a shared X budget (200 reads/day), Secrets Manager tokens, Threads renewal, alarms, also used by the SQS worker. [#212](https://github.com/dystrophyless/earsburning/issues/212) adds the production variable, secrets, permissions and alarms in `infra/pilot`. | Owner funds X credits, sets the console spend cap and adds the Threads tester. Platform, SRE & Load Lead sets the secret values, applies `social_sources` and records the live check, then closes #192. |
| Decision model | #149 pilot merged. [#165](https://github.com/dystrophyless/earsburning/issues/165) compares a model with rules on a larger labeled set. | Run #165 before relying on a model for ranking. |
| Part 1.4 | PR #153 for [#151](https://github.com/dystrophyless/earsburning/issues/151) compares a scheduled prompt with the Discover feed. | Review and merge. |
| Design | PR #87 for [#56](https://github.com/dystrophyless/earsburning/issues/56) design system and reference screens. | Record owner approval per feature before UI implementation. |
| DEV | Draft PR #141 for [#140](https://github.com/dystrophyless/earsburning/issues/140) runs temporary OIDC DEV checks. PR #172 merged standing DEV on ECS Fargate for [#164](https://github.com/dystrophyless/earsburning/issues/164). The standing DEV run rolled back to zero tasks after both non-root containers failed to read staged files. [#185](https://github.com/dystrophyless/earsburning/issues/185) fixes the staged permissions. [#62](https://github.com/dystrophyless/earsburning/issues/62) remains open. See the [DEV contract](agents/DEV_CONTRACT.md). | Live verification is pending the owner-approved merge of the #185 fix and one rerun on unchanged PR #168 (`9d48d4e`). The Platform, SRE & Load Lead completes the pending #164 evidence, then closes or narrows #62 and #140. |
| Production app | [#200](https://github.com/dystrophyless/earsburning/issues/200) initializes the temporary volume before nginx starts as UID 101 with a read-only root. [#188](https://github.com/dystrophyless/earsburning/issues/188) adds landing Sign In and Get Started, onboarding and PostgreSQL storage. [#189](https://github.com/dystrophyless/earsburning/issues/189) adds the app service, PostgreSQL instance and listener routing on earsburning.app in `infra/pilot/app.tf`. | After owner-approved merges of both, follow the first release in [pilot operations](infra/pilot.md#first-release) and record live evidence in #189. |
| Production observability | [#195](https://github.com/dystrophyless/earsburning/issues/195) adds trace-correlated JSON request logs, an ADOT sidecar on the app task, the `earsburning-prod` dashboard and SLO alarms relayed through SNS and a Lambda to Telegram, with a hook for a read-only AI on-call responder, in `infra/pilot/observability.tf`. | After merge and apply, set the Telegram secret and send a test alert as in [production SLOs and alerts](infra/RUNBOOKS.md#production-slos-and-alerts); record evidence in #195. |
| Pilot | [#35](https://github.com/dystrophyless/earsburning/issues/35) and [#36](https://github.com/dystrophyless/earsburning/issues/36) open. Domain is earsburning.app, agreed with the instructor. | Close from [pilot evidence](infra/pilot.md) after review. |
| Economics | [#41](https://github.com/dystrophyless/earsburning/issues/41) open. | Document unit economics and changelog. |
| Engineering process | [#166](https://github.com/dystrophyless/earsburning/issues/166) merged: the chat session is the orchestrator with [Markdown role files](agents/team/). The Python graph stays for the proof and Telegram. Umbrella Issues [#37](https://github.com/dystrophyless/earsburning/issues/37) and [#40](https://github.com/dystrophyless/earsburning/issues/40) are open. Open graph work: PR #162 for #129 and [#130](https://github.com/dystrophyless/earsburning/issues/130). PR #168 for [#167](https://github.com/dystrophyless/earsburning/issues/167) covers merge commits. | Adapt Telegram to the chat process in a new Issue. Check whether #52, #54, #95, #129 and #130 are still needed after #166. |
| Skills | [Inventory](agents/SKILLS_INVENTORY.md) groups frameworks. Superpowers is removed. | Record source, purpose and demonstrated use per skill. |

Live-run evidence (private ledgers stay out of Git): the #51 run stopped `budget_exhausted` at PM after 438,849 tokens, a flat estimate of $4.39. The #68 run passed PM, then stopped at engineering review. #71 fixed it. Later managed runs reached a PR: #84 for #76, #135 for #134 and #162 for #129. Their per-stage costs are not recorded in this file.

## Keep the snapshot current

The orchestrator updates the matching row in the PR of each change that alters project state, as [the process](agents/PROCESS.md) requires. A full refresh goes through its own labeled Issue. Each workstream keeps its own PR or Issue current with head SHA, completed work, commands and results, blockers, owner decisions and the next safe action. Prefer newer verified evidence over this snapshot. Before submission check linked Issues, public history and secrets, defense files and the Moodle text file containing the public repository URL.
