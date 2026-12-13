# When does answering a recommendation request help a small software team?

Part 1.3 · [Issue #7](https://github.com/dystrophyless/earsburning/issues/7) · [Interview log](cusdev-log.md) · [Guide](cusdev-script.md)

**Test Discover with founders who already look for customer requests.** Two participants attributed a sale of their own software to a personal reply. Both found the discussion manually. One had abandoned paid alerts. A service would have to improve on what those founders already accomplish for free.

## What the interviews show

The 15 core interviews meet the Part 1.3 minimum under the stated screen. Only the acquisition questionnaire contributes evidence. The [log](cusdev-log.md) defines the audience and distinguishes a personal reply from a referral through another person. Each row here counts participants once within its own denominator.

| Observation | Core service operators | All interviews |
|---|---:|---:|
| Recalled a request for a tool or alternative, including forwarded requests | 12/15 | 16/21 |
| Answered personally, among those with a request | 9/12 | 12/16 |
| Asked someone else to respond, among those with a request | 1/12 | 2/16 |
| Decided to pass, among those with a request | 2/12 | 2/16 |
| Linked a personal reply to a sale, among those who replied | 2/9 | 2/12 |
| Reported zero dedicated search expense | 15/15 | 19/21 |
| Described an online brand mention | 5/15 | 8/21 |
| Requested, approved or reused a testimonial | 13/15 | 17/21 |
| Described publishing a testimonial on their own site | 4/15 | 4/21 |
| Agreed to a specific research follow-up | 8/15 | 10/21 |

The other accounts describe free alerts without a full budget (M2U) and hosting without a separate discovery figure (X8B). Four follow-up statuses are unknown. An introduction offer and a conditional review are excluded from agreements. No completed research follow-up was documented.

The sample includes many early products and people recruited through founder and student networks. The counts are self-reports. They cannot establish a conversion rate, the prevalence of demand worldwide or the size of a commercially accessible feed. A forwarded screenshot can describe a genuine request in a group the founder cannot access. Neither relay case demonstrates that a search engine could have found that request.

## Top three validated pains

A pain qualifies here when multiple core participants describe a concrete obstacle and its effect on their work. The ordering reflects the strength of the reported consequences. The interviews establish that these problems occurred. Their market prevalence, cost and willingness to pay for a remedy remain unknown.

### 1. Filtering noisy alerts still takes manual work

S5J cancelled paid alerts and resumed searching manually because irrelevant hits and restrictions on links still required review. V6C abandoned free alerts and switched to directories. G9U found mostly promotions and now approaches businesses individually. H4P provides a counterexample from the adjacent sample. Existing alerts and organic acquisition work for that participant.

### 2. A relevant topic can hide a product mismatch

C7V skipped a request because a required integration was missing. M5F disclosed a missing capability to a different buyer from the one who tried the product. D7G reported a trial that stalled on an integration requirement. B4X reached a prospect through a customer, but the prospect preferred the existing workflow. J3N already screens requests by buyer role.

### 3. Teams struggle to connect a reply to a paying customer

F7X traced signups through a link but could not connect them to payments. N7G saw traffic from a platform without identifying the requester. P3N could not tell whether a signup led to payment. Two accounts show how the gap can close. S5J used a requested tracking link and J3N followed a single prospect through a private conversation and trial.

## Invalidated assumptions and explicit specification changes

These changes define the next product test. They do not imply that the features have shipped.

| Assumption contradicted by the interviews | Evidence | Change to the specification | How to check it |
|---|---|---|---|
| An alert matching a keyword is enough to justify a reply. | S5J, V6C, D7M, M2U | **Discover** distinguishes an open request for a tool from troubleshooting or a decision already made. Record why a suggestion was excluded. Keep publication under human control. | A support question and a request with a chosen alternative produce no promotional draft. A still-open request can proceed to the fit check. |
| Every request in the right category fits the product. | C7V, M5F, D7G, J3N | **Discover** compares buyer role, task and mandatory capabilities with known product facts before suggesting an answer. Show the reason for a mismatch and flag missing information. | A missing required integration suppresses the suggestion. An unverified capability cannot appear as a product claim. |
| Platform traffic is enough to credit a reply with a sale. | F7X, N7G, P3N, S5J | Keep a source reference with each reviewed reply. Record the furthest supported outcome and its basis. Allow an unknown result. | A traffic spike alone leaves payment attribution unknown. A linked signup counts only as a signup. |
| Every brand mention needs discovery or signals buying intent. | F7X, H4P, N7G, X4F, U8T | **Monitor** distinguishes a tag, an untagged recommendation and a request to choose a tool. Count the same conversation once. | A tagged thank-you stays a mention. A post with both a brand name and a choice request retains both labels under one record. |
| Permission to quote a customer carries across destinations. | B4X, S5J, J3N | **Showcase** records the approved destination and attribution for each quote. Keep it unpublished until approved for that destination and allow withdrawal. | Approval for a presentation does not enable a website embed. A site-only quote cannot enter a public reply. |

## What remains unproven

- The two reported sales were for the participants' own software. Both people found the requests manually. There is no measured advantage for an AI draft or an automated search service.
- Thirteen core participants handled testimonials. Only four described a live placement on their own site. Asking for feedback does not establish demand for a paid widget.
- A current search budget of zero across the core group leaves the subscription price open. One previous paid subscription was cancelled.

## Decision

Keep the three actions independent. For the next comparison, use a permitted source, distinguish direct discovery from forwarded messages, and measure suitable requests and false matches against ordinary search. The [Ask HN comparison](https://github.com/dystrophyless/earsburning/blob/issue-9/discovery-pricing/docs/product/discover/README.md) yielded one eligible match per 100 cards against eight for ordinary search. These interviews do not reverse that result.

Use the agreed follow-ups to reconstruct a successful reply, a rejection and a cancelled monitoring subscription. Ask what the existing method missed and how the outcome was established. No participant has committed to buying this service. Pricing remains open.
