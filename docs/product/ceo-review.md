# earsburning · CEO review, Part 1.2 (interactive revision)

15 December 2026 · Issue #29 · PR #32 · gstack `/plan-ceo-review` · SELECTIVE EXPANSION · strategy-only · owner present

The owner confirmed D1–D13. This revision supersedes the provisional review. It authorizes planning only.

**Evidence and review inputs**

[Office hours](office-hours.md) · [Interview synthesis](cusdev-synthesis.md) · [Case 8](publishing-alerts/screen.csv) · [Product facts](publishing-alerts/README.md#product-evidence) · [Provisional review](https://github.com/dystrophyless/earsburning/blob/bf9d04dc79b2b14c57b9073d9bc1407a8ac5cd17/docs/product/ceo-review.md) · [Research synthesis](https://github.com/dystrophyless/earsburning/blob/84dffeb0efe49bf1b5a70a301c7a7f9efde7d529/docs/product/research-synthesis.md) · [Draft comparison](https://github.com/dystrophyless/earsburning/blob/afd326da711140164485171cdfd1db90f7606881/docs/product/kill-the-prompt/queue.md) · [Source restrictions](https://github.com/dystrophyless/earsburning/blob/f7aa4e40d13a83c8a8867354c167bc80bf20cd8e/docs/product/source-access/replies.md) · [Prototype](https://github.com/dystrophyless/earsburning/blob/d6a60179a730df79b7d6d03b5ce76f55dc7cef07/landing/index.html)

## Terms used in this file

| Term | Meaning | Source |
|---|---|---|
| **Core sample** | The 15 core interviewees. Counts such as 9/15, 5/15, 4/15 and 0/15 describe the whole core sample, not a segment. | [Interview log](cusdev-log.md) |
| **Segment A** | Active manual responders: 9 of the 15 core interviewees who answered a request personally. Five of them recall five or more discussions. | Synthesis lines 91–95 |
| **Segment M** | Potential paying users of small monitoring tools. This is the secondary segment chosen in D1. The D1–D12 question texts called it "B". | D1 |
| Synthesis segment B | Interviewees who abandoned or declined the channel. They are excluded. This is not segment M. | Synthesis line 96 |
| Segment G | Publishers who maintain their own testimonial evidence. They are the Showcase check audience. | Synthesis line 101; D6 |
| Vendor price | The list price a vendor publishes. It is not proof that any buyer paid that amount. | Independent review, finding 1 |

## Review setup

| Item | Value |
|---|---|
| Plan under review | `git show 84dffeb0:docs/product/research-synthesis.md` (Issue #27, PR #28, unmerged) |
| Prior provisional review | `git show bf9d04d:docs/product/ceo-review.md`. Its delegated decisions were reopened. They are history, not approvals. |
| Prototype | `d6a6017` on `issue-31/discover-landing`. Context only. |
| Session | Interactive. The owner answered D1–D13. |
| Depth | Strategy-only. The local prototype exists. There is no production service. |
| Deadline | 17 December 2026, 23:59 Asia/Qyzylorda (UTC+5) |
| Storage | This file, plus the CEO summary in local gstack state. No TODOS.md. Deferrals are listed under NOT in scope. |
| Q0 prerequisite | No gstack design doc. The owner said: "Reuse existing office-hours and research". `/office-hours` was not offered again. |
| Not run by this reviewer | The vendoring-migration prompt, because it needs git mutations. Landscape web search, because the owner said to reuse existing research. Spec review and outside voice, because extra agents and external reviewers were prohibited for this reviewer. |
| Run by the parent | An API check for #23 (PR #24, `docs/product/source-access/replies.md`) and an independent review by a separate Codex agent. That review was not the gstack built-in outside voice. Both were requested in the D12 answer. |

## Pre-review system audit

- `main` holds documentation and research only. Branch `issue-31/discover-landing` adds the local landing at `d6a6017` (11 files, 698 lines). There is no TODOS.md, stash or architecture doc.
- Six studies and the synthesis are unmerged, so their counts can change.
- Retrospective: the HN subscription test (#5) and the Discover ranking (#9) failed their frozen criteria. Later studies narrowed the claims instead of reversing the failures.
- gstack state: no design doc, 0 learnings, cross-project learnings off, brain unreachable.
- UI scope: the landing is accepted scope (D10), so Section 11 applies.

## Decision ledger

| ID and owner | Contract and evidence | Current | Proposed | Status | Exact approval and scope |
|---|---|---|---|---|---|
| Q0 · owner | No design doc | Skip `/office-hours` and reuse existing work | — | approved | Owner's request text, 15 Dec. Admin choice only. |
| TARGET · owner | Synthesis lines 91–103 | **Segment A is primary. Segment M is secondary and is used for a separate check of commercial potential. The two are evaluated separately. Interview findings are never carried over to M. There is no public-sources-only restriction.** | — | approved | D1. Evaluate A and M separately. No public-only restriction was selected. |
| APPROACH · owner | Synthesis lines 127–135; pricing brief line 5 | **All three modules are mandatory in the final product. Staging sets only the build order: Discover, then Monitor, then Showcase. Discover is the core advantage. Each module gets its own demand check. Nothing promises three ready modules at launch.** | — | approved | D2 option D, clarified in D10. Price is separate under D3. |
| PRICE · owner | Pricing brief line 5; synthesis lines 172 and 179; $10.35 contribution | **$19 per product per month is a hypothesis for Discover only. It is tested by payment for a delivered month. Monitor and Showcase have no price. The $39–149 tiers stay deferred.** | — | approved | D3 answer: "$19 for Discover only (recommended)". Confirmed unchanged in the D10 answer. Authorizes no charge, offer or publication. |
| MODE · owner | 0E. The rule recommended HOLD SCOPE. | **SELECTIVE EXPANSION** | — | approved | D4 answer: "SELECTIVE EXPANSION". Admin choice. |
| SCOPE-MONITOR · owner | Synthesis line 124; D2 | **Monitor demand check. The pilot puts a "names the brand" label on each Discover record. Segment A and segment M are reported separately. The check is not a vote on whether Monitor exists.** | — | approved | D5 answer: "Add a Monitor gate now (recommended)". D10 reframed the gate as a demand check. D11 sets what failure means. |
| SCOPE-SHOWCASE · owner | Synthesis line 125; segment G | **Showcase demand check and a separate study outline for segment G. A consent record (quote, byline, destination, withdrawal) is the stage-3 minimum. It is specified, not built. Pilot replies contain no quotes.** | — | approved | D6 answer: "Add a Showcase gate now". D10 reframed it as a demand check. D11 sets what failure means. |
| SCOPE-REPLIES · owner | Queue study, 64 vs 226 words; office hours line 57; #23 | **Target UX: the D9 status line, the original post as is, a text field, a "Generate reply" button that drafts only when pressed, and a separate "Post reply" button. Only an explicit "Post reply" press publishes the current text into the original Reddit discussion under the user's account. The user never has to copy text or switch to Reddit. Nothing is generated or sent in the background. Generation never overwrites the user's own text without consent. Fact checking for generation stays internal. API access and the rights to display and publish are unconfirmed. The local demo sends nothing.** | — | approved | D7 option B, amended before D12 and confirmed in D13. Copy reply is outside the primary path. No live action authorized. |
| SEGMENT-M-CHECK · owner | TARGET; D5; D3 | **A desk-only summary for segment M, built from repo files: TrustMRR snapshots, vendor pages, and complaint studies #17, #19, #21 and #25. No buyer contact. M data is never pooled with A.** | — | approved | D8 answer: "Desk-only B summary". |
| CARD-STATUS · owner | Synthesis line 123; replay case 8 | **One status line above the post. It shows each mandatory requirement with its source, the unknowns, and a "changed since you last looked" badge.** | — | approved | D9 answer: "One status line (recommended)". |
| LANDING-STAGES · owner | D2; d6a6017 | **Each module gets a full landing section with a description and an interface visual. The page clearly separates the local interactive demo (Discover) from mockups of planned functions (Monitor, Showcase). No "Under consideration" wording. No mockup is presented as a working service. No availability dates.** | — | approved | D10 answer: owner chose C, with the D2 clarification. |
| GATE-CONSEQUENCE · owner | D5, D6, D2; synthesis lines 176–185 | **Adaptive development. When demand for a module is weak, revise that module's functionality, positioning and monetization, and keep working on the others. A Discover failure does not block Monitor or Showcase. Results are evaluated per module. Nothing automatically makes a module free or keeps its price.** | — | approved | D11 answer (parent option D). The price that applies after a failure is still **open**. |
| DOCS-APPROVAL · owner | 0H | **Working plan and CEO summary approved (third version)** | — | approved | D12. The owner approved the third revision on 15 December. Proposals remain open. The checkpoint is day 7. |
| POST-SAFEGUARDS · owner | Section 2 gaps; #23 | **Required contract for any future Post reply build. (1) Discover drops threads from the queue in advance when a comment from this account through earsburning is known to be impossible: deleted, locked, and similar. Unknown availability is never shown as confirmed. (2) Monitor shows mentions that are allowed to be viewed, even in threads closed to comments, with sending disabled where it is forbidden. (3) The preview is built into the editor: the current text, the account and the target discussion are visible. No extra confirmation window. (4) Only an explicit Post reply press sends. (5) If access is lost while typing or sending fails, the typed text stays in the field and the reason is explained. (6) Duplicate protection. (7) A visible result, with a link on success. (8) Disallowed sending is disabled. (9) A per-platform emergency kill switch for sending. (10) One test per rule. The demo still sends nothing.** | — | approved | D13 answer, 15 Dec: owner confirmed A with amendments (no separate confirmation window; queue pre-exclusion; Monitor view-only mentions; text kept on failure). Scope: requirements for the future product. |
| PILOT-RUN · owner | Synthesis line 141 | Not authorized | — | unresolved | Not asked. |

**Superseded rules.** D10 and D11 replace every earlier rule that would stop, cancel or remove a module. That includes the bf9d04d deferrals, the synthesis stop branches "ends the paid direction" and "publish the queue rules as a free template", and any reading of D2, D5 or D6 as an inclusion vote. A missing check result for segment M means **no data**. It is not a failure.

## Step 0A · Premise challenge

**Real problem.** Founders who answer tool-choice requests by hand spend attention on noise and on mismatches with their product. Sometimes they act after a thread has already changed. The target outcome is more timely threads they would answer, or the same threads with less review time, compared with their free routine. The pilot measures a proxy, "would answer" labels. It cannot see which replies lead to payments.

**Cost of doing nothing.** Unmeasured. Both self-reported sales from replies came from manual search.

| # | Premise | Evidence | Verdict |
|---|---|---|---|
| P1 | Segment A is the customer | 9/15 of the core sample answered requests. Five recall five or more discussions. 0/15 of the core sample report search spend. | Weak. There is no spare capacity for recruitment. |
| P2 | The service can reach where these buyers ask | S5J, J3N and X4F find requests in groups | Contradicted for 3 of the 5 recallers |
| P3 | The fit check plus memory is the differentiator | Exposed prompt agreement was 19/22 and 21/22. In the replay, every method suppresses 106 of 128 repeats. | The logic is matched by free methods. The offer is the labor. |
| P4 | A concierge can lead to a $19 product | The contribution at $19 is $10.35, which runs out at about $2 an hour of operator time | The build branch is nearly unreachable |
| P5 | Discover is the right job to lead with | Ask HN pairs: 8/100 vs 1/100. No founder has rated a card. | Plausible but unrated |
| P6 | Monitor has demand | 5/15 of the core sample described a mention. Hootsuite complaints: 0/100. Segment M: vendor prices only. | No evidence of demand in the core sample. Segment M is unknown. |
| P7 | Showcase has demand | 13/15 of the core sample handle testimonials and 4/15 publish them. StoryProof shows $5,080 MRR (TrustMRR). | No evidence in the core sample. Segment G is untested. |
| P8 | The deadline artifact means something | A demo built on frozen data | It is a demo only, never validation |

**What the evidence says about payment.** Small monitoring vendors list entry prices of $20–29. TrustMRR shows Xquik at $3,007 MRR (87 subscriptions), RedShip at $675 and Mention Drop at $121 (4 subscriptions). List prices and MRR snapshots do not show what any individual buyer paid or which job they paid for. None of these buyers were interviewed.

**Owner vision against the evidence (recorded).** The owner made all three modules mandatory (D10). The core-sample evidence does not show demand for Monitor or Showcase. The review accepts this as the owner's product decision. It keeps the landing and the checks from turning that decision into a claim of demand.

## Step 0B · Existing assets

Reusable assets: the 22 frozen requests and the 44 reference decisions in `screen.csv`, `review.html`, the nine cues, the six-branch replay, Prompt C, evidence codes P1–P4 and R1–R7, the pricing model, the source-access rules, the API findings from #23, and the `d6a6017` landing (context).

```
REALITY: premise-table finding unverified=3 (labor, founder rating, cost of inaction) research-synthesis.md@84dffeb0:91
REALITY: already-done finding landing exists at d6a6017; FAQ says "never posts" (conflicts with D7) landing/index.html@d6a6017:107
REALITY: surface-check pass plan names no CLI or route research-synthesis.md@84dffeb0:137
REALITY: binding-decisions finding owner $19 Starter kept only for Discover (D3) docs/product/pricing-strategy.md:5
REALITY: numbers pass case 8 = r/digital_marketing, 2026-11-30, P1 P2 per screen.csv docs/product/publishing-alerts/screen.csv:9
REALITY: deferred-asks pass Issue #29 criteria map to sections ceo-review.md@bf9d04d:94
REALITY: pr-count pass one PR #32 for #29 AGENTS.md:1
```

PLAN_REALITY: the check was not run, because its input is a thread-storage file. The rows above were completed by hand.

## Step 0C · Dream state

```
  CURRENT STATE                  THIS PLAN                           12-MONTH IDEAL
  11 studies, 0 users,   --->    three mandatory modules in order;  ---> Discover renewed because it beats
  0 spend in core sample;        $19 Discover hypothesis; per-module      the founder's free setup at a cost
  local Discover demo            demand checks that steer design;         automation can meet; Monitor and
                                 truthful landing; integrations           Showcase shaped by their own checks;
                                 not cleared                              integrations cleared per source
```

## Answered decisions (history)

- **D1 TARGET.** Options were A) Segment A (recommended), B) paid-monitoring switchers, C) A from public sources only. The owner chose both: A primary and M secondary, evaluated separately.
- **D2 APPROACH.** Options were A) Discover only with no price (recommended), B) Discover at $19, C) the $19 suite. The owner chose D: keep all three modules, build them in stages, decide the price separately. D10 clarified that all three are mandatory.
- **D3 PRICE.** Options were A) no price, B) $19 for Discover only (recommended), C) $19 for all stages. The owner chose B.
- **D4 MODE.** HOLD was recommended. The owner chose SELECTIVE EXPANSION.
- **D5 SCOPE-MONITOR.** Adding the check now was recommended. The owner chose it.
- **D6 SCOPE-SHOWCASE.** Deferring was recommended. The owner chose to add the check now.
- **D7 SCOPE-REPLIES.** Cue plus question was recommended. The owner chose an optional draft generated on press. The owner then amended the card (post as is, no cue blocks) and corrected publishing (explicit Post reply). A final clarification after the report confirmed this as target UX only: Copy reply is not primary, and no sending, account connection or real integration is authorized now. It does not answer D8, which stays as recorded (desk-only summary).
- **D8 SEGMENT-M-CHECK.** A full check was recommended. The owner chose desk-only.
- **D9 CARD-STATUS.** One status line was recommended. The owner chose it.
- **D10 LANDING-STAGES.** One honest line was recommended. The owner chose three full sections and made all three modules mandatory.
- **D11 GATE-CONSEQUENCE.** Order and investment was recommended. The owner chose D, adaptive development.
- **D12 DOCS-APPROVAL.** Not approved twice. First, for the Post reply and subreddit correction. Second, to wait for the API check and the independent review. Approved on the third version.

