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
| V1 feed | [PRD](specs/PRD.md) scoped in #97. Issue #97 is still open after PR #142 merged. #169 for [#145](https://github.com/dystrophyless/earsburning/issues/145) scoring and ranking is merged. #157 was closed; [#224](https://github.com/dystrophyless/earsburning/issues/224) match percentage (continuing #144) is in PR #225. Open PR: #148 for [#147](https://github.com/dystrophyless/earsburning/issues/147) fit check approach in the PRD. | Review #148 against the percentage design now in PRD V1-4. Close #97 if PR #142 fully covered it. [#187](https://github.com/dystrophyless/earsburning/issues/187) makes the #155 collector the only Reddit path and reads Reddit through Monid only (listings every cycle, searches hourly, daily spending cap `MONID_DAILY_USD`, default $1); our page source stays unwired and Arctic Shift is removed; the old search source and the #125 monitor are retired. Owner decision: Reddit is collected for all users without an official agreement. #187 is merged. [#230](https://github.com/dystrophyless/earsburning/issues/230) wires it into AWS: after its PR merges, the Platform, SRE & Load Lead sets `earsburning/dev/monid-key`, applies `infra/standing` with `reddit` in `sources` and checks the status, then repeats for production with `reddit_enabled` after the first production release ([runbook](infra/RUNBOOKS.md#reddit-through-monid)). Next: further Monid sources as separate Issues (Bluesky has no keyword search there; LinkedIn post search costs about $0.0065 per result). |
| V1 app | [#152](https://github.com/dystrophyless/earsburning/issues/152) app shell (PR #160): `app/` with sign-in, emailed code, sidebar, feed with decisions, product, settings and password change; the server hands out `app/dist`. The old page stays at `/classic` for profile onboarding (#143) and pass reasons (#156). [#224](https://github.com/dystrophyless/earsburning/issues/224), continuing #144, in PR #225: cards show an "N% match" badge from checked buyer requirements (DeepSeek V4.1 Flash 1214 through OpenRouter, stepfun, deepinfra, morph fp8, caps $0.10/$0.50, [ADR 0003](adr/0003-openrouter-fit-check.md)); opt-in with `--fit-check` and `OPENROUTER_API_KEY` for the web process and the queue worker; migration `0003_fit_matches.sql`. [#96](https://github.com/dystrophyless/earsburning/issues/96) architecture and OpenAPI baseline is open. Backlog #100 to #107 and #112 is open. #102, #104, #105 and #106 are deferred. | Owner reviews and merges PR #225. Then enable the fit check in production in a separate infrastructure Issue: OpenRouter key in Secrets Manager, `--fit-check` and the key for the app and worker in `infra/pilot/app.tf`, migration `0003` before the new worker. Move pass reasons into the app and remove `/classic`. Add an `app/` build to CI and to the DEV release (#164). |
| Brand Signals | [#219](https://github.com/dystrophyless/earsburning/issues/219) in [PR #222](https://github.com/dystrophyless/earsburning/pull/222) (Full-Stack & API Lead, `Ramung55`). `/signals` shows Hacker News share of voice with the founder's product labeled and listed first. Competitors start from the onboarding profile and are editable on the page. Filter competitor mentions by name and tone (positive, neutral or negative), and sort latest or oldest first. | Review PR #222. |
| Threads and X | [#192](https://github.com/dystrophyless/earsburning/issues/192) code merged in PR #193: scheduled collection with a shared X budget (200 reads/day), Secrets Manager tokens, Threads renewal, alarms, also used by the SQS worker. [#212](https://github.com/dystrophyless/earsburning/issues/212) adds the production variable, secrets, permissions and alarms in `infra/pilot`. | Owner funds X credits, sets the console spend cap and adds the Threads tester. Platform, SRE & Load Lead sets the secret values, applies `social_sources` and records the live check, then closes #192. |
| Decision model | #149 pilot merged. [#165](https://github.com/dystrophyless/earsburning/issues/165) compares a model with rules on a larger labeled set. | Run #165 before relying on a model for ranking. |
| Part 1.4 | PR #153 for [#151](https://github.com/dystrophyless/earsburning/issues/151) compares a scheduled prompt with the Discover feed. | Review and merge. |
| Design | PR #87 for [#56](https://github.com/dystrophyless/earsburning/issues/56) design system and reference screens. | Record owner approval per feature before UI implementation. |
| DEV | Draft PR #141 for [#140](https://github.com/dystrophyless/earsburning/issues/140) runs temporary OIDC DEV checks. PR #172 merged standing DEV on ECS Fargate for [#164](https://github.com/dystrophyless/earsburning/issues/164). The standing DEV run rolled back to zero tasks after both non-root containers failed to read staged files. [#185](https://github.com/dystrophyless/earsburning/issues/185) fixes the staged permissions. [#62](https://github.com/dystrophyless/earsburning/issues/62) remains open. See the [DEV contract](agents/DEV_CONTRACT.md). | Live verification is pending the owner-approved merge of the #185 fix and one rerun on unchanged PR #168 (`9d48d4e`). The Platform, SRE & Load Lead completes the pending #164 evidence, then closes or narrows #62 and #140. |
| Production app | Merged: #189 app service and PostgreSQL (PR #191), #188 sign-in and onboarding, #200 nginx volume. Only the landing is live; the app has not been applied. | An administrator follows the [first production release](infra/README.md#first-production-release), then records live evidence in #189. |
| Production infrastructure | Merged as code, not yet applied: hosts and mail records #194, SLO alarms to Telegram #195, PgBouncer, SQS and restore drill #196, CI security gates #197 (live in CI), load suite #198, GitHub OIDC deploys #206, failure drills #207, AI on-call responder #208. PR #216 for #215 adds app autoscaling and Cloud Map. [Requirement map](infra/README.md). | Merge #216. Then the Platform, SRE & Load Lead runs the first release and collects the evidence listed in the [requirement map](infra/README.md#evidence-to-collect), closing each Issue with its evidence. |
| Pilot | [#35](https://github.com/dystrophyless/earsburning/issues/35) and [#36](https://github.com/dystrophyless/earsburning/issues/36) open. Domain is earsburning.app, agreed with the instructor. | Close from [pilot evidence](infra/pilot.md) after review. |
| Economics | [#41](https://github.com/dystrophyless/earsburning/issues/41) open. | Document unit economics and changelog. |
| Engineering process | [#166](https://github.com/dystrophyless/earsburning/issues/166) merged: the chat session is the orchestrator with [Markdown role files](agents/team/). The Python graph stays for the proof and Telegram. Umbrella Issues [#37](https://github.com/dystrophyless/earsburning/issues/37) and [#40](https://github.com/dystrophyless/earsburning/issues/40) are open. Open graph work: PR #162 for #129 and [#130](https://github.com/dystrophyless/earsburning/issues/130). PR #168 for [#167](https://github.com/dystrophyless/earsburning/issues/167) covers merge commits. | Adapt Telegram to the chat process in a new Issue. Check whether #52, #54, #95, #129 and #130 are still needed after #166. |
| Skills | [Inventory](agents/SKILLS_INVENTORY.md) groups frameworks. Superpowers is removed. | Record source, purpose and demonstrated use per skill. |

Live-run evidence (private ledgers stay out of Git): the #51 run stopped `budget_exhausted` at PM after 438,849 tokens, a flat estimate of $4.39. The #68 run passed PM, then stopped at engineering review. #71 fixed it. Later managed runs reached a PR: #84 for #76, #135 for #134 and #162 for #129. Their per-stage costs are not recorded in this file.

## Keep the snapshot current

The orchestrator updates the matching row in the PR of each change that alters project state, as [the process](agents/PROCESS.md) requires. A full refresh goes through its own labeled Issue. Each workstream keeps its own PR or Issue current with head SHA, completed work, commands and results, blockers, owner decisions and the next safe action. Prefer newer verified evidence over this snapshot. Before submission check linked Issues, public history and secrets, defense files and the Moodle text file containing the public repository URL.
