# EarsBurning V1 · Discover

17 December 2026 · [Issue #58](https://github.com/dystrophyless/earsburning/issues/58) · Product proposal for review

**Help a founder decide whether to answer a request while the buyer is still choosing.**
One founder reviews one product's queue. Each conversation shows what the buyer
requires, what the product can prove and what changed since the last decision.
The founder can pass, wait for evidence or prepare a personal reply.

The submission cutoff is 17 December 2026 at 23:59 UTC+05. The owner confirmed
with the instructor that **earsburning.app** qualifies. This supersedes the
older .kz requirement in the [pilot notes](../infra/pilot.md). The deadline
does not imply that the service is available or that a longitudinal test has run.

## Why this workflow

The first user already searches for requests and answers personally. Their
alternative is ordinary search, a saved prompt and a spreadsheet. The bet is
that remembering prior decisions and checking new facts saves review time or
reveals useful opportunities they would otherwise miss.

| Evidence | Consequence for V1 |
| --- | --- |
| [CusDev](../product/cusdev-synthesis.md) and [interview log](../product/cusdev-log.md) · 12/15 core operators recalled a request, 9/12 replied personally and 2/9 attributed a sale of their own software to a manual reply. All 15 reported zero current dedicated search spend. | Start with active responders. Measure the outcome of a specific reply separately from interest in EarsBurning. Neither sale validates our service. |
| [Research synthesis](../product/research-synthesis.md) and [search comparison](../product/discover/README.md) · ordinary Ask HN search found eight eligible pairs in two threads versus one pair in one thread for Discover. | Keep ordinary search as a control. Count distinct threads per product. No claim of better ranking or dependable volume. |
| [Prompt test](../product/kill-the-prompt/README.md) · a supplied-facts prompt can reproduce many static decisions. A person can maintain the history manually. | Test the incremental value of revisiting a changed conversation. A convincing draft alone cannot pass the test. |
| [CEO decisions D2, D5–D11](../product/ceo-review.md) and [engineering review E5](../product/eng-review.md) | Stage Discover first. Monitor and Showcase retain separate demand tests. Source selection and publication rights remain open. |

These are small, selected samples and self-reports. Frequency, incremental
sales, willingness to pay and the cost of reliable coverage remain unknown.

## What the public experiments measure

The [Starter/Pro pilot](../../pilot/index.html) offers a monthly preview at
$19/$39, optional X at $29 and extra products at $15 each. It shows $0 due.
The [operations record](../infra/pilot.md) documents a successful QA flow and
zero qualified participants **at that check**. This is a dated observation.
There is no conversion estimate from an empty cohort.

The earlier [Discover landing](../../landing/src/pages/Landing.tsx) has a
[different offer](../../landing/src/tiers.json) at $19/$39/$79 including
Business. Keep experiment IDs, participants and denominators separate.
Neither a plan selection nor a confirmation establishes payment, signup,
delivery of useful conversations or repeat use.

| Landing promise | V1 interpretation |
| --- | --- |
| Find people asking for what you sell | Review eligible requests from declared inputs. Show where each came from. No all-network search guarantee. |
| See why it fits and prepare a reply | Check requirements against evidence. The pilot's copy interaction illustrates a draft. The intended in-app posting action depends on separate approval. |
| Know when to return | Surface a material change in the saved queue after a successful update. Reposts stay quiet. No guaranteed latency, email, Telegram, Slack, Discord or webhooks. |
| One inbox, competitor tracking, testimonials, team access and plan limits | Offer hypotheses. V1 excludes standalone brand alerts, quote collection and embeds, assignments, multi-product reporting, billing and paid quotas. |

## Inputs and release boundary

**Proposed first test.** Use a founder-supplied public reference plus their
own authorized summary and dated product facts. The founder supplies updates
manually. Record direct discovery separately from a forwarded lead. A link
alone grants no permission to fetch, reproduce or send content to a model.
Use fixtures for demonstrations if rights are unclear. This path can test
review and persistence only. It cannot prove automated discovery or freshness.

The [access study](../product/source-access/README.md) and
[reply review](../product/source-access/replies.md) establish these limits.

| Candidate | Decision before enabling it |
| --- | --- |
| Reddit | Research found 136 distinct requests. Commercial access, price, display, processing, deletion and reply permissions are unresolved. Keep ingestion and posting off. |
| Hacker News | Searchable for research. [The recurrence check](../product/hn/README.md) failed for 30/30 products. No dependable feed or integrated posting assumed. |
| Threads, Bluesky, X | Planned coverage only. Verify each platform separately. Threads needs approvals. X self-serve replies cannot address the studied unsolicited case. The X add-on price establishes no yield. |
| Stack Exchange or an opt-in read-only GitHub App | E5 alternatives. Verify attribution, permissions and relevant volume first. Read access cannot authorize publication. |

Before a live connector, document allowed operations, user grants, removal
rules, quota and cost. Demonstrate a permitted read, update, revocation and
deletion end to end. Enable writing only after a separate account-bound test.
No scraping fallback, private group import or background posting.

## Functional requirements and acceptance

Each row is a release test for the proposed slice unless explicitly gated.
The interview codes refer to the anonymized log above.

| ID and basis | Required behavior | Acceptance case |
| --- | --- | --- |
| FR1 · C7V, J3N | Save audience, task, supported capabilities, limits and dated evidence per product. | A founder saves a scheduler with a free quota of ten. Reload preserves the quota and source. An undocumented network stays unknown. A second account cannot read or edit the record. |
| FR2 · S5J, V6C, G9U | Keep one record per product and canonical thread with provenance, last check and decision history. Distinguish an open request from promotion, support and a completed choice. | Importing the same thread through two phrases yields one card. A thank-you naming the brand receives a mention label only. A resolved request records the exclusion reason and offers no draft. |
| FR3 · C7V, M5F, D7G | Show a status line above the permitted context with each must-have, evidence, unknowns and changes. A known mismatch means pass. Missing evidence means hold. | A buyer requires LinkedIn on the free plan. A generic scheduling claim leaves the card on hold. A paid-only integration yields a visible mismatch. Neither allows a promotional suggestion. |
| FR4 · S5J, D9, prompt replay | Save pass, watch or ready decisions. Re-evaluate on a new authorized observation or changed product fact. | A watched thread gains verified free LinkedIn support while the choice remains open. Reopen the same card once with the reason and prior decision. Replaying the update adds no alert. A later closed choice invalidates ready status. |
| FR5 · M5F, D7 | Let the founder write and edit a reply. Generate only on request with permitted evidence and approved processing. Preserve existing text unless replacement is confirmed. | With generation disabled or unavailable, manual editing works. With generation enabled, every product claim has support. A changed requirement blocks use of the stale suggestion. No draft, copy or edit publishes anything. |
| FR6 · F7X, N7G, P3N | Retain a source reference and the furthest supported outcome with its basis. Separate prepared, reported reply, verified reply, signup and payment. | Opening the original leaves the reply unknown. A linked signup records only signup. A traffic spike cannot establish a sale. A second observation of that signup adds no conversion. |
| FR7 · S5J, access review | Distinguish empty, stale, unavailable and removed sources. Respect withdrawal. | A failed refresh shows last success and uncertainty, blocks action and preserves prior decisions. A successful empty check says no new matches. Revocation stops reads and removes restricted content and derived drafts under the agreed deletion policy. |

**Gated target for FR5.** D7 calls for a separate **Post reply** action.
Keep it unavailable until the source permits it. Then show the destination,
account and current text, recheck the thread and require an explicit click.
Only a confirmed platform receipt establishes success. On timeout show unknown
and reconcile before another attempt. Never retry an uncertain publication.

**End-to-end demonstration.** Save the scheduler request from FR3, watch it,
reload, add the verified fact from FR4 and inspect the change. Prepare a
reply, then replay the same update and close the choice. Expect one thread,
one material change notification, no actionable stale draft and zero sends.
Label simulated inputs. Repeat with a failed refresh to exercise FR7.

## Measurement and decisions

**Primary outcome** is the number of distinct, timely threads per founder
that the founder would personally answer while the choice is open. Record
already known, irrelevant and too late separately. A would-answer label is
an intention. Report actual replies and linked outcomes independently.

| Measure | Calculation |
| --- | --- |
| Pilot intent | Unique qualified invitees confirming the displayed total divided by qualified visitors in that experiment. Report plan views and selections separately. Exclude QA and retries. |
| Acquisition and activation | Track campaign → unique landing visitor → signup → first saved would-answer decision on a real eligible thread within seven days. Report unique users at each stage and conversion from the prior stage. |
| Day-7 retention | Activated founders reviewing another real card or material update on day 7 after activation divided by activated founders with a full observation window. Report users with no new supply separately. |
| Quality and effort | Irrelevant cards divided by labeled cards, unsupported claims counted individually, review minutes per timely would-answer thread and operator cost per paying founder-month. |

Use pseudonymous IDs, experiment, timestamp, input mode and decision reason.
Keep raw conversations, invitation tokens and personal details out of analytics.
Show counts and denominators. Report missing instrumentation and zero
denominators as unavailable. Keep fixtures outside all customer measures.

### Proposed comparison before a paid rollout

Follow the [research protocol](../product/research-synthesis.md) as amended
by D11. This is a separate 14-day concierge experiment requiring approval,
consent and a permitted source shared by both arms.

1. Recruit five active manual responders within seven days. If recruitment
   falls short, report that outcome alone. Freeze the free alternative,
   costs, permissions and labeling rules before starting.
2. Compare independent concierge and free-search workflows at five cards per
   arm per day. Pool cards blind. Credit first timely delivery, both arms on
   the same UTC day. Count the same request by the same author once.
3. At day 7, zero useful cards across active founders under a valid protocol
   triggers Discover revision. Report lost source days separately. Withdrawal
   or under 80% labeled counts as a failed founder without replacement.
4. At day 14 require at least 30% more timely would-answer threads or at
   least 50% less review time per such thread without losing any control-only
   opportunity. With zero control yield require at least two useful threads.
   Both zero, a tie without time savings or any unsupported claim fails.
5. Test $19 per product only through separately authorized, delivered
   continuation. Require the same three or more of five to pass value and pay.
   Deposits, letters and pilot confirmations stay separate. If operator cost
   exceeds the [modeled $10.35 contribution](../product/discovery-pricing-review.md),
   hold expansion and reassess costs. Five founders cannot establish market demand.

Weak value or payment evidence triggers a review of Discover's functionality,
positioning and price. D11 leaves the other modules' tests independent.

## Decisions still needed

- **Owner and engineering** choose the E5 source, approve the manual test boundary and define retention, deletion deadlines and acceptable refresh delay.
- **Owner and product** freeze the comparison, recruitment window, price after failure and revision time limit before inviting anyone.
- **Engineering and product** verify rights and cost for generation and posting separately. Until then use manual text and keep external actions disabled.
- **Product** decide which pilot promises to retain after measuring coverage. Test Monitor with its own audience and Showcase with destination-specific consent and withdrawal before expanding scope.
