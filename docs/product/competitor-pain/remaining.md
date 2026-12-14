# How much did the Senja founder filter add?

14 December 2026 · [Issue #21](https://github.com/dystrophyless/earsburning/issues/21) · [Page and card decisions](senja.csv) · [Earlier coverage](coverage.md)

**Eleven additional cards, zero additional complaints.** The earlier reviewer reported 15 of 28 Product Hunt reviews. Rechecking the saved Edge pages brought coverage to 26 of 28. The two concrete accounts remain [p1-5 and p1-7](reviews.csv). One paid user exported their data and cancelled after unanswered follow-ups. Another described a slow widget and unreachable support. The second account gives no evidence of cancellation.

## Decision and remaining gaps

Stop this round with the [existing single-product result](expanded.md). EmbedSocial has 40 broad reports, including 13 with a consequence and two low scores. Even if all 17 unseen G2 cards qualified, the total from those sources would reach 57. The [102 complaints across vendors](README.md) answer a different question. Neither sample establishes willingness to pay for EarsBurning.

For Showcase, compare a static card against an embedded widget on load time and ease of replacement. For Discover and Monitor, [test whether saved conversations survive filter changes](coverage.md) against a spreadsheet. These are proposed tests. The additional cards provide no evidence about lead generation or response speed.

Two attempts to reconnect Browser Use to the owner's Edge timed out before any new page loaded. This audit uses previously captured pages. Two Product Hunt cards and two G2 cards for Senja remain unseen. Additional launch replies, the second StoryProof review, deeper Octolens questions and the three YouTube comment sections in the [discussion ledger](discussions.csv) remain unverified. No failed request counts as a page with zero complaints.

## Reproduce the count

Read the [default listing](https://www.producthunt.com/products/senja/reviews) and pages 2 and 3. These exposed nine founder reviews and all six other reviews. The [founder filter](https://www.producthunt.com/products/senja/reviews?filter=founder) exposed ten cards. Its first nine matched the founder cards already seen. [Page two](https://www.producthunt.com/products/senja/reviews?filter=founder&page=2) exposed ten more. Compare the opening line of each review across pages and check repeated bodies. Ignore interface labels and view counts. The ledger records the page order and card position at capture. Live rankings can change.

Use one ID per distinct visible review. A repeat carries the original ID. Exclude a card when its visible text describes no concrete problem with the product. For example, card 22 endorses Framer without describing a failure. Card 23 mentions having few reviews without attributing that to Senja. A positive rating alone would never exclude a concrete issue. No stars were inferred. A card can be truncated and a reviewer can write more than one card.

The saved G2 pages for Senja also reconcile to 20 distinct cards from 55 appearances across the default listing, four- and five-star filters and three sorts (highest, lowest, recent). Compare date, score and dislike text together. Two reviews on July 30, 2024 have the same 4.5 score and different text. The [earlier decisions](coverage.md#showcase-decisions) stand.

```python
import csv
from collections import Counter

def read(name):
    with open(name + ".csv", encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))

rows = read("senja")
assert len(rows) == len({(r["url"], r["position"]) for r in rows}) == 35
assert Counter(r["page"] for r in rows) == {"1":9, "2":3, "3":3, "4":10, "5":10}
prior = {r["id"] for r in rows if int(r["page"]) <= 3}
seen = set()
for r in rows:
    assert (r["decision"] == "repeat") == (r["id"] in seen)
    seen.add(r["id"])
assert (len(prior), len(seen - prior), 28 - len(seen)) == (15, 11, 2)
cases = {r["card"] for r in read("reviews") if r["product"] == "Senja"
         and "producthunt.com" in r["url"] and r["decision"] == "report"}
assert cases == {"p1-5", "p1-7"}
assert Counter(r["decision"] for r in rows) == {"repeat":9, "exclude":24, "p1-5":1, "p1-7":1}
print("Senja Product Hunt", len(seen), "distinct cards,", len(cases), "prior reports")
```
