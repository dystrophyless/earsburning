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

[![Server guide](https://img.shields.io/badge/ops-single--server-FF360B)](docs/infra/server.md)
[![OpenAPI 3.1](https://img.shields.io/badge/OpenAPI-3.1-6BA539)](docs/specs/openapi.yaml)
[![Terraform IaC](https://img.shields.io/badge/IaC-Terraform-7B42BC)](infra/server/aws)
[![Lightsail + Docker Compose](https://img.shields.io/badge/AWS-Lightsail%20%2B%20Compose-FF9900)](docs/infra/server.md)
[![Python 3.13 + React TS](https://img.shields.io/badge/Python%203.13-React%20%2B%20TypeScript-3776AB)](discover/README.md)

[Environments](#environments) · [Architecture](#architecture) · [Rubric Evidence Map](#rubric-evidence-map) · [AI-Native Pipeline](#ai-native-pipeline) · [Load Testing](#load-testing) · [Quickstart](#quickstart)

</div>

earsburning helps founders find public discussions where people are already asking for a product like theirs. **Discover** brings those requests into an account-scoped feed with a checked fit per post. Founders review the source and decide whether and how to answer. earsburning never posts for them.

The repository holds the product (Python server and React app), its AWS infrastructure as Terraform, and a spec-driven, multi-agent engineering process in bb.

## Environments

| Surface | Address | Purpose | Status |
| --- | --- | --- | --- |
| Landing | `https://earsburning.app/` | Non-recording price preview (`pilot/index.html`) | Configured in `infra/server/`; live check pending ([server.md](docs/infra/server.md)) |
| App and API | `https://earsburning.app/` | Discover web app and same-origin JSON API ([OpenAPI](docs/specs/openapi.yaml)) | Configured in `infra/server/`; live check pending ([server.md](docs/infra/server.md)) |

The earlier ECS/Fargate, `app.`, `api.`, `obs.` and standing DEV hosts belonged to a retired AWS account and are kept only in historical documents under `docs/infra/`.

## Architecture

### Production system

Production runs on one AWS Lightsail instance (`ubuntu_24_04`, `small_3_1`, Mumbai `ap-south-1`, IPv4 only, about $12/month) managed with Docker Compose in [infra/server/](infra/server/). See [docs/infra/server.md](docs/infra/server.md) for setup, release, backup and restore. Live checks are pending.

```mermaid
flowchart LR
    U[Visitor or founder] --> NGX["nginx (TLS 1.2/1.3, HSTS, rate limits)"]
    NGX --> LAND["Static price preview (/)"]
    NGX --> APP["Discover API + React app (127.0.0.1:8767)"]
    APP --> PG[("PostgreSQL 17 (127.0.0.1:5432)")]
    APP --> SRC["HN, Stack Exchange, Lemmy"]
    APP --> EXT["Resend, OpenRouter"]
    CB["certbot (12 h renew)"] --> NGX
    BK["backup.py (daily 20:00 UTC)"] --> PG
    BK --> S3[("S3 encrypted backup bucket")]
    BK --> MON["External uptime & heartbeat monitor"]
```

| Part | Where |
| --- | --- |
| Operating guide | [docs/infra/server.md](docs/infra/server.md) |
| Architecture, data model, API | [ARCHITECTURE.md](docs/specs/ARCHITECTURE.md), [DATA_MODEL.md](docs/specs/DATA_MODEL.md), [openapi.yaml](docs/specs/openapi.yaml) |
| AWS resources (Lightsail, S3, IAM, budget) | [infra/server/aws/](infra/server/aws/) |
| Reverse proxy, TLS and rate limits | [nginx.conf](infra/server/nginx.conf), [site.conf.template](infra/server/site.conf.template), [Proxyfile](infra/server/Proxyfile) |
| App stack, release, backup and restore | [compose.yaml](infra/server/compose.yaml), [Dockerfile](infra/server/Dockerfile), [autorelease.py](infra/server/autorelease.py), [release.py](infra/server/release.py), [backup.py](infra/server/backup.py), [restore.py](infra/server/restore.py) |

Locally the same server uses SQLite and refreshes feeds in-process.

### AI-Native pipeline

<a id="ai-native-pipeline"></a>

Feature requests flow through role agents in bb with a fresh session per role. Only Dev and the Designer edit files. The team merges after required checks, QA and final review pass. Every push to `main` publishes images and the server's timer releases them automatically once first production setup is done; until then, merged work is ready, not yet live. See the [engineering process](docs/agents/PROCESS.md), the [historical note](docs/agents/HISTORY.md), and [ADR 0002](docs/adr/0002-markdown-orchestrator.md), [ADR 0015](docs/adr/0015-remove-deterministic-graph.md) and [ADR 0030](docs/adr/0030-server-releases-main-itself.md).

```mermaid
flowchart LR
    CHAT["Owner intent in bb chat"] --> PM["Feature Planner<br/>questions, spec, plan, tasks"]
    PM -->|"UI: required"| DS["Designer + blind Design Critic"]
    DS --> RV["Consistency review"]
    PM -->|"UI: none / minor"| RV
    RV --> DEV["Dev in Issue worktree<br/>up to 3 parallel tasks"]
    DEV --> QA["QA + final review<br/>same head commit"]
    QA -->|fail| DEV
    QA -->|pass| PR["Open one PR"]
    PR --> CI["Project policy, Agent checks, Security"]
    CI --> MG["Team merges (merge rule)"]
    MG --> IMG["release-images.yml (push to main)"]
    IMG --> PROD["eb-release.timer + autorelease.py on server"]
```

## Rubric Evidence Map

Each row links a file, workflow, Issue or PR that exists in `main`. **Pending** means the evidence is not recorded yet. Numbering of Part 1.2 to 1.5, Part 2.6 and Part 3 follows the repository's own documents. The other labels group evidence by topic.

### Part 1 · Product

| # | Requirement | Evidence | Fact |
| --- | --- | --- | --- |
| 1.1 | Concept and launch scope | [Office hours](docs/product/office-hours.md), [research synthesis](docs/product/research-synthesis.md), [#5](https://github.com/dystrophyless/earsburning/issues/5), [#27](https://github.com/dystrophyless/earsburning/issues/27) | Three ideas narrowed to Track A, Discover with a mandatory fit check |
| 1.2 | CEO, design and engineering review | [CEO review](docs/product/ceo-review.md), [design review](docs/product/design-review.md), [eng review](docs/product/eng-review.md), [#29](https://github.com/dystrophyless/earsburning/issues/29), [#30](https://github.com/dystrophyless/earsburning/issues/30) | Scope decisions recorded; Discover staged first |
| 1.3 | Customer interviews | [Synthesis](docs/product/cusdev-synthesis.md), [log](docs/product/cusdev-log.md), [#7](https://github.com/dystrophyless/earsburning/issues/7) | 15 core interviews (21 total). They show past behavior, not willingness to pay |
| 1.4 | Four validation methods | [Consolidated evidence](docs/product/part-1-4-evidence.md), [pilot results](docs/product/pilot-results.md), [#251](https://github.com/dystrophyless/earsburning/issues/251) | Landing pilot: 8 qualified visitors, 6 plan confirmations. 112 cold emails: 2 visits, 0 plan clicks. Counting ended before 31 Dec 2026 because old data is unreachable |
| 1.5 | V1 build and requirements | [PRD](docs/specs/PRD.md), [app/](app/README.md), [discover/](discover/README.md), [#152](https://github.com/dystrophyless/earsburning/issues/152), [#58](https://github.com/dystrophyless/earsburning/issues/58) | Sign-up, onboarding, feed, decisions, billing sandbox merged. Release boundary [#97](https://github.com/dystrophyless/earsburning/issues/97) still open |

### Part 2 · Development

| # | Requirement | Evidence | Fact |
| --- | --- | --- | --- |
| 2.1 | Issue-driven workflow | [issue.yml](.github/workflows/issue.yml), [CONTRIBUTING.md](CONTRIBUTING.md), [#1](https://github.com/dystrophyless/earsburning/issues/1) | The required check reads the branch, PR body, Issue and every commit |
| 2.2 | Spec-driven planning | [Planning contract](docs/specs/README.md), [ADRs](docs/adr/README.md), [#57](https://github.com/dystrophyless/earsburning/issues/57) | Specification, plan and task cards precede Dev |
| 2.3 | Multi-agent orchestration | [Process](docs/agents/PROCESS.md), [role files](docs/agents/team), [ADR 0015](docs/adr/0015-remove-deterministic-graph.md), [#166](https://github.com/dystrophyless/earsburning/issues/166), [#309](https://github.com/dystrophyless/earsburning/issues/309) | Chat orchestrator with Markdown role threads in bb; role policy checked by `python -B -m orchestrator roles` |
| 2.4 | Phone-to-DEV delivery | [PHONE.md](docs/agents/PHONE.md), [HISTORY.md](docs/agents/HISTORY.md), [#317](https://github.com/dystrophyless/earsburning/issues/317) | Rebuilding on bb in #317 (not yet available); earlier Telegram runs (#51, #68, #88, #266) are preserved in Git history |
| 2.5 | Quality and security gates | [agent-checks.yml](.github/workflows/agent-checks.yml), [security.yml](.github/workflows/security.yml), [red-team report](docs/agents/redteam-report.md), [#197](https://github.com/dystrophyless/earsburning/issues/197), [#248](https://github.com/dystrophyless/earsburning/issues/248) | Ruff, unit tests, Trivy, Gitleaks, Semgrep and Terraform validate run on PRs |
| 2.6 | Load tests across seven tiers | [loadtest/](loadtest/README.md), [report](docs/load-testing/REPORT.md), [#198](https://github.com/dystrophyless/earsburning/issues/198) | Local SQLite fixture: 1K completed, 5K aborted. AWS tiers: Pending |
| 2.7 | Application and API contract | [ARCHITECTURE.md](docs/specs/ARCHITECTURE.md), [openapi.yaml](docs/specs/openapi.yaml), [check_openapi.py](docs/specs/check_openapi.py), [#96](https://github.com/dystrophyless/earsburning/issues/96) | OpenAPI 3.1 baseline with a route parity check |

### Part 3 · Infrastructure

Current guide: [docs/infra/server.md](docs/infra/server.md). Previous ECS/ALB/ADOT docs stay under `docs/infra/` marked as history.

| # | Requirement | Evidence | Status |
| --- | --- | --- | --- |
| 3.1 | Domain, DNS, mail records | [server.md DNS table](docs/infra/server.md#5-dns-records-namecom) | Live checks on new DNS pending |
| 3.2 | TLS, HSTS, renewals | [site.conf.template](infra/server/site.conf.template), [compose.yaml](infra/server/compose.yaml) | Offline tests; live check and renewal dry run pending |
| 3.3 | Reverse proxy and rate limits | [nginx.conf](infra/server/nginx.conf), [site.conf.template](infra/server/site.conf.template) | Offline tests; live check pending |
| 3.4 | Images, scanning, automatic release | [release-images.yml](.github/workflows/release-images.yml), [security.yml](.github/workflows/security.yml), [autorelease.py](infra/server/autorelease.py), [release.py](infra/server/release.py) | Automatic GHCR build and scan on push to `main`; server timer configured; first setup pending |
| 3.5 | Monitoring and log caps | [bootstrap.sh](infra/server/bootstrap.sh), [server.md](docs/infra/server.md#4-external-monitoring) | Journald capped at 500 MB / 14 d; external monitor pending |
| 3.6 | IaC, backups, restore | [infra/server/aws/](infra/server/aws/), [backup.py](infra/server/backup.py), [restore.py](infra/server/restore.py) | Offline/mock tests; live apply, backup and restore pending |

### Deliverables

| Deliverable | Where | Note |
| --- | --- | --- |
| Final presentation | [final_presentation.pdf](presentation/final_presentation.pdf), [slides.html](presentation/slides.html), [#246](https://github.com/dystrophyless/earsburning/issues/246) | Product, infrastructure and development evidence summaries: [product](presentation/product-info.md), [infra](presentation/infra-info.md), [dev](presentation/dev-info.md) |
| Handoff | [docs/HANDOFF.md](docs/HANDOFF.md) | Current state and next action per workstream |

## Key Engineering Highlights

- **Issue policy enforced by CI.** Every change follows 1 Issue, 1 branch, 1 PR, checked by [Project policy](.github/workflows/issue.yml). On 19 Dec 2026, `gh` listed 140 Issues, none without a label, and 115 merged PRs.
- **Security gates on every PR.** [Security](.github/workflows/security.yml) runs Trivy on the app and proxy images, Gitleaks over the full history, Semgrep (Python and TypeScript rules) and Terraform validation/tests for `infra/server/aws`. Tool versions are pinned, containers by digest.
- **Pinned single-server stack.** The [app](infra/server/Dockerfile) runs as UID 65534 with a read-only filesystem; the [proxy](infra/server/Proxyfile) serves the non-recording landing preview and proxies API routes over loopback with overwritten forwarding headers.
- **Write-only backups.** The IAM backup user in [infra/server/aws/main.tf](infra/server/aws/main.tf) allows only `s3:PutObject` on `db/*` in an encrypted, versioned, Object Lock bucket (14-day retention).
- **Load suite.** The [k6 and Chromium suite](loadtest/README.md) models seven tiers from 1K to 100K users. Measured so far: local 1K runs with 0 failed protocol checks, and the 5K local run aborted on SQLite locking ([report](docs/load-testing/REPORT.md), historical). The AWS load-test stand is retired.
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
| [landing/](landing/README.md), [pilot/](pilot) | Earlier landing experiment and non-recording price preview (`pilot/index.html`) |
| [infra/server/](infra/server/) | Single-server Docker Compose stack, nginx, backup/restore/release scripts and AWS Terraform (`aws/`) |
| [loadtest/](loadtest/README.md) | Local k6 protocol, browser and hybrid load suite |
| [orchestrator/](docs/agents/BB.md) | Standalone role-policy CLI (`roles`, `bb-check`), CI sandbox verifier and private diagnostics |
| [docs/](docs/PROJECT.md) | [Specs](docs/specs), [product research](docs/product), [infrastructure](docs/infra/server.md), [agent process](docs/agents), [ADRs](docs/adr) |
| [presentation/](presentation) | Final presentation and evidence summaries |
| [.github/workflows/](.github/workflows) | CI, security and automatic image build (`release-images.yml`) |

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
python -B -m orchestrator roles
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
