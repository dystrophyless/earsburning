# Part 1.4 · Consolidated Validation Evidence (All Four Methods)

18 December 2026 · [Issue #251](https://github.com/dystrophyless/earsburning/issues/251) · Consolidates [#11](https://github.com/dystrophyless/earsburning/issues/11), [#17](https://github.com/dystrophyless/earsburning/issues/17), [#19](https://github.com/dystrophyless/earsburning/issues/19), [#21](https://github.com/dystrophyless/earsburning/issues/21), [#36](https://github.com/dystrophyless/earsburning/issues/36), [#151](https://github.com/dystrophyless/earsburning/issues/151) (PR #153 merged) and [#183](https://github.com/dystrophyless/earsburning/issues/183) (PR #184 merged).

**Overview.** This document indexes all four Part 1.4 validation methods completed for **earsburning** in one place, separating verified repository evidence from live slots still awaiting owner measurement. Every count below comes directly from merged repository artifacts; no figures are extrapolated or estimated.

---

## Summary Register

| # | Method | Status | Key Observed Result | Primary Source(s) | Pending / Limits |
| --- | --- | --- | --- | --- | --- |
| 1 | **Kill-the-Prompt** | **Documented** (`#11`, `#151` / PR #153 merged) | Static shortlist reproducible by a prompt; recurring state (reopened threads, failed-source visibility, persistent `watch` decisions) requires stateful tracking. Live Discover run returned 20 cards, kept `watch` across restart/refresh (10/10 tests), and surfaced failed Reddit access as `unavailable`/`stale`. | [kill-the-prompt/part-1-4.md](kill-the-prompt/part-1-4.md), [snapshot.md](kill-the-prompt/snapshot.md), [replay.md](kill-the-prompt/replay.md) | Scheduled-prompt side counts in `snapshot.md` `[Pending owner input]`; single-session snapshot only. |
| 2 | **100+ Market Pain Mining** | **Documented** (`#17`, `#19`, `#21`, `#25`) | **100** distinct 1–3 star Hootsuite reviews (66 billing/cancellation, 0/100 direct Discover/Monitor/Showcase); **102** cross-vendor reviews across 11 vendors (**11** direct monitoring accounts across 5 vendors); **121** Sprout Social records (64 non-invited; 7 listening); **14** EmbedSocial use problems. | [market-pain/README.md](market-pain/README.md), [competitor-pain/README.md](competitor-pain/README.md), [sprout.md](competitor-pain/sprout.md), [bazzly/README.md](bazzly/README.md) | Bazzly (Track A reference) had only 1/13 qualifying rated reviews; single-competitor threshold met via Hootsuite/Sprout Social. |
| 3 | **Fake-Door Landing (`suite-v2`)** | **Live & Recorded** (`#36`, `#183` / PR #184 merged) | **8** qualified visitors → **8** saw pricing → **6** clicked & chose a plan → **6** confirmed a displayed monthly total ($0 due: Starter $19 × 2, Starter+X $48 × 1, Pro $39 × 1, Pro+X $68 × 1, Pro+2 products $69 × 1). All 6 confirmations came from 20 hand-distributed links. | [pilot-results.md](pilot-results.md), [landing-plan.md](landing-plan.md), [docs/infra/pilot.md](../infra/pilot.md) | Below D14.4 threshold (n < 20 qualified visitors; no verdict). Fresh `pilot/ops.py report` after 17 Dec 18:41 UTC+5 & link cohort register `[Pending owner input]`. |
| 4 | **100+ Cold Emails** | **Executed & Recorded** (`#183` / PR #184 merged) | **112** personal emails sent to founders found in public tool-choice threads (17 Dec 2026, 15:51–18:13 UTC+5) → **2** qualified visits (1.8%), **0** plan clicks, **0** confirmations as of 18:41 UTC+5 (0.5–2.8 h post-send). | [pilot-results.md](pilot-results.md) | Manual email reply count (positive / neutral / negative / bounce) and post-17-Dec visits over the 14-day window `[Pending owner input]`. |

---

## Method 1 · Kill-the-Prompt

**Artifacts:** [Part 1.4 analysis](kill-the-prompt/part-1-4.md), [protocol](kill-the-prompt/protocol.md), [44-decision recount](kill-the-prompt/README.md), [signed-out ChatGPT runs](kill-the-prompt/chatgpt.md), [30-day repeat replay](kill-the-prompt/repeat.md), [six-branch counterexample](kill-the-prompt/replay.md), [ranking vs. drafting replay](kill-the-prompt/queue.md), [scheduled-prompt snapshot](kill-the-prompt/snapshot.md) (`#151`, PR `#153` merged).

- **One-off prompt reproduction (`chatgpt.md`, `repeat.md`):** Five signed-out ChatGPT runs and two follow-ups on two real products took 21–38 seconds of displayed processing. Of 15 captured links, 14 pages were readable; neither full-URL run resurfaced the three previously shortlisted product–post pairs in the overlapping window.
- **Filtering & deduplication (`README.md`, `repeat.md`):** 44 historical decisions agreed in 40/44 cases with the earlier screen (saving 1/13 cards for Post Bridge and 0/15 for Repurpose.io). In the 30-day replay, 128 appearances collapsed to 22 unique requests (106 repeats suppressed)—behavior achievable by any stateful ledger.
- **Stateful counterexample (`replay.md`):** Six-branch replay proves that resolving a changed buyer constraint, a reopened mention, or a withdrawn permission depends on observations arriving after the initial prompt.
- **Live Discover feed snapshot (`snapshot.md`, `#151` / PR `#153`):** Running `python -m discover scheduler <5 phrases> --once` at `main` `4ac6048` returned 20 API-verified cards (14 HN, 3 Stack Exchange, 3 Lemmy; newest 31 days old; 0 under 24 h), preserved a `watch` decision across a server restart and refresh (`discover/test_decisions*.py` passed 10/10), and reported anonymous Reddit refusal honestly as `unavailable` (fresh DB) or `stale` with last success timestamp (existing DB) rather than "no new posts".
- **Fit check status update:** At the time of `snapshot.md`, V1-4 fit checking (`#101`) was specification-only. Verified requirement fit checking (`#224`, PR `#225`) with DeepSeek V4.1 Flash 1214 via OpenRouter has since merged to `main` (behind `fit_check`, `#226`).
- **Pending slot:** Scheduled-prompt side counts for the recorded prompt in [snapshot.md](kill-the-prompt/snapshot.md) `[Pending owner input]`.

---

## Method 2 · 100+ Market Pain Mining

**Artifacts:** [Hootsuite 100-review study](market-pain/README.md) ([screen.csv](market-pain/screen.csv)), [20-competitor cross-vendor study](competitor-pain/README.md) ([screen.csv](competitor-pain/screen.csv)), [Sprout Social 121-record follow-up](competitor-pain/sprout.md), [direct competitor synthesis](competitor-pain/synthesis.md), [expanded 13-alternative screen](competitor-pain/expanded.md), [Bazzly audit](bazzly/README.md) and [Bazzly workflow](bazzly-workflow/README.md).

- **Hootsuite single-competitor study (`#17`):** 100 distinct 1–3 star Trustpilot reviews retained out of 147 screened slots (85 one-star, 8 two-star, 7 three-star; 47 excluded). Primary complaints: **66 billing/cancellation**, 10 support, 8 publishing, 8 price/plan access, 6 usability/account access, 2 other. Direct evidence of our three jobs: **Discover 0/100, Monitor 0/100, Showcase 0/100**. Product implication: transparent billing, explicit next-payment dates, and frictionless cancellation are mandatory trust controls.
- **Cross-vendor monitoring screen (`#21`):** **102** distinct 1–3 star reviews across 11 vendors in 190 positions (110 complaints across 219 positions excluding sales contacts). **11 accounts across 5 vendors** directly describe monitoring/listening failures:
  - Ambiguous or noisy keyword matches (4 vendors: Mention, Meltwater, Awario, Talkwalker).
  - Missed or deteriorating source coverage (4 vendors: Mention, Awario, Meltwater, Talkwalker).
  - Opaque limits or difficult setup (2 vendors: Meltwater, Sprout Social).
  - Sentiment scoring errors (1 vendor: Meltwater).
- **Sprout Social & EmbedSocial follow-ups (`#21`):** Sprout Social yielded **121** low-rated records across three sources (64 after removing known invitations; 7 listening complaints). EmbedSocial's expanded screen found **14** use problems (7 with concrete consequences). Direct competitor synthesis (`synthesis.md`) recorded **84** observations across 6 of 17 targets (63 after removing flagged sources).
- **Track A reference (`#19`, `#25`):** Bazzly had 1/13 qualifying rated reviews; its workflow audit separates TrustMRR subscription revenue ($49,139 MRR / 246 active subscriptions on 12 Dec 2026) from its $199 publication bundle and 35.7% Google-attributed comment destinations.

---

## Method 3 · Fake-Door Landing (`suite-v2` on `earsburning.app`)

**Artifacts:** [Pilot results](pilot-results.md) (`#183`, PR `#184` merged), [landing plan & D14 rules](landing-plan.md) (`#31`), [pilot operations](../infra/pilot.md) (`#36`).

- **Offer tested:** Starter $19/month or Pro $39/month, optional X add-on +$29/month ($48 / $68), extra products +$15/month each, with **$0 due** (explicit priced-intent confirmation, no card or charge).
- **Measurement window:** Opened 17 Dec 2026 09:48 UTC+5, closes 31 Dec 2026 09:48 UTC+5 (capped at 100 qualified visitors). Last recorded snapshot from `python pilot/ops.py report`: **17 Dec 2026 18:41 UTC+5**.
- **Aggregate funnel (all 132 invitations — 20 hand-distributed + 112 emails):**
  - Qualified visitors: **8** (6 hand-distributed, 2 email)
  - Saw pricing: **8** (6 hand-distributed, 2 email)
  - Clicked a plan: **6** (6 hand-distributed, 0 email)
  - Chose a plan: **6** (6 hand-distributed, 0 email)
  - Changed options: **3** (3 hand-distributed, 0 email)
  - Confirmed a displayed monthly total: **6** (6 hand-distributed, 0 email)
- **First confirmation by configuration:** Starter $19 (2), Starter + X $48 (1), Pro $39 (1), Pro + X $68 (1), Pro + two extra products $69 (1).
- **Strict evidence limits:**
  1. **No conversion verdict:** n = 8 qualified visitors is below the D14.4 minimum of 20 qualified visitors.
  2. **Intent ≠ payment:** Confirmations show priced intent at $0 due, not orders, signups, or revenue.
  3. **Cohort register required:** Recipients of the 20 hand-distributed links are not yet classified in a cohort register; any non-founder visits would overstate the 6/8 rate.
- **Pending slot:** Fresh `python pilot/ops.py report` aggregate counts after 17 Dec 18:41 UTC+5 and founder-only cohort breakdown `[Pending owner input]`.

---

## Method 4 · 100+ Cold Emails (112 Founder Outreach Emails)

**Artifact:** [Pilot results](pilot-results.md) (`#183`, PR `#184` merged).

- **Execution:** **112 personal emails** sent on 17 Dec 2026 (15:51–18:13 UTC+5) to founders identified in public tool-choice threads, each with an isolated tracking link to `earsburning.app` (`suite-v2`).
- **Observed early funnel (as of 17 Dec 2026 18:41 UTC+5, 0.5–2.8 hours after sending):**
  - Emails sent: **112**
  - Qualified landing visits: **2** (1.8%)
  - Saw pricing: **2**
  - Clicked a plan: **0**
  - Confirmed a displayed monthly total: **0**
- **Pending slots `[Pending owner input]`:**
  - Manual inbox reply count (total replies, positive/interested, objections, unsubscribes, bounces) — tracked by hand outside page telemetry.
  - Updated email-channel visits, plan clicks, and confirmations from `python pilot/ops.py report` after the initial 2.8-hour snapshot.

---

## Supporting Discovery Context

- **Customer discovery interviews (`#7`, [cusdev-synthesis.md](cusdev-synthesis.md)):** 21 founder interviews (15 core) documented irrelevant alerts, missing integrations, and attribution difficulty. All 15 core respondents reported $0 current dedicated search spend (1 had previously paid and cancelled).
- **Problem-search spending signals (`#12`, [problem-search/README.md](problem-search/README.md)):** 15 public Reddit spending signals documented around buyers' own software selection tasks.
