# EarsBurning · CEO review, Part 1.2

15 December 2026 · [Issue #29](https://github.com/dystrophyless/earsburning/issues/29) · gstack `/plan-ceo-review` · SCOPE REDUCTION · Strategy-only

**Stop the three-module $19 subscription. Keep one hypothesis: Discover as an owner-reviewed queue that checks mandatory product fit and notices when a thread changes.** Before 17 December, hand in the decision, an amended pilot protocol and a truthful English landing prototype that runs only locally. A frozen historical example drives the prototype. The prototype is a demonstration. It is not validation. A paid product is justified only if the five-founder pilot later beats the founder's best free setup and founders pay for a delivered month. Nothing in the evidence shows that yet.

**Decision authority.** The coordinating agent answered Q0 using the existing office hours reports. On 15 December the owner delegated autonomous work through the landing page. The reviewer's scope reduction is a recommendation under that delegation. It has no separate owner sign-off. The [open questions](#unresolved-decisions) remain for the owner.

## Review setup

| Item | Value |
|---|---|
| Plan under review | [Research synthesis, PR #28](https://github.com/dystrophyless/earsburning/blob/84dffeb0efe49bf1b5a70a301c7a7f9efde7d529/docs/product/research-synthesis.md) at `84dffeb`, unmerged |
| Base | `main` at `3377b06`, equal to `origin/main` by `git ls-remote` on 15 December |
| Skill | Project-local `.agents/skills/gstack-plan-ceo-review` (gstack 1.110.3.0). Session interactive until the owner delegated, then autonomous. |
| Review depth | **Strategy-only.** No application exists. Capability rows replace method contracts. Implementation contracts belong to `/plan-eng-review`. |
| Storage | Only this file. No TODOS.md, CEO archive, task JSONL or other repository writes. Deferrals live in [NOT in scope](#not-in-scope). Local gstack history outside the repository is best-effort. |
| Deadline | **17 December 2026, 23:59 UTC+5.** A 14-day pilot cannot finish before it. No client participation now. |
| Q0 prerequisite | `/office-hours` offered because no gstack design doc exists. **The coordinating agent skipped the repeat on 15 December.** [Office hours](office-hours.md) and the memos [#5](../memos/earsburning.md) and [#9](../memos/discover-search.md) supply the problem statement. |
| Not run | Preamble upgrade and vendoring-migration prompts. They conflict with the no-git-mutation rule and the upgrade rule in [CONTRIBUTING](../../CONTRIBUTING.md). Landscape web search: the owner limited this review to local evidence, so the Layer 2 search findings are missing. |
| Historical context | The 12–13 December CEO review at commit `dde4b00`. That commit exists only in a private migration remote, not in this repository's GitHub history, so there is no public link. Read it with `git show dde4b00:docs/product/ceo-review.md`. Its approvals do not carry over. |

## Pre-review system audit

- `main` holds 14 commits, all documentation, research data and repository policy. No application code, TODOS.md, architecture document or stash exists. Before this file the branch had no diff against `main`.
- The plan (#28) and six studies are unmerged in open PRs #16, #18, #20, #22, #24 and #26. Links pin their commits: [#11 `afd326d`](https://github.com/dystrophyless/earsburning/blob/afd326da711140164485171cdfd1db90f7606881/docs/product/kill-the-prompt/README.md), [#17 `700e00e`](https://github.com/dystrophyless/earsburning/blob/700e00e920ca0c76406a5ccfc3f8cb733cbc01a7/docs/product/market-pain/README.md), [#19 `ec0317b`](https://github.com/dystrophyless/earsburning/blob/ec0317b87789af4de096a344db418c4ca2498fbd/docs/product/bazzly/README.md), [#21 `87591fc`](https://github.com/dystrophyless/earsburning/blob/87591fc16cf049322418dd3a258099413a11c07e/docs/product/competitor-pain/README.md), [#23 `faece25`](https://github.com/dystrophyless/earsburning/blob/faece25407b3aecc440b855019244875862674f1/docs/product/source-access/README.md), [#25 `7c36c7b`](https://github.com/dystrophyless/earsburning/blob/7c36c7b6b60ad7c6de75ffc2681685f6afd8312d/docs/product/bazzly-workflow/README.md). Counts here can change if those PRs change.
- **Retrospective pattern.** The HN subscription test (#5) and the Discover ranking (#9) both failed their frozen criteria. Each later study narrowed the claim rather than reversing a failure. The evidence keeps supporting a free workflow, not a paid one.
- No gstack design doc, learnings, brain digests or prior gstack review records exist. UI scope: the accepted landing prototype, so Section 11 runs.

## Decision ledger

"Delegated" means decided under the owner's 15 December autonomy instruction relayed by the parent thread, following the reviewer's recommendation. It is not explicit owner approval.

| ID and owner | Contract and evidence | Current | Proposed | Status | Exact approval and scope |
|---|---|---|---|---|---|
| Q0 · owner | Skill prerequisite offer, no design doc | — | Skip `/office-hours` | approved | Coordinator chose "B) Skip", 15 Dec. Admin choice, approves no plan change. |
| AUTONOMY · owner | Parent-thread relay of the owner's message, 15 Dec | Interactive review | Finish autonomously with recommended scope reduction | approved | Owner instruction. Authorizes delegated decisions for this review only. No external action, recruitment or payment. |
| APPROACH-1 · owner | [Synthesis decision table](https://github.com/dystrophyless/earsburning/blob/84dffeb0efe49bf1b5a70a301c7a7f9efde7d529/docs/product/research-synthesis.md#decision-and-minimum-scope), deadline, no-client rule | No approved direction | C, amended: frozen pilot protocol plus a truthful English **local landing prototype for Discover** that embeds the offline example | approved (delegated) | Recommended option C. The owner's instruction made the landing prototype the priority. Covers the specification in this file only. Building it is a later task. Publishing it, hosting it or collecting sign-ups is excluded. |
| MODE · owner | 0E | — | SCOPE REDUCTION | approved (delegated) | The owner named "recommended scope reduction". The 0E rule alone would have recommended HOLD SCOPE because the categories overlap. The explicit instruction wins. |
| SCOPE-BUNDLE · owner | [Pricing brief](pricing-strategy.md) line 5 selected $19 Starter as a first hypothesis. Synthesis line 131 stops the bundle. | $19 three-module hypothesis | Stop the three-module subscription and all tiers | approved (delegated) | **Reverses an earlier explicit owner selection.** Needs ratification. Reversibility 4/5: the brief stays in the repo. |
| SCOPE-MONITOR · owner | Synthesis line 124. 5/15 mentions, Hootsuite 0/100. | Label plus last check | Defer the brand-mention label and any mention feed. Keep the last successful check and coverage gap inside Discover, because Discover needs them to stay truthful. | approved (delegated) | Defer to NOT in scope. Not a rejection. |
| SCOPE-SHOWCASE · owner | Synthesis line 125. 13/15 handle testimonials, 4/15 publish. | Consent record if a quote enters a reply | Defer entirely, including the consent record | approved (delegated) | Defer to NOT in scope. The pilot must then forbid quotes in replies. |
| SCOPE-DRAFTS · owner | [Queue study](https://github.com/dystrophyless/earsburning/blob/afd326da711140164485171cdfd1db90f7606881/docs/product/kill-the-prompt/queue.md): 64-word cues versus 226-word drafts | Synthesis drops drafts | Keep the owner cue and one clarifying question. Cut drafts. | approved (delegated) | Matches the synthesis. No change. |
| PILOT-ELIG · owner | P1, P2 below | Synthesis eligibility, line 145 | Classify each founder's reach before day one. Founders with mostly group channels are judged on review minutes only and reported separately. | approved (delegated) as protocol text | Amends the proposal only. The pilot itself remains unauthorized. |
| PILOT-ECON · owner | P4 below | Build if operator cost ≤ $10.35 | Log operator minutes per step. Replace the build branch test with projected cost after automation of measured steps. | approved (delegated) as protocol text | Amends the proposal only. |
| PILOT-RUN · owner | Synthesis "Status" line 141 | Not authorized | Recruitment, consent wording, any charge, start date | **unresolved** | Not delegable: requires client participation, which the owner excluded for now. |
| OUTSIDE · reviewer | Closing sequence | — | Outside voice | unavailable | Harness mismatch, no native fallback on this host, extra agents excluded by the owner. |

Approval readiness: PASS. Checked rows Q0, AUTONOMY, APPROACH-1, MODE, SCOPE-BUNDLE, SCOPE-MONITOR, SCOPE-SHOWCASE, SCOPE-DRAFTS, PILOT-ELIG, PILOT-ECON. Each cites the coordinator's administrative answer (Q0) or the 15 December autonomy instruction (all others, delegated). PILOT-RUN stays unresolved and outside accepted work.

## Step 0A · Premise challenge

**The real problem.** Founders who answer tool requests by hand spend attention on noise and mismatches. Sometimes they act on a thread after it has changed. The target outcome is more timely threads they would answer, or the same threads with less review, compared with their current free routine. The plan measures a proxy: would-answer labels. It cannot see replies that become payments. Three of 15 core interviewees already could not trace that ([interviews](cusdev-synthesis.md#3-teams-struggle-to-connect-a-reply-to-a-paying-customer)).

**Cost of doing nothing.** Unmeasured. Time spent was never quantified ([synthesis limitations](https://github.com/dystrophyless/earsburning/blob/84dffeb0efe49bf1b5a70a301c7a7f9efde7d529/docs/product/research-synthesis.md#limitations)). Both reported reply-linked sales came from manual search. For the proposed customer, the do-nothing path already works.

| # | Premise in the plan | Challenge | Evidence | Verdict |
|---|---|---|---|---|
| P1 | Segment A, active manual responders, is the primary customer | They have the pain and a working free method, and 0/15 core spend on search. The pilot needs five founders who recall five or more discussions. Exactly five core interviewees qualify: S5J ~15, N7G 7–8, X4F 6–7, F7X ~6, J3N 5. That leaves zero slack, and interview consent does not carry over. | [Interview log, Q8](cusdev-log.md) lines 256, 372, 517, 575, 662 | **Weak.** Recruitment failure is the most likely outcome from this pool. |
| P2 | A discovery service can reach where these customers' buyers ask | Three of the five find requests in groups: S5J in relevant groups, J3N in professional groups, X4F in course and peer groups. F7X and N7G keyword-search platforms. The pilot admits private-group threads only as founder-supplied links. For most of the segment the service would triage threads the founder already found. That cannot win the "more timely threads" arm of the value test. | [Log Q4 and Q7](cusdev-log.md) lines 252, 255, 368, 371, 571, 574, 658, 661 · [evidence item 9](https://github.com/dystrophyless/earsburning/blob/84dffeb0efe49bf1b5a70a301c7a7f9efde7d529/docs/product/research-synthesis.md#evidence-against-the-product) | **Contradicted for 3/5.** Only the review-time arm stays testable for them. Fixed by PILOT-ELIG. |
| P3 | The fit check and memory are the differentiator | A supplied-facts prompt agreed with the reference on 19/22 and 21/22, with the reference exposed. In the 30-day replay, a sheet, a scheduled assistant and the service suppress the same 106 repeats. The remaining difference is who does the work. | [Kill the Prompt](https://github.com/dystrophyless/earsburning/blob/afd326da711140164485171cdfd1db90f7606881/docs/product/kill-the-prompt/README.md) · [replay](https://github.com/dystrophyless/earsburning/blob/afd326da711140164485171cdfd1db90f7606881/docs/product/kill-the-prompt/replay.md) | **Logic parity, labor unmeasured.** The offer is labor, so it is a service until automated. |
| P4 | A concierge pilot can show a path to a $19 product | Base renewal contribution at $19 is $10.35. An operator spending 10 minutes a day (5 hours a month) breaches it at about $2.07 an hour. The "build" branch is almost unreachable, and most passing outcomes would land on "hold". | [Pricing review](discovery-pricing-review.md#price-sensitivity), recomputed: 0.95×19 − 0.50 − 3 − 660×0.005 − 200×0.0025 − 20×0.02 = 10.35 · [stopping rule](https://github.com/dystrophyless/earsburning/blob/84dffeb0efe49bf1b5a70a301c7a7f9efde7d529/docs/product/research-synthesis.md#proposed-falsifiable-test-and-stopping-rule) | **Design gap.** Fixed by PILOT-ECON. |
| P5 | Discover is the job worth keeping | Ordinary search beat the ranking 8/100 to 1/100 on Ask HN (recounted from [pairs.csv](discover/pairs.csv)). The synthesis drops generic ranking. No founder has rated the card it keeps. | [Discover study](discover/README.md) · [queue study](https://github.com/dystrophyless/earsburning/blob/afd326da711140164485171cdfd1db90f7606881/docs/product/kill-the-prompt/queue.md) | **Plausible, unrated.** |
| P6 | Monitor survives as a label | 5/15 core described an online mention. Hootsuite showed 0/100 Monitor problems. Free alerts cover mentions. | [Interviews](cusdev-synthesis.md) · [Hootsuite](https://github.com/dystrophyless/earsburning/blob/700e00e920ca0c76406a5ccfc3f8cb733cbc01a7/docs/product/market-pain/README.md) | **No standalone value.** Deferred. |
| P7 | Showcase survives as a consent record | 13/15 handled testimonials, 4/15 published on their own site. A quote entering a reply during a 14-day pilot is unlikely. The consent wording would add load to recruitment. | [Interviews](cusdev-synthesis.md) | **No standalone value.** Deferred. |
| P8 | The deadline allows a meaningful artifact | A demo on frozen data can show the workflow. It cannot show recurrence, timeliness, preference or payment. | [Office hours](office-hours.md#pricing-and-feasibility) | **Demo only.** Never report it as validation. |

**Reframing.** The strongest commercial signal is Bazzly at $49,537 MRR. It sells execution and placement for future readers: 35.7% of its live comments went to threads already ranked by Google ([#25](https://github.com/dystrophyless/earsburning/blob/7c36c7b6b60ad7c6de75ffc2681685f6afd8312d/docs/product/bazzly-workflow/README.md)). Buyer search alone is not what customers visibly pay for. EarsBurning rejects that path because of platform rules and the human-control principle. What remains is a narrow bet on saved attention for people already doing the work for free. The synthesis says so honestly. This review makes sure the next step can fail cleanly and that nothing shown before the deadline overclaims.

## Step 0B · What already exists

No code. All reusable assets are local research files.

| Sub-problem | Existing asset | Reuse in accepted scope |
|---|---|---|
| Frozen request set | [22 Post Bridge-category requests](problem-search/requests.csv) and [44 reference decisions](publishing-alerts/screen.csv) | Landing example and operator calibration |
| Neutral review form | [review.html](publishing-alerts/review.html) | Founder-side blind labelling in the pilot |
| Card wording | [Nine cues and drafts](https://github.com/dystrophyless/earsburning/blob/afd326da711140164485171cdfd1db90f7606881/docs/product/kill-the-prompt/queue.md) | Card format: fact plus one question |
| Later events | [Six-branch replay](https://github.com/dystrophyless/earsburning/blob/afd326da711140164485171cdfd1db90f7606881/docs/product/kill-the-prompt/replay.md), case 8 branches | "What changed" example on the landing |
| Free substitute | [Prompt C and protocol](https://github.com/dystrophyless/earsburning/blob/afd326da711140164485171cdfd1db90f7606881/docs/product/kill-the-prompt/protocol.md) | Arm S in the pilot. The landing's honest comparison. |
| Product evidence codes | [P1–P4, R1–R7](publishing-alerts/README.md#product-evidence) | Every product claim on a card cites a code |
| Cost model | [pricing-model.xlsx](pricing-model.xlsx), [pricing review](discovery-pricing-review.md) | PILOT-ECON |
| Source rules | [Source access](https://github.com/dystrophyless/earsburning/blob/faece25407b3aecc440b855019244875862674f1/docs/product/source-access/README.md) | Landing must not promise Reddit, X, Threads or Bluesky coverage |

### Reality rows

| Row | Result | Receipt |
|---|---|---|
| premise-table | finding | Eight premises. unverified=3: P3 labor, P5 founder rating, cost of inaction. |
| already-done | pass | `git ls-remote origin main` = `3377b06` = local `main`. `git log origin/main -- docs/product/ceo-review.md` is empty. No fetch, per the owner's rule. |
| surface-check | pass | The plan names no CLI command, flag or route. External tools appear only as substitutes. |
| binding-decisions | finding | `gstack-decision-search` returned nothing. Binding repo decisions are the [#5 memo](../memos/earsburning.md) and [#9 memo](../memos/discover-search.md), each approved for its own investigation, and the [pricing brief](pricing-strategy.md) line 5 selecting $19 Starter. SCOPE-BUNDLE reverses that selection under delegation. |
| numbers | pass | Recounted 8/100 and 1/100 (2 and 1 threads) from `pairs.csv`, 136 requests from `requests.csv`, 6/6/10 and 3/12/7 from `screen.csv`, $10.35 and 2,568 reads from the stated formulas. `[measured]` from local files. Interview counts are `[self-reported]`. |
| deferred-asks | pass | Issue #29 asks for the skill record, premise challenge, 10-star workflow, alternatives, minimum scope, cuts, evidence status and verification. Each is a section here. |
| pr-count | pass | No `.gstack/ship-policy.json`. Default one PR. The owner handles Git and the PR. |

```
REALITY: premise-table finding unverified=3 (labor, founder rating, cost of inaction) docs/product/cusdev-log.md:575
REALITY: already-done pass origin/main=3377b06, no prior ceo-review.md on main docs/product/ceo-review.md:1
REALITY: surface-check pass no CLI or route named in the plan research-synthesis.md@84dffeb:137
REALITY: binding-decisions finding $19 Starter selection reversed under delegation docs/product/pricing-strategy.md:5
REALITY: numbers pass recounted pairs, requests, screen and contribution docs/product/discover/pairs.csv:1
REALITY: deferred-asks pass all Issue #29 criteria mapped to sections docs/product/ceo-review.md:1
REALITY: pr-count pass default one PR, owner-managed AGENTS.md:1
```

`PLAN_REALITY`: the `gstack-plan-reality check` command was not run. Its input would have to be this file, and the check writes nothing. The seven rows above were completed by hand. Treat the check as missing tool coverage.

## Step 0C · Dream state

```
  CURRENT STATE                    THIS PLAN                          12-MONTH IDEAL
  11 studies, 0 users,      --->   bundle stopped; Discover    --->   either a queue founders renew
  0 spend, three unproven          queue only; local landing          because it measurably beats their
  jobs, no code                    demo; amended 5-founder            free setup at a cost that automation
                                   pilot ready for approval           can meet, or a clean stop with the
                                                                      queue rules published free
```

## Step 0D · APPROACH-1 decision record

| Commitment | Source/approval or pending | Current | A | B | C (delegated) |
|---|---|---|---|---|---|
| $19 three-module bundle | Synthesis line 131 | Hypothesis, pricing brief | Stop | Stop | Stop |
| Five-founder concierge pilot after 17 Dec | Synthesis lines 143–187 | None | Frozen proposal | None | Frozen proposal, amended by PILOT-ELIG and PILOT-ECON |
| Artifact before 17 Dec | Owner instruction | None | Decision and protocol only | Free template of the queue rules | Local English landing prototype for Discover with an embedded offline example, labelled a demo |
| Free template publication | Synthesis line 180, stop branch | None | Only if the pilot fails | Now | Only if the pilot fails. Separate decision. |
| App code beyond the local prototype, live sources, outreach, payments | Owner constraints | Excluded | Excluded | Excluded | Excluded |

Options differed in kind, so no completeness score was given. **D1 answer: C, delegated.** The interactive question was saved and then superseded by the owner's autonomy instruction before it was asked. The recommendation reasoning stands. C reuses frozen local data with no source access or client contact. It gives the design and engineering reviews a concrete workflow. The same material becomes the pilot operator's reference, or the free template if the pilot fails. Its risk is being mistaken for evidence. The [demo versus validation](#demo-versus-validation) table controls that risk.

## Step 0E · Mode

`Mode: SCOPE REDUCTION; approved decisions: APPROACH-1 (delegated).` Printed by `gstack-ceo-mode-handoff`. **Provenance:** explicit owner instruction relayed by the parent thread ("Use recommended scope reduction"). No question was asked or logged. Under SCOPE REDUCTION, 0F, 0H and 0I do not apply. 0G runs below.

## Step 0G · Minimum viable core and cuts

**Minimum scope to keep.** Discover only, one product per founder, as an owner-reviewed queue. Each card shows:

- the open choice;
- mandatory-fit status against cited product evidence;
- missing information;
- one clarifying question;
- what changed since the last decision;
- the last successful check per source, with any gap.

The pilot runs in a shared sheet with a human operator. Before the deadline, the only artifact is the local landing prototype.

| Item | Disposition | Answer | Reason |
|---|---|---|---|
| $19 three-module subscription and the $39/$79/$149 tiers | Cut | SCOPE-BUNDLE, delegated | No interviewee spend, no commitment to pay, strong free substitutes, failed recurrence and ranking tests |
| Monitor: mention feed, brand label, sentiment | Defer | SCOPE-MONITOR, delegated | 5/15 mentions, 0/100 Hootsuite complaints, free alerts suffice. Revisit only if pilot founders repeatedly ask for it. |
| Showcase: widget, wall, consent record, $12 offer | Defer | SCOPE-SHOWCASE, delegated | 4/15 publish. The separate publisher market is untested. No quotes may enter pilot replies. |
| Generic relevance scores and mixed-source feeds | Cut | Synthesis, kept | Ordinary search beat the ranking 8/100 to 1/100. Mixed feeds displaced useful results. |
| Automatic drafts, posting, voting, direct messages | Cut | SCOPE-DRAFTS, delegated, and the human-control rule in [office hours](office-hours.md) | Cue plus question carried the decision in 64 words. Platform rules forbid automation. |
| Delegated distribution like Bazzly | Cut | Synthesis, kept | Relies on provider accounts and votes. Breaks the human-control rule. |
| Messenger delivery, scrapers, paid APIs, billing | Defer | Synthesis minimum scope, kept | Not needed to test the hypothesis. Reddit commercial access is unresolved. |

## The 10-star core workflow

This describes the ideal product, so design and engineering can see the target. Today's pilot delivers it by hand. The landing shows it with one frozen example.

1. **Setup, once, ten minutes.** The founder states the product, the jobs it does, its hard limits and the sources they are allowed to read. They paste links to private-group threads only where group rules allow. The queue turns this into a list of facts with sources. Nothing is claimed that is not on that list.
2. **Daily, under two minutes.** At most three cards, newest first, each a 20-second decision. A card shows:
   - who is choosing and what they asked;
   - each mandatory requirement against the product (fits ✓, does not fit ✗, unknown ?), with the fact's source;
   - what is missing;
   - one question worth asking;
   - when the thread was last checked.
3. **The founder acts in their own name.** They open the thread, ask the question, snooze until the buyer replies, or skip with a reason. A skip teaches the filter. The product never posts.
4. **The thread changes.** If the buyer confirms requirements the product meets, the card comes back once and shows what changed. If the buyer chooses another tool, the card closes with a note. Repeats and cross-posts merge into one canonical thread.
5. **Weekly, honest accounting.** Minutes spent, threads the founder would answer, threads already known, and whether each source was actually checked. These are shown next to what the founder's free setup produced. If the free setup is as good, the product says so.

**The ten-star moment, from frozen case 8.** On 30 November 2026 someone asked on Reddit for an affordable scheduler for five venues on three networks each. The card says: "Fits: 15 connected accounts on the $39/month tier [P1, P2]. Unknown: posting volume and budget. Ask: how many posts per venue per week?" On day three of the replay the buyer confirms modest volume and accepts $39. The card resurfaces with that one change. In the other branch the buyer chooses another scheduler, and the card closes silently. A one-off prompt answer cannot do both ([replay](https://github.com/dystrophyless/earsburning/blob/afd326da711140164485171cdfd1db90f7606881/docs/product/kill-the-prompt/replay.md)). The branches are synthetic. No founder has seen this card.

## Demo versus validation

| Question | Local landing demo can show | Needs real validation |
|---|---|---|
| What a card looks like and how a thread change appears | Yes, with frozen case 8 and its two synthetic branches | — |
| Whether founders would answer the cards | No | Founder labels in the pilot |
| More timely threads or less review than a free setup | No | Blind C versus S comparison at equal cap |
| How often a founder gets a useful card | No. The 22-request set was preselected. | Live sources over 14 days |
| Willingness to pay $19 | No. A local page has no visitors. | Payment for a delivered month |
| Operator cost and how much can be automated | No | Per-step operator minutes (PILOT-ECON) |

Any write-up must label the landing "prototype, not live, illustrative historical example". It must not cite the landing as Part 1.4 evidence. It is not a priced smoke test, because nobody sees it.

## Landing prototype specification (design and engineering handoff)

**Constraints.**

- English. One self-contained local page that opens from the file system or localhost.
- Zero network requests: no web fonts, CDN, analytics, embedded media or form endpoint.
- The call to action is inert and visibly says nothing was sent.
- No logos and no testimonials.
- No customer, user, lead or revenue counts for EarsBurning.
- The example names Post Bridge only as "an example scheduling product from public historical posts, not a customer or partner".

**Information hierarchy.**

1. **Headline:** the job, in the founder's words. Suggested: "See which tool requests your product actually fits, and what changed since you last looked."
2. **The card:** frozen case 8 rendered as the card above, with its evidence codes and the date 30 November 2026.
3. **What changed:** a toggle between the two synthetic day-three branches, labelled "simulated".
4. **What it never does:** post, vote, send messages, write replies for you, or promise leads.
5. **Honest comparison:** "If a saved search, a sheet or a scheduled ChatGPT task already works for you, keep it." Link to [Prompt C](https://github.com/dystrophyless/earsburning/blob/afd326da711140164485171cdfd1db90f7606881/docs/product/kill-the-prompt/protocol.md).
6. **Coverage:** the sources the founder can already read, plus thread links they supply. Reddit, X, Threads and Bluesky coverage is not promised.
7. **Status:** "Pilot proposal. No customers yet. Recruitment has not started."
8. **Inert CTA:** "Interested in a 14-day free pilot?" On click: "This is a local prototype. Nothing was sent or stored."

Optional pilot terms may appear only as the synthesis states them: free pilot, and possibly an optional further month at $19, charged only once delivered. Label them "proposed, not offered".

**Claim checklist (each item blocks release of the prototype for review).** Every sentence maps to a row in this file or a linked study. Banned words: "AI finds buyers", "never miss", "guaranteed", "leads", "customers love". Every number on the page appears in the evidence above with its date.

## Pilot protocol amendments (delegated, pilot still unauthorized)

- **PILOT-ELIG.** Before day one, record where each founder's last five recalled requests appeared: a source the operator can read, or a group the founder must supply links from. If most are group links, that founder is judged on the review-time arm only and reported as a separate subgroup. Recruiting beyond the 15-person interview pool is likely needed to reach five eligible founders. That requires its own owner approval.
- **PILOT-ECON.** The operator logs minutes per card in four steps: search, fit check, change check and card writing. The build branch now requires that the projected cost per paying founder-month stays at or below $10.35. The projection removes steps a prompt or scheduler reproduced in the dry run, and the hourly rate is fixed before day one. If no step can be automated, the outcome is "hold", as the synthesis already says.
- **Quotes.** Because Showcase is deferred, C cards and operator notes must contain no customer quotes.
- **Claims.** Each product claim on a C card cites an evidence code. An uncited claim counts as unsupported, and the synthesis rule then fails that founder.

## Review sections (strategy-only)

### Section 1 · Architecture

**Current scope.** SCOPE REDUCTION, delegated via the owner's autonomy instruction. Accepted, all delegated: APPROACH-1 (C, landing), SCOPE-BUNDLE (cut), SCOPE-DRAFTS (cut), PILOT-ELIG and PILOT-ECON (protocol text). Deferred, delegated: SCOPE-MONITOR, SCOPE-SHOWCASE. Pending: PILOT-RUN.

```
LANDING (before 17 Dec, local only)
  frozen files: screen.csv case 8 + replay branches + evidence codes P1/P2
        |
        v
  static page (no network) --> reader sees card, toggles simulated change --> inert CTA

PILOT (after owner approval, not before 17 Dec)
  founder facts + allowed sources + supplied group links
        |
        +--> Arm C: operator --> fit check --> change check --> card (cap 5/day) --+
        |                                                                          +--> pooled, arm hidden --> founder labels --> ledger --> stopping rule
        +--> Arm S: other person --> prompt C / F5Bot / Bazzly connection --> card -+
        |
        +--> Founder log (descriptive only)
```

Coupling: the landing depends only on frozen files. The pilot depends on source access and two isolated operators. Single points of failure: the operator, who is one person, and recruitment from a pool with zero slack. The landing has no auth or API surface. The pilot exposes only a shared sheet, which must restrict access to the founder, the operator and the analyst. Rollback: delete the local file. Stop the pilot by the synthesis rules. Value test for this file: the owner, design and engineering use it to decide what to build. It retires once `/plan-eng-review` accepts or replaces it.

### Section 2 · Error and rescue map (capability level)

See the [Error and Rescue Registry](#error-and-rescue-registry). Ten capability boundaries are mapped. In the synthesis two were silent gaps: P2's structural value failure and P4's unreachable build branch. Delegated amendments now address both. Neither fix is verified.

### Section 3 · Security and threat model

| Threat | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Landing makes an external request (font, CDN, script) | Medium | Medium: an external action the owner prohibited | Zero-request rule. Verify by loading with the network blocked. |
| Landing implies endorsement by Post Bridge or real customers | Medium | High: misleading claim | Neutral label, no logos, claim checklist |
| Prompt injection from public thread text into an operator's assistant changes a product claim | Medium | Medium | Claims only from evidence codes. Operator verifies each cited code. |
| Private-group content or member identities stored | Low | High: privacy and group rules | Links only, per the synthesis. Operator never pastes text from private groups. |
| Shared pilot sheet exposed publicly | Low | High | Named-account sharing only. Owner checks before day one. |
| Charge for an undelivered month | Low | Medium | Charge only after delivery. Refund any undelivered part. |

### Section 4 · Data flow and interaction edge cases

```
INPUT (thread link) -> VALIDATE (source allowed? group rules?) -> TRANSFORM (fit vs evidence codes, change vs last state)
  -> PERSIST (sheet row per product + canonical thread) -> OUTPUT (card, cap 5/arm/day)
shadow: nil link -> reject, log | dead or locked thread -> close "unavailable" | duplicate or cross-post -> merge
        source check fails -> gap row, last success shown, day counts zero for both arms
        stale (decision already made) -> close "too late" | unknown capability -> "?" never "✓"
```

| Interaction | Edge case | Handled? | How |
|---|---|---|---|
| Landing CTA | Repeated clicks | Yes | Same inert notice, nothing stored |
| Landing change toggle | No JavaScript | Gap | Show both branches stacked when scripts are off. Task T1. |
| Founder labels a card | Label after the thread closed | Yes | Synthesis "too late" label |
| Founder labels fewer than 80% of cards | Attrition | Yes | Synthesis counts that founder as failure |
| Same thread delivered by both arms | Same UTC day | Yes | Both credited, per synthesis |
| Founder withdraws | Data deletion | Partial | Deletion within seven days. Add a deletion log entry. Task T2. |

### Section 5 · Quality

Strategy-only: no code to assess. Over-engineering risk: building a scheduler or scraper before the pilot. The plan excludes it. Under-engineering risk: an untested sheet with no fixed columns. Task T2 fixes the columns.

### Section 6 · Test review

| New thing | Test type | Happy path | Failure path | Edge |
|---|---|---|---|---|
| Landing page | Manual system check | Renders card, toggle, inert CTA | Network blocked: no request attempted | Scripts off, narrow screen, keyboard only |
| Claim checklist | Review | Every sentence maps to a source | Banned word present | A number without a date |
| Pilot sheet | Dry run without participants | Case 8 replay yields "suppress" and "review" | Source down shows a gap row | Cross-post merges once |
| Stopping rule | Tabletop | Each synthesis branch reachable with PILOT-ECON | Zero baseline handled | Tie fails |

Assertion check: "the landing makes zero network requests" rejects any page that loads a font. `no_claim`: says nothing about founders' interest. "Replay yields both branches" rejects a static answer. `no_claim`: live source behavior (synthetic events). A green result at 2am Friday: the page opens offline with all claims sourced. Hostile QA test: find any sentence implying customers or results.

### Section 7 · Performance

The landing is static, under 100 KB, with no slow path. The pilot's limit is operator time: 5 cards per arm per day across five founders means up to 25 C cards a day. That limit bounds the economics question. It is not a technical constraint.

### Section 8 · Observability

The pilot ledger is the observability layer. Each card row records arm, source, check timestamp, operator minutes per step, founder label and label time. A daily row records each source check with success or failure. The landing deliberately has no analytics, so it cannot produce traction metrics. Runbook: when a source fails, record the gap, notify the owner and continue. When the operator misses a day, both arms record zero.

### Section 9 · Deployment and rollout

```
local file --> /plan-design-review --> /plan-eng-review --> owner decision on hosting (not in scope)
rollback: delete or revert the file; no users, data or state to migrate
```

No migrations, flags or environments. Post-deploy check: open the page offline and run the claim checklist.

### Section 10 · Long-term trajectory

Debt: six unmerged studies feed this review through pinned links, and their counts can change. Reversibility: landing 5/5, bundle stop 4/5, pilot amendments 5/5. Path dependency: low. The sheet's columns become the data model if the queue is later automated, so fix them carefully in T2. A new engineer in a year needs this file, the synthesis and the replay.

### Section 11 · Design and UX (landing)

```
[Hero: the job] -> [Example card, 30 Nov 2026] -> [Toggle: simulated day 3 -> resurface | close]
      -> [What it never does] -> [Free alternatives] -> [Status: no customers] -> [Inert CTA -> notice]
```

| Feature | Loading | Empty | Error | Success | Partial |
|---|---|---|---|---|---|
| Page | None (static) | n/a | n/a (no network) | Renders all sections | Scripts off: both branches stacked |
| CTA | n/a | n/a | n/a | Notice "Nothing was sent" | n/a |

AI-slop risk: generic hero copy and invented social proof. The checklist forbids both. Accessibility: semantic headings, readable contrast, keyboard-operable toggle. Mobile: a single column. The emotional arc is recognition ("that is my Tuesday"), trust ("it shows what it does not know"), then a low-pressure next step. Recommended: run `/plan-design-review` on this specification before building.

## Outside voice

Unavailable. `codex_reviews` is not disabled. The preflight detected Claude Code as the harness (`CODEX_MODE: under_current_harness`). On this host the skill prescribes the unavailable path without a native subagent, and the owner excluded extra agents. Fix: run the review from a Codex session with gstack installed for Codex, or ask the owner to allow an outside reviewer. Missing outside coverage counts as no review, never a clean one.

## NOT in scope

**Cut (rejected, no TODO):** the $19 three-module subscription and all tiers. Generic relevance ranking and mixed feeds. Automatic drafts, posting, voting and direct messages. Delegated distribution. The local landing is never a priced smoke test or validation.

**Deferred (postponed, recorded here because TODOS.md writes are out of scope):**

| Item | Reason | Revisit when |
|---|---|---|
| Monitor: mention label, feed, sentiment | No standalone demand | Pilot founders repeatedly ask for mentions |
| Showcase: consent record, widget, $12 offer | 4/15 publish, separate buyer untested | A separate publisher study is approved |
| Messenger delivery, scrapers, paid APIs, billing | Not needed for the test. Source rights unresolved. | Pilot passes value and payment |
| Hosting or publishing the landing | No external actions now | Owner approves after design and engineering review |
| Free template publication | Stop-branch outcome | Pilot fails value or payment |

## What already exists

No application code. Reused: the frozen request set and reference decisions, the neutral review form, the nine cues, the six-branch replay, Prompt C, the evidence codes, the cost model and the source-access rules (see [Step 0B](#step-0b--what-already-exists)). Nothing is rebuilt.

## Dream state delta

After this plan: one job, one artifact and one test ready for approval. Still missing for the 12-month ideal: any founder's rating, a live comparison against a free setup, measured operator minutes and any payment. The landing moves design forward. It moves evidence nowhere.

## Error and Rescue Registry

| Capability | Failure mechanism | User impact | Safeguard | Verification owner |
|---|---|---|---|---|
| Landing | External request | Prohibited external action | Zero-request rule | Engineering: load with network blocked |
| Landing | Overclaim or implied endorsement | Misleading page | Claim checklist, neutral label | Design review |
| Landing | CTA looks live | Visitor thinks they signed up | Inert notice | QA |
| Queue C | Source down or rate-limited | Silent zero | Gap row, last success shown | Operator |
| Queue C | Thread changed or decided | Stale advice | Change check before delivery | Operator |
| Queue C | Unsupported product claim | Wrong answer, founder fails | Evidence code per claim | Operator, founder |
| Queue C | Duplicate or cross-post | Double count | Canonical thread key | Analyst |
| Pilot | Arm leakage | Biased result | Separate people and accounts, pooled hidden cards | Research lead |
| Pilot | Group-only founders cannot win the timeliness arm | False "value failure" | PILOT-ELIG subgroup | Research lead |
| Pilot | Operator cost exceeds contribution in every case | Build branch unreachable | PILOT-ECON step minutes | Owner |

## Failure Modes Registry

```
  CODEPATH (capability) | FAILURE MODE              | RESCUED? | TEST?        | USER SEES?            | LOGGED?
  ----------------------|---------------------------|----------|--------------|-----------------------|--------
  landing               | external request          | planned  | planned T1   | nothing (silent)      | no
  landing               | overclaim                 | planned  | checklist T1 | misleading copy       | n/a
  landing               | CTA looks live            | planned  | planned T1   | inert notice          | n/a
  queue C               | source down               | planned  | dry run T2   | gap row               | yes
  queue C               | stale thread              | planned  | replay T2    | close/resurface       | yes
  queue C               | unsupported claim         | planned  | dry run T2   | fail rule             | yes
  queue C               | duplicate                 | planned  | dry run T2   | merged card           | yes
  pilot                 | arm leakage               | planned  | unknown      | silent                | unknown
  pilot                 | group-only founders       | amended  | tabletop T3  | subgroup report       | yes
  pilot                 | build branch unreachable  | amended  | tabletop T3  | hold decision         | yes
  pilot                 | withdrawal deletion missed| partial  | none         | silent                | add T2
  pilot                 | recruitment < 5           | yes      | n/a          | reported failure      | yes
```

No row has RESCUED=N, TEST=N and a silent result together, so there are **0 open critical gaps**. Three silent rows depend on planned safeguards that nobody has verified: external request, arm leakage and withdrawal deletion.

## Diagrams

Produced above: system architecture (Section 1), data flow with shadow paths (Section 4), error flow (shadow paths in Section 4), deployment sequence and rollback (Section 9), landing user flow (Section 11). The card state machine:

```
NEW --fit check--> REVIEW | CHECK (missing info) | SKIP (reason)
CHECK --buyer clarifies, fits--> REVIEW        CHECK/REVIEW --buyer chose other--> CLOSED_DECIDED
REVIEW --founder label--> WOULD_ANSWER | KNOWN | IRRELEVANT | TOO_LATE
any open --thread deleted/locked--> CLOSED_UNAVAILABLE
CLOSED_* --new event on same canonical thread--> REVIEW (once)
invalid: any state -> POSTED (no posting exists); SKIP -> WOULD_ANSWER without a new event
```

**Stale diagram audit.** This file had no earlier diagrams on `main`. Diagrams in the historical `dde4b00` review describe a support-question product and are superseded.

## Evidence, assumptions, pending decisions and risks

| Type | Items |
|---|---|
| Evidence (measured or documented) | 0/30 HN recurrence. 8/100 versus 1/100 Ask HN. 0/15 core spend. 2 manual reply-linked sales. 136 Reddit requests, 22 in publishing. 19/22 and 21/22 exposed agreement. 106/128 repeats suppressed equally. Bazzly $49,537 MRR on 14 Dec. $10.35 base renewal at $19. |
| Assumptions | Founders value saved review minutes. Group-channel founders can supply links in time. The case 8 card format transfers to other categories. Five founders can detect only a large effect. |
| Pending owner decisions | PILOT-RUN. Ratification of every delegated row, especially SCOPE-BUNDLE, which reverses the pricing brief. The Part 1.4 comparator ruling (Hootsuite or Sprout), from the synthesis. |
| Risks | Recruitment failure (P1). A structural value failure without PILOT-ELIG (P2). An economics hold (P4). Source access (Reddit commercial terms). The landing being read as validation. Six unmerged studies changing counts. |

## Implementation Tasks

Strategy-only: each task names the next action and owner. Files are to be decided unless known. JSONL task output is **not persisted**, because the owner limited repository writes to this file.

- [ ] **T1 (P1, human: ~4h / CC: ~30min)** — Landing — Build the local English Discover prototype to the specification above
  - Surfaced by: APPROACH-1 (delegated), Sections 3, 4 and 11
  - Files: to be determined by `/plan-eng-review`
  - Verify: open with the network blocked and confirm zero requests. Run the claim checklist. Test keyboard use, scripts off and a narrow screen.
- [ ] **T2 (P2, human: ~2h / CC: ~20min)** — Pilot sheet — Fix the columns: canonical thread, arm, source check log, per-step minutes, label, deletion log. Dry-run on case 8 with no participants.
  - Surfaced by: Sections 4 and 8, PILOT-ECON
  - Files: to be determined
  - Verify: the replay of case 8 yields "suppress" and "review", and a duplicate merges once.
- [ ] **T3 (P1, human: ~1h / CC: ~10min)** — Protocol — Apply PILOT-ELIG and PILOT-ECON to the synthesis text in PR #28 or a follow-up Issue
  - Surfaced by: P2, P4
  - Files: `docs/product/research-synthesis.md` on its own branch
  - Verify: tabletop each stopping branch and confirm each is reachable.
- [ ] **T4 (P1, owner)** — Run `/plan-design-review`, then `/plan-eng-review`, on this file before building T1
  - Surfaced by: Section 11, review chaining
  - Verify: both review reports exist.
- [ ] **T5 (P3, owner)** — Decide PILOT-RUN after the deadline: recruitment, consent wording, charge, start date
  - Surfaced by: ledger
  - Verify: the owner's answer is recorded in the Issue.

_No new tasks from Sections 5, 7 and 10._

## Completion Summary

```
  +====================================================================+
  |            MEGA PLAN REVIEW — COMPLETION SUMMARY                   |
  +====================================================================+
  | Mode selected        | SCOPE REDUCTION (delegated)                 |
  | System Audit         | docs only, no code; 7 unmerged PRs pinned   |
  | Step 0               | Q0 skip office-hours; C + local landing     |
  | Section 1  (Arch)    | 2 issues found (operator SPOF, pool slack)  |
  | Section 2  (Errors)  | 10 error paths mapped, 0 GAPS open          |
  | Section 3  (Security)| 6 issues found, 0 High severity likely      |
  | Section 4  (Data/UX) | 6 edge cases mapped, 2 unhandled -> T1, T2  |
  | Section 5  (Quality) | 1 issue found                               |
  | Section 6  (Tests)   | Diagram produced, 0 gaps beyond T1-T3       |
  | Section 7  (Perf)    | 0 issues found                              |
  | Section 8  (Observ)  | 1 gap found (landing has no metrics, by design) |
  | Section 9  (Deploy)  | 1 risk flagged (hosting needs approval)     |
  | Section 10 (Future)  | Reversibility: 4/5, debt items: 2           |
  | Section 11 (Design)  | 3 issues (slop, endorsement, no-JS)         |
  +--------------------------------------------------------------------+
  | NOT in scope         | written (10 items)                           |
  | What already exists  | written                                     |
  | Dream state delta    | written                                     |
  | Error/rescue registry| 10 rows, 0 CRITICAL GAPS                    |
  | Failure modes        | 12 total, 0 CRITICAL GAPS                   |
  | TODOS.md updates     | 0 items (writes out of scope; deferrals in file) |
  | Scope proposals      | n/a (REDUCTION: 7 dispositions, delegated)  |
  | CEO plan             | skipped by mode                             |
  | Outside voice        | Claude Code outside review: unavailable     |
  | Lake Score           | N/A                                         |
  | Diagrams produced    | 6 (arch, data, state, error, deploy, flow)  |
  | Stale diagrams found | 0 (historical review superseded)            |
  | Unresolved decisions | 3 (listed below)                            |
  | Reality rows         | 7/7 rows (PLAN_REALITY not run), 3 unverified |
  +====================================================================+
```

## Unresolved Decisions

1. **PILOT-RUN.** The owner must approve recruitment, consent wording, any charge and the start date. This cannot be delegated.
2. **Ratify delegated decisions.** APPROACH-1, MODE, SCOPE-BUNDLE, SCOPE-MONITOR, SCOPE-SHOWCASE, SCOPE-DRAFTS, PILOT-ELIG and PILOT-ECON. SCOPE-BUNDLE reverses the owner's earlier $19 Starter selection.
3. **Part 1.4 comparator.** Whether Hootsuite or Sprout Social counts for market pain mining, as raised in the synthesis.

## GSTACK REVIEW REPORT

| Review | Trigger | Why | Runs | Status | Findings |
|--------|---------|-----|------|--------|----------|
| CEO Review | `/plan-ceo-review` | Scope & strategy | 1 | ISSUES OPEN | mode: SCOPE_REDUCTION, 0 critical gaps |
| Outside Review | Claude Code outside review (default-on) | Independent 2nd opinion | 1 | unavailable | Harness mismatch and no native fallback on this host; no completed external review |
| Eng Review | `/plan-eng-review` | Architecture & tests (required) | 0 | — | — |
| Design Review | `/plan-design-review` | UI/UX gaps | 0 | — | — |
| DX Review | `/plan-devex-review` | Developer experience gaps | 0 | — | — |

- **OUTSIDE COVERAGE:** Claude Code outside review, plan-review phase, unavailable. No external or native reviewer completed. Not a clean review.
- **VERDICT:** No review is CLEAR. CEO review recorded with delegated decisions. Eng review required.

**UNRESOLVED DECISIONS:**
- PILOT-RUN: owner approval of recruitment, consent wording, charge and start date
- Owner ratification of the delegated decisions, especially SCOPE-BUNDLE
- Part 1.4 comparator ruling for market pain mining