## Integration of the API check and the independent review

### API check (#23, PR #24, `docs/product/source-access/replies.md`, relayed by the parent)

No integration is cleared for launch. No authorized requests were made and nothing was published.

| Source | Reply capability | Blocking condition |
|---|---|---|
| Reddit | `/api/comment` exists | Commercial access, displaying posts, processing for AI, and price all require agreement with Reddit |
| X | Self-serve replies are restricted | A reply, even on an explicit click, is not allowed unless the original author mentioned or quoted the replying account |
| Threads | Searching other people's posts needs app review | Replying needs `basic`, `content_publish` and `manage_replies`, plus `keyword_search` or `manage_mentions` for another account's root post |
| Bluesky | Authorized replies set `parent` and `root` | Search returned 403 in earlier checks |

**Effect.** D7 stays the target UX. Post reply and showing posts as is are **design targets with no cleared source**. The landing must not imply live posting or live coverage of any source.

### Independent review (separate Codex agent, run by the parent)

| # | Finding | Disposition |
|---|---|---|
| 1 | Separate the segment labels. 9/15, 5/15 and 4/15 describe the whole core sample. D1's "B" (potential monitoring payers) is not #27's "B" (channel abandoned). Vendor prices are not actual payments. | **Applied as a factual correction.** See Terms. Segment M renamed. Wording fixed throughout. No decision changed. |
| 2 | Mark the old D2/D5/D6 stop and cancel rules as superseded by D10–D11. No data for M is not a failure. Zero useful cards by day 7, with the protocol followed, is a value failure. The price after a failure is open. | **Applied.** See Superseded rules and the protocol text. The day-7 rule was already in the synthesis. Under D11 it now triggers a Discover revision, not a stop. |
| 3 | Local demo truthfulness. Show case 8 as a clearly marked paraphrase with a link until permission to show the original exists. Instead of "Fits 2/2", show the 15-account capacity, with budget and volume unknown. The decision happens on day 4, using events from days 2–3. Use a prepared Generate reply example. Post reply sends nothing. The real FAQ in d6a6017 says "never posts". The pilot has no app, so clicks and edits are unmeasured; rate the card before any draft. Don't present proposals as approvals. | **Applied as corrections to the landing spec and the protocol text.** The card diagram is fixed. D13 subsequently made the amended safeguards mandatory. |

