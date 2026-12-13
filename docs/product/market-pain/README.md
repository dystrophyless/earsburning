# What did 100 dissatisfied Hootsuite reviewers want fixed?

14 December 2026 · [Issue #17](https://github.com/dystrophyless/earsburning/issues/17) · [Protocol fixed before counting](https://github.com/dystrophyless/earsburning/commit/cec11950ab396b5018cb90ac20075ed493421481) · [All decisions and sources](screen.csv)

**Keep the paid bundle on hold.** In this sample, 66 of 100 complaints concerned payment or cancellation. None described missing a prospective buyer's request, failing to notice a brand conversation or struggling to publish an approved testimonial. The clearest lesson for EarsBurning concerns how a future subscription would work. The sample supplies no direct reason to build it.

## Recurring problems

Each row counts one primary complaint per retained review. Reports describe reviewer experiences. We could not verify transactions, current product behavior or individual identities.

| Code | Primary problem | Reviews | Example to inspect by screen slot |
|---|---|---:|---|
| B | Billing or cancellation | 66 | [2](https://www.trustpilot.com/reviews/6afae724dd58a0830ebbde32) lost access before renewal and could not reach cancellation settings. |
| S | Support | 10 | [15](https://www.trustpilot.com/reviews/6997530f58a14394b9277d33) needed a receipt and described leaving after delays. |
| P | Publishing and network features | 8 | [97](https://www.trustpilot.com/reviews/6622746bb3be80cc9f30772e) could not rely on scheduled delivery. |
| C | Price or plan access | 8 | [115](https://www.trustpilot.com/reviews/656f6659253d62953b9bc054) planned to return to native tools after a price rise. |
| U | Usability and account access | 6 | [4](https://www.trustpilot.com/reviews/6a94e207696e339a801343a8) reported losing linked profiles. |
| O | Other | 2 | Slots 62 and 134 concern training accessibility and certification. |

No primary complaint concerned reporting or listening. A separate check for direct evidence across all retained accounts found **Discover 0/100, Monitor 0/100, Showcase 0/100**. A reviewer objecting to a monitoring contract (38) did not describe missing a mention. An alert about trial expiry (140) concerns billing. Story publishing (102) concerns a social format. None establishes a problem with our three jobs.

### What went wrong around payment?

The second pass divided B into mutually exclusive groups. Use the reported event closest to the complaint. For example, a debit after cancelling a trial goes under trial, a failed refund after an unrelated technical fault under refund.

| Detail | Count | Example slots |
|---|---:|---|
| trial · conversion, cancellation or deadline | 17 | 8, 39, 73, 128 |
| renew · renewal, automatic payment or changed rate | 15 | 2, 61, 96, 138 |
| exit · closing, downgrading or a charge after leaving | 12 | 6, 83, 110, 141 |
| other_payment · payment errors, disputed charges and other invoices | 10 | 3, 49, 71, 94 |
| refund · refund dispute or delay | 7 | 53, 58, 92, 93 |
| double · overlapping or repeated debits | 5 | 1, 5, 43, 114, 144 |

These counts include attempted charges and resolved complaints. [61](https://www.trustpilot.com/reviews/67f52e3aef1b0452d4fccc7b) reported recovering money through a dispute and [93](https://www.trustpilot.com/reviews/6643cf9c3c08e04fce6d0dae) updated the review after resolution. They cannot be counted as outstanding losses.

**Sensitivity.** Restricting the sample to one-star reviews leaves 59/85 in B. Moving every other_payment and refund case out of B leaves 49/100. Billing still ranks first even if all 17 move to support (27/100), but the majority claim depends on grouping. Prioritizing monetary outcomes can hide secondary support problems. One AI assessor coded the sample and revisited ambiguous entries. There was no independent second rating.

## Implications for the product

- **Discover.** The [interviews](../cusdev-synthesis.md) documented noise and missing integrations. This study adds no corroborating buyer-search experience. Compare fresh requests with the founder's existing search and count which ones they would answer before funding new ranking work.
- **Monitor.** Publishing failures illustrate why a user might want to know whether a background job ran. Showing the last successful scan and coverage gaps is a hypothesis to test. Scheduled outbound posts and inbound mention alerts have different failure modes.
- **Showcase.** No evidence here supports expanding widgets. Keep destination approval and withdrawal in the [existing scope](../discovery-pricing-review.md).
- **Pricing.** If testing the [proposed offer](../pricing-strategy.md), show the exact next payment and date, require an explicit subscription choice after the free check, and test cancellation confirmation and account recovery. Check whether founders can find these controls. The complaints give no estimate of demand at $19.

## Evidence boundary and reproduction

[Hootsuite](https://www.hootsuite.com/suite) reports over 25 million lifetime users and supports [social search](https://www.hootsuite.com/platform/social-media-search). It qualifies by scale as a separate comparator. The number of active listening users is unknown. [Bazzly](../competitive-analysis.md) remains the selected TrustMRR reference. This is a single-competitor 100-complaint study for Hootsuite only. If Part 1.4 requires the exact Track A reference, that requirement remains open. No course acceptance, payment or outreach is claimed.

The [protocol](protocol.md) followed the default review lists on Trustpilot pages [1](https://www.trustpilot.com/review/hootsuite.com), [2](https://www.trustpilot.com/review/hootsuite.com?page=2), [3](https://www.trustpilot.com/review/hootsuite.com?page=3), [4](https://www.trustpilot.com/review/hootsuite.com?page=4), [5](https://www.trustpilot.com/review/hootsuite.com?page=5), [6](https://www.trustpilot.com/review/hootsuite.com?page=6), [7](https://www.trustpilot.com/review/hootsuite.com?page=7) and [8](https://www.trustpilot.com/review/hootsuite.com?page=8). The reader fetched extra pages for availability. Scoring stopped at page 8 position 7. The lists span 2023–2026 and were indexed at different times, from about a day to two months before collection. Gaps and shifting page boundaries are possible. The sample does not establish how often customers experience these problems.

Read the review text and stars from the listings. The source column stores each title link target. Individual detail pages were inaccessible to the reader. Use the page and position as a fallback, allowing for later edits and movement. No raw review archive is included. The recount below checks the saved assessment. A fresh retrieval may differ.

Of 147 slots, 47 were excluded (X) — 18 higher ratings, 14 political responses without a specific service problem, nine insufficiently specific complaints, two repeated IDs (101 and 121), two non-English reviews, one unclear commission dispute and one unrelated investment story. Duplicate takes precedence over rating. The two ID repeats also matched on body text. Of 100 retained, 85 gave one star, eight gave two and seven gave three.

Run with Python 3 from this directory.

```python
from collections import Counter
from csv import DictReader
with open("screen.csv",encoding="utf8") as f:
    rows=list(DictReader(f))
seen=set()
kept=[]
for i,r in enumerate(rows):
    assert (int(r['slot']),int(r['page']),int(r['position']))==(i+1,i//20+1,i%20+1)
    assert (r["source"] in seen)==(r["summary_or_exclusion"]=="duplicate")
    seen.add(r["source"])
    if r["primary"]=="X": continue
    assert int(r["stars"]) in (1,2,3) and r["summary_or_exclusion"]
    assert bool(r["detail"])==(r["primary"]=="B")
    kept.append(r)
assert len(kept)==len({r["source"] for r in kept})==100
for field in ("stars","primary","detail","page"):
    print(field,Counter(r[field] for r in kept))
print(Counter(r["summary_or_exclusion"] for r in rows if r["primary"]=="X"))
print(Counter(r["primary"] for r in kept if r["stars"]=="1"))
```
