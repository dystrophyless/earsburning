# What did the replies change?

Update after this screen · [Sprout Social across three sources](sprout.md) reaches 121 low-rated records. The Trustpilot-only figures below describe the earlier sample.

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

## Audit across all targets

**63 observations remain, including six low ratings.** Starting from the partial sensitivity check of 74, remove eleven more reviews marked as G2 invitations across all files. Three concern Senja, seven Testimonial.to and one EmbedSocial. The six remaining low ratings are four Octolens and two EmbedSocial cards. Unknown sourcing stays in the sample. This checks recorded flags only. It cannot establish independent authorship. The 63 here have no connection to the 63 Trustpilot reviews left after removing Sprout Social from the original sample.

The two July 30 cards show different reviewer profiles in the saved G2 listing. The refund account describes a small IT services business and the styling account an industrial automation enterprise. They also differ in title and text. Keep two cards without claiming two verified individuals. Both drop out under the invitation rule.

**The single-competitor method in Part 1.4 remains unfulfilled for these products.** In the separate [Trustpilot ledger](screen.csv), Sprout Social contributes 39 in the frozen sample. Across all five pages, 61 survive the original exclusions, including six sales contacts. Removing those leaves 55, of which 35 concern billing or terms and only one explicitly concerns listening. These overlapping counts cannot be added. Even 55 would leave a gap of 45 for this adjacent suite. Its eligibility as the chosen competitor is unestablished.

## What the nine low ratings actually cover

Group by the main obstacle for this comparison only. One card can mention several issues.

| Primary obstacle | Cards | What the reviewer experienced |
|---|---|---|
| Finding suitable discussions | [Octolens 327466, 327430, 327252 and 325215](direct.csv) | Regional and source gaps, keyword limits, rapid credit use and matches without buying intent. All four concern a 2024 AppSumo deal. |
| Publishing proof | [g0-3, g2-3 and g2-5](reviews.csv), [wpd0](followup.csv) | Template editing, brand styling, incorrect site detection and missing plugin controls. The last reviewer uninstalled. |
| Billing and support | [refund](supplement.csv) | A buyer reported unanswered emails after cancellation. The refund outcome is unknown. |

Only one vendor supplies all four low ratings about finding discussions. None of those four establishes how often a better match would lead to a sale. For example, 325215 describes people with complaints who lacked buying intent. Count that as a reason to check intent separately from negative sentiment. The four publishing cases span two vendors. Neither group tells us what a founder would pay for earsburning.

The [supplement](supplement.csv) transcribes four previously counted observations from [the pagination check](expanded.md) and [the Showcase follow-up](coverage.md). On G2, use the date, score and described problem together. The two July 30, 2024 Testimonial.to cards rated three concern different issues, styling and a refund. The links open review lists whose ordering can change.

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
reports = direct + [r for name in ("reviews","social","followup","supplement")
                    for r in read(name) if r["decision"] == "report"]
broad = Counter(r["product"] for r in reports)
low = Counter(r["product"] for r in reports if r.get("stars") and 1 <= float(r["stars"]) <= 3)
assert all(float(r["stars"]) > 3 for r in read("g2-extra"))
broad["EmbedSocial"] += sum(r["decision"] in ("consequence","limitation") for r in read("g2-extra"))
for name in ("octolens", "discussions"):
    broad["Octolens"] += sum(r["decision"] == "report" and
        r.get("subject","Octolens") == "Octolens" for r in read(name))
targets = {r["product"] for name in ("direct","sources") for r in read(name)}
assert len(targets) == 17 and len(targets - set(broad)) == 11
ids = {r.get("card") or r.get("key") or r["source"].rstrip("/").split("-")[-1]
       for r in reports if r.get("stars") and 1 <= float(r["stars"]) <= 3}
assert ids == set("327466 327430 327252 325215 g0-3 g2-3 g2-5 wpd0 refund".split())
assert low == {"EmbedSocial":2,"Octolens":4,"Testimonial.to":3}
assert broad == {"EmbedSocial":40,"Octolens":17,"F5Bot":11,"Testimonial.to":9,"Senja":6,"Syften":1}
drop = sum(r["context"] not in ("unknown","organic") for r in direct)
omit = [r for r in read("octolens") if r["id"] == "322253" and r["decision"] == "report"]
assert len(omit) == 1 and sum(broad.values()) - drop - len(omit) == 74
invited = [r for r in reports if r.get("source") == "G2 invite"]
invited += [r for r in read("g2-extra") if r["decision"] != "exclude" and r["source"] == "G2 invite"]
assert Counter(r.get("product","EmbedSocial") for r in invited) == {"Senja":3,"Testimonial.to":7,"EmbedSocial":1}
assert sum(broad.values()) - drop - len(omit) - len(invited) == 63
assert all(not r["stars"] or float(r["stars"]) > 3 for r in direct if r["context"] not in ("unknown","organic"))
assert sum(low.values()) - sum(float(r["stars"]) <= 3 for r in invited) == 6
screen = read("screen")
def sprout(rows):
    return [r for r in rows if r["domain"] == "sproutsocial.com" and r["primary"] != "X"]
full = sprout(screen)
users = [r for r in full if r["primary"] != "A"]
assert (len(sprout(screen[:190])), len(full), len(users)) == (39, 61, 55)
assert sum(r["primary"] in ("B","T") for r in users) == 35
assert sum(r["job"] == "M" for r in users) == 1
print(broad, low)
```
