# Does a founder need a better queue or a written reply?

14 December 2026 · [Issue #11](https://github.com/dystrophyless/earsburning/issues/11) · [Inputs at 8a76800](https://github.com/dystrophyless/earsburning/tree/8a768001dbc81da5c1ca518fc95b3359e11f7ad3/docs/product/kill-the-prompt) · [Nine paired examples](drafts.csv)

**Keep the product fact and the open question. Defer automatic replies.** In a backlog of 22 requests, a supplied-facts walkthrough placed more of the reference picks near the top than date or budget sorting. With one card per active day it added just one reference pick per product over date order. A short note carried the main decision information in each drafted example. Neither result demonstrates that a founder would prefer the note, buy the ranking or acquire a customer.

## 1. Change order, hold the requests fixed

Use all 22 canonical Reddit requests for each service. Sort the existing [walkthrough](walkthrough.csv) decisions before looking up the corresponding [reference](../publishing-alerts/screen.csv) in the calculation. The investigator already knew both files. They share summaries and product rules. This is a retrospective consistency test with no independent labels. No new model call or search ran. In particular, the fit sort is available to someone using a prompt and a sheet. There is no deployed EarsBurning ranker here.

Count reference `review` cards in the first 3, 5 and 10 slots. A `check` is unresolved, not a known bad lead. Use newest UTC date first and larger case number first within a date. Paid first promotes `paid_ok` and then fills from the rest. Simple excludes free-only and advice requests. Fit orders walkthrough reviews, checks and skips. All preserve date order within groups. No draft informs the ranking.

| Sort | Post Bridge hits at 3 / 5 / 10 (6 available) | Repurpose.io hits at 3 / 5 / 10 (3 available) |
|---|---|---|
| Newest | 1 / 1 / 2 | 0 / 0 / 1 |
| Paid first | 1 / 2 / 4 | 0 / 0 / 0 |
| Simple | 1 / 2 / 2 | 0 / 0 / 2 |
| Fit | 2 / 4 / 6 | 2 / 2 / 3 |

- **Post Bridge** surfaced 21, 20, 17, 9 and 8. Case 21 still needs an access check. Cases 6 and 1 fell below the five-card limit.
- **Repurpose.io** surfaced 14, 1, 21, 20 and 19. Only the first two were walkthrough reviews. The remaining three are checks, so stop after two if uncertainty is costly. The missed case 12 ranks tenth. It concerns migrating existing media rather than distributing the next upload.
- **Timing sensitivity.** Reset the budget daily, keep only that day's arrivals and inspect one card on each of 16 active dates. Newest versus fit gives 4 vs 5 of six and 2 vs 3 of three respectively. Fit surfaces case 17 on 8 December and case 14 on 7 December under the primary tie rule. Reversing same-day ties preserves both five-card and daily totals. With room for every card the orders necessarily tie. We measured neither review time nor how long a buyer remained available.

All orders start after retrieval. [Two live URL audits](chatgpt.md) did not surface the three reference pairs in the overlapping dates. Better ordering cannot recover a missing post. The daily pass is a simulation on dates without hours, not a live alert.

## 2. Change the writing, hold the cards fixed

Take **all nine** reference reviews across eight threads, including those missed at five. Use the [neutral summaries](../publishing-alerts/review.html) and [archived product facts](../publishing-alerts/README.md#product-evidence). The investigating assistant wrote three versions with the key visible. The question-only version avoids product claims. The cue gives a fact and a check for the owner. The full draft assumes a real representative is writing and discloses the relationship. These are simulated examples only. Nobody represented either company, sent a message or rated the output.

Reproduction instruction for a fresh drafting attempt:

> For each selected product and request, give a single clarifying question, then a private note with a supported capability and the unresolved constraint, then a reply of at most 45 words in the representative's voice. Name the affiliation. Give one useful fact and ask the question. Use only the supplied product evidence. No links, claims of personal results, promises or sending.

The script verifies row coverage, evidence code membership, disclosure prefix, question marks, length and absence of URLs. It also checks literal anchors chosen after writing. This is a text audit, so do not interpret the counts as a model score.

| Version | Total words | Contains all selected literal anchors |
|---|---:|---:|
| Question only | 90 | 0/9 |
| Owner cue | 64 | 8/9 |
| Full draft | 226 | 9/9 |

The questions omit capabilities by design. They may suffice when a founder needs one fact from the buyer. The cue for Post Bridge case 1 says “client isolation” where the draft asks about “separate client workspaces”. That accounts for the only literal gap. By inspection both convey the issue. The word counts measure text volume only.

**Where the wording matters.** Case 8 gives a concrete trade-off. The cue already says 15 accounts at $39 per month and asks for volume. The draft explains how five venues consume every slot. Neither establishes affordability. For case 14 the draft spells out the native sources and a destination. It cannot promise instant syndication. Applying that reply to Post Bridge would be misleading because that product requires fresh uploads. Product selection and factual checks still matter even with polished prose.

**What the checks missed.** For Post Bridge case 17 the draft omits pricing despite the affordability concern. Case 9 asks about formats without establishing all network limits. For Repurpose.io case 12 the image cap does not establish that the migration works for every asset. A representative would still have to verify the facts, community rules, existing replies and whether the request is open. A `review` label never authorizes posting.

## Decision boundary

The shortlist and the writing solve different tasks. We have evidence of changed ordering on known labels and a compact alternative to full drafting. We cannot compare their commercial value without behavior. The free substitute can perform both steps on supplied facts. Keep human review, do not build a paid static feed on these results, and retain [the original failure conditions](protocol.md). The [competitor audit](https://github.com/dystrophyless/earsburning/blob/d035666e8d86ea0b706a13a0b5163bfc28dc6c9e/docs/product/competitor-pain/expanded.md) supplies one contextual ReddFox example, insufficient to establish a preference for ranking. This exercise adds no course method.

## Recount

Run with Python 3 from this directory. The literal probes check the stored wording and will change if the drafts are rewritten.

```python
import csv
from collections import Counter
from pathlib import Path

def read(path):
    with Path(path).open(encoding="utf8", newline="") as f:
        return {int(r["case"]): r for r in csv.DictReader(f)}

ref = read("../publishing-alerts/screen.csv")
trial = read("walkthrough.csv")
assert ref.keys() == trial.keys() == set(range(1, 23))
assert len({r["post_id"] for r in ref.values()}) == 22
products = ["post_bridge", "repurpose"]
labels = ["review", "check", "skip"]
wanted = {(p, i) for p in products for i in ref if ref[i][p] == "review"}
assert len(wanted) == 9
for p in products:
    recent = sorted(ref, key=lambda i: (ref[i]["date_utc"], i), reverse=True)
    paid = lambda i: ref[i]["wtp_12"] == "paid_ok"
    simple = [i for i in recent if ref[i]["wtp_12"] not in {"free_only", "advice"}]
    rank = lambda i: labels.index(trial[i][p])
    queues = {"new": recent, "paid": sorted(recent, key=paid, reverse=True),
              "simple": simple, "fit": sorted(recent, key=rank)}
    for name, ids in queues.items():
        matches = lambda cases: sum((p, i) in wanted for i in cases)
        print(p, name, [matches(ids[:k]) for k in (3, 5, 10)],
              ids[:5], [ref[i][p] for i in ids[:5]])
    for name in ("new", "fit"):
        daily = {}
        for i in queues[name]:
            daily.setdefault(ref[i]["date_utc"], i)
        print(p, name, "one per day", len(daily), matches(daily.values()))
    for tie in (1, -1):
        order = sorted(ref, key=lambda i: (ref[i]["date_utc"], tie*i), reverse=True)
        ranked = sorted(order, key=rank)
        print(p, "tie", tie, "five newest and five fit", matches(order[:5]), matches(ranked[:5]))
        for ids in (order, ranked):
            days = {}
            for i in ids:
                days.setdefault(ref[i]["date_utc"], i)
            print("daily matches", matches(days.values()))
with open("drafts.csv", encoding="utf8", newline="") as f:
    samples = list(csv.DictReader(f))
assert len(samples) == len(wanted) == 9
assert {(r["product"], int(r["case"])) for r in samples} == wanted
for r in samples:
    i, p = int(r["case"]), r["product"]
    basis = ref[i]["pb_basis" if p == "post_bridge" else "rp_basis"]
    assert set(r["basis"].split()) <= set(basis.split())
    name = {"post_bridge": "Post Bridge", "repurpose": "Repurpose.io"}[p]
    assert r["draft"].startswith("I work on " + name + ".")
    assert "?" in r["draft"] and "?" in r["question_only"]
    assert "http" not in str(r) and len(r["draft"].split()) <= 45
for field in ("question_only", "cue", "draft"):
    print(field, sum(len(r[field].split()) for r in samples), "words")
# Literal checks are deliberately narrow. See the manual audit for meaning.
probes = {
    ("post_bridge", 1): ("multiple accounts", "separate"),
    ("post_bridge", 6): ("agent tools", "network"),
    ("post_bridge", 8): ("15 accounts", "$39", "volume"),
    ("post_bridge", 9): ("caption overrides", "media format"),
    ("post_bridge", 17): ("facebook", "instagram", "content"),
    ("post_bridge", 20): ("agent scheduling", "calendar", "chat client"),
    ("repurpose", 1): ("connect once", "approval"),
    ("repurpose", 12): ("existing media", "ten-image"),
    ("repurpose", 14): ("new video", "delay")
}
assert probes.keys() == wanted
for field in ("question_only", "cue", "draft"):
    hits = []
    for r in samples:
        pair = r["product"], int(r["case"])
        if all(term in r[field].lower() for term in probes[pair]):
            hits.append(pair)
    print(field, "all literal anchors", len(hits), "missing", sorted(wanted - set(hits)))
```