## Working plan (amended by D1–D11, the D7 corrections and the D12 review inputs)

**In one line.** earsburning is a three-module product built in order: Discover, then Monitor, then Showcase. Discover leads for segment A, with a $19 price hypothesis. Each module has a demand check that steers its design, positioning and monetization, and never removes it. Before 17 December the deliverables are this decision record, amended protocol text, a desk summary for segment M, and a landing spec for #31. None of them validates anything.

### Accepted scope

| # | Item | Audience | Answer |
|---|---|---|---|
| S1 | Segment A is primary. Segment M is secondary, evaluated separately. No public-sources-only restriction. | A, M | D1 |
| S2 | Three mandatory modules, built in the order Discover, Monitor, Showcase. No launch promise for all three. | all | D2, D10 |
| S3 | $19 per product per month for Discover only, tested by payment for a delivered month | A | D3 |
| S4 | Monitor check: a "names the brand" label on every Discover record in the pilot. Segment M is described only by desk evidence. | A; M by desk only | D5, D8 |
| S5 | Showcase check: a segment G study outline. The consent record is specified as the stage-3 minimum. | G | D6 |
| S6 | Card (target UX; final D7 clarification has priority; Copy reply is not the primary path; no account connection or integration authorized now): status line, post as is (link-only where display isn't permitted), text field, Generate reply on press, Post reply on press to the original Reddit discussion under the user's account. No copy-and-switch step, no background generation or sending, no overwrite without consent, internal fact check. No source is cleared. | A | D7 + corrections, D9 |
| S7 | Desk-only summary for segment M | M | D8 |
| S8 | Landing: a full section per module. The Discover demo is clearly separated from the Monitor and Showcase mockups. | all | D10 |
| S9 | Adaptive consequence for each module's check | all | D11 |
| S10 | Post reply contract for any future build: drop known-uncommentable threads in advance, never show unknown as confirmed; Monitor shows viewable mentions with sending disabled where forbidden; preview inside the editor (text, account, target thread) with no extra confirmation window; send only on explicit press; keep the text and explain on lost access or failure; duplicate protection; visible result with link; disable disallowed sending; per-platform kill switch; one test per rule | A, M (Monitor view) | D13 |

### Card (target UX) and the demo variant

```
TARGET UX (no source cleared)                         LOCAL DEMO (#31, sends nothing)
+---------------------------------------------------+ +---------------------------------------------------+
| Status: capacity 15 accounts fits $39 tier [P1,P2]| | same status line (frozen case 8)                  |
|         budget ? · weekly volume ? · changed: yes | |                                                   |
+---------------------------------------------------+ +---------------------------------------------------+
| Original post as is (permitted sources only;      | | "Paraphrase of a public post" label + link to     |
| link-only for private groups / no display right)  | | r/digital_marketing, 30 Nov 2026 (screen.csv)     |
+---------------------------------------------------+ +---------------------------------------------------+
| [ text field ]  [Generate reply]  [Post reply]    | | [ text field ] [Generate reply] -> prepared       |
|  generate: on press, never overwrites own text    | |  example draft;  [Post reply] -> "Demo: nothing   |
|  post: on press, current text -> original thread  | |  was sent"                                        |
|  under the user's account; no background send     | |                                                   |
+---------------------------------------------------+ +---------------------------------------------------+
| Day-4 view: decision from day-2/day-3 events      | | Toggle: "simulated" day 2-3 branches -> day 4      |
|  (resurface once | close quietly)                 | |  resurface | close                                 |
+---------------------------------------------------+ +---------------------------------------------------+
```

### Landing specification changes for #31 (d6a6017 is context)

1. Replace the FAQ answer "earsburning never posts, votes or sends private messages on your behalf" (`landing/index.html:107` at d6a6017). New meaning: the founder writes the reply, optionally starting from a draft generated on request. The founder publishes it by pressing Post reply under their own account. earsburning never votes, sends messages, or posts without that press. In this demo Post reply sends nothing. Live posting is not available.
2. **Discover section (local interactive demo).** Use case 8 as a clearly labelled paraphrase, with a link to the original r/digital_marketing post of 30 November 2026. Keep the paraphrase until permission to show the original exists. The status line shows the 15-account capacity against the $39 tier [P1, P2], with budget and weekly volume unknown. Do not write "Fits 2/2". The day-2 and day-3 branches are labelled "simulated", and the decision is shown on day 4. Generate reply shows a prepared example. Post reply shows "Demo: nothing was sent".
3. **Monitor and Showcase sections.** Each has a description and a static interface mockup, visibly labelled as a mockup of a planned function. No "Under consideration", no dates, no working-service implication, no price.
4. **Price.** "$19 per product per month for Discover" may appear only as a proposed price.
5. **Coverage.** No source is promised. Reddit, X, Threads and Bluesky access are not cleared (#23).
6. Unchanged from bf9d04d: zero network requests, inert CTA, no logos or testimonials, no customer or revenue counts, neutral Post Bridge label, banned words, the status "Pilot proposal. No customers yet. Recruitment has not started."

### Protocol amendments (text only; the pilot is still unauthorized)

- **Eligibility.** Segment A only. Group-channel founders are allowed. Their threads use the link-only card.
- **No app in the pilot.** Founders post the way they do today. Composer use, Generate reply presses, edits and Post reply are **unmeasured**. The founder labels each card before seeing any draft.
- **Logged per card:** arm, source, check time, status-line values, founder label, label time, and operator minutes per step.
- **Claims.** The unsupported-claim rule covers status lines and any concierge-prepared draft.
- **Monitor label.** Recorded on every Discover record.
- **Stopping rule under D11.** Branches that "end the paid direction" or "publish a free template" now read "revise Discover's functionality, positioning and monetization; Monitor and Showcase continue in order". Day 7 with zero useful cards across active founders, with the protocol followed, is a **value failure**. Recruitment failure, attrition and lost source days are unchanged. **The price after a failed payment test is open** and must be fixed before day one.
- **Segment M.** No pilot data. The desk summary is descriptive. Missing M data is not a failure.

### Proposals (not approved)

- Post reply safeguards: **resolved by D13** (now S10).
- Time-box each D11 revision and re-check it against the same frozen check, so revisions can't loop indefinitely.
- Composer gaps from Section 4: keep an unsent draft per card when the founder navigates away; refresh the status line during typing without touching the text. These go to `/plan-eng-review`.

### Open items

- The segment M side of the Monitor check has no live data source (D5 × D8).
- No source is cleared for display or publishing (#23).
- The price after a failed payment test is open (D11).
- Threshold values for the Monitor and Showcase checks are not set.
- PILOT-RUN is not authorized.

## NOT in scope

| Item | Disposition | Reason / answer |
|---|---|---|
| Background or scheduled sending, voting, direct messages | Cut | D7 corrections: publish only on an explicit Post reply press |
| Background draft generation | Cut | D7 |
| Connecting user accounts or any real integration now | Deferred | Final D7 clarification: target UX only; access and permissibility need a separate check (#23) |
| Live posting in the local demo or in the concierge pilot | Cut | D12 correction; the pilot has no app |
| Delegated distribution (Bazzly-style) | Cut | Synthesis |
| Generic relevance scores, mixed-source feeds | Cut | Synthesis; Ask HN 8/100 vs 1/100 |
| Interviews or a priced test with segment M buyers | Deferred | D8 |
| Prices for Monitor and Showcase; the $39–149 tiers | Deferred | D3 |
| Source integrations, scrapers, paid APIs, billing, messenger delivery | Deferred | #23 cleared nothing; owner constraints |
| Hosting or publishing the landing; outreach, recruitment, charges | Deferred | Owner constraints; PILOT-RUN |
| Stop or removal of any module | Superseded | D10, D11 |

## Step 0I · Temporal interrogation

This covers the deadline work (documents and the landing spec) and the first build of Discover after the deadline. Effort is given as human team / CC + gstack.

| When | Question the implementer will hit | Status |
|---|---|---|
| Hour 1 (foundations) | Which source does Discover read first, given that none is cleared (#23)? | **Feasibility blocker for any live build.** It is not a blocker before 17 Dec, because the deadline work is documents and a local demo only. Owner: source access, #23. |
| Hour 1 | What does "fits" mean? Requirements come from product evidence codes. | Settled: claims cite evidence codes (bf9d04d, carried) |
| Hours 2–3 (core logic) | What is the canonical thread key across reposts and cross-posts? | Carried from the synthesis: one record per product and canonical thread |
| Hours 2–3 | When does a closed card resurface? | Settled by replay case 8: once, on a material change, read at day 4 |
| Hours 4–5 (integration) | What does Post reply do when the token is expired, the thread is locked, the comment is removed or a call is rate-limited? | Pending. See Section 2. |
| Hours 4–5 | Where does generation get its facts, and how is a draft prevented from adding an uncited claim? | Settled at the policy level (internal fact check, D7). Mechanism pending for `/plan-eng-review`. |
| Hour 6+ (polish and tests) | How do we prove that Generate reply never overwrites the user's text? | Test required (Section 6) |
| Hour 6+ | Threshold values for the Monitor and Showcase checks; the price after a failed payment test | Pending owner decisions before pilot day one. They do not block the 17 Dec deliverables. |

Effort until 17 Dec: integrating this file into #29 takes about 1 hour for a human, or about 15 minutes with CC. The #31 landing changes take about 3 hours for a human, or about 30 minutes with CC.

## Review sections

### Section 1 · Architecture (strategy level)

```
                  +--------------------------- earsburning (target) ---------------------------+
 product facts -->| evidence codes (P*, R*)                                                    |
 (founder)        |        |                                                                   |
                  |        v                                                                   |
 sources -------->| Discover: fetch -> canonical thread -> fit/status -> card queue (cap)       |
 (none cleared,   |        |                                   |                               |
  #23)            |        +--> brand label (Monitor check)    +--> composer --Generate--> LLM  |
                  |                                            |        (internal fact check)  |
                  |                                            +--Post reply--> source API ----+--> original thread
                  |  later: Monitor (stage 2), Showcase (stage 3: consent record)               |   (user's account)
                  +----------------------------------------------------------------------------+
 LOCAL DEMO (#31): frozen case 8 paraphrase + simulated days 2-3 + prepared draft; zero network
 PILOT (unauthorized): sheet + operator, no app; founder posts as today
```

| Concern | Finding |
|---|---|
| New coupling | Post reply couples the product to each platform's write API and terms. This is new, compared with a read-only queue. |
| Single points of failure | Source access (none cleared), the concierge operator in the pilot, and the LLM endpoint for Generate reply |
| Security boundary | The user's OAuth token for posting becomes a high-value secret. That is a new surface. |
| Scale | Not a constraint before the pilot. Operator time is the limiter, as with the $10.35 economics. |
| Rollback | Demo: revert the file. Product: Post reply needs a kill switch per source. Pending for eng review. |
| Value test for this file | The owner, #29 and `/plan-eng-review` use it. It retires once eng review accepts or replaces it. |
| Platform potential | The canonical-thread record serves Discover, Monitor (brand label) and Showcase (consent record). That is coherent with D10. |

No new owner decision. The coupling and the token risk carry into Sections 2–3.

### Section 2 · Error and rescue map (capability level)

```
  CAPABILITY / CODEPATH     | WHAT CAN GO WRONG                          | CLASS (capability)     | RESCUED?  | USER SEES
  --------------------------|--------------------------------------------|------------------------|-----------|---------------------------
  Source fetch              | access revoked / 403 / rate limit          | SourceUnavailable      | planned   | gap row + last success
  Source fetch              | thread deleted or locked                   | ThreadUnavailable      | planned   | card closed "unavailable"
  Status line               | requirement has no evidence code           | UnsupportedClaim       | planned   | "unknown", never "fits"
  Generate reply (LLM)      | timeout / refusal / empty / malformed      | GenerationFailed       | GAP       | ? (must not touch text)
  Generate reply (LLM)      | draft adds an uncited product claim        | HallucinatedClaim      | policy    | ? (internal check, D7)
  Generate reply            | user already typed text                    | OverwriteRisk          | approved  | consent prompt (D7)
  Post reply                | double press / retry after timeout         | DuplicatePost          | GAP       | two public comments
  Post reply                | token expired / revoked                    | AuthExpired            | GAP       | ?
  Post reply                | thread locked, removed, or sub rules block | PostRejected           | GAP       | ?
  Post reply                | X: author did not mention/quote account    | PolicyForbidden        | GAP       | ? (must be disabled)
  Post reply                | link-only private-group card               | NoTarget               | proposal  | button disabled
  Pilot                     | arm leakage, deletion missed, < 5 founders | (bf9d04d, carried)     | planned   | carried
```

**Critical gaps.** Five Post reply rows are unrescued, and each can cause a public action that is wrong or duplicated under the user's own account. The generation-failure row must leave the user's text untouched. The proposals listed in the working plan cover most of these rows, but they are not approved.

**D13 — POST-SAFEGUARDS (answered).** Options: A) Required contract (recommended), B) Defer to eng review, C) Minimal guard. The owner chose A with amendments (see ledger). Effect on the map: every Post reply row is now planned, with a required test. The generation-failure row is covered by rule (5): the user's text is kept and the reason explained. "Hallucinated claim" stays policy-level (internal fact check). The implementation owner must prove a draft cannot add an uncited product claim.

| Capability | Failure | Safeguard (approved unless marked) | Verification owner |
|---|---|---|---|
| Source fetch | revoked, 403, rate limit | Gap row and last successful check (carried) | Eng review |
| Queue | known-uncommentable thread | Dropped in advance; unknown stays "unknown" (D13-1) | Eng review |
| Status line | uncited requirement | "unknown", never "fits" (carried) | Eng review |
| Generate reply | timeout, refusal, empty, malformed | Text kept, reason shown (D13-5) | Eng review |
| Generate reply | uncited claim or injected link | Internal fact check (D7). The mechanism must be proven. | Eng review |
| Generate reply | existing user text | Consent before overwrite (D7) | Eng review |
| Post reply | double press or retry | Duplicate protection (D13-6) | Eng review |
| Post reply | auth lost or post rejected | Text kept and reason explained (D13-5); visible result (D13-7) | Eng review |
| Post reply | forbidden by source rules (X, private groups, closed threads) | Disabled (D13-8); per-platform kill switch (D13-9) | Eng review, #23 |
| Pilot | arm leakage, missed deletion, fewer than 5 founders | Carried from bf9d04d | Research lead |

### Section 3 · Security and threat model

| Threat | Likelihood | Impact | Mitigation in plan |
|---|---|---|---|
| The user's posting token is stolen or misused | Low | High (public posts under their name) | Not specified. The implementation owner must prove least-scope OAuth, encrypted storage, revocation, and a per-platform kill switch (D13-9). |
| Prompt injection in a displayed post steers Generate reply (links, claims) | Medium | Medium | Internal fact check (D7). Preview of the exact text before an explicit press (D13-3, D13-4). The implementation owner must prove a draft cannot add URLs or product claims missing from the evidence codes. |
| Displaying, storing or sending post text to an AI endpoint without platform permission | Medium | High (terms breach, access loss) | No source is cleared (#23). Reddit requires agreement for display and AI processing. Integration is blocked until cleared. |
| Deleted or private content shown after removal | Medium | Medium | Deleted threads are dropped (D13-1). Private groups are link-only. Removal of already shown cards must be proven. |
| The demo implies live posting or real customers | Medium | High (misleading claim) | Landing spec: inert Post reply, paraphrase label, mockup labels, FAQ fix |
| The landing makes network requests | Low | Medium | Zero-request rule (carried) |
| The pilot sheet is exposed | Low | High | Named-account sharing (carried) |

No owner decision is needed. Every High-impact row has either an approved safeguard or an "implementation owner must prove" note.

### Section 4 · Data flow and interaction edge cases

```
INPUT (source item) -> VALIDATE (source cleared? commentable? display allowed?) -> TRANSFORM (canonical thread, status line vs evidence codes, change since last look)
  -> PERSIST (record per product + canonical thread; brand label) -> OUTPUT (card) -> [Generate] -> [Post]
shadow: source not cleared -> no card | deleted/locked -> dropped (D13-1) | display not allowed -> link-only, Post disabled
        unknown commentability -> shown as unknown, never confirmed | duplicate/cross-post -> merge
        generation error -> text kept + reason | post error -> text kept + reason | double press -> one post
```

| Interaction | Edge case | Handled? | How |
|---|---|---|---|
| Generate reply | Field already has text | Yes | Consent before overwrite (D7) |
| Generate reply | Generation fails | Yes | Text kept, reason shown (D13) |
| Post reply | Double press, slow link, retry | Yes | Duplicate protection (D13) |
| Post reply | Access lost while typing | Yes | Text kept, reason explained (D13) |
| Post reply | Thread locked between queue and press | Yes | Visible result with reason, text kept (D13) |
| Composer | Founder navigates away with unsent text | **Gap** | Not specified. Pending for eng review: keep a per-card draft. |
| Card | Thread changes while the founder is typing | **Gap** | Not specified. Pending for eng review: refresh the status line without touching the text. |
| Monitor | Mention in a thread closed to comments | Yes | View-only (D13-2) |
| Demo | Post reply pressed | Yes | "Demo: nothing was sent" |

The two gaps are non-blocking UX choices for `/plan-eng-review`. Neither causes a public action.

### Section 5 · Quality

Strategy-only. Over-engineering risk: D10 makes all three modules mandatory, which could pull Monitor or Showcase work forward before Discover's check reports. D11 allows parallel work, so this risk is accepted. Under-engineering risk: Post reply is the most complex capability, and no source is cleared. It should not start before #23 clears one source.

### Section 6 · Test review

| New thing | Type | Happy path | Failure path | Edge |
|---|---|---|---|---|
| Landing demo | Manual system + `scripts/check-landing.cjs` | Three sections render, demo and mockups labelled | Network blocked: zero requests | Scripts off, keyboard only, narrow screen |
| Demo Post reply | Manual | Shows "nothing was sent" | — | Repeated presses |
| FAQ and claims | Review | Says Post reply posts only on press; demo sends nothing | Any "never posts" or live-posting claim present | Any unlabelled mockup |
| Queue exclusion (D13-1) | Unit / integration (future) | Locked thread is dropped | Unknown status is shown as unknown | Thread locked after queueing |
| Generate reply (D7, D13-5) | Unit (future) | Draft only on press | Error keeps text | Existing text needs consent |
| Post reply (D13) | Integration with a mocked source (future) | One post and a link | Auth lost keeps text | Double press produces one post; disabled where forbidden; kill switch blocks all |
| Pilot sheet | Dry run | Case 8 day-4 decision from day-2/3 events | Source down gives a gap row | Cross-post merges once |

Assertions. "Double press produces one post" rejects two comments; no_claim: real platform idempotency (mocked source). "Generate never overwrites without consent" rejects silent replacement; no_claim: none beyond protects. "Demo sends nothing" rejects any network request; no_claim: founder interest. Friday-2am test: the demo opens offline and every claim maps to a source. Hostile QA: find a sentence implying live posting, customers or coverage.

### Section 7 · Performance

The landing is static. For the future product: Generate reply latency depends on the LLM endpoint, and the press must show progress without blocking the text field. Source rate limits bound queue freshness. Operator time remains the pilot limiter (the $10.35 economics). No issue needs a decision now.

### Section 8 · Observability

Required for the future product: the last successful check per source, kill-switch state per platform, Post reply results (success link or named error) per card, generation failure counts, and queue exclusions with their reason. Pilot: per-card ledger as amended; clicks and edits unmeasured (no app). Runbook: if a platform starts rejecting posts, flip its kill switch, keep users' texts, show the reason. One gap: the plan names these signals but no dashboard. That is deferred to eng review.

### Section 9 · Deployment and rollout

```
landing (local) -> /plan-design-review -> /plan-eng-review -> #23 clears a source -> Discover read-only
   -> Post reply behind a per-platform flag + kill switch (D13-9) -> Monitor (stage 2) -> Showcase (stage 3)
rollback: demo = revert file; Post reply = kill switch per platform (posted comments cannot be unposted)
```

Risk flagged: Post reply is the only one-way action. Turning the flag off stops new posts, but it cannot remove comments already published.

### Section 10 · Long-term trajectory

Reversibility: landing 5/5, pricing hypothesis 4/5, mandatory three-module concept 3/5 (path dependency on roadmap and positioning), Post reply 2/5 (public actions). Debt items: (1) six unmerged studies feed this review through pinned links; (2) D11 revisions have no time box, so the proposal to time-box them stays pending with the owner; (3) source clearance is a hard dependency for every module. Platform potential: the canonical-thread record is shared across all three modules. A new engineer in 12 months needs this file, the synthesis, the replay and #23.

### Section 11 · Design and UX (landing)

```
[Hero: the job] -> [Discover: interactive demo card (status line -> paraphrase + link -> text field -> Generate (prepared) / Post (inert))]
   -> [simulated days 2-3 -> day 4 decision] -> [Monitor: labelled mockup] -> [Showcase: labelled mockup]
   -> [What it never does: vote, DM, post without your press] -> [Free alternatives] -> [Status: no customers] -> [Inert CTA]
```

| Feature | Loading | Empty | Error | Success | Partial |
|---|---|---|---|---|---|
| Discover demo | none (static) | n/a | n/a | Card and toggle work | Scripts off: both branches stacked |
| Generate (demo) | none | n/a | n/a | Prepared example; own text needs consent | n/a |
| Post (demo) | none | n/a | n/a | "Demo: nothing was sent" | n/a |
| Monitor/Showcase mockups | none | n/a | n/a | Visible "mockup of a planned function" label | n/a |

Issues: (1) AI-slop risk in the new sections: generic "coming soon" copy. Banned by D10. (2) Visual mockups can read as live. They need a persistent label on the image itself. (3) The FAQ contradiction at d6a6017 line 107. Recommendation: run `/plan-design-review` on this landing spec before building #31.

## Outside voice

This reviewer did not run an outside voice, because the review assignment excluded additional agents and external reviewer calls for this session. The parent ran an independent review with a separate Codex agent as part of the D12 answer. Its three findings were integrated above as factual corrections, and no decision was reopened. That review is the parent's coverage. It was not run through this skill's outside-voice procedure, so no cross-model comparison is claimed.

## Approval readiness

Checked rows and their answer references: Q0 (owner request), TARGET (D1 + relay), APPROACH (D2 + D10), PRICE (D3), MODE (D4), SCOPE-MONITOR (D5), SCOPE-SHOWCASE (D6), SCOPE-REPLIES (D7 + relay amendment + D12 correction), SEGMENT-M-CHECK (D8), CARD-STATUS (D9), LANDING-STAGES (D10), GATE-CONSEQUENCE (D11), DOCS-APPROVAL (D12, third), POST-SAFEGUARDS (D13). Pending and outside accepted work: PILOT-RUN, the price after a failed payment test, Monitor and Showcase threshold values, the D11 revision time box, and the Section 4 composer gaps.

Approval readiness: PASS

## What already exists

There is no production service. Reused, with nothing rebuilt: the frozen request set and `screen.csv` decisions (case 8 = r/digital_marketing, 30 Nov 2026, P1/P2), `review.html`, the nine cues, the six-branch replay, Prompt C, evidence codes, the pricing model, source-access rules and the API findings from #23, and the local landing at `d6a6017`. The landing's FAQ and card wording must change, per the landing spec above.

## Dream state delta

After this plan, one approved product concept, one price hypothesis, one card UX, a Post reply contract and a truthful demo spec are ready. Still missing for the 12-month ideal: any cleared source, any founder rating, a live comparison against a free setup, measured operator minutes, any payment, and any buyer evidence for segment M or G. The plan moves direction and design forward. It moves evidence nowhere.

## Error and Rescue Registry

See the Section 2 capability table after D13. It has ten rows and 0 open critical gaps. Every Post reply row is planned under the approved D13 contract. None is built or verified.

## Failure Modes Registry

```
  CODEPATH (capability)  | FAILURE MODE                    | RESCUED?        | TEST?          | USER SEES?                 | LOGGED?
  -----------------------|---------------------------------|-----------------|----------------|----------------------------|--------
  landing demo           | network request                 | planned         | planned        | nothing (silent)           | no
  landing demo           | implies live posting/customers  | planned (spec)  | review         | misleading copy            | n/a
  queue                  | known-uncommentable thread      | planned (D13)   | planned        | not shown                  | planned
  queue                  | unknown commentability          | planned (D13)   | planned        | "unknown"                  | planned
  status line            | uncited requirement             | planned         | planned        | "unknown"                  | planned
  generate reply         | failure                         | planned (D13)   | planned        | reason, text kept          | planned
  generate reply         | uncited claim / injected link   | policy (D7)     | unknown        | visible in preview         | unknown
  post reply             | duplicate                       | planned (D13)   | planned        | one post                   | planned
  post reply             | auth lost / rejected            | planned (D13)   | planned        | reason, text kept          | planned
  post reply             | forbidden by source rules       | planned (D13)   | planned        | button disabled            | planned
  composer               | navigate away with unsent text  | GAP (pending)   | none           | text lost                  | no
  pilot                  | arm leakage / deletion missed   | planned         | unknown        | silent                     | unknown
```

0 CRITICAL GAPS: no row combines RESCUED=N, TEST=N and a silent outcome. The composer row is a visible loss, pending for eng review. Three silent rows depend on safeguards nobody has verified: landing network, pilot arm leakage and pilot deletion. The injected-link row needs a test design from `/plan-eng-review`.

## Scope Expansion Decisions

The full record is in the CEO plan at `~/.gstack/projects/dystrophyless-earsburning/ceo-plans/2026-12-15-earsburning-part-1-2-interactive.md`.

- **Accepted:** X1 Monitor check (D5), X2 Showcase check (D6), X3 segment M check in desk-only form (D8), X4 reply help (replaced by D7: Generate reply and Post reply on press), X5 landing stages as full sections (D10).
- **Deferred:** interviews and a priced test with segment M (D8). No TODOS.md writes.
- **Skipped:** none.

## Diagrams

1. System architecture (Section 1)
2. Data flow with shadow paths (Section 4)
3. Card target UX and demo variant (working plan)
4. Error map (Section 2)
5. Deployment sequence and rollback (Section 9)
6. Landing user flow (Section 11)
7. Card state machine:

```
NEW --source cleared & commentable-or-unknown--> QUEUED      NEW --known uncommentable--> DROPPED (D13-1)
QUEUED --founder opens--> REVIEW (status line + post + text field)
REVIEW --Generate (press)--> REVIEW [draft in field; consent if own text]
REVIEW --Post (press, allowed)--> SENDING --ok--> POSTED (link shown)
                                          --fail--> REVIEW [text kept, reason shown]
REVIEW --label--> WOULD_ANSWER | KNOWN | IRRELEVANT | TOO_LATE
any open --thread deleted/locked--> CLOSED_UNAVAILABLE      CLOSED_* --material change--> REVIEW (once)
invalid: QUEUED->POSTED without REVIEW; SENDING twice for the same card+text (D13-6);
         Post on link-only or forbidden card (D13-8); any send while the platform kill switch is on (D13-9)
```

**Stale diagram audit.** The bf9d04d card state machine says "invalid: any state -> POSTED (no posting exists)". It is superseded by D7, the D12 correction and D13. bf9d04d's landing flow ("What it never does: post") is superseded by D10 and the FAQ change. The other bf9d04d diagrams (pilot arms, deployment) are still accurate for the pilot.

## Implementation Tasks

Strategy-only. Each task names the next action and its owner. The JSONL task artifact was **not persisted**: it would be written inside the shared repository checkout, and repo writes are prohibited. `gstack-tasks prior` returned no earlier lists.

- [x] **T1 (P1, human: ~1h / CC: ~15min)** — #29 — Integrate this revised review into `docs/product/ceo-review.md` on `issue-29/ceo-review` (PR #32), replacing the provisional bf9d04d text
  - Surfaced by: the whole review; the parent's request
  - Files: `docs/product/ceo-review.md`
  - Verify: every ledger row cites its D-answer, and the report is the last section
- [ ] **T2 (P1, human: ~3h / CC: ~30min)** — #31 landing — Apply the landing spec changes: FAQ at `index.html:107`, case 8 paraphrase with link, status line with 15-account capacity and unknowns, prepared Generate example, inert Post reply, labelled Monitor and Showcase mockups, proposed $19 for Discover only
  - Surfaced by: D10, D13, independent review finding 3, Section 11
  - Files: `landing/index.html`, `landing/demo.js`, `landing/style.css`, `scripts/check-landing.cjs`
  - Verify: `node scripts/check-landing.cjs`; open offline with the network blocked; hostile read for any live-posting or customer claim
- [ ] **T3 (P1, human: ~1h / CC: ~10min)** — #27 synthesis — Apply the protocol amendments: segment terms, D11 stopping rule, no-app measurement limits, Monitor label
  - Surfaced by: D1, D5, D11, independent review findings 1–2
  - Files: `docs/product/research-synthesis.md` on its own branch
  - Verify: tabletop each stopping branch against D11
- [ ] **T4 (P2, human: ~2h / CC: ~20min)** — Segment M desk summary from repo files (D8)
  - Files: to be determined
  - Verify: every figure is labelled vendor price or TrustMRR snapshot; none is presented as a buyer payment
- [ ] **T5 (P2, human: ~2h / CC: ~20min)** — Showcase segment G study outline and consent-record spec (D6)
  - Files: to be determined
  - Verify: no outreach; withdrawal path specified
- [ ] **T6 (P1 before pilot day one, owner)** — Decide the price after a failed payment test, the Monitor and Showcase threshold values, and the D11 revision time box
  - Verify: answers recorded in the Issue
- [ ] **T7 (P1, owner and engineering)** — Review D13 and Section 3 during engineering review. Require source clearance before implementing live posting.
  - Verify: the eng review report exists; the source agreement is documented
- [ ] **T8 (P2, owner)** — Run `/plan-design-review` on the landing spec before T2 ships
  - Verify: the design review report exists

## Completion Summary

```
  +====================================================================+
  |            MEGA PLAN REVIEW — COMPLETION SUMMARY                   |
  +====================================================================+
  | Mode selected        | SELECTIVE EXPANSION                         |
  | System Audit         | docs only; landing at d6a6017; 7 PRs pinned |
  | Step 0               | D1–D13: A+M, 3 mandatory modules, $19 Disc. |
  | Section 1  (Arch)    | 4 issues found                              |
  | Section 2  (Errors)  | 12 error paths mapped, 6 GAPS -> 0 (D13)    |
  | Section 3  (Security)| 7 issues found, 3 High impact               |
  | Section 4  (Data/UX) | 9 edge cases mapped, 2 unhandled            |
  | Section 5  (Quality) | 2 issues found                              |
  | Section 6  (Tests)   | Diagram produced, 1 gap (injected link)     |
  | Section 7  (Perf)    | 0 issues found                              |
  | Section 8  (Observ)  | 1 gap found (no dashboard named)            |
  | Section 9  (Deploy)  | 1 risk flagged (posts are one-way)          |
  | Section 10 (Future)  | Reversibility: 3/5, debt items: 3           |
  | Section 11 (Design)  | 3 issues                                    |
  +--------------------------------------------------------------------+
  | NOT in scope         | written (10 items)                          |
  | What already exists  | written                                     |
  | Dream state delta    | written                                     |
  | Error/rescue registry| 10 rows, 0 CRITICAL GAPS                    |
  | Failure modes        | 12 total, 0 CRITICAL GAPS                   |
  | TODOS.md updates     | 0 items (writes out of scope)               |
  | Scope proposals      | 5 proposed, 5 accepted (EXP + SEL)          |
  | CEO plan             | written                                     |
  | Outside voice        | this skill: not run (owner); parent Codex review completed, integrated |
  | Lake Score           | N/A (no coverage-scored questions)          |
  | Diagrams produced    | 7 (arch, data, card, error, deploy, flow, state) |
  | Stale diagrams found | 2 (bf9d04d state machine, landing flow)     |
  | Unresolved decisions | 5 (listed below)                            |
  | Reality rows         | 7/7 rows (PLAN_REALITY not run), 3 unverified |
  +====================================================================+
```

## Unresolved Decisions

Every question asked was answered. These choices remain open:

1. **PILOT-RUN.** Recruitment, consent wording, any charge and the start date.
2. **Price after a failed payment test** (D11 left it open). Must be fixed before pilot day one.
3. **Threshold values** for the Monitor and Showcase demand checks.
4. **D11 revision time box.** Proposed, not approved.
5. **Part 1.4 comparator ruling** (Hootsuite or Sprout Social), carried from the synthesis.

## Next steps

First run interactive `/plan-design-review` on this revision, then `/plan-eng-review`. The abbreviated [earlier reviews](https://github.com/dystrophyless/earsburning/pull/33) cover the previous scope. Run counts below refer to this revision only.

## GSTACK REVIEW REPORT

| Review | Trigger | Why | Runs | Status | Findings |
|--------|---------|-----|------|--------|----------|
| CEO Review | `/plan-ceo-review` | Scope & strategy | 1 | ISSUES OPEN | 5 proposals, 5 accepted, 0 deferred |
| Outside Review | Independent Codex agent run by the parent (not this skill's outside voice) | Independent 2nd opinion | 1 | completed (parent) | 3 findings; 3 resolved as factual corrections; 0 unresolved |
| Eng Review | `/plan-eng-review` | Architecture & tests (required) | 0 | — | — |
| Design Review | `/plan-design-review` | UI/UX gaps | 0 | — | — |
| DX Review | `/plan-devex-review` | Developer experience gaps | 0 | — | — |

- **OUTSIDE COVERAGE:** This skill's outside voice was not run, because the review assignment excluded additional agents and external reviewer calls for this reviewer. The parent ran a separate Codex review and an API check (#23), relayed with the D12 answer. Three findings were integrated. No cross-model comparison was run by this skill.
- **VERDICT:** No review is CLEAR. CEO review recorded with owner decisions D1–D13. Eng review required.

**UNRESOLVED DECISIONS:**
- PILOT-RUN: recruitment, consent wording, charge and start date
- Price after a failed Discover payment test
- Threshold values for the Monitor and Showcase demand checks
- D11 revision time box (proposed, not approved)
- Part 1.4 comparator ruling (Hootsuite or Sprout Social)
