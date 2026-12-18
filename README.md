<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="brand/earsburning-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="brand/earsburning-light.svg">
  <img src="brand/earsburning-light.svg" alt="earsburning" width="360">
</picture>

**Find the public conversations where people already ask for a product like yours, then decide whether to join them.**

[![Agent checks](https://github.com/dystrophyless/earsburning/actions/workflows/agent-checks.yml/badge.svg)](https://github.com/dystrophyless/earsburning/actions/workflows/agent-checks.yml)
[![Security](https://github.com/dystrophyless/earsburning/actions/workflows/security.yml/badge.svg)](https://github.com/dystrophyless/earsburning/actions/workflows/security.yml)
[![Project policy](https://github.com/dystrophyless/earsburning/actions/workflows/issue.yml/badge.svg)](https://github.com/dystrophyless/earsburning/actions/workflows/issue.yml)
[![Standing DEV](https://github.com/dystrophyless/earsburning/actions/workflows/standing-dev.yml/badge.svg)](https://github.com/dystrophyless/earsburning/actions/workflows/standing-dev.yml)

[![Live earsburning.app](https://img.shields.io/badge/live-earsburning.app-FF360B)](https://earsburning.app/)
[![TLS A+](https://img.shields.io/badge/TLS-A%2B-brightgreen)](docs/infra/tls-proof.md)
[![OpenAPI 3.1](https://img.shields.io/badge/OpenAPI-3.1-6BA539)](docs/specs/openapi.yaml)
[![Terraform IaC](https://img.shields.io/badge/IaC-Terraform-7B42BC)](infra)
[![AWS ECS + ADOT](https://img.shields.io/badge/AWS-ECS%20Fargate%20%2B%20ADOT-FF9900)](docs/infra/README.md)
[![Python 3.13 + React TS](https://img.shields.io/badge/Python%203.13-React%20%2B%20TypeScript-3776AB)](discover/README.md)

[Live App](#live-environments) · [Architecture](#architecture) · [Rubric Evidence Map](#rubric-evidence-map) · [AI-Native Pipeline](#ai-native-pipeline) · [Load Testing](#load-testing) · [Quickstart](#quickstart)

<img src="landing/public/brand/hero-find-conversation.webp" alt="earsburning Discover shows a public request, the checked fit and an AI reply draft the founder edits" width="760">

</div>

earsburning helps founders find public discussions where people are already asking for a product like theirs. **Discover** brings those requests into an account-scoped feed with a checked fit per post. Founders review the source and decide whether and how to answer. earsburning never posts for them.

The repository holds the product (Python server and React app), its AWS infrastructure as Terraform, and a spec-driven, multi-agent engineering process that turns Telegram messages into reviewed pull requests.

## Live Environments

| Environment | Address | Purpose | Status |
| --- | --- | --- | --- |
| Landing | [earsburning.app](https://earsburning.app/) | Pricing pilot (`suite-v2`) | Live. Apex TLS graded A+ ([proof](docs/infra/tls-proof.md)) |
| Production App | [app.earsburning.app](https://app.earsburning.app/) | Discover web app | Answered HTTP 200 on 19 Dec 2026. See the release note below |
| API | [api.earsburning.app](https://api.earsburning.app/) | Same-origin JSON API ([OpenAPI](docs/specs/openapi.yaml)) | Answered HTTP 200 on 19 Dec 2026. See the release note below |
| Standing DEV | [dev.earsburning.app](https://dev.earsburning.app/) | ECS Fargate preview of `main` ([DEV contract](docs/agents/DEV_CONTRACT.md)) | Answered HTTP 200 on 19 Dec 2026. Live evidence for the Issue is still open ([#164](https://github.com/dystrophyless/earsburning/issues/164)) |
| Observability | [obs.earsburning.app](https://obs.earsburning.app/) | Redirects to the CloudWatch dashboard behind AWS sign-in | Answered HTTP 200 on 19 Dec 2026 |

**Release note.** The only [Deploy production](.github/workflows/deploy-production.yml) run so far, [50356630610](https://github.com/dystrophyless/earsburning/actions/runs/50356630610) on 18 Dec 2026, **failed** at the Trivy scan before it touched AWS. The fix ([#263](https://github.com/dystrophyless/earsburning/issues/263)) is merged, but the workflow has not run again. This README therefore does not claim that production runs the current `main`. Status per requirement is in the [infrastructure requirement map](docs/infra/README.md#requirement-map).

## Architecture

### Production system and telemetry

The diagram shows what the Terraform in [infra/pilot](infra/pilot) and the [architecture spec](docs/specs/ARCHITECTURE.md) define. Parts of it are code that is not yet verified live (see the [map](docs/infra/README.md#requirement-map)).

```mermaid
flowchart LR
    U[Visitor or founder] --> ALB["ALB + WAF<br/>TLS 1.2/1.3, HSTS"]
    ALB --> NGX["Nginx sidecar<br/>rate limits"]
    subgraph TASK["ECS Fargate app task"]
        NGX --> APP["Discover API + React app"]
        APP -.-> ADOT["ADOT collector"]
    end
    APP --> PGB["PgBouncer"]
    PGB --> RDS[("RDS PostgreSQL 17")]
    APP --> SQS[["SQS queue + DLQ"]]
    SQS --> WRK["Collection worker"]
    WRK --> PGB
    WRK -.-> ADOT
    ADOT --> XR["X-Ray traces"]
    ADOT --> CW["CloudWatch metrics, logs, dashboard"]
    CW -->|SLO alarms| SNS["SNS topic"]
    SNS --> AL["Alert Lambda"]
    AL --> OC["Read-only AI on-call Lambda"]
    AL --> TG["Telegram"]
    OC --> TG
    APP --> EXT["Resend, OpenRouter, Polar"]
    WRK --> MON["Monid and public sources"]
```

| Part | Where |
| --- | --- |
| Architecture, data model, API | [ARCHITECTURE.md](docs/specs/ARCHITECTURE.md), [DATA_MODEL.md](docs/specs/DATA_MODEL.md), [openapi.yaml](docs/specs/openapi.yaml) |
| Edge, WAF and routing | [ingress.tf](infra/pilot/ingress.tf), [hosts.tf](infra/pilot/hosts.tf), [nginx.conf](infra/app/nginx.conf) |
| App service, database, queue | [app.tf](infra/pilot/app.tf), [app_data.tf](infra/pilot/app_data.tf), [app_scaling.tf](infra/pilot/app_scaling.tf) |
| Telemetry and alerts | [observability.tf](infra/pilot/observability.tf), [oncall.tf](infra/pilot/oncall.tf), [telemetry.py](discover/telemetry.py) |

Locally the same server uses SQLite and refreshes feeds without SQS.

### AI-Native pipeline

<a id="ai-native-pipeline"></a>

Feature requests flow through role agents with a fresh session per role. Only Dev edits files. A human merges and releases. See the [engineering process](docs/agents/PROCESS.md), the [legacy Python graph](docs/agents/GRAPH.md) that still serves the Telegram path, and [ADR 0001](docs/adr/0001-managed-graph.md) and [ADR 0002](docs/adr/0002-markdown-orchestrator.md).

```mermaid
flowchart LR
    TG["Telegram text or voice"] --> IN["Phone Intake<br/>clarify or reject"]
    IN -->|"labeled Issue"| PM["PM: spec, plan, task cards"]
    PM --> RV["Consistency review"]
    RV --> DEV["Dev in isolated worktrees<br/>up to 3 parallel tasks"]
    DEV --> QA["QA + security review<br/>criterion by criterion"]
    QA -->|fail| DEV
    QA -->|pass| PR["Scan and open one PR"]
    PR --> CI["Project policy, Agent checks, Security"]
    CI --> DV["Standing DEV"]
    DV --> HG{"Human gate"}
    HG -->|owner approves| PROD["Production release (manual)"]
```

## Rubric Evidence Map

Each row links a file, workflow, Issue or PR that exists in `main`. **Pending** means the evidence is not recorded yet. Numbering of Part 1.2 to 1.5, Part 2.6 and Part 3 follows the repository's own documents. The other labels group evidence by topic.

### Part 1 · Product

| # | Requirement | Evidence | Fact |
| --- | --- | --- | --- |
| 1.1 | Concept and launch scope | [Office hours](docs/product/office-hours.md), [research synthesis](docs/product/research-synthesis.md), [#5](https://github.com/dystrophyless/earsburning/issues/5), [#27](https://github.com/dystrophyless/earsburning/issues/27) | Three ideas narrowed to Track A, Discover with a mandatory fit check |
| 1.2 | CEO, design and engineering review | [CEO review](docs/product/ceo-review.md), [design review](docs/product/design-review.md), [eng review](docs/product/eng-review.md), [#29](https://github.com/dystrophyless/earsburning/issues/29), [#30](https://github.com/dystrophyless/earsburning/issues/30) | Scope decisions recorded; Discover staged first |
| 1.3 | Customer interviews | [Synthesis](docs/product/cusdev-synthesis.md), [log](docs/product/cusdev-log.md), [#7](https://github.com/dystrophyless/earsburning/issues/7) | 15 core interviews (21 total). They show past behavior, not willingness to pay |
| 1.4 | Four validation methods | [Consolidated evidence](docs/product/part-1-4-evidence.md), [pilot results](docs/product/pilot-results.md), [#251](https://github.com/dystrophyless/earsburning/issues/251) | Landing pilot: 8 qualified visitors, 6 plan confirmations. 112 cold emails: 2 visits, 0 plan clicks. No verdict yet; the window closes 31 Dec 2026 |
| 1.5 | V1 build and requirements | [PRD](docs/specs/PRD.md), [app/](app/README.md), [discover/](discover/README.md), [#152](https://github.com/dystrophyless/earsburning/issues/152), [#58](https://github.com/dystrophyless/earsburning/issues/58) | Sign-up, onboarding, feed, decisions, billing sandbox merged. Release boundary [#97](https://github.com/dystrophyless/earsburning/issues/97) still open |

### Part 2 · Development

| # | Requirement | Evidence | Fact |
| --- | --- | --- | --- |
| 2.1 | Issue-driven workflow | [issue.yml](.github/workflows/issue.yml), [CONTRIBUTING.md](CONTRIBUTING.md), [#1](https://github.com/dystrophyless/earsburning/issues/1) | The required check reads the branch, PR body, Issue and every commit |
| 2.2 | Spec-driven planning | [Planning contract](docs/specs/README.md), [ADRs](docs/adr/README.md), [#57](https://github.com/dystrophyless/earsburning/issues/57) | Specification, plan and task cards precede Dev |
| 2.3 | Multi-agent orchestration | [Process](docs/agents/PROCESS.md), [role files](docs/agents/team), [GRAPH.md](docs/agents/GRAPH.md), [#166](https://github.com/dystrophyless/earsburning/issues/166) | Role threads per task; legacy graph keeps an offline proof (`python -B -m orchestrator proof`) |
| 2.4 | Phone-to-DEV delivery | [PHONE.md](docs/agents/PHONE.md), [#51](https://github.com/dystrophyless/earsburning/issues/51), [#68](https://github.com/dystrophyless/earsburning/issues/68), [#88](https://github.com/dystrophyless/earsburning/issues/88) | Three phone requests merged. [#266](https://github.com/dystrophyless/earsburning/issues/266) was sent from the phone and reached Intake. Chat-process hook-up [#182](https://github.com/dystrophyless/earsburning/issues/182) is open |
| 2.5 | Quality and security gates | [agent-checks.yml](.github/workflows/agent-checks.yml), [security.yml](.github/workflows/security.yml), [red-team report](docs/agents/redteam-report.md), [#197](https://github.com/dystrophyless/earsburning/issues/197), [#248](https://github.com/dystrophyless/earsburning/issues/248) | Ruff, unit tests, Trivy, Gitleaks, Semgrep and Terraform validate run on PRs |
| 2.6 | Load tests across seven tiers | [loadtest/](loadtest/README.md), [report](docs/load-testing/REPORT.md), [#198](https://github.com/dystrophyless/earsburning/issues/198) | Local SQLite fixture: 1K completed, 5K aborted. AWS tiers: Pending |
| 2.7 | Application and API contract | [ARCHITECTURE.md](docs/specs/ARCHITECTURE.md), [openapi.yaml](docs/specs/openapi.yaml), [check_openapi.py](docs/specs/check_openapi.py), [#96](https://github.com/dystrophyless/earsburning/issues/96) | OpenAPI 3.1 baseline with a route parity check |

### Part 3 · Infrastructure

Full table with Issue links: [docs/infra/README.md](docs/infra/README.md#requirement-map).

| # | Requirement | Evidence | Status |
| --- | --- | --- | --- |
| 3.1 | Domain, DNS, mail records | [hosts.tf](infra/pilot/hosts.tf), [ingress.tf](infra/pilot/ingress.tf), [#194](https://github.com/dystrophyless/earsburning/issues/194) | Apex and www live. `app.`, `api.`, `obs.` and mail records: code, apply not recorded |
| 3.2 | TLS, HSTS, A rating | [TLS proof](docs/infra/tls-proof.md), [screenshot](docs/infra/tls-proof.png) | Apex A+ on 17 Dec 2026. New hosts: SSL Labs Pending |
| 3.3 | Reverse proxy and rate limits | [nginx.conf](infra/app/nginx.conf), [ingress.tf](infra/pilot/ingress.tf), [#189](https://github.com/dystrophyless/earsburning/issues/189) | Code; apex routing live |
| 3.4 | Registry, orchestration, image scanning | [app.tf](infra/pilot/app.tf), [app_scaling.tf](infra/pilot/app_scaling.tf), [security.yml](.github/workflows/security.yml) | Trivy gate live in CI. Fargate services and autoscaling: code |
| 3.5 | Traces, metrics, logs, alerts | [observability.tf](infra/pilot/observability.tf), [oncall.tf](infra/pilot/oncall.tf), [postmortem-01](docs/infra/postmortem-01.md), [#195](https://github.com/dystrophyless/earsburning/issues/195), [#208](https://github.com/dystrophyless/earsburning/issues/208) | Code and unit tests. Synthetic alarm timings recorded. Telegram receipt: Pending |
| 3.6 | IaC, CI/CD, database, queue, backups, drills | [Terraform roots](infra), [deploy-production.yml](.github/workflows/deploy-production.yml), [restore drill](docs/infra/backup-restore-drill.md), [chaos drills](docs/infra/chaos-drills.md) | Validate live in CI. Restore drill and both failure drills executed. First production deploy failed ([#263](https://github.com/dystrophyless/earsburning/issues/263)); rerun Pending |

### Deliverables

| Deliverable | Where | Note |
| --- | --- | --- |
| Final presentation | [final_presentation.pdf](presentation/final_presentation.pdf), [slides.html](presentation/slides.html), [#246](https://github.com/dystrophyless/earsburning/issues/246) | Product, infrastructure and development evidence summaries: [product](presentation/product-info.md), [infra](presentation/infra-info.md), [dev](presentation/dev-info.md) |
| Handoff | [docs/HANDOFF.md](docs/HANDOFF.md) | Current state and next action per workstream |

## Key Engineering Highlights

- **Issue policy enforced by CI.** Every change follows 1 Issue, 1 branch, 1 PR, checked by [Project policy](.github/workflows/issue.yml). On 19 Dec 2026, `gh` listed 140 Issues, none without a label, and 115 merged PRs.
- **Security gates on every PR.** [Security](.github/workflows/security.yml) runs Trivy on four images, Gitleaks over the full history, Semgrep (Python and TypeScript rules) and Terraform validate. Tool versions are pinned, containers by digest.
- **Non-root, pinned containers.** The [app](infra/app/Dockerfile) and [PgBouncer](infra/app/Pgbouncerfile) images run as UID 65534 and the [proxy](infra/app/Proxyfile) as the unprivileged nginx user 101, all built from digest-pinned bases.
- **Read-only AI on-call.** The responder Lambda in [oncall.tf](infra/pilot/oncall.tf) is tested so its IAM policy allows no write actions except its own log stream ([test](infra/pilot/test_oncall_lambda.py)), and the alert Lambda may only invoke it.
- **Load suite.** The [k6 and Chromium suite](loadtest/README.md) models seven tiers from 1K to 100K users. Measured so far: local 1K runs with 0 failed protocol checks, and the 5K local run aborted on SQLite locking ([report](docs/load-testing/REPORT.md)). AWS results are Pending.
- **Phone-triggered delivery.** [#51](https://github.com/dystrophyless/earsburning/issues/51), [#68](https://github.com/dystrophyless/earsburning/issues/68) and [#88](https://github.com/dystrophyless/earsburning/issues/88) started in Telegram and shipped. [#266](https://github.com/dystrophyless/earsburning/issues/266) was run through Intake and is open. Per-feature agent cost ranged from $2 to $100 ([dev summary](presentation/dev-info.md#cost-per-feature-feature)).
- **Red-team QA.** A skill probed one PR with 32 probes (13 IDOR, 7 SQL injection, 4 XSS, 2 race, 6 rate-limit) ([report](docs/agents/redteam-report.md)).
- **Honest validation.** Track A was chosen from [office hours](docs/product/office-hours.md). The [15 interviews](docs/product/cusdev-synthesis.md) establish past behavior, not willingness to pay, and the [pilot](docs/product/pilot-results.md) reports no verdict yet.

## Load Testing

| Tier | Result |
| --- | --- |
| 1K to 100K users, seven tiers | Modeled targets only. Measured cells on AWS: Pending |
| Local 1K (SQLite fixture) | Completed with 0 failed checks in the hold window |
| Local 5K (SQLite fixture) | Aborted. `database is locked` errors; WAL mode reduced the error rate but did not finish the tier |

Details, method and the operator runbook: [report](docs/load-testing/REPORT.md), [loadtest/README.md](loadtest/README.md).

## Repository Map

| Path | Contents |
| --- | --- |
| [discover/](discover/README.md) | Python server: auth, sources, scoring, fit check, billing, telemetry, migrations |
| [app/](app/README.md), [design-system/](design-system/README.md) | React and TypeScript app and its design system |
| [landing/](landing/README.md), [pilot/](pilot) | Landing page and pricing pilot |
| [infra/](infra) | Terraform roots (`bootstrap`, `cicd`, `pilot`, `standing`), nginx and PgBouncer images, chaos drill |
| [loadtest/](loadtest/README.md) | k6 protocol, browser and hybrid load suite |
| [orchestrator/](docs/agents/GRAPH.md) | Legacy Python graph runner and Telegram adapter |
| [docs/](docs/PROJECT.md) | [Specs](docs/specs), [product research](docs/product), [infrastructure](docs/infra), [agent process](docs/agents), [ADRs](docs/adr) |
| [presentation/](presentation) | Final presentation and evidence summaries |
| [.github/workflows/](.github/workflows) | CI, security, DEV and production deploy |

## Quickstart

Requires Python 3.11+ and Node 22. Build the app, then run Discover with local SQLite storage.

```sh
(cd design-system && npm ci)
(cd app && npm ci && npm run build)
python -m discover --auth --sources hn,stackexchange,lemmy
```

Open [the local app](http://127.0.0.1:8767/), sign up and set up a product. For verification emails, add `--verify-email` and export `RESEND_API_KEY` and `EB_MAIL_FROM`. The [environment example](.env.example) lists settings, and the [Discover guide](discover/README.md) explains them.

Run the checks:

```sh
python -B -m unittest discover -s discover -p "test_*.py"
python -B -m unittest discover -s orchestrator -t .
python -B -m orchestrator proof
python -B -m discover.fit_eval
ruff check --isolated orchestrator discover docs/specs/check_openapi.py
node --test .github/scripts/issue-workflow.test.mjs
(cd app && npm run typecheck && npm test)
```

New contributors follow [AGENTS.md](AGENTS.md) and [CONTRIBUTING.md](CONTRIBUTING.md).

## Team and Ownership

| Role | Owns |
| --- | --- |
| AI & Agent Systems Engineer | Orchestrator and agent loop, GitHub and custom skills, phone voice and text pipeline, AI on-call responder |
| Product & Growth Lead | Product validation, customer discovery, pricing and sales experiments, analytics and feedback |
| Platform, SRE & Load Lead | Domain and DNS, HTTPS and proxy, registry and cluster, observability, infrastructure as code, load tests |
| Full-Stack & API Lead | V1 frontend and backend, Discover search and feed, APIs, persistence, integration and end-to-end tests |
