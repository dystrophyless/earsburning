# earsburning · Architecture and AI development process

Issue [#246](https://github.com/dystrophyless/earsburning/issues/246). Snapshot of 18 December 2026. Repository state from the GitHub API at 22:30 UTC+5: 131 Issues (84 closed), 116 PRs (101 merged). Every change follows **1 Issue → 1 branch → N commits → 1 PR**, enforced by the required [Issue workflow check](../.github/workflows/issue.yml).

## Application architecture

```text
Founder browser ── React + Vite app (app/) ──► Discover server (discover/__main__.py)
                                                 ├─ auth: email + password + emailed one-time code (Resend)
                                                 ├─ profile: URL → model-drafted product profile
                                                 ├─ collectors: HN, Stack Exchange, Lemmy; Reddit, X,
                                                 │   Threads, LinkedIn, G2 through Monid (daily $ cap)
                                                 ├─ scoring + request/not-request labels
                                                 ├─ fit check: DeepSeek V4.1 Flash via OpenRouter,
                                                 │   quotes verified in code, capped match %
                                                 ├─ reply draft: model drafts, founder edits and posts
                                                 └─ PostgreSQL (RDS) · SQS worker · PgBouncer
```

| Layer | Implementation | Source |
| --- | --- | --- |
| Frontend | React, Vite, TypeScript built from the [design system](../DESIGN.md) | [app/](../app/README.md), #152, #56 |
| Backend | Python HTTP server, account isolation per product | [discover/](../discover/README.md), #99 |
| Fit check | Model extracts buyer requirements; code drops requirements without a verbatim post quote, treats unverified fact quotes as unknown, caps a mandatory contradiction at 49% | [ADR 0003](../docs/adr/0003-openrouter-fit-check.md), #224 |
| Data | PostgreSQL 17 on RDS with forward-only migrations, SQS queue with a dead-letter queue | #189, #196 |
| Contract | OpenAPI baseline | [#96](https://github.com/dystrophyless/earsburning/issues/96) (open) |

## AI development process

Two generations of the process, both recorded as ADRs.

1. **First-generation Python graph runner** ([ADR 0001](../docs/adr/0001-managed-graph.md), superseded by [ADR 0015](../docs/adr/0015-remove-deterministic-graph.md); preserved in [HISTORY.md](../docs/agents/HISTORY.md)). A request from the owner's phone (text or voice in Telegram) passed Phone Intake, which created a labeled Issue, then ran PM → consistency reviewer → Dev waves of up to three parallel tasks in separate worktrees → QA with security review → content scan → partial PR → DEV verification → human review.
2. **Markdown orchestrator** ([ADR 0002](../docs/adr/0002-markdown-orchestrator.md), [PROCESS.md](../docs/agents/PROCESS.md), #166, #309). The chat session orchestrates bb child threads for Feature Planner, Designer, Design Critic, Reviewer, Dev and QA. Each role runs on the model in [.bb/roles.json](../.bb/roles.json), validated with `python -B -m orchestrator roles`; planner and reviewer, Designer and Design Critic, and Dev and QA must run on different models. The phone path is being rebuilt on bb in [#317](https://github.com/dystrophyless/earsburning/issues/317).

Quality gates on every PR: [Project policy](../.github/workflows/issue.yml), [Agent checks](../.github/workflows/agent-checks.yml) (Ruff, orchestrator, Discover, landing, alert, on-call and chaos unit tests, policy tests) and [Security](../.github/workflows/security.yml) (Trivy, Gitleaks, Semgrep, Terraform validate and read-only plan). Skills: [inventory](../docs/agents/SKILLS_INVENTORY.md), including `eb-workflow` and `eb-redteam-qa`.

## Telegram pipeline: #51, #68, #88

The owner sent these three requests from the phone in Russian. Phone Intake turned each into a labeled Issue. Source: Issue bodies and PR bodies on GitHub.

| Issue | Owner's request (translated) | PR | Merged (UTC) | What shipped |
| --- | --- | --- | --- | --- |
| [#51](https://github.com/dystrophyless/earsburning/issues/51) | "Notify me in Telegram when the request is accepted, passes intake, development and testing start, and when it finishes; on error name the stage" | [#81](https://github.com/dystrophyless/earsburning/pull/81) | 17 Dec 13:34 | Fixed-template progress messages, durable dedupe, failed sends never change the run; 214 tests |
| [#68](https://github.com/dystrophyless/earsburning/issues/68) | "Add /budget showing token use and estimated cost of the last task by stage" | [#89](https://github.com/dystrophyless/earsburning/pull/89) | 17 Dec 15:11 | Owner-only `/budget`; QA passed all 11 criteria on `ab1fa74`; 271 tests |
| [#88](https://github.com/dystrophyless/earsburning/issues/88) | "Separate thousands in token counts with spaces, e.g. 12 345; do not change the cost calculation; add a test" | [#92](https://github.com/dystrophyless/earsburning/pull/92) | 17 Dec 15:48 | Space-grouped tokens and two-decimal dollars in reports and `/budget`; 278 tests |

Honest outcome: the managed #51 run stopped `budget_exhausted` at PM after 438,849 tokens (flat estimate $4.39) and was completed on a new branch ([handoff](../docs/HANDOFF.md)). The #68 run passed PM and stopped at engineering review; #71 fixed that stage. The #88 run escalated at PM and was completed manually after the planner was interrupted (PR #92 body).

### `/budget` output from the recorded run journals

Produced on 18 Dec 2026 by calling `orchestrator.phone.budget_report` (the exact code behind `/budget` after #68 and #88) on the private run journals in `.runs/`. The journals stay out of Git. Costs are the runner's flat **budget estimate**, not an invoice.

```text
https://github.com/dystrophyless/earsburning/issues/88
Intake: 143 443 tokens, $0.21
PM: 381 043 tokens, $7.62, usage partly unknown
Total: 524 486 tokens (incomplete)
Budget estimate: $7.83
```

### Phone-to-Dev: Issue #266 (real Telegram screenshots)

The owner asked from the phone (in Russian) for a short Quick start section in `docs/agents/PHONE.md` with the listener start command and the required environment variables. The bot answered "Request accepted.", then "Intake passed." with a link to [#266](https://github.com/dystrophyless/earsburning/issues/266). `/budget` for that Issue reports Intake 25 126 tokens, $0.06, total 25 126 tokens, cost $0.06. The run did not get past Intake: the PM stage was interrupted for a reason not yet known (the error text is hidden by `PhoneError`). No PM, Dev or QA cost is recorded for #266.

| Request accepted, Intake passed | `/budget` for #266 |
| --- | --- |
| <img src="evidence/telegram-phone-intake-266.png" alt="Telegram: Request accepted, then Intake passed with a link to Issue 266" width="320"> | <img src="evidence/telegram-budget-266.png" alt="Telegram: /budget reply for Issue 266, Intake 25 126 tokens, $0.06" width="320"> |

## Cost per feature ($/feature)

Same source and method. Runs that reached a PR:

| Issue → PR | Intake | PM | Review | Dev | QA | Total tokens | Budget estimate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [#76](https://github.com/dystrophyless/earsburning/issues/76) → [#84](https://github.com/dystrophyless/earsburning/pull/84) | $0.18 | $0.45* | $0.34 | $0.69 | $0.37 | 997 209* | **$2.02** |
| [#134](https://github.com/dystrophyless/earsburning/issues/134) → [#135](https://github.com/dystrophyless/earsburning/pull/135) | $0.38 | $13.65 | $0.80 | $12.38 | $0.48 | 2 767 775 | **$27.68** |
| [#129](https://github.com/dystrophyless/earsburning/issues/129) → [#162](https://github.com/dystrophyless/earsburning/pull/162) | $0.38 | $55.62 | $2.55 | $39.18* | $1.86 | 9 959 920* | **$99.60** |
| [#88](https://github.com/dystrophyless/earsburning/issues/88) (escalated at PM) | $0.21 | $7.62* | — | — | — | 524 486* | **$7.83** |

\* usage partly unknown, so the total is a lower bound. The range $2–$100 per feature shows that planning on large Issues dominates spend. The fix was splitting the planner into specification, plan and task turns (#110) and then moving to the Markdown orchestrator (#166).

## Red-team QA

The `eb-redteam-qa` skill probed [PR #240](https://github.com/dystrophyless/earsburning/pull/240) (head `919b2c2`) on a local server with a throwaway SQLite file: 32 probes, 13 IDOR, 7 SQL injection, 4 XSS, 2 race and 6 rate-limit. The PR introduced no new weakness. Three findings sit in unchanged code: RT-1 (medium) parallel wrong passwords exceed the 5-failure login limit, observed 12 and 15 attempts in two runs; RT-2 (medium) sign-up has no per-client throttle; RT-3 (low) five wrong passwords lock a known email for 15 minutes. Report: `docs/agents/redteam-report.md` in [PR #256](https://github.com/dystrophyless/earsburning/pull/256) (open).

## Links

- Final sprint PRs on 18 Dec: [#245](https://github.com/dystrophyless/earsburning/pull/245), [#252](https://github.com/dystrophyless/earsburning/pull/252), [#254](https://github.com/dystrophyless/earsburning/pull/254), [#256](https://github.com/dystrophyless/earsburning/pull/256), [#253](https://github.com/dystrophyless/earsburning/pull/253) (this presentation, #246).
- Issues: <https://github.com/dystrophyless/earsburning/issues> · PRs: <https://github.com/dystrophyless/earsburning/pulls>
- DEV: `dev.earsburning.app` on ECS Fargate with GitHub OIDC ([#164](https://github.com/dystrophyless/earsburning/issues/164), [DEV contract](../docs/agents/DEV_CONTRACT.md)). Live verification is pending the #185 fix rerun.
- Phone path: [PHONE.md](../docs/agents/PHONE.md) (rebuilding on bb in #317). Historical graph records: [HISTORY.md](../docs/agents/HISTORY.md).
