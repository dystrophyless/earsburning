# EarsBurning · Product brief for customer discovery and demand tests

12 December 2026 · [Issue #5](https://github.com/dystrophyless/earsburning/issues/5) · Track A · Working hypothesis, before V1

**EarsBurning helps a small SaaS team find public questions worth answering and return to the right people when a fix ships.** A founder opens a short list of conversations, sees why each one needs attention and can go back to the source. If the team promises a fix, the same conversation comes back when the team can act.

Use this brief internally for sections 1.3 and 1.4. Keep the product description and pricing out of the discovery portion of interviews. The [approved memo](../memos/earsburning.md) approved a research test. [Office Hours](office-hours.md) records the result. No customer, price, platform integration or V1 feature has been validated yet.

## Who has the problem?

The first prospective buyer is a founder of a small B2B software company selling an API, developer tool or other self-service product. The person handling public questions might be that founder, a developer or a support lead. Record who could authorize a purchase separately from who replies.

Look for teams that recently shipped a change or launched a product and handled external feedback in public. Include teams whose current process works well. Recruiting only people who say they missed a message would bias the result. A team with no recent public conversations is a useful boundary case for the broader idea.

| Moment | What might go wrong | Existing alternative to investigate | What would weaken the case |
|---|---|---|---|
| Someone reports a blocker without tagging the company | Nobody sees the question until the user has moved on | Native notifications, saved searches, keyword alerts | The team finds relevant questions quickly and rarely misses one |
| The same issue appears in several threads | People investigate twice or answer a question already resolved | Manual checks, shared inbox, ticket links | The current system already merges reports accurately |
| A developer promises an update | The ticket gets closed and the original user never hears back | Issue tracker, support automation, reminders | The team can trace releases back to every affected conversation cheaply |
| A customer later shares a positive result | The team cannot find a relevant, approved example | Manually maintained quotes, testimonial widgets | Proof is rarely reused or the existing process is sufficient |

These are possible failure modes. A public post without a visible reply does not tell us whether the team missed it, resolved it privately or chose to ignore it.

## One complete example

The following scenario is fictional. Do not count it as interview, demand or usage evidence.

A developer asks in a public discussion why a CSV export drops timestamps. A second user reports the same symptom in a different thread. The founder answers the first person, promises a fix and opens issue 42. A week later the team ships a release.

1. **Find.** The founder enters a domain, confirms product aliases and connects a permitted source or imports links. The first screen shows the last successful check, the interval covered and any inaccessible sources.
2. **Triage.** Two source links appear under one possible export problem. Each keeps its own author, date and reply state. The founder can split an incorrect match. An unrelated request about time zones stays separate.
3. **Decide.** Before alerting, recheck for meaningful replies. A suggestion that merely repeats what the user has tried leaves the question open. If context is missing, show “needs review”. The owner can dismiss a false match or open the original thread and reply.
4. **Remember.** The founder confirms the promise, links issue 42 and names an owner. Someone answers the second thread with a working workaround. That thread can be marked resolved without closing the first.
5. **Return.** When the owner confirms the release contains the fix, the web inbox or Telegram resurfaces the first link with the promise and release reference. Closing a ticket alone is insufficient. The founder posts a follow-up personally and records the outcome.
6. **Optional proof.** If a customer later reports a useful result, the team can request permission for a linked, removable testimonial. Praise never publishes automatically.

A useful alert would read “CSV export fix shipped in 2.4. One person is still waiting for the update you promised. Open the original question.” The owner sees the original text and the evidence for the match. A stale source shows its last check time. It cannot justify an “all clear”.

**First useful moment:** the owner opens a previously overlooked, still-actionable conversation. **Repeat value:** a later change brings the owner back to a specific promise that would otherwise need manual tracking. Measure these separately. A click alone proves neither resolution nor revenue.

## Scope and positioning

| Capability | Candidate for the first test | Deferred until supported by evidence |
|---|---|---|
| Monitor | One authorized source or import, original links, answer checks, editable grouping and an owner | Simultaneous X, Threads, Reddit and other network coverage |
| Follow-up | A confirmed promise, issue or release reference, reminder and per-thread outcome | Automatic issue matching, automatic posting, additional messengers |
| Discover | Separately measure requests about the problem or a competitor even when the brand is absent | A prospect database, outreach automation and sales attribution |
| Showcase | Check how teams currently collect and reuse proof | Hosted walls, logos, carousels, analytics and opt-in EarsBurning attribution |

The global direction includes an English interface, original-language posts, local time zones and optional Telegram or WhatsApp delivery. Availability depends on source permissions and local delivery support. RSSHub is a candidate for permitted feeds. No assumption of free commercial access is built into the offer.

The [Track A comparison](competitive-analysis.md) uses Bazzly for discovery, Xquik for alerts and StoryProof for publishing. EmbedSocial already combines several of these jobs. The distinction worth testing is whether preserving each conversation through a release saves a team time or recovers an important response. Native notifications plus an issue tracker are the baseline to beat.

**Pricing to test.** A free, bounded scan could show one verifiable finding and coverage limits. A tentative $19 per product per month could cover ongoing checks and follow-up for one team. Only recurring work would support that offer. The $12 seven-day pass is a weak fallback. The [launch review](review-k.md) found that the free scan could consume most of its value. Neither price is a measured willingness to pay.

## Two tracks that can start together

Use the same definitions in both tracks. Count a **missed question** only when the team confirms that it found an actionable request late or never saw it. Count a **missed follow-up** when the team made an explicit commitment and can identify a delayed or omitted return to the original person. Label a silent public thread **unknown** until there is evidence. Keep repeated posts about the same event linked.

### 1.3 · Learn how teams work today

Recruit at least 15 genuine target users. Start with their last actual release or discussion. Invite them to walk through it before introducing EarsBurning. Use the following prompts selectively.

- “Walk me through the last time someone outside your team asked about a release. Where did the conversation start?”
- “How did you first hear about it? What happened next? Who else was involved?”
- “What did you tell the person? After the change shipped, how did you decide whom to contact?”
- “Can you show how you kept track, with anything private hidden? When did this last work well?”
- “How often did that happen in the past month? What did it cost in time or money? What changed as a result?”

Record counterexamples, existing spend, consequences and the person's own words. Ask for a concrete next step such as reviewing a redacted example together or an introduction to the workflow owner. Record a decline as a decline. Never count compliments or a hypothetical purchase answer as commitment.

Deliver a non-leading guide in `cusdev-script.md`, anonymized notes in `cusdev-log.md` and findings with affected scope in `cusdev-synthesis.md`. Count people and distinct teams separately. Preserve evidence for well-handled cases, even if it weakens the proposed product.

### 1.4 · Test whether the workflow adds value and attracts commitment

| Proposed method | What to do | What to record and what it means |
|---|---|---|
| 1 · Kill-the-Prompt | Give a single prompt and a workflow simulation the same initial threads. Later introduce a real answer, a duplicate, a release and an unavailable source. Keep model, input and expected outcomes fixed. Also compare manual use of an issue tracker. | Correct reminders, missed promises, false alerts, time and manual re-entry. A prompt may summarize perfectly. If the existing workflow handles later events cheaply, the proposed advantage shrinks. This measures utility only. |
| 4 · Market Pain Mining | Check source volume before committing to this method. Collect at least 100 distinct, first-hand complaints about Bazzly if available. Keep URLs, dates, issue categories and deduplication decisions. Separate complaints about promotion from those about finding or resolving questions. | Report unique complaints and counts by theme, including unrelated complaints. The initial Trustpilot snapshot had 13 reviews in total. If the quota is unreachable, report the shortfall and use another eligible method, such as the course's three concrete partner commitments. Do not pool unrelated products to reach 100. |
| 2 · Smoke test | Prepare a transparent early-access page with a free scan and a proposed $19 monthly tier. Compare “find unanswered questions” and “return after a fix” with the same price, audience, traffic source and call to action. Explain availability before collecting any details. | Count unique qualified visitors by variant, pricing views, booking starts, confirmed onboarding bookings and attendance. Exclude team traffic and duplicates. Bookings indicate effort, not payment. No traffic means inconclusive evidence. |

Before launch, freeze the exposure window, traffic target, minimum meaningful action count and decision rule. Track interview referrals separately from cold traffic. Do not infer a winner from a handful of clicks. These are proposed experiments. No public page, outreach, payment or commitment is represented as complete.

## How the two tracks meet

For each finding, retain an anonymized evidence ID, date, task, current workaround, consequence, contrary evidence, observed commitment and proposed decision. Use this record to explain what changed in the next review.

| If the evidence shows… | Decision to take into scope review |
|---|---|
| Teams repeatedly discover important questions late and existing alerts are noisy | Prioritize relevance, reply checks and timely delivery. Defer release tracking. |
| Teams spot questions readily but lose promises after a release | Start with imported conversations, an issue link and a reminder to return. Defer broad monitoring. |
| Both jobs recur in the same teams and a priced offer earns concrete action | Test the smallest end-to-end path from one question to one confirmed follow-up. |
| Neither job has a concrete consequence, or existing tools solve it adequately | Reopen the target-user and problem choice. More integrations are unlikely to rescue the hypothesis. |
| Evidence is missing, contradictory or from the wrong audience | Document the gap and collect more evidence before selecting a V1. |

The [0/30 Hacker News result](hn/README.md) applies to that particular recurring-alert method. It cannot answer these interview questions. Each V1 feature needs a traceable customer pain and a separate decision during plan review.
