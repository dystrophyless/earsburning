# Sprout Social passes 100 review records. What does that tell us?

15 December 2026 · [Issue #21](https://github.com/dystrophyless/earsburning/issues/21) · [Review decisions](sprout.csv) · [Page order and IDs](sprout-views.csv) · [Earlier Trustpilot ledger](screen.csv)

**121 distinct review records with a concrete complaint and a displayed score from 1 through 3. Seven explicitly concern public listening.** This reaches the numerical target for one adjacent competitor. [Sprout sells listening as an add-on](competitors.md). Bazzly remains the chosen Track A comparator. Counting Sprout toward Part 1.4 depends on acceptance of that choice and the eligibility criterion. Revenue alone does not establish a user count. This study provides no payment commitments to earsburning.

| Source | Positions | Distinct cards | In rating range and retained | Explicit listening |
|---|---:|---:|---:|---:|
| Trustpilot, five pages | 89 | 89 | 55 | 1 |
| G2, 18 views | 180 | 109 | 65 | 6 |
| Capterra, first page | 25 | 25 | 1 | 0 |
| Total | 294 | 223 | 121 | 7 |

**Sensitivity to invitations.** G2 labels 47 retained cards as seller invitations, eight as G2 invitations and two as G2 invitations on the seller's behalf. Removing all 57 leaves 64 records and just the Trustpilot listening complaint. Invitation status elsewhere is unknown. Eight retained G2 cards carry organic labels. Invitations can affect who responds. They do not on their own invalidate a user's account.

## What failed

| Main issue | Trustpilot | G2 and Capterra | Together |
|---|---:|---:|---:|
| Publishing (P) | 4 | 23 | 27 |
| Contract terms (T) | 25 | 0 | 25 |
| Usability (U) | 4 | 16 | 20 |
| Support (S) | 7 | 6 | 13 |
| Cost or packaging (C) | 4 | 8 | 12 |
| Reporting (R) | 0 | 11 | 11 |
| Billing (B) | 10 | 0 | 10 |
| Listening (L) | 1 | 2 | 3 |

The contrast between Trustpilot terms and G2 publishing issues is large. Different review prompts, invitation mixes, dates and filters prevent estimating market frequencies. One main code per review keeps the totals additive. An independent M flag also catches monitoring problems under support, reporting or usability.

- **Coverage and time.** [G2 V5](https://www.g2.com/products/sprout-social/reviews?filters%5Bnps_score%5D%5B%5D=3#reviews), ID 13917052, describes manually searching across platforms to check client mentions. [G2 V16](https://www.g2.com/products/sprout-social/reviews?filters%5Bindustry%5D%5B%5D=313&order=lowest_rated#reviews), ID 11429186, describes an X item still missing after an hour and a mismatch between potential and observed impressions on X and Reddit. Neither is a measured recall or latency benchmark.
- **Access and setup.** IDs 5128688 and 4016719 concern additional listening or share-of-voice charges. ID 7636026 raises navigation across packages and lack of support. ID 13916956 describes incomplete use after testing without isolating a cause. The [2023 Trustpilot reviewer](https://www.trustpilot.com/reviews/649ac648ee65445cfb9919dc) reports listening restrictions and added cost.
- **Scope.** No retained account explicitly describes finding a prospective customer looking for a similar product or publishing a testimonial. Capterra C4 describes manual setup and a separate review inbox. A slow support inbox and a failed scheduled post also fall outside these three jobs.

For Monitor, test whether a founder can distinguish an unchecked source from a checked source with no matches. Compare against manual search using known mentions, a query change and a delayed result. Record time to detection and manual rechecks. This is a proposed test. These accounts give no reason to build an outbound publishing suite or set a price.

## How to inspect the evidence

This is a separate follow-up to the [frozen cross-vendor study](protocol.md). Reuse all Sprout Trustpilot rows once, excluding X and sales contacts A. The original 39 are already included. Never add the 102-review total to this one. Browser Use read public pages in the owner's Edge. The G2 batch finished all queued filters, including those past the threshold.

1. For [G2](https://www.g2.com/products/sprout-social/reviews?order=lowest_rated#reviews), open the views in ledger order. Match the numeric suffix of the article ID `sprout-social-review-<id>`. Positions can move. Record the first displayed date (US format, sometimes an update), score and source label. The filters overlap. Read the visible dislike section, capped at 1,100 characters including the question suffix. Other sections and hidden text can change the interpretation. Of 109 distinct cards, 25 fell below one, six exceeded three and 78 were in range. Exclude 13 in-range cards for the reasons recorded, including sales pressure and nonspecific criticism. A filter labelled one also returned zero and half-star cards.
2. For [Capterra](https://www.capterra.com/p/121447/Sprout-Social/reviews/), skip top highlights and vendor responses. C1–C25 are positions at capture, with ISO dates. Fourteen locked AI summaries were all above three. Eleven entries displayed review text. Locate C4 by November 25, 2026, 2.5 stars and the inbox and iOS setup title. Its content and date did not match the captured G2 complaints.
3. Compare the reported problem, date and context across sources. Trustpilot only has years and short notes here. No clear repeated incident was identifiable across the ledgers. Cross-posts and shared authors cannot be ruled out. The count measures records. The number of people remains unknown. Classifications are one assessor's reading of historical reports. No product behavior was independently verified.

## Recount from this directory

```python
import csv
from collections import Counter

def read(name):
    with open(name + ".csv", encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))

tp = [r for r in read("screen") if r["domain"] == "sproutsocial.com"]
assert len(tp) == len({r["source"] for r in tp}) == 89
old = [r for r in tp if r["primary"] not in {"X","A"}]
rows, views = read("sprout"), read("sprout-views")
assert len(views) == len({r["url"] for r in views}) == 19
g = [r for r in rows if r["platform"] == "G2"]
c = [r for r in rows if r["platform"] == "Capterra"]
for cards, batch, n, size in [(g,views[:-1],180,109),(c,views[-1:],25,25)]:
    ids = [k for v in batch for k in v["cards_in_order"].split()]
    assert len(ids) == n and len(set(ids)) == len(cards) == size
    assert set(ids) == {r["id"] for r in cards}
assert all(r["note"] and r["date"] and None not in r for r in rows)
assert sum(1 <= float(r["stars"]) <= 3 for r in g) == 78
new = [r for r in rows if r["primary"] != "X"]
assert Counter(r["platform"] for r in new) == {"G2":65,"Capterra":1}
all_cases = old + new
assert all(1 <= float(r["stars"]) <= 3 for r in all_cases)
assert len(old) == 55 and len(all_cases) == 121
assert Counter(r["primary"] for r in all_cases) == dict(P=27,T=25,U=20,S=13,C=12,R=11,B=10,L=3)
without = [r for r in all_cases if "invite" not in r["source"].lower()]
assert len(without) == 64
assert [sum(r["job"] == "M" for r in a) for a in (old,new,without)] == [1,6,1]
print("Sprout Social", len(all_cases), "without known invitations", len(without))
```
