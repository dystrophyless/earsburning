# earsburning · Unit Economics & Growth Loops

18 December 2026 · [Issue #41](https://github.com/dystrophyless/earsburning/issues/41) · Modeled from repository code, [pricing strategy](pricing-strategy.md), [pricing review](discovery-pricing-review.md), [pilot results](pilot-results.md), [ADR 0003](../adr/0003-openrouter-fit-check.md) and [AWS FinOps](../infra/finops.md).

**Summary.** Under the current V1 architecture (DeepSeek V4.1 Flash 1214 via OpenRouter, Reddit and social sources via Monid, OTP email via Resend, and AWS ECS Fargate + RDS PostgreSQL in `eu-central-1`), **Monid social data collection represents >90% of direct variable COGS**, while **LLM inference is <2% (~$0.07/active user/month)** thanks to fp8 routing caps and per-product fit caching. Modeled gross margins at **1K / 10K / 100K active users** range from **62.0%–76.3%** on Starter ($19), **78.9%–85.9%** on Pro ($39), **77.3%–85.1%** on Starter + X ($48), and **82.5%–88.0%** on Pro + X ($68) after a conservative 5% + $0.50 Merchant-of-Record fee. No live paying cohort, churn rate, or paid CAC has been observed yet; all volume, deduplication, and acquisition figures below are explicitly marked as **recorded repository inputs** or **`[Assumption]`**.

---

## 1. Pricing Tiers & ARPU Inputs

Current pilot and billing configurations define four primary monthly ARPU points:

| Tier | Monthly ARPU | Included Scope | Source in Repository |
| --- | ---: | --- | --- |
| **Starter** | **$19** | 1 user, 1 product; HN, Stack Exchange, Lemmy, Reddit, Threads, LinkedIn, G2 | [discover/billing.py](../../discover/billing.py), [pilot-results.md](pilot-results.md) |
| **Pro** | **$39** | Shared inbox for up to 3 people, 1 product (extra products +$15 each) | [discover/billing.py](../../discover/billing.py), [pilot-results.md](pilot-results.md) |
| **Starter + X** | **$48** | Starter ($19) + optional X monitoring add-on ($29) | [pilot-results.md](pilot-results.md) (`suite-v2` pilot offer) |
| **Pro + X** | **$68** | Pro ($39) + optional X monitoring add-on ($29) | [pilot-results.md](pilot-results.md) (`suite-v2` pilot offer) |

**Payment processing fee.** Consistent with [pricing-strategy.md](pricing-strategy.md), the model deducts a conservative Merchant-of-Record benchmark of **5% + $0.50** per monthly checkout ($1.45 on $19, $2.45 on $39, $2.90 on $48, $3.90 on $68). Production checkout is wired to **Polar** ([discover/billing.py](../../discover/billing.py), `#238`), whose published fee is 4% + $0.40 (`[Assumption — vendor list price]`), which would improve gross margin by ~1.2–1.5 percentage points across every tier.

**Observed pilot mix (intent only, not revenue).** In the initial [pilot snapshot](pilot-results.md) (`#183`, 6 priced-intent confirmations from 8 qualified visitors), 3 selected Starter ($19 × 2, $48 × 1) and 3 selected Pro ($39 × 1, $68 × 1, $69 × 1 with two extra products) — an unweighted mean displayed monthly total of **$43.67**. Because n = 6 is below the D14.4 threshold of 20 qualified visitors, this mix is recorded for context only and not used as a revenue forecast.

---

## 2. Per-Active-User Monthly Cost Components

An **active user** is defined as one paying workspace monitoring 1 product (`[Assumption]` typical profile: 3 subreddits, 5 search phrases, 2 competitors), running daily feed refreshes, verified fit checks, occasional AI reply drafts, and transactional OTP/account emails.

### 2.1 OpenRouter (LLM Inference)

**Repository sources:** [ADR 0003](../adr/0003-openrouter-fit-check.md) (`#224`), [discover/fit_openrouter.py](../../discover/fit_openrouter.py), [discover/fit_cache.py](../../discover/fit_cache.py), [discover/model.py](../../discover/model.py) (`#143`, `#218`).

- **Model & routing:** DeepSeek V4.1 Flash 1214 via OpenRouter, reasoning disabled, strict JSON Schema output, ordered allowlist `stepfun/fp8` ($0.075 / $0.30 / $0.0015 per 1M input / output / cache-read tokens), `deepinfra/fp8` ($0.098 / $0.294 / $0.00294), `morph/fp8` ($0.10 / $0.40 / $0.003).
- **Hard routing caps:** ≤ **$0.10 / 1M input** and ≤ **$0.50 / 1M output** tokens (enforced in code). Base costs below are conservatively modeled at the **routing cap** rather than the lower `stepfun/fp8` primary rate.
- **Caching:** Fit checks are cached per account, product, and input version hash (`discover/fit_cache.py`), preventing repeat LLM billing on feed refreshes.

| Workload | Monthly Volume per Active User | Token Budget `[Assumption]` | Cost at Cap ($0.10 / $0.50) | Cost at `stepfun/fp8` |
| --- | --- | --- | ---: | ---: |
| Verified fit checks (`#224`) | 200 posts (`[Assumption]`, base from [pricing review](discovery-pricing-review.md)) | 1,200 in / 350 out per post (240K in / 70K out) | $0.059 | $0.039 |
| AI reply drafts (`#218`) | 20 drafts (`[Assumption]`, base from [pricing review](discovery-pricing-review.md)) | 2,000 in / 600 out per draft (40K in / 12K out) | $0.010 | $0.007 |
| URL-first onboarding / profile refresh (`#143`, `#218`) | 1 refresh/mo amortized `[Assumption]` | 4,000 in / 1,000 out | $0.001 | $0.001 |
| **Total OpenRouter LLM** | | **284K in / 83K out** | **$0.07 / user / mo** | **$0.05 / user / mo** |

OpenRouter cost scales linearly with active users ($0.07/user/mo at 1K, 10K, and 100K). Prompt cache hits ($0.0015–$0.003/1M) are not credited in the base case.

### 2.2 Monid (External Social Data APIs)

**Repository sources:** [discover/reddit_sources.py](../../discover/reddit_sources.py) (`#187`), [discover/social.py](../../discover/social.py) and [discover/social_schedule.py](../../discover/social_schedule.py) (`#239`), [docs/infra/RUNBOOKS.md](../infra/RUNBOOKS.md).

Free sources (Hacker News Algolia, Stack Exchange, Lemmy) have **$0.00** API cost. Paid social sources run through Monid under a database-enforced daily spend cap (`MONID_DAILY_USD`, default $2/day in single-tenant pilot; scales with subscriber count in production):

| Platform & Route | Code Price / Call | Default Schedule (`discover/social_schedule.py`, `reddit_collect.py`) | Calls / Month / Target | Monthly Cost / Target | Typical Profile `[Assumption]` | Unduplicated Monthly Cost |
| --- | ---: | --- | ---: | ---: | --- | ---: |
| Reddit subreddit listing (`/reddit.subreddit_posts`) | $0.00035 | Every 15 min (96/day) | 2,880 | $1.01 | 3 subreddits | $3.03 |
| Reddit search (`/reddit/search`) | $0.00020 | Hourly (24/day) | 720 | $0.144 | 5 phrases | $0.72 |
| Threads (`/threads.search`) | $0.00350 | Every 6 h (4/day) | 120 | $0.42 | 5 phrases | $2.10 |
| LinkedIn (`/linkedin.search_posts`) | $0.00350 | Every 12 h (2/day) | 60 | $0.21 | 5 phrases | $1.05 |
| G2 reviews (`/g2.reviews`) | $0.00500 | Every 24 h (1/day) | 30 | $0.15 | 2 competitors | $0.30 |
| **Core Monid Subtotal (without X)** | | | | | | **$7.20 / product / mo** |
| X search (`/twitter/search-posts`) — optional add-on | $0.00250 | Every 3 h (8/day) | 240 | $0.60 | 5 phrases | $3.00 |
| **Core + X Monid Subtotal** | | | | | | **$10.20 / product / mo** |

**Cross-user deduplication at scale `[Assumption]`.** Because `discover/reddit_collect.py` and `discover/social_schedule.py` poll by unique subreddit and unique query queue rather than re-fetching per account, overlapping SaaS communities (e.g., `r/SaaS`, `r/entrepreneur`, `r/startups`) and common category phrases amortize across subscribers, while unique brand/competitor queries remain per-account:

| Scale | Assumed Deduplication `[Assumption]` | Core Monid / Active User | Core + X Monid / Active User |
| --- | ---: | ---: | ---: |
| **1K active users** | 25% shared targets | **$5.40** | **$7.65** |
| **10K active users** | 45% shared targets | **$3.96** | **$5.61** |
| **100K active users** | 60% shared targets | **$2.88** | **$4.08** |

*Note:* If deduplication is 0% (every user tracks completely disjoint subreddits and phrases), Monid remains **$7.20** (Core) and **$10.20** (Core + X). See Section 4 for the zero-deduplication stress case.

### 2.3 Resend (Transactional Email)

**Repository source:** [discover/mailer.py](../../discover/mailer.py) (`#128`, one-time sign-up/sign-in codes).

- `[Assumption]` 5 transactional emails per active user per month (sign-in OTPs, password changes, periodic digest/alert emails).
- `[Assumption — vendor list prices]` Resend Pro ($20/month for up to 50,000 emails) and Scale/overage (~$0.90 per 1,000 emails):
  - **1K users** (5,000 emails/mo): $20/mo Pro tier → **$0.02 / user / mo**.
  - **10K users** (50,000 emails/mo): $20/mo Pro tier (+ headroom for retries/bounces) → **$0.01 / user / mo**.
  - **100K users** (500,000 emails/mo): ~$450/mo (~$0.90/1K) → **$0.01 / user / mo** (rounded up from $0.0045).

### 2.4 AWS Cloud Infrastructure (`eu-central-1`)

**Repository sources:** [docs/infra/finops.md](../infra/finops.md) (`#42`, `#189`) and [docs/infra/README.md](../infra/README.md) (`#196`, `#215`).

The checked-in production baseline (1 pilot task + 1 app task at 0.25 vCPU / 0.5 GB = $10.36/task-month, ALB = $19.71/mo, IPv4 = $3.65/address-month, Route 53 = $1.00/mo, RDS `db.t4g.micro` + 20 GB gp3 = $14.70/mo, Secrets Manager = $0.40/secret) costs **~$71/month** before metered usage. Scaling to 1K / 10K / 100K active users is modeled below from those `eu-central-1` unit rates (`[Assumption]`):

| Scale | ECS Fargate (Web + SQS Workers) | RDS PostgreSQL + PgBouncer | ALB, Transfer, Route 53 | CloudWatch, X-Ray, SQS, ECR | Total AWS / Month | AWS / Active User |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **1K users** | $104 (3 web + 2 worker, 0.5 vCPU/1 GB) | $65 (`db.t4g.medium`, 50 GB gp3) | $45 | $66 | **$280** | **$0.28** |
| **10K users** | $660 (10 web + 6 worker, 1 vCPU/2 GB) | $420 (`db.m6g.large` Multi-AZ, 200 GB) | $180 | $240 | **$1,500** | **$0.15** |
| **100K users** | $3,600 (40 web + 30 worker, Savings Plan/Spot) | $3,400 (`db.r6g.2xlarge` Multi-AZ + 2 replicas, 1 TB) | $1,500 | $1,500 | **$10,000** | **$0.10** |

---

## 3. Unit Economics Summary at 1K, 10K and 100K Active Users

### 3.1 Per-Active-User Direct COGS (before payment fee)

| Cost Component | 1K (Core) | 10K (Core) | 100K (Core) | 1K (Core + X) | 10K (Core + X) | 100K (Core + X) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| OpenRouter (LLM) | $0.07 | $0.07 | $0.07 | $0.07 | $0.07 | $0.07 |
| Monid (Social APIs) | $5.40 | $3.96 | $2.88 | $7.65 | $5.61 | $4.08 |
| Resend (Email) | $0.02 | $0.01 | $0.01 | $0.02 | $0.01 | $0.01 |
| AWS (`eu-central-1`) | $0.28 | $0.15 | $0.10 | $0.28 | $0.15 | $0.10 |
| **Total Direct COGS** | **$5.77** | **$4.19** | **$3.06** | **$8.02** | **$5.84** | **$4.26** |

### 3.2 Gross Profit & Gross Margin by ARPU Tier

Formula: `Gross Profit = ARPU − Payment Fee (5% + $0.50) − Direct COGS`; `Gross Margin = Gross Profit / ARPU`.

| Plan & ARPU | Payment Fee | 1K Gross Profit | 1K Gross Margin | 10K Gross Profit | 10K Gross Margin | 100K Gross Profit | 100K Gross Margin |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Starter ($19)** | $1.45 | **$11.78** | **62.0%** | **$13.36** | **70.3%** | **$14.49** | **76.3%** |
| **Pro ($39)** | $2.45 | **$30.78** | **78.9%** | **$32.36** | **83.0%** | **$33.49** | **85.9%** |
| **Starter + X ($48)** | $2.90 | **$37.08** | **77.3%** | **$39.26** | **81.8%** | **$40.84** | **85.1%** |
| **Pro + X ($68)** | $3.90 | **$56.08** | **82.5%** | **$58.26** | **85.7%** | **$59.84** | **88.0%** |

*Additional products (+$15/month per [pilot-results.md](pilot-results.md)):* On a shared account, an extra product adds ~$5.47–$3.00 in Monid/LLM variable cost plus $0.75 payment fee (5% marginal), contributing **$8.78–$11.25/month (58.5%–75.0% marginal gross margin)**.

---

## 4. Stress & Sensitivity Checks

| Stress Scenario | Change vs. Base (1K Users) | Starter ($19) GM | Starter + X ($48) GM | Pro + X ($68) GM |
| --- | --- | ---: | ---: | ---: |
| **Zero Monid deduplication** | Monid = $7.20 Core / $10.20 Core+X | 52.5% ($9.98) | 71.9% ($34.53) | 78.7% ($53.53) |
| **5× LLM workload** (1,000 checks + 60 drafts) | OpenRouter = $0.35/user/mo | 60.5% ($11.50) | 76.7% ($36.80) | 82.1% ($55.80) |
| **Direct X API fallback** ([pricing-strategy.md](pricing-strategy.md)) | 600 X post reads at $0.005 + $0.002/cand = $3.40/mo | n/a | 76.4% ($36.68) | 81.9% ($55.68) |
| **Free-check allocation in Month 1** ([pricing review](discovery-pricing-review.md)) | $2.00/new payer (20 checks × $0.10 at 5% conv.) | 51.5% ($9.78) | 73.1% ($35.08) | 79.5% ($54.08) |

**Key operational lever.** Because Monid polling frequency drives >90% of COGS, adjusting Reddit subreddit polling from 15 min to 30 min or capping search phrases per Starter plan immediately cuts variable COGS by 30–40% without degrading LLM quality. Conversely, `MONID_DAILY_USD` in `discover/reddit_sources.py` acts as a hard circuit breaker against runaway API spend.

---

## 5. CAC Payback Analysis (`[Assumption]`)

No paid acquisition campaign or 35-day renewal cohort has been executed yet. The table below maps **months to recover CAC** (`CAC / Monthly Gross Profit`) at the **1K-user** cost structure under two illustrative acquisition channels:

| Acquisition Channel & Assumed CAC `[Assumption]` | Starter ($19, $11.78 GP) | Pro ($39, $30.78 GP) | Starter + X ($48, $37.08 GP) | Pro + X ($68, $56.08 GP) |
| --- | ---: | ---: | ---: | ---: |
| **Founder-led / organic / targeted outreach ($35 CAC)** | **3.0 mo** | **1.1 mo** | **0.9 mo** | **0.6 mo** |
| **Content / SEO + free diagnostic ($60 CAC)** | **5.1 mo** | **1.9 mo** | **1.6 mo** | **1.1 mo** |
| **Paid search / social ads ($150 CAC)** | **12.7 mo** | **4.9 mo** | **4.0 mo** | **2.7 mo** |

**Implication.** At $19 Starter ARPU, paid ads ($150+ CAC) exceed a 12-month payback window and are uneconomic under typical SMB monthly churn. Paid acquisition is only viable on **Pro ($39)**, **Starter + X ($48)**, **Pro + X ($68)**, or annual prepayment, while Starter ($19) should rely on low-CAC organic, founder-led, and product-led loops.

---

## 6. Built-In Growth Loops & Measurement

earsburning has two V1-native growth loops and one deferred Showcase loop (consistent with [pricing-strategy.md](pricing-strategy.md) and [PRD](../specs/PRD.md)):

### Loop 1 · URL-First Diagnostic → Public Reply → Peer Founder Discovery (Primary V1 Loop)
1. **Trigger:** A founder pastes their product URL into the URL-first onboarding flow (`#143`, `#218`) and receives a bounded live feed with verified fit percentages (`#224`).
2. **Action:** The founder replies manually to a high-match public buyer thread (Reddit, HN, X, Threads, LinkedIn) using their own account and disclosing affiliation.
3. **Propagation:** Other SaaS founders browsing the same tool-choice threads or founder communities see timely, constraint-accurate replies (and, when a founder shares their workflow in indie/SaaS communities, a link back to the URL-first check).
4. **Measurement:**
   - `diagnostic_started` → `profile_confirmed` → `first_reply_marked` (activation within 7 days).
   - `referred_diagnostic_started` tagged by UTM / referral source (excluding team/QA traffic).
   - **Loop health metric:** `K_organic = (referred qualified diagnostics per active user per month) × (diagnostic-to-paid conversion rate)`. Target before scaling paid spend: ≥ 15% of new qualified diagnostics originating from organic/referred founders.

### Loop 2 · Shared Team Inbox Expansion (Pro Seat & Multi-Product Loop)
1. **Trigger:** A solo Starter ($19) founder marks threads as `watch` / `reply` and needs a co-founder or marketer to triage the same feed or track a second product.
2. **Action:** Upgrades from Starter ($19) to Pro ($39, up to 3 seats) or adds an extra product (+$15/mo) or X coverage (+$29/mo) via `/billing/plans` (`#238`).
3. **Measurement:**
   - Net Dollar Retention (NDR) at Day 35 and Day 90.
   - Expansion rate: `% of Starter accounts upgrading to Pro, +X, or +Extra Product within 60 days`.

### Loop 3 · Permissioned Showcase Attribution (Deferred Post-V1)
- As specified in [pricing-strategy.md](pricing-strategy.md), an optional, off-by-default `"Verified by earsburning"` credit on permissioned customer quote cards can refer site visitors back to the free check.
- **Measurement:** `referred_teams_reaching_timely_reply / total_published_cards` (keeping publishers who leave attribution off in the denominator, assuming 0 referral revenue until observed).

---

## 7. Open Risks & Validation Next Steps

1. **Unmeasured live conversion & churn:** Real CAC, diagnostic-to-paid conversion, and 35-day renewal must be measured after production billing (`#238`) leaves Polar sandbox mode.
2. **Monid pricing & availability:** Monid is a third-party data marketplace; commercial terms, rate changes, and source uptime must be reconciled against actual monthly invoices once `reddit_enabled` (`#230`) and `social_sources` (`#239`) run in production.
3. **Deduplication telemetry:** Instrument the ratio of `(total active user targets) / (unique Monid calls executed)` in production logs to replace the 25%/45%/60% deduplication assumptions with measured values.
