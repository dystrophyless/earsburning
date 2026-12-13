# Would one prompt replace EarsBurning?

14 December 2026 · [Issue #11](https://github.com/dystrophyless/earsburning/issues/11) · [Frozen protocol](https://github.com/dystrophyless/earsburning/commit/7c86449d8cb73075595d377ff40d920e9fc306f4) · [Paste-ready prompt](protocol.md)

**Hold the $19 bundle.** A founder can give a prompt the product facts and ask for a shortlist. Nothing in the static decision rules requires EarsBurning. A completed answer cannot observe a later change or remove a withdrawn quote. A person with alerts and a sheet can make the same decisions as the proposed service. We have no evidence that outsourcing those steps is worth a subscription.

## What we actually tested

Two [follow-up searches and a 30-day replay](repeat.md) tested repeated results and explicit memory. Neither follow-up established a new recommendation. A live daily delivery comparison remains open.

- **A · Free ChatGPT.** The initial attempt stopped at an access screen. A [later live test](chatgpt.md) returned real discussions from a URL alone. The two Post Bridge recommendations in the link audit both needed clarification under the earlier screen. Repurpose.io received no recommendations in that audit.
- **B · Supplied facts.** The investigating assistant applied the written instructions to all 22 neutral summaries for both products. It had seen the earlier report and examples. [Decisions](walkthrough.csv) were recorded before comparing the full key. This exposed walkthrough tests how much judgment the rules leave. It cannot estimate independent model performance. Collecting summaries and checking capabilities fall outside the paste budget.
- **C–E · Later events.** We executed the [six synthetic branches](replay.md) as a Python truth table. The same history suffices for a configured assistant, a manual sheet and the proposed workflow. No scheduler, alert delivery, live integration or publishing was tested.

## Discover · Can a founder decide where to respond?

[Historical requests](../problem-search/README.md) → [neutral form](../publishing-alerts/review.html) → [reference decisions](../publishing-alerts/screen.csv). The reference is one person's prediction. No founder has rated it. Each team starts with 22 already selected requests. “Review” means inspect, with no assurance a reply is still appropriate.

| Product | Exact three-way agreement | Shared reviews / walkthrough reviews | Reference reviews missed | Cards including checks, walkthrough / reference |
|---|---:|---:|---:|---:|
| Post Bridge | 19/22 | 6/8 | 0/6 | 13 / 12 |
| Repurpose.io | 21/22 | 2/2 | 1/3 | 15 / 15 |

Case 8 needs 15 accounts. Post Bridge has a documented route while Repurpose.io needs a source check. Case 14 reverses the preference because the creator publishes in the native apps first. A prompt supplied with [the same constraints](../publishing-alerts/README.md#product-evidence) can be instructed to make this distinction.

- Cases 5 and 21 added Post Bridge reviews by treating format, budget and delegated access as follow-up questions. The earlier screen held both. Treating uploads as sufficient risks a premature suggestion.
- Case 12 accounts for both remaining differences. The walkthrough held both products. The earlier assessment excluded Post Bridge because fresh uploads would be needed and surfaced Repurpose.io because existing media can transfer subject to format limits. The summary leaves room to ask if re-uploading is acceptable. Preserve the disagreement.

Even taking the reference as the service, Post Bridge saves two of eight immediate reviews or one of thirteen with checks. Repurpose.io adds one immediate review and saves no cards with checks. Neither establishes a 50% workload reduction. Counting reference labels as truth would give the service a built-in advantage. There is no equal-attention estimate of 30% extra suitable opportunities against a configured assistant.

[Ask HN](../discover/README.md) already showed ordinary search at 8/100 pairs across two requests versus Discover at 1/100 across one. The mixed feed's 0 versus 1 found no new eligible discussion. Do not revive that ranking. The 15 spending signals among 136 Reddit requests concern underlying products. They say nothing about buying alerts.

## Monitor and Showcase · What changes tomorrow?

[HN records](../hn/screen.csv) contain 17 distinct route-A Kagi items in [one thread](https://news.ycombinator.com/item?id=50615481) across 23–24 November. One conversation card could replace 17 item cards here. Silencing the thread permanently risks hiding an update. This deliberately dense example measures grouping, without establishing that any update deserved a reply.

For Showcase, B4X, S5J and J3N informed the [destination rule](../cusdev-synthesis.md). A prompt can prepare a preview and check supplied permissions. It cannot learn of a private withdrawal from a public search. Someone must receive it, locate placements and disable controlled copies. An ordinary site editor can do this for one quote. Only 4/15 core participants described publishing on their own site despite 13/15 handling testimonials. Defer a standalone widget.

### Strong substitutes

| Substitute | Setup and recurring work | Remaining uncertainty |
|---|---|---|
| [Scheduled ChatGPT](https://help.openai.com/en/articles/10291617-tasks-in-chatgpt) | Use [C](protocol.md) daily with accessible history. Supply private decisions and authorize any external action separately. | Schedules and supported triggers exist. Account eligibility, cost, retention, source recall and write access untested. |
| [Free F5Bot](https://f5bot.com/) plus native search | Enter brand, domain and problem phrases for Reddit and HN. Review hits and update one sheet row per thread. | Keyword misses and daily handling time unknown. |
| [Google Alerts](https://support.google.com/websearch/answer/4815696?hl=en) | Set frequency and sources for web mentions. Merge duplicates and check replies manually. | Index gaps and delay unknown. |
| [Senja free tier](https://senja.io/pricing) or a static quote | Collect or place approved text. Maintain destination records and remove on withdrawal. | No test of revocation propagation or plan limits. |

These are documented alternatives. No accounts were enrolled. Zero software spend can still require labor. The [paired histories](replay.md) isolate observation, memory and execution. Access to all three eliminates the logical advantage even if setup takes longer. We measured no time savings.

## Decision and Part 1.4

[Interviews](../cusdev-synthesis.md) provide a reason to test less noise (S5J cancelled alerts) and fewer mismatches (C7V skipped a missing integration). Both reported sales came from manual discovery. All 15 core participants reported zero dedicated search spend. Only 5/15 described an online mention. The technical counterexample establishes a limit of one finished answer. It leaves the strongest substitute competitive.

Of six options at least three are required. This documents method 1's narrow distinction. Even if accepted, two more need evidence. Prefer a **five-user concierge pilot** on fresh requests against each founder's own configured search, then **priced smoke testing** with a real high-intent action only if useful. Record unique opportunities they would answer, misses, review minutes and setup separately at equal attention. Apply the [frozen thresholds](protocol.md). Stop if a free setup ties or wins. If only workflow-specific screening helps, narrow to that service. A click still leaves payment and renewal open.

The other options also lack evidence here — 100+ competitor complaints, paid distribution or 100 targeted contacts, and three qualifying commitments. No outreach, sales or application work occurred.

## Recount

Run with Python 3 from `docs/product` at this revision, then run the separate [event check](replay.md). The form supplies the summaries in case order. The CSV uses case numbers for the join. Links identify historical posts and may change.

```python
from pathlib import Path
import csv
def rows(path):
    with Path(path).open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))
key = rows("publishing-alerts/screen.csv")
trial = rows("kill-the-prompt/walkthrough.csv")
assert len(key) == len(trial) == len({r["post_id"] for r in key}) == 22
form = Path("publishing-alerts/review.html").read_text(encoding="utf8")
assert all(a["case"] == b["case"] == str(i) and a["url"] in form
           for i,(a,b) in enumerate(zip(key,trial),1))
for product in ("post_bridge","repurpose"):
    def cases(data,label):
        return {r["case"] for r in data if r[product] == label}
    x,y = [cases(d,"review") for d in (key,trial)]
    print(product, [r["case"] for r,s in zip(key,trial) if r[product]!=s[product]],
          len(x & y),len(y),x-y,len(y | cases(trial,"check")))
hits = [r for r in rows("hn/screen.csv") if r["root"].endswith("=50615481")
        and "A" in r["routes"] and r["product"] == "Kagi"]
print(len(hits),len({r["item"] for r in hits}),len({r["utc_date"] for r in hits}))
for method in ("ordinary","discover"):
    shown = [r for r in rows("discover/pairs.csv") if r[method]]
    good = [r for r in shown if r["eligible"] == "1"]
    print(method,len(shown),len(good),len({r["thread"] for r in good}))
```
