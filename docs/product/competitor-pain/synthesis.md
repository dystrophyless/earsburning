# What did the replies change?

15 December 2026 · [Issue #21](https://github.com/dystrophyless/earsburning/issues/21) · [Earlier screen](coverage.md)

**Support eventually replied to the Octolens buyer.** In the [Tier 3 discussion](https://appsumo.com/products/octolens/questions/how-come-new-platforms-not-available-for-1510593/), the original poster followed up twice. They still could not access newer sources and later reported an offer to move to a regular account. This is the buyer's account of the reply. We cannot verify a working upgrade, a fix to invitations or a purchase. The third comment expresses disappointment without describing a separate failed attempt. Keep one case.

In the [roadmap discussion](https://appsumo.com/products/octolens/questions/updates-please-1301706/), the original buyer questioned development again after the founder supplied a link. A second commenter also reported the roadmap missing. Keep that corroboration attached to the same incident. Their own product use is unclear. [Question page two](https://appsumo.com/products/octolens/questions/?page=2) displayed 21–40 of 138 but exposed the same five questions. Both threads retain their original counts.

## Showcase and Discover

The [last two Senja founder cards](https://www.producthunt.com/products/senja/reviews?filter=founder&page=3) praise social proof and testimonial management. The [ledger](senja.csv) now covers 22 founder reviews and six others. The same two complaints remain. [StoryProof](https://www.producthunt.com/products/storyproof/reviews?filter=other) displayed one positive review and [page two](https://www.producthunt.com/products/storyproof/reviews?page=2) displayed none despite the total of two. Leave the other card unknown.

A [self-described paying Senja user](https://www.producthunt.com/products/senja/launches/social-proof-everywhere?page=2#comments) found it easier to reuse testimonials and was considering using them in social replies. This links Showcase to Discover but establishes neither actual replies nor sales. A similar endorsement appears in both the wheel launch and Senja card 12. Do not count endorsements as independent conversions.

The [launch ledger](launch-pages.csv) records page two for every earlier Product Hunt launch with more than ten visible entries. Count visible Report/Share pairs followed by an age in the comments area. Read each body including maker replies. These are appearances, with possible overlap across pages. No additional concrete use complaint qualified. Later pages and collapsed replies remain outside this check. Retrying all three [YouTube links](discussions.csv) in the same Edge session returned no readable comment bodies. Their actual comment counts remain unknown.

## Combined direct competitor screen

| Product | Broad observations | Confirmed ratings from 1 to 3 |
|---|---:|---:|
| EmbedSocial | 40 | 2 |
| Octolens | 17 | 4 |
| F5Bot | 11 | 0 |
| Testimonial.to | 9 | 3 |
| Senja | 6 | 0 |
| Syften | 1 | 0 |
| Total | 84 | 9 |

These are product observations across the [four](direct.md) and [thirteen](expanded.md) targets, including minor limits and unrated experiences. Eleven targets contributed no qualifying observation in these passes. One promotional source discusses both F5Bot and Syften. Dropping the nine observations flagged in the original four-product sensitivity check and Octolens case 322253 leaves 74. This only tests those exclusions. Invited reviews elsewhere remain. Neither total measures distinct customers, prevalence or willingness to pay.

Keep the contextual ReddFox reply, Bazzly, Hootsuite and the 102-review sample separate. No direct product meets the single-competitor threshold. For a product test, preserve saved conversations across filter changes and measure how often people actually reuse a relevant testimonial in a reply. No such test was run here.

## Recount from this directory

```python
import csv
from collections import Counter

def read(name):
    with open(name + ".csv", encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))

pages = read("launch-pages")
assert {p["url"] for p in pages} == {r["url"] + "?page=2#comments"
    for r in read("discussions") if r["platform"] == "Product Hunt" and int(r["visible"]) > 10}
assert sum(int(p["visible"]) for p in pages) == 66
direct = [r for r in read("direct") if r["decision"] == "report"]
reports = direct + [r for name in ("reviews","social","followup")
                    for r in read(name) if r["decision"] == "report"]
broad = Counter(r["product"] for r in reports)
low = Counter(r["product"] for r in reports if r.get("stars") and 1 <= float(r["stars"]) <= 3)
# gdate-7 in expanded.md and additional G2 decisions
broad["EmbedSocial"] += 1 + sum(r["decision"] in ("consequence","limitation") for r in read("g2-extra"))
for name in ("octolens", "discussions"):
    broad["Octolens"] += sum(r["decision"] == "report" and
        r.get("subject","Octolens") == "Octolens" for r in read(name))
# Three additional G2 cards in coverage.md, only the refund case rated 1–3
broad["Testimonial.to"] += 3
low["Testimonial.to"] += 1
assert low == {"EmbedSocial":2,"Octolens":4,"Testimonial.to":3}
assert broad == {"EmbedSocial":40,"Octolens":17,"F5Bot":11,"Testimonial.to":9,"Senja":6,"Syften":1}
drop = sum(r["context"] not in ("unknown","organic") for r in direct)
assert sum(broad.values()) - drop - 1 == 74
print(broad, low)
```
