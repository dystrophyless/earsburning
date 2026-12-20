# Changelog

All notable user-visible and operational changes to **earsburning** are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Dates reflect the repository merge history on `main`, and each entry links to its tracked GitHub Issue.

## [Unreleased]

### Changed
- Removed the deterministic Python graph runner, its Telegram phone runner, its offline proof and the graph-only QA skills, leaving standalone `roles`/`bb-check` tools and the CI verifier in `orchestrator/` while the phone path is rebuilt on bb in #317 ([#309](https://github.com/dystrophyless/earsburning/issues/309), [ADR 0015](docs/adr/0015-remove-deterministic-graph.md)).

### Added
- Unit economics model at 1K, 10K and 100K active users (`docs/product/unit-economics.md`) and public `CHANGELOG.md` ([#41](https://github.com/dystrophyless/earsburning/issues/41)).

---

## [0.4.0] - 2026-12-18 · V1 App, Verified Fit Checks, Monid Social Sources & Production Stack

### Added
- **Brand Signals page** in the V1 React application for tracking brand-mention conversations alongside buyer requests ([#219](https://github.com/dystrophyless/earsburning/issues/219)).
- **Billing & Plans screens (`/billing`, `/billing/plans`)** with Starter ($19) and Pro ($39) plans, dark-theme pricing table, and Polar checkout integration (sandbox by default) ([#238](https://github.com/dystrophyless/earsburning/issues/238)).
- **Verified match percentage ("N% match")** on Discover cards using DeepSeek V4.1 Flash 1214 through OpenRouter with strict JSON Schema validation, quote provenance checks, mandatory-contradiction capping at 49%, and per-account caching ([#224](https://github.com/dystrophyless/earsburning/issues/224), [ADR 0003](docs/adr/0003-openrouter-fit-check.md)), gated by a production `fit_check` switch ([#226](https://github.com/dystrophyless/earsburning/issues/226)).
- **URL-first onboarding & AI reply drafts** powered by OpenRouter ([#218](https://github.com/dystrophyless/earsburning/issues/218)) and V1 reply field in the feed ([#178](https://github.com/dystrophyless/earsburning/issues/178)).
- **Monid-backed social collection** for Reddit (`#187`, `#230`) plus X, Threads, LinkedIn and G2 reviews under a shared database-enforced daily spend cap (`MONID_DAILY_USD`) ([#239](https://github.com/dystrophyless/earsburning/issues/239)).
- **Legal & privacy pages** covering privacy policy, terms of service, and data deletion instructions ([#232](https://github.com/dystrophyless/earsburning/issues/232)).
- **React application shell (`app/`)** with sign-in, emailed verification codes, sidebar navigation, Discover feed with decisions, product settings, and password change ([#152](https://github.com/dystrophyless/earsburning/issues/152)), served on standing DEV ([#229](https://github.com/dystrophyless/earsburning/issues/229)) alongside the approved design system ([#56](https://github.com/dystrophyless/earsburning/issues/56)).
- **Feed scoring and ranking** for buyer-intent requests ([#145](https://github.com/dystrophyless/earsburning/issues/145)) and larger labeled decision-model comparison ([#165](https://github.com/dystrophyless/earsburning/issues/165)).
- **Production AWS infrastructure as code** in `eu-central-1`: ECS Fargate app service with RDS PostgreSQL 17 and PgBouncer ([#189](https://github.com/dystrophyless/earsburning/issues/189), [#196](https://github.com/dystrophyless/earsburning/issues/196)), SQS async worker and forward-only migrations ([#196](https://github.com/dystrophyless/earsburning/issues/196)), target-tracking autoscaling and Cloud Map ([#215](https://github.com/dystrophyless/earsburning/issues/215)), host routing and mail DNS records ([#194](https://github.com/dystrophyless/earsburning/issues/194)), structured JSON logs, CloudWatch dashboard and Telegram SLO alerts ([#195](https://github.com/dystrophyless/earsburning/issues/195)), read-only AI on-call responder ([#208](https://github.com/dystrophyless/earsburning/issues/208)), GitHub OIDC production deploys with automatic rollback ([#206](https://github.com/dystrophyless/earsburning/issues/206)), CI security gates with Trivy and Gitleaks ([#197](https://github.com/dystrophyless/earsburning/issues/197)), controlled failure drills ([#207](https://github.com/dystrophyless/earsburning/issues/207)), and seven-tier load testing suite ([#198](https://github.com/dystrophyless/earsburning/issues/198)).
- **Validation evidence** recorded on `main`: first Starter/Pro fake-door pilot and 112-founder email outreach results (`docs/product/pilot-results.md`, [#183](https://github.com/dystrophyless/earsburning/issues/183)) and one-session scheduled-prompt versus Discover feed snapshot (`docs/product/kill-the-prompt/snapshot.md`, [#151](https://github.com/dystrophyless/earsburning/issues/151)).

### Security & Fixes
- Patched critical `brotli-libs` CVE in the nginx reverse-proxy image ([#227](https://github.com/dystrophyless/earsburning/issues/227)).
- Made RDS backup retention configurable for AWS free-plan compatibility ([#236](https://github.com/dystrophyless/earsburning/issues/236)) and fixed nginx temporary volume and DEV staged-file permissions ([#185](https://github.com/dystrophyless/earsburning/issues/185), [#200](https://github.com/dystrophyless/earsburning/issues/200)).

---

## [0.3.0] - 2026-12-17 · Discover V1 Core, AWS Pilot Launch & Engineering Orchestration

### Added
- **Live two-plan Starter/Pro fake-door pilot (`suite-v2`)** deployed on `earsburning.app` with isolated invitation tracking, TLS A+ proof, runbooks, and FinOps cost model ([#36](https://github.com/dystrophyless/earsburning/issues/36), [#42](https://github.com/dystrophyless/earsburning/issues/42), [#65](https://github.com/dystrophyless/earsburning/issues/65)).
- **Discover V1 backend and feed**: scoped V1 PRD ([#58](https://github.com/dystrophyless/earsburning/issues/58), [#97](https://github.com/dystrophyless/earsburning/issues/97)), Ask HN, Stack Exchange, Lemmy, Reddit, Threads and X collection ([#67](https://github.com/dystrophyless/earsburning/issues/67), [#115](https://github.com/dystrophyless/earsburning/issues/115), [#123](https://github.com/dystrophyless/earsburning/issues/123), [#125](https://github.com/dystrophyless/earsburning/issues/125), [#155](https://github.com/dystrophyless/earsburning/issues/155)), account isolation ([#99](https://github.com/dystrophyless/earsburning/issues/99)), dated product facts ([#98](https://github.com/dystrophyless/earsburning/issues/98)), per-account product setup ([#121](https://github.com/dystrophyless/earsburning/issues/121)), Resend one-time sign-up codes ([#128](https://github.com/dystrophyless/earsburning/issues/128)), model-drafted product profile onboarding ([#143](https://github.com/dystrophyless/earsburning/issues/143)), and pass-reason capture ([#156](https://github.com/dystrophyless/earsburning/issues/156)).
- **Project documentation**: root `README.md` with quickstart and architecture ([#132](https://github.com/dystrophyless/earsburning/issues/132)), lowercase `earsburning` brand standardization ([#136](https://github.com/dystrophyless/earsburning/issues/136)), and Reddit API access/cost analysis ([#154](https://github.com/dystrophyless/earsburning/issues/154)).
- **Agentic engineering workflow**: persistent Python graph orchestrator with independent QA loop and Telegram progress/budget reporting ([#37](https://github.com/dystrophyless/earsburning/issues/37), [#40](https://github.com/dystrophyless/earsburning/issues/40), [#51](https://github.com/dystrophyless/earsburning/issues/51), [#72](https://github.com/dystrophyless/earsburning/issues/72), [#73](https://github.com/dystrophyless/earsburning/issues/73), [#74](https://github.com/dystrophyless/earsburning/issues/74), [#88](https://github.com/dystrophyless/earsburning/issues/88)), later streamlined to chat-orchestrated Markdown role threads ([#166](https://github.com/dystrophyless/earsburning/issues/166), [ADR 0002](docs/adr/0002-markdown-orchestrator.md)).

---

## [0.2.0] - 2026-12-15 to 2026-12-16 · Synthesis, CEO Review & Smoke-Test Landing

### Added
- **Product synthesis & CEO review**: consolidated research synthesis with Discover stopping rules ([#27](https://github.com/dystrophyless/earsburning/issues/27)), interactive CEO decisions D1–D13 ([#29](https://github.com/dystrophyless/earsburning/issues/29)), and full product design and engineering reviews ([#30](https://github.com/dystrophyless/earsburning/issues/30)).
- **React smoke-test landing & interactive replay**: hardened event logger, three-scene Discover walkthrough, design system/brand kit, and D14 measurement rules ([#31](https://github.com/dystrophyless/earsburning/issues/31)).

---

## [0.1.0] - 2026-12-12 to 2026-12-14 · Customer Discovery, Market Pain Mining & Kill-the-Prompt

### Added
- **Repository foundation & Issue-linked workflow policy** ([#1](https://github.com/dystrophyless/earsburning/issues/1), [#3](https://github.com/dystrophyless/earsburning/issues/3)).
- **Discovery & pricing research**: 21 founder interviews (15 core) ([#7](https://github.com/dystrophyless/earsburning/issues/7)), competitive analysis, HN 30-product frequency study, pricing strategy and independent pricing review ([#5](https://github.com/dystrophyless/earsburning/issues/5), [#9](https://github.com/dystrophyless/earsburning/issues/9)), Reddit problem-search and spending signals ([#12](https://github.com/dystrophyless/earsburning/issues/12)), and social publishing alert assessment ([#14](https://github.com/dystrophyless/earsburning/issues/14)).
- **Part 1.4 validation studies**: Kill-the-Prompt protocol, live ChatGPT runs, 30-day replay, and six-branch counterexample ([#11](https://github.com/dystrophyless/earsburning/issues/11)); 100-complaint Hootsuite market pain mining ([#17](https://github.com/dystrophyless/earsburning/issues/17)); Bazzly audit and workflow analysis ([#19](https://github.com/dystrophyless/earsburning/issues/19), [#25](https://github.com/dystrophyless/earsburning/issues/25)); 20-competitor low-rated review screen including 102 cross-vendor and 121 Sprout Social records ([#21](https://github.com/dystrophyless/earsburning/issues/21)); and public monitoring access/cost review ([#23](https://github.com/dystrophyless/earsburning/issues/23)).
