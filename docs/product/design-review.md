# Design review · Whole earsburning product (Part 1.2)

**Part 1.2 · `/plan-design-review` · Independent review · 16 December 2026**

## Review record

| Item | Value |
|---|---|
| Issue | #30 · Part 1.2 |
| Target | The whole product plan: `docs/product/ceo-review.md` at `15a1dec` (#29: D1–D13, scope S1–S10) plus D14–D14.9 in `docs/product/landing-plan.md` (#31) |
| Replaces | The landing-only design review previously on this branch (`8b83cc5`); landing decisions now live in `docs/product/landing-plan.md` |
| Method | gstack `/plan-design-review` sections: Step 0 and Passes 1–7 |
| Who | Run by an independent Codex `gpt-6.3-astra` medium agent (bb thread `thr_carrftr2cb`) and checked by Claude. The owner delegated design-level decisions to agreement between the two; both agree on UX1–UX34. Owner items stay open. |
| Limits | No mockups: the gstack designer has no image API key. Scores below are before the recommendations are built. |

## Owner decisions taken during this review (16 Dec 2026)

- **Order of work:** Part 1.4 (the smoke-test landing, #31 and #35) first, then Part 1.5, then the application build. No application code is written under this review.
- **Application ownership:** the Full-Stack & API role belongs to a fourth team member. Their GitHub login is still to be recorded.
- **Spending now:** only the domain and hosting. Domain `earsburning.app` (free through the owner's GitHub Student Developer Pack at name.com); the instructor allowed any domain instead of `.kz`. Hosting on AWS, as the course names. AI, identity and other paid services are not approved yet.
- **Conversation source for the application: open.** Direct competitors rely on Reddit (Bazzly, RedShip, Reppit, ReddLeads, Mention Drop; #21), and SubSignal shut down after losing Reddit API access (#23). Options recorded for the owner: Stack Exchange API with attribution plus founder-supplied links (Claude's recommendation), a read-only GitHub App plus links (the engineering reviewer's proposal), founder-supplied links only, or Reddit under a commercial agreement.

---

| Assessment | Result |
|---|---|
| Initial design completeness | **5/10** |
| Overall design score | **3/10** — lowest rated dimension |
| Strongest element | The Discover decision card |
| Weakest elements | First-run experience, recovery, mobile interaction and consent lifecycle |
| Recommendation | Resolve the application workflow before implementation |
| Review status | Issues open. Recommendations awaiting approval |

## Executive judgment

earsburning has a compelling interaction at its center. A founder opens a conversation, understands what the buyer needs, checks what their product can actually do, and decides whether to reply.

**The product should make a good decision faster, including the decision to do nothing.**

The CEO plan establishes that principle through D7, D9 and D13. It is unusually specific about human control over public replies. It is substantially less specific about the experience surrounding that decision.

A founder can understand the proposed reply card today. They cannot yet tell how to configure their product accurately, why their queue is empty, what happens to unfinished work, whether a failed submission reached Reddit, or how to withdraw permission for a published quote.

Those are central product experiences.

My recommendation is to preserve the three-module strategy while making the application a **product-specific review workspace**. Discover should open directly into a working queue. Monitor should reuse the same conversation model with different eligibility rules. Showcase should manage explicit, destination-specific permission separately from conversation activity.

The application should feel quiet enough that a founder can finish reviewing it and leave.

---

## Review basis

I reviewed the supplied Git snapshots independently of the checked-out branch.

| Artifact | Role in this review |
|---|---|
| `15a1dec:docs/product/ceo-review.md` | Governing product plan, D1–D13, S1–S10, safeguards and open decisions |
| `origin/issue-31/discover-landing:docs/product/landing-plan.md` | D14–D14.9 and subsequent owner decisions, used as context |
| `origin/issue-31/discover-landing:DESIGN.md` | Binding visual and component system |
| `origin/main:docs/product/office-hours.md` | Original problem and workflow hypothesis |
| `origin/main:docs/product/cusdev-synthesis.md` | Interview evidence and invalidated assumptions |
| `origin/main:docs/product/pricing-strategy.md` | Pricing hypotheses, economics and permission requirements |
| `origin/issue-23/source-access:docs/product/source-access/README.md` | Source availability and commercial constraints |
| `origin/issue-30/landing-reviews:docs/product/design-review.md` | Superseded landing-only review |
| `final-project-requirements.md` | Course Part 1.2 requirements |

The previous design review addressed a local landing experience. Its completion score does not establish application readiness.

This review follows the requested gstack review sections. It is a specification review with proposed ASCII wireframes. No rendered application, customer usability tests or live integrations were evaluated. No files were changed, no network requests were made, and no paid services were used.

### Evidence that should constrain the design

| Evidence | Design consequence |
|---|---|
| 9/15 core participants personally answered a request | Design first for someone who already knows how to reply. |
| 15/15 reported zero dedicated search spending | The product must demonstrate saved effort or better decisions before asking for payment. |
| Two participants attributed a sale to a manual reply | Preserve personal authorship and existing working practices. |
| The Ask HN comparison returned one eligible match per 100 cards against eight for ordinary search | Avoid volume-based value claims. Make exclusions and source coverage understandable. |
| 5/15 described a brand mention | Monitor needs an independent usefulness test. |
| 13/15 handled testimonials, but only 4/15 described publishing one on their site | Separate collecting permission from publishing. |
| No commercial source has been cleared | Coverage, drafting permission and posting permission must be visible independently. |

These findings come from the supplied research. They do not validate subscription demand, automated discovery, generative drafting, or the proposed higher tiers.

### Decision notation

- **Design** — a recommended interaction or presentation decision that can be settled within the existing product mandate.
- **Owner** — requires a business, scope, spending, external-action, publication or legal decision.

All proposed changes remain recommendations.

---

# Step 0 — Design scope assessment

## 0A. Initial rating — 5/10

The plan specifies a strong central object, the Discover card, and gives it meaningful safety requirements. It also has a coherent visual language and a staged product strategy.

The surrounding application is largely described at capability level.

| Area | Current maturity |
|---|---|
| Discover card | Strong |
| Posting safeguards | Strong contract, incomplete interaction details |
| Product setup | Largely unspecified |
| Queue management | Partially specified |
| Return visits | Strong example, incomplete general rules |
| Monitor | Defined purpose, incomplete workflow |
| Showcase | Defined minimum record, incomplete lifecycle |
| Settings | Partial |
| Billing | Commercial hypotheses only |
| Responsive application | Structural breakpoint only |

**A 10/10 plan** would let two independent product teams implement substantially the same experience, including when sources disappear, the founder returns a week later, a draft is interrupted, a submission times out, or a customer withdraws permission.

## 0B. Design system status

`DESIGN.md` exists and governs the future application.

The system already makes several valuable decisions.

- A 232 px sidebar and an inset workspace.
- A dense list with a corresponding detail view.
- Gray trays, white content cards and actions on the tray.
- Inter with an explicitly approved visual identity.
- Matte primary and secondary controls.
- Semantic color, with burn red reserved for active conversations and branding.
- Static activity indicators without a pulse.
- Light and dark themes.
- Human-controlled generation and posting.

I retain those decisions.

The application should adopt DR8's plain-language activity labels as requested. The landing decision itself leaves application adoption open, so this review makes that adoption explicit.

## 0C. Existing design leverage

Reuse the canonical conversation record, requirement evidence, per-product facts, source gap records, account identity, D13 safeguards and the existing component vocabulary.

The principal missing design work is how those pieces behave together.

## 0D. Focus areas

The review prioritizes five questions.

1. Can the founder get to a trustworthy first result?
2. Can they judge a conversation without performing the research again?
3. Can they leave and return without losing work?
4. Can they distinguish a safe action from an unavailable or uncertain one?
5. Can the product expand to Monitor and Showcase without becoming a collection of unrelated dashboards?

---

# Pass 1 — Information architecture

**Rating: 5/10**

**10/10 standard:** Every screen has a clear first, second and third priority. The founder always knows which product they are working on, what needs a decision, and what action is available.

The CEO plan defines the contents of a card more successfully than the structure of an application.

## Recommended application structure

```text
earsburning
│
├── Product setup                         First visit
│   ├── Product and audience
│   ├── Facts and limits
│   └── Sources and availability
│
└── Product workspace
    │
    ├── Discover                          Default destination
    │   ├── To review
    │   ├── Saved
    │   ├── Closed / Posted
    │   └── Conversation detail
    │       ├── Requirements and changes
    │       ├── Original post or permitted link
    │       └── Reply composer and result
    │
    ├── Monitor                           Stage 2
    │   └── Mention detail
    │
    ├── Showcase                          Stage 3
    │   ├── Permission records
    │   └── Publication and withdrawal
    │
    └── Settings
        ├── Product facts
        ├── Sources and connected accounts
        ├── Posting permissions
        ├── Notifications
        └── Plan and billing
```

Monitor and Showcase remain mandatory future modules. During earlier stages, show their planned status without creating empty working areas or implying availability.

## Constraint test — only three things

If the application could show only three things on entry, they should be:

1. **What needs my attention?**
2. **What makes this conversation worth reviewing?**
3. **What can I safely do about it?**

Revenue estimates, total mentions, activity charts, generated-reply counts and generic relevance scores do not earn space here.

## Wireframe 1 — Discover queue

Illustrative future application with hypothetical permitted data. The numbers and availability below are examples.

```text
┌───────────────────┬──────────────────────────────────────────────────────────┐
│ earsburning       │ Discover                                                 │
│                   │ Product A · Last checked 10:42                            │
│ Product A       v │ 1 source unavailable · View coverage                     │
│                   ├────────────────────────┬─────────────────────────────────┤
│ Discover       3  │ To review 3 · Saved 1  │ Need a tool for 15 accounts     │
│ Monitor           │ History                │ Reddit · Original discussion    │
│ Planned · stage 2 ├────────────────────────┤                                 │
│                   │ > 15 accounts          │ [Still active] New reply today  │
│ Showcase          │   Reddit · 12 min ago  │ [Changed since you last looked] │
│ Planned · stage 3 │   Budget confirmed     │                                 │
│                   │   Changed              │ Capacity supported [P1, P2]     │
│                   ├────────────────────────┤ Weekly volume unknown           │
│                   │   Scheduling limits    │                                 │
│                   │   Reddit · 1 hour ago  │ Original post                   │
│                   │   Volume unknown       │ ┌─────────────────────────────┐ │
│                   ├────────────────────────┤ │ Full permitted post text    │ │
│                   │   Team permissions     │ │                             │ │
│                   │   Reddit · 3 hours ago │ └─────────────────────────────┘ │
│                   │   Role confirmed       │                                 │
│                   │                        │ Your reply                      │
│                   │                        │ [                             ] │
│                   │                        │                                 │
│ Settings          │                        │ Save · Close    Generate  Post  │
└───────────────────┴────────────────────────┴─────────────────────────────────┘
```

The list is a set of rows. The selected conversation receives the tray-and-card treatment. This preserves visual hierarchy without creating a stack of competing cards.

## Wireframe 2 — Product setup

The initial experience should teach the founder how the application makes decisions.

```text
┌──────────────────────────────────────────────────────────────────┐
│ earsburning                                    Set up a product  │
│                                                                  │
│ Product          Facts and limits          Sources                │
│ ──────────────────────────────────────────────────────────────── │
│                                                                  │
│ What can your product actually do?                               │
│ These facts determine which requests we suggest.                  │
│                                                                  │
│ Product name                                                     │
│ [ Product A                                                    ] │
│                                                                  │
│ Who uses it, and for what?                                       │
│ [ Independent teams scheduling social posts                   ] │
│                                                                  │
│ Product facts                                                    │
│ ┌─────────────────────┬────────────────────┬───────────────────┐ │
│ │ Capability          │ Value              │ Evidence          │ │
│ ├─────────────────────┼────────────────────┼───────────────────┤ │
│ │ Connected accounts  │ Up to 15           │ Pricing page      │ │
│ │ Weekly posts        │ Unknown            │ Add evidence      │ │
│ │ Required integration│ Unsupported        │ Product docs      │ │
│ └─────────────────────┴────────────────────┴───────────────────┘ │
│                                                                  │
│ + Add a fact or limitation                                       │
│                                                                  │
│ Unknown information will never become a supported claim.         │
│                                                                  │
│ [Back]                                    [Continue to sources] │
└──────────────────────────────────────────────────────────────────┘
```

The next step shows source-specific availability, permissions and any limitations. In the current documented situation, no commercial source is cleared. Setup must be able to end honestly with a saved product and unavailable discovery.

## Issues

| ID | User experience | Principle broken | Recommended plan line | Decision |
|---|---|---|---|---|
| IA1 | A new founder has no defined route from account creation to a useful queue. | Progressive disclosure | Introduce a three-step setup covering product, facts and limits, then sources. | Design |
| IA2 | The founder may describe their product generously and receive misleading suggestions. | Evidence before inference | Give each capability a value, evidence reference and explicit unknown or unsupported state. | Design |
| IA3 | The founder cannot predict where reviewed conversations go. | Spatial consistency | Define To review, Saved and History within Discover, with Posted and Closed available in history. | Design |
| IA4 | A fresh reply can appear more important than an actual product match. | Semantic separation | Display conversation activity, requirement status and posting availability as distinct properties. | Design |
| IA5 | A brand mention that is also a buying request can create two independent tasks. | One object, one history | Use one canonical conversation per product, retaining both Discover and Monitor classifications. | Design |
| IA6 | A Business user could review a thread under the wrong product or reuse an unrelated draft. | Context visibility | Make product identity persistent and scope facts, decisions, drafts and posting context to that product. | Design |
| IA7 | The proposed Pro tier introduces assignments without specifying who may publish. | Accountability | Define team roles, handoff ownership and posting authority before enabling shared work. | Owner |

**Pass 1 conclusion:** Discover should be the home screen. The application does not need a separate dashboard.

---

# Pass 2 — Interaction state coverage

**Rating: 4/10**

**10/10 standard:** Every significant feature has visible loading, empty, error, success and partial states. No failure silently destroys work, misrepresents coverage or creates an ambiguous public action.

D13 substantially improves the plan. It defines important outcomes, including text preservation, duplicate protection, explicit posting, disabling forbidden actions and an emergency switch.

The remaining work is to specify exactly what founders see while those outcomes are being established.

## Wireframe 3 — Conversation and reply composer

```text
╭────────────────────────────────────────────────────────────────────╮
│ Need a scheduler for 15 accounts             Reddit · 12 min ago   │
│ [Still active] New reply today                 Open original ↗     │
│                                                                    │
│ ┌────────────────────────────────────────────────────────────────┐ │
│ │ 15 accounts supported [P1, P2] · Budget unknown                │ │
│ │ Weekly volume unknown · [Changed since you last looked]       │ │
│ │                                                                │ │
│ │ Original post                                                  │ │
│ │                                                                │ │
│ │ <Complete original text where display is permitted>           │ │
│ │                                                                │ │
│ │ ────────────────────────────────────────────────────────────── │ │
│ │                                                                │ │
│ │ Your reply                                                     │ │
│ │ Posting as u/founder → r/example · Original discussion         │ │
│ │                                                                │ │
│ │ ┌────────────────────────────────────────────────────────────┐ │ │
│ │ │ Your editable reply                                        │ │ │
│ │ │                                                            │ │ │
│ │ └────────────────────────────────────────────────────────────┘ │ │
│ │                                                   112 / limit │ │
│ └────────────────────────────────────────────────────────────────┘ │
│                                                                    │
│ [Save] [Close]                   [Generate reply] [Post reply]     │
│ Draft saved on this conversation.                                 │
╰────────────────────────────────────────────────────────────────────╯
```

The status area is one logical line of information. It may wrap naturally on narrow screens. Evidence references must resolve to understandable product facts.

The account, target and actual current text form the posting preview. D13's decision against an extra confirmation dialog remains intact.

## Interaction-state matrix

The following is the recommended application contract. States that require unapproved future capabilities are conditional specifications.

| Feature | Loading | Empty | Error | Success | Partial |
|---|---|---|---|---|---|
| **Product setup** | Restoring saved information | “Describe the product you want to review requests for.” | Field-specific explanation, input retained | Product saved, next step visible | Missing optional facts listed |
| **Product facts** | Existing facts remain readable while refreshing | “Add your first capability or limit.” | Evidence unavailable, show affected fact | Saved fact and supporting reference | Unsupported and unknown values remain explicit |
| **Source selection** | “Checking source availability…” | “No sources are available for this product yet.” | Source-specific reason and recovery | Available capabilities shown individually | Some sources or permissions unavailable |
| **Discover queue** | Stable list skeleton and checking status | “Nothing needs review right now.” Include last successful check | “We couldn't check your sources.” | Reviewable conversations shown | Existing results plus a visible coverage gap |
| **Conversation detail** | Preserve selected row and show detail skeleton | “Choose a conversation to review.” | Removed or inaccessible thread explanation | Complete permitted post and source | Link-only view where permitted |
| **Requirement check** | “Checking against your product facts…” | “No mandatory requirements identified.” | Cannot verify, show unknown | Requirement with evidence reference | Supported facts and unresolved requirements together |
| **Changed status** | Keep previous known status visible | No change badge | “Latest changes unavailable.” | Explain the material change and time | Show the last known event and coverage gap |
| **Generate reply** | “Generating…” with editor still usable | Blank editable field | Explain failure, preserve text | Editable draft, clearly unsent | Unverified claims omitted or generation withheld |
| **Draft recovery** | “Restoring draft…” | Empty composer | “Draft couldn't be saved.” Keep visible text | “Draft saved.” | Latest saved time and unsaved changes distinguished |
| **Post reply** | “Posting…” with repeat submission blocked | Disabled for blank text | Explain known rejection and preserve text | “Posted” with permanent source link | “Posting status unknown. Checking.” |
| **Save and close** | Preserve current position | No saved conversations | Keep card visible if action fails | Move to appropriate view with undo where possible | Explain any remaining unresolved change |
| **Return visit** | “Checking what changed…” | “You're caught up.” | Last known state and retry | Materially changed conversations identified | Some sources unchecked |
| **Monitor** | Mention list skeleton | “No mentions found in checked sources.” | Affected source and reason | Mentions categorized and linked | View-only where sending is unavailable |
| **Showcase consent** | Existing record remains visible | “No permission records yet.” | Incomplete approval explained | Approved text, byline and destination shown | Missing permission keeps publication disabled |
| **Publication** | “Publishing…” after an explicit action | No approved placement | Publication failed, permission retained | Live destination and date visible | Some placements unavailable |
| **Withdrawal** | “Removing approved placements…” | No active placements | Remaining locations and recovery action | Controlled placements removed | Individual outstanding locations listed |
| **Connected accounts** | Checking connection | “No account connected.” | Reconnect with reason | Account identity and permissions visible | Read permission available, posting unavailable |
| **Posting switch** | “Turning off posting…” | No posting-capable platform | Switch state unconfirmed, posting unavailable | Platform status visibly updated | Another platform remains unchanged |
| **Notifications** | Preferences loading | In-app updates only | Preference save failed | Preference saved | Unsupported channels visibly unavailable |
| **Plan and billing** | Retrieving plan status | No active subscription | No fabricated renewal or charge status | Current entitlement and verified dates | Payment or entitlement status pending |

### Four empty states that must never be confused

| Situation | Recommended copy | Primary action |
|---|---|---|
| Setup incomplete | “Tell us what your product supports before we check requests.” | Complete setup |
| No cleared source | “Your product is saved. Discovery isn't available from these sources yet.” | View source availability |
| Sources checked, no suitable requests | “No suitable requests found in the sources checked.” | Review product facts |
| Source outage | “We couldn't complete the latest check. Your last successful check was at 10:42.” | View coverage |

A fifth state is important for returning founders.

> **You're caught up.** You've reviewed every available conversation for this product.

It should be possible to leave the application with confidence.

## Posting interaction contract

The most consequential omission is the distinction between a failed request and an unknown delivery result.

```text
                        Editable draft
                              │
                    Explicit Post reply
                              │
                           Posting
                       ┌──────┼──────────┐
                       │      │          │
                    Posted  Rejected   Unknown
                       │      │          │
                    Link    Keep text   Check result
                              │          │
                        Correct issue    ├── Posted → Link
                              │          └── Confirmed absent
                        Explicit retry          │
                                         Explicit retry
```

An uncertain result must survive navigation and reloading. A timeout alone cannot establish that a public comment was never created.

### Recommended visible copy

| Condition | Message |
|---|---|
| Connection expired before sending | “Your Reddit connection expired. Your reply is still here.” |
| Discussion locked while typing | “Replies are now closed. Your text has been kept.” |
| Platform emergency stop | “Posting on Reddit is turned off. You can still review this conversation.” |
| Unknown submission result | “We couldn't confirm whether your reply was posted. Don't send it again while we check.” |
| Confirmed success | “Posted as u/founder.” **View reply** |
| Unsupported generated claim | “We couldn't create a reply supported by your product facts. Your text is unchanged.” |

## Issues

| ID | User experience | Principle broken | Recommended plan line | Decision |
|---|---|---|---|---|
| ST1 | Zero results may look like successful monitoring during an outage. | Visibility of system status | Implement separate setup, unavailable, no-match, interrupted and caught-up states. | Design |
| ST2 | A timeout invites the founder to send the same public reply twice. | Error prevention | Introduce a persistent unknown-submission state with duplicate protection and reconciliation before retry. | Design |
| ST3 | A generated response may arrive after the founder has continued typing. | User ownership | Compare editor revisions and require consent before replacing any intervening text. | Design |
| ST4 | Navigation may silently discard unfinished work. | Recoverability | Preserve a draft per product, conversation and posting identity, with visible save status. | Design |
| ST5 | A changed discussion may invalidate the reply being written. | Situational awareness | Refresh the status above the editor, preserve text and re-evaluate availability before sending. | Design |
| ST6 | A removed source post could remain visible inside a saved card or generated draft. | Data minimization | Define removal, retention and recovery behavior for source content, derived drafts and founder-authored text separately. | Owner |
| ST7 | The founder may assume a disabled send button is broken. | Explainability | Display the reason and an appropriate next action alongside every unavailable posting control. | Design |
| ST8 | A success toast disappears, leaving the founder uncertain later. | Durable feedback | Persist the posting result, target, account, timestamp and source link on the conversation. | Design |
| ST9 | An emergency switch may appear off while the server cannot confirm it. | Fail-safe interaction | Show pending and unconfirmed switch states, blocking new sends until permission is established. | Design |
| ST10 | Cancellation or payment trouble could interfere with removal of a published quote. | Continuing user control | Keep consent withdrawal and correction accessible independently of paid entitlement. | Owner |

**Pass 2 conclusion:** The application needs a defined uncertainty state everywhere it performs an irreversible external action.

---

# Pass 3 — User journey and emotional arc

**Rating: 5/10**

**10/10 standard:** The application supports the founder's confidence and attention from the first setup through repeated use, including deliberate non-action and recovery from mistakes.

The central emotional risk is reputational.

A founder can tolerate an irrelevant suggestion. A confident but inaccurate public reply under their own identity is much more damaging.

The design should progressively earn trust.

## Journey storyboard

The emotions below are design hypotheses derived from the workflow and supplied evidence. They have not been measured in usability testing.

| Step | User does | User feels | Plan specifies? |
|---|---|---|---|
| 1 | Opens the application | Curious, skeptical about another alert tool | Partial |
| 2 | Describes their product | Impatient, uncertain about required detail | No |
| 3 | Enters capabilities and limitations | Concerned about inaccurate suggestions | Partial |
| 4 | Reviews accessible sources | Wants evidence that coverage is useful | Partial |
| 5 | Opens the first queue | Wants a quick judgment of value | Partial |
| 6 | Reads a requirement and its evidence | More confident when the reason is inspectable | Yes, D9 |
| 7 | Discovers a missing capability | Relieved to avoid an unsuitable pitch | Partial |
| 8 | Reads the original conversation | Wants to understand context personally | Yes, D7 |
| 9 | Writes or requests a draft | Wants assistance without surrendering authorship | Yes, D7 |
| 10 | Verifies account and destination | Cautious before a public action | Yes, D13 |
| 11 | Posts and sees the result | Needs certainty | Partial |
| 12 | Returns after several days | Wants to know what actually changed | Partial |
| 13 | Reviews an ordinary mention | Wants context without sales pressure | Partial |
| 14 | Records permission for a quote | Wants clarity about what may be published | Partial |
| 15 | Withdraws a published quote | Needs control and evidence of removal | Partial |
| 16 | Evaluates the subscription | Wants to know whether the product saves meaningful effort | No complete journey |

## Time-horizon design

### Five seconds — orientation

A founder should immediately understand:

- Which product is selected.
- Whether any conversations require attention.
- Whether the application checked its promised sources successfully.

The first screen should expose actual work, with a visible coverage summary.

### Five minutes — behavioral value

The founder should be able to:

1. Configure one meaningful product limitation.
2. Understand why a request qualifies or fails.
3. Inspect the evidence.
4. Decide to reply, save or close.
5. Leave without losing unfinished work.

A five-minute target is a proposed usability criterion, not a measured result.

### Five years — reflective value

The durable value should come from accumulated decision context.

The founder can see which conversations were reviewed, why something returned, which account replied, and what permission was granted for a particular quote.

Historical records remain subject to source rights, deletion obligations and an approved retention policy.

The product must remain understandable even after hundreds of interactions.

## The return-visit experience

The day-four replay is the strongest differentiating experience in the plan. It should become an application behavior with explicit rules.

| Event after the last review | Recommended behavior |
|---|---|
| Buyer confirms a previously unknown mandatory requirement | Return once and explain the new evidence. |
| Buyer chooses another tool | Close quietly with a recorded reason. |
| Same request is reposted without new information | Merge into the existing conversation. |
| Unrelated participant adds a generic reply | Update activity without creating a new task. |
| Thread becomes locked | Remove from actionable Discover results. Preserve permitted history. |
| Account loses posting access | Preserve draft and show the access problem. |
| Source was unavailable | Show that the change history is incomplete. |

The distinction between **activity** and **material change** is essential.

A conversation can still be active while no longer deserving the founder's attention.

### Recommended return screen

```text
Since your last review

1 conversation needs another look
  The buyer confirmed their budget.
  Previously unknown · Updated yesterday

2 conversations closed quietly
  Buyer chose another tool
  Replies closed

1 source could not be checked
  Last successful check yesterday at 16:20
```

This is an in-app summary. No messenger delivery or external notification is assumed.

## Monitor — the second journey

The Monitor workflow should answer three questions.

1. Who mentioned the product?
2. What was said?
3. Is there anything the founder can or should do?

Use explicit conversation classifications.

| Conversation | Monitor treatment |
|---|---|
| Direct tag | Mention |
| Untagged recommendation | Recommendation |
| Request comparing tools | Selection request, shared with Discover if eligible |
| Thank-you message | Mention, with no automatic sales suggestion |
| Closed discussion | View-only where permitted |
| Removed content | Remove restricted content and explain its availability |

A founder should be able to review a mention without generating a draft.

The first Monitor version should avoid introducing sentiment scores, automated outreach or a second independent reply history.

## Showcase — the third journey

Showcase should begin with evidence of permission.

A public compliment can be a candidate. It does not establish permission to publish, identify the author, display a logo or reuse the quote elsewhere.

## Wireframe 4 — Showcase consent record

```text
┌──────────────────────────────────────────────────────────────────┐
│ Showcase / Permission record                     [Not published] │
│                                                                  │
│ Approved quotation                                               │
│ ┌──────────────────────────────────────────────────────────────┐ │
│ │ <Exact text authorized by the author>                       │ │
│ └──────────────────────────────────────────────────────────────┘ │
│                                                                  │
│ Author and byline                                                │
│ [ Approved name and role                                      ] │
│                                                                  │
│ Approved destination                                             │
│ [ example.com/customer-stories                                ] │
│                                                                  │
│ Permission evidence                                              │
│ [ Reference to the author's approval                          ] │
│                                                                  │
│ Approval date                  Permission status                 │
│ [ 14 Dec 2026 ]                [ Approved for this placement ]   │
│                                                                  │
│ Additional attribution or credit                                │
│ [ ] Separately approved                                         │
│                                                                  │
│ ──────────────────────────────────────────────────────────────── │
│ Publication preview                                              │
│ <Exact quote, byline and destination as they will appear>        │
│                                                                  │
│ [Record withdrawal]                 [Save record] [Publish]      │
└──────────────────────────────────────────────────────────────────┘
```

Illustrative future state only. Publication remains disabled until the owner has approved the publication model and the exact permission requirements are satisfied.

### Recommended permission lifecycle

```text
Candidate
    │
    ▼
Permission missing
    │
    ▼
Approved for exact text + byline + destination
    │
    ├── Material edit → New approval required
    │
    └── Explicit publication
              │
              ▼
           Published
              │
              ▼
        Withdrawal requested
              │
              ├── Removal incomplete
              │
              └── Removed from controlled placements
```

A withdrawal must identify outstanding controlled placements. The interface should explicitly disclose the limits of removing third-party copies.

## Issues

| ID | User experience | Principle broken | Recommended plan line | Decision |
|---|---|---|---|---|
| J1 | Setup feels like administrative work before any value is visible. | Immediate feedback | Explain how each fact affects eligibility and preview one clearly labeled example using the entered information. | Design |
| J2 | The founder may feel that closing a thread means losing an opportunity. | Confidence in non-action | Make Save and Close first-class actions with understandable outcomes. | Design |
| J3 | Every new reply could recreate the noise that caused users to abandon alerts. | Attention protection | Resurface once only for a material decision-changing event and display the exact reason. | Design |
| J4 | The founder cannot distinguish a previously reviewed conversation from a new request. | Continuity | Retain the previous decision, review time and change explanation on the canonical record. | Design |
| J5 | The founder may treat a thank-you as a sales opportunity. | Intent preservation | Give Monitor its own classifications and suppress automatic promotional suggestions. | Design |
| J6 | Reviewing a mention could unexpectedly start a request for testimonial permission. | Explicit consent | Keep transfer to Showcase deliberate and prohibit automatic permission outreach. | Design |
| J7 | The founder may think approved wording can be reused anywhere. | Specific permission | Bind approval to an exact quote, byline and destination, invalidating approval for materially changed variants. | Design |
| J8 | A withdrawal may leave a customer uncertain about remaining copies. | Accountability | Define evidence requirements, withdrawal channels, removal responsibilities and supported destinations. | Owner |
| J9 | External notifications could become another source of interruption. | Respect for attention | Start with in-app updates and require separate authorization for channels, frequency and external delivery. | Owner |
| J10 | A founder cannot tell whether reviewed replies contributed to business outcomes. | Honest attribution | Preserve source-linked posting evidence and allow unknown outcomes. Defer additional conversion tracking until explicitly scoped. | Owner |

**Pass 3 conclusion:** The emotional payoff is relief. The founder knows what deserved attention, what was safely dismissed and what remains uncertain.

---

# Pass 4 — AI slop risk

**Rating: 8/10**

Here a higher score means stronger design specificity and lower generic-interface risk.

**10/10 standard:** Every screen is recognizable as earsburning through its interaction model, evidence, language and visual hierarchy. Generic dashboards, inflated claims and decorative AI patterns are unnecessary.

## Surface classification

| Surface | Mode | Governing design behavior |
|---|---|---|
| Product setup | Operate | Clear fields, examples and progressive disclosure |
| Discover queue | Operate | Dense, scannable rows and decision context |
| Original post | Read | Complete text, source and comfortable measure |
| Reply composer | Operate | Editable content, visible identity and deliberate actions |
| Monitor | Operate / Read | Mention context before action |
| Showcase administration | Operate | Precise permission and publication status |
| Published testimonial, if approved | Experience / Read | The authorized quote owns the presentation |
| Settings and billing management | Operate | Status and consequences before promotion |
| Future upgrade offer | Persuade | Clear price, entitlement, terms and evidence |

The landing page itself is outside this review.

## Hard rejection checks

| Criterion | Hit? | Evidence |
|---|---|---|
| Generic SaaS card grid as first impression | No | DESIGN.md specifies a working list and detail. |
| Beautiful image with weak brand | No | The application is content-led and has a defined identity. |
| Strong headline with no clear action | No | The central card has explicit actions. First-run actions still need specification. |
| Busy imagery behind text | No | The neutral surface system excludes it. |
| Sections repeating the same mood statement | No | The three modules have distinct jobs. |
| Carousel without narrative purpose | No | No carousel is specified. |
| App UI made of stacked cards instead of layout | No | The binding application layout supports a single selected detail. |

**Confirmed hard-rejection hits: 0.** These are plan-level judgments. No rendered pixels were inspected.

## Litmus scorecard

| Question | Answer | Evidence |
|---|---|---|
| Is the product unmistakable on the first screen? | **No** | The brand is defined, but the actual first-run application screen is missing. |
| Is there one strong visual anchor? | **Yes** | The selected conversation and its original post. |
| Can the user understand the page by scanning headings? | **No** | Queue sections, billing status and permission headings are incomplete. |
| Does each section have one job? | **Yes** | Discover, Monitor and Showcase have distinct intentions. |
| Are cards actually necessary? | **Yes** | The selected conversation is an interactive object with a meaningful boundary. |
| Does motion improve hierarchy or atmosphere? | **Yes** | Functional control feedback is appropriate, subject to resolving the loading-motion conflict. |
| Would the design remain premium without decorative shadows? | **Yes** | Typography, trays, spacing and semantic color provide the hierarchy. |

## The main AI-generated interface risk

The product could accidentally become an AI lead-generation dashboard.

The supplied evidence gives no justification for a large opportunity score, estimated pipeline value, AI-generated confidence percentage or a celebratory count of replies sent.

The interface should emphasize the buyer's actual requirement.

| Avoid | Prefer |
|---|---|
| “98% match” | “Supports 15 accounts. Weekly volume unknown.” |
| “Hot lead” | “Still active · New reply today” |
| “AI recommends engaging” | “The buyer confirmed their budget.” |
| “Unlock your next customer” | “Review conversation” |
| “Sent successfully!” | “Posted as u/founder · View reply” |
| “No opportunities detected” | “No suitable requests found in checked sources.” |
| “Leverage social proof” | “Record permission” |
| “AI-powered insights” | “What changed since your last review” |

## Issues

| ID | User experience | Principle broken | Recommended plan line | Decision |
|---|---|---|---|---|
| AI1 | Generic activity metrics can obscure the actual conversation. | Content hierarchy | Make the selected conversation the only prominent working card and keep queue items as flat rows. | Design |
| AI2 | Generate reply can become the apparent purpose of the product. | Human agency | Put requirements and the original post before the composer, with Generate reply as a secondary action. | Design |
| AI3 | Colorful labels can imply a purchasing probability unsupported by evidence. | Semantic honesty | Restrict activity colors to observed time and status facts, with no desirability score. | Design |
| AI4 | Generic headings make settings and consent feel interchangeable with any SaaS product. | Task-specific language | Use headings such as “What your product supports,” “Where you can post,” and “Permission for this placement.” | Design |
| AI5 | Loading animation and activity indicators could create artificial urgency. | Motion restraint | Use one deliberate pressed-state transition and loading progress only, with no breathing labels or pulsing activity. | Design |

**Pass 4 conclusion:** The system has a strong defense against generic SaaS styling. The implementation should protect the distinctive decision workflow with equal care.

---

# Pass 5 — Design system alignment

**Rating: 7/10**

**10/10 standard:** Every application surface uses established tokens and components, with explicit extensions for unsupported interactions, accessible states and responsive behavior.

## Existing system mapping

| Application element | Binding token or component | Recommended application |
|---|---|---|
| Workspace background | `{colors.page}` | Main application background |
| Selected conversation tray | `{components.tray}` | 20 px radius, 6 px padding |
| Original post and editor content | `{components.card}` | 16 px radius and neutral border |
| Primary action | `{components.button-primary}` | Matte near-black Post reply key |
| Secondary action | `{components.button-secondary}` | Generate reply and secondary operations |
| Text field | `{components.input}` | Setup and settings |
| Activity | `{components.badge-warm}` | Still active, static dot and time fact |
| Declining activity | `{components.badge-cooling}` | Going quiet, last meaningful activity |
| Closed conversation | `{components.badge-closed}` | Closed, with reason |
| Material change | `{colors.info}`, `{colors.info-tint}` | Changed since last review |
| Posted result | `{colors.success}`, `{colors.success-tint}` | Confirmed publication and link |
| Error | `{colors.error}`, `{colors.error-tint}` | Failure with recovery |
| Main app heading | `{typography.h3}` or appropriate established heading | Inter 500 |
| Metadata | `{typography.meta}` | Source, time, last successful check |
| Focus | `{colors.focus}` | Keyboard focus with theme-specific contrast |
| Spacing | `{spacing.sm}`, `{spacing.md}`, `{spacing.lg}`, `{spacing.xl}` | Existing spacing ladder |

## Resolve the badge vocabulary

The binding visual system uses Warm, Cooling and Closed internally. DR8 specifies more understandable language.

| Internal token | User-facing label | Supporting fact |
|---|---|---|
| Warm | Still active | New reply 12 minutes ago |
| Cooling | Going quiet | Last reply 4 days ago |
| Closed | Closed | Buyer chose a tool yesterday |
| Info | Changed since you last looked | Budget confirmed |
| Success | Posted | View reply |
| Error | Posting failed | Your text was kept |

Activity must remain separate from permission.

A thread can be **Still active** and **View only** simultaneously. An account can be connected while posting is disabled.

## Design-system conflicts

### 1. Typography

The design system defines:

- Body at 14 px.
- Posts at 15/24.
- Metadata at 13 px.
- Badges at 12.5 px.

The gstack universal review rule requests a minimum 16 px body size.

The existing typography is an intentional owner choice. I recommend retaining Inter, the weight scheme and the dense metadata hierarchy while adding a 16 px reading and editing variant for original posts, longer descriptions, consent wording and composer text.

This requires an explicit design-system amendment before it becomes binding.

### 2. Focus and field contrast

The existing focus token is `#0060E2` at 70% opacity.

Calculated from the supplied colors using standard relative luminance, the approximate focus-ring contrasts are:

| Background | Approximate contrast |
|---|---:|
| White page | 3.24:1 |
| Light tray | 3.01:1 |
| Dark tray | 2.10:1 |
| Dark card | 1.99:1 |

The dark ring falls below the proposed 3:1 focus-indicator acceptance threshold.

The light input border `#E5E5E5` against white is approximately 1.26:1. Where that border is the only indication of an editable field, it is insufficiently distinct.

These are token calculations. Actual rendering remains unverified.

### 3. Loading and pulse

The button component specifies a breathing loading label. The motion section explicitly prohibits pulse.

Resolve this in favor of the later, clearer prohibition. Use a stable label and a small spinner. Reduced motion should replace animation with static progress text.

### 4. Draft persistence

The CEO review describes navigation persistence as proposed. The design system already requires retention through page leave.

Reconcile the two documents by adopting draft persistence as a product requirement, subject to permitted storage and deletion rules.

## New components needed

These components extend the existing vocabulary.

| Component | Composition | Purpose |
|---|---|---|
| Conversation row | Text, metadata, activity badge and selected background | Queue navigation |
| Requirement strip | Wrapping fact text, evidence references and unknown states | Explain eligibility |
| Source coverage notice | Neutral or information treatment with last success | Expose partial results |
| Evidence disclosure | Anchored detail with fact origin and update time | Inspect a requirement |
| Posting identity line | Account, platform and target link | Confirm public destination |
| Submission result | Persistent notice with reply link or recovery | Prevent ambiguous outcomes |
| Permission record | Established fields, status and preview | Showcase consent |
| Platform permission row | Account identity, permission text and switch | Emergency control |
| Plan status row | Plan name, entitlement and relevant dates | Billing clarity |

No new visual language is necessary for these components.

## Issues

| ID | User experience | Principle broken | Recommended plan line | Decision |
|---|---|---|---|---|
| DS1 | Small post and composer text makes careful reading harder. | Readability | Add a 16/24 reading and editing variant for substantive content. | Design |
| DS2 | Dark-theme keyboard focus can disappear against a card. | Perceivability | Add a dark-theme focus token achieving at least 3:1 against every adjacent working surface. | Design |
| DS3 | Editable fields may blend into their backgrounds. | Affordance | Introduce an accessible field-boundary token while retaining quiet decorative dividers. | Design |
| DS4 | Activity vocabulary differs across the landing and future application. | Consistency | Adopt DR8 labels throughout the application, preserving existing token names. | Design |
| DS5 | Breathing labels conflict with the approved no-pulse direction. | Motion consistency | Remove label opacity cycling and keep stable progress text. | Design |
| DS6 | Evidence and source-coverage controls have no component definition. | System completeness | Extend DESIGN.md with the nine application components above. | Design |
| DS7 | Previously opened source links may look identical to untouched links. | Recognition over recall | Add accessible visited-link colors, underline offsets, selection, caret and scrollbar treatments for both themes. | Design |

**Pass 5 conclusion:** Keep the existing identity. The necessary changes concern product-specific components and accessibility, with no need for a visual redesign.

---

# Pass 6 — Responsive and accessibility

**Rating: 3/10**

**10/10 standard:** Every essential journey works with a keyboard, a screen reader, a narrow phone, a software keyboard, large text, reduced motion and both themes.

The existing 900 px breakpoint provides a starting point. It does not resolve how the application behaves on a phone.

A three-column workspace compressed vertically would create a particularly bad experience for a founder trying to revisit one conversation and finish a draft.

## Recommended viewport behavior

| Viewport | Navigation | Queue and detail | Composer |
|---|---|---|---|
| ≥1200 px | Persistent 232 px sidebar | List up to 380 px and comfortable detail | Inline below original post |
| 900–1199 px | Persistent sidebar where space permits | Narrower list, flexible detail with a readable minimum width | Inline, actions wrap when required |
| 600–899 px | Compact app header and accessible navigation drawer | List and detail become separate navigation states | Full-width editor beneath content |
| 320–599 px | Product name, current section and navigation control | Queue first, individual conversation screen on selection | Editor expands naturally with keyboard-safe actions |

The proposed narrow-screen navigation refines the system's existing stacking rule. It should be recorded explicitly in DESIGN.md.

## Mobile conversation detail

```text
┌────────────────────────────────┐
│ ‹ Discover          Product A  │
│                                │
│ Need a tool for 15 accounts    │
│ Reddit · 12 min ago            │
│                                │
│ [Still active]                 │
│ New reply today                │
│                                │
│ 15 accounts supported [P1,P2]  │
│ Budget unknown                 │
│ Weekly volume unknown          │
│ [Changed since last review]    │
│                                │
│ Original post              ↗   │
│ Complete permitted text wraps  │
│ into the available width.      │
│                                │
│ Your reply                     │
│ Posting as u/founder           │
│ To r/example · Original thread │
│ ┌────────────────────────────┐ │
│ │ Your editable text         │ │
│ │                            │ │
│ └────────────────────────────┘ │
│ Draft saved                    │
│                                │
│ [Generate reply] [Post reply]  │
│                                │
│ [Save]                [Close]  │
└────────────────────────────────┘
```

### Mobile interaction requirements

- Back returns to the previous list position and filter.
- Selecting a row opens a dedicated detail state.
- The operating system's Back action preserves the draft.
- The virtual keyboard must never obscure the active editor or posting identity.
- The composer uses at least 16 px text.
- No swipe gesture publishes, closes or otherwise performs an irreversible action.
- No essential information is available only through hover.
- The source URL wraps safely.
- Primary actions remain reachable without horizontally scrolling.
- The posting action is visibly distinct from Generate reply.

## Keyboard interaction

| Action | Recommended behavior |
|---|---|
| Skip to workspace | Visible skip link on focus |
| Navigate application | Standard links with current section identified |
| Move through conversations | Native focusable rows with optional arrow navigation |
| Open conversation | Enter or Space where appropriate |
| Return to queue | Back navigation restores previous row focus |
| Inspect evidence | Keyboard-accessible disclosure with expanded state |
| Write reply | Enter inserts a newline |
| Post reply | Explicit activation of Post reply only |
| Close disclosure or drawer | Escape restores focus to the initiating control |
| Toggle platform posting | Keyboard-operable switch with text status |
| Review consent | Logical field order and keyboard-accessible preview |

Do not bind Enter, Ctrl+Enter or another editor shortcut to public posting by default.

## Screen-reader requirements

- Use semantic navigation, main and complementary landmarks.
- Give each conversation a descriptive accessible name containing its title and source.
- Expose selection through programmatic state.
- Announce material changes without repeatedly interrupting typing.
- Use polite announcements for saving, generating, checking and confirmed results.
- Announce errors requiring immediate attention clearly.
- Associate errors and disabled-action explanations with their controls.
- Expose the posting account and target before the posting control in reading order.
- Provide descriptive evidence links, such as “Product pricing evidence for 15 connected accounts.”
- Use visible text for every state also represented by color or a dot.

## Touch, contrast and motion acceptance criteria

| Requirement | Proposed acceptance criterion |
|---|---|
| Interactive targets | Minimum 44 × 44 CSS px hit area, including small visual controls |
| Body and reading contrast | At least 4.5:1 |
| Essential control boundaries and focus | At least 3:1 against adjacent surfaces |
| Zoom | Functional at 200% text enlargement |
| Reflow | Essential journeys usable at 320 CSS px |
| Reduced motion | No animated sheen, spinner movement, scaling or press displacement |
| Dark theme | Independently tested focus, inputs, activity and notices |
| Language expansion | Long product names, usernames and evidence descriptions wrap |
| Non-Latin content | Original posts render legibly with appropriate fallback coverage |

The current 28–40 px buttons, 36 px fields and 32 × 20 switch can retain their visual dimensions where appropriate if their effective target area is enlarged without overlapping adjacent controls.

## Issues

| ID | User experience | Principle broken | Recommended plan line | Decision |
|---|---|---|---|---|
| A1 | Mobile users may scroll through the entire queue before reaching their selected post. | Responsive task continuity | Use distinct list and detail navigation below 900 px. | Design |
| A2 | Returning from a conversation can lose the previous reading position. | Context preservation | Restore queue filter, selected row, scroll position and focus. | Design |
| A3 | The software keyboard can hide the account or the publishing action. | Error prevention | Keep editor, identity and explicit actions accessible within the visible mobile viewport. | Design |
| A4 | Small badges, buttons and switches are difficult to operate by touch. | Motor accessibility | Provide 44 px effective targets with adequate separation. | Design |
| A5 | A keyboard user could accidentally publish while writing. | Deliberate action | Reserve editor Enter for text entry and require explicit button activation to post. | Design |
| A6 | A screen-reader user may miss a changed requirement or uncertain submission. | Accessible feedback | Define live announcements, associated descriptions and focus recovery for every asynchronous action. | Design |
| A7 | Long original posts and multilingual content may truncate or overflow. | Content integrity | Require natural wrapping, complete permitted text, fallback glyph coverage and narrow-screen reflow. | Design |
| A8 | Reduced-motion users may lose meaningful progress feedback. | Equivalent experience | Replace animated progress with persistent state labels when motion is reduced. | Design |

**Pass 6 conclusion:** Responsive and accessible behavior is the largest unresolved design risk. It should be specified before application components become difficult to change.

---

# Pass 7 — Unresolved design decisions

**Decision readiness: 4/10**

The gstack method treats Pass 7 as an unscored decision register. The separate readiness rating above satisfies the requested seven-pass assessment and is excluded from the overall gstack score.

**10/10 standard:** Every consequential choice has a documented outcome, the existing approvals remain intact, and implementation teams have no reason to invent product policy.

## 7.1. Source access and posting permissions

The most important product-level conflict is that the approved target includes publishing under the founder's account while the source investigation has cleared no commercial integration.

Treat each source as a set of independent permissions.

| Capability | Required visible distinction |
|---|---|
| Find conversations | Can the product discover items from this source? |
| Display original content | Can it show the original text or only an authorized link? |
| Store content | Can it retain the source material and for how long? |
| Generate from content | May it process this material for drafting? |
| Publish a reply | May the selected account send through earsburning? |
| Check submission outcome | Can it verify whether an uncertain submission succeeded? |

A connected account alone does not establish all six capabilities.

### Recommended publishing eligibility

| Condition | Discover | Monitor | Generate reply | Post reply |
|---|---|---|---|---|
| No cleared source access | No live card | No live mention | Unavailable | Unavailable |
| Permitted display, known closed discussion | Exclude from actionable queue | View-only | Suppress sales drafting | Disabled |
| Comment availability unknown | Clearly marked unknown | Clearly marked unknown | Only where processing is permitted | Disabled until confirmed |
| Link-only reference | Permitted reference under the applicable workflow | Link-only where permitted | Disabled without processing rights | Disabled |
| Known unsupported requirement | Exclude from suggested opportunities | Retain relevant mention | No promotional draft | Follow applicable eligibility |
| Account access lost during editing | Preserve current work | Preserve permitted content | Depends on processing rights | Disabled |
| Platform posting switched off | Preserve eligible review context | View-only | Depends on processing rights | Disabled |
| All relevant permissions confirmed | Eligible if request qualifies | Eligible | On explicit press | On explicit press |

The known-uncommentable exclusion remains the D13 rule for Discover. A link-only historical or pilot reference should not silently enter the live actionable queue.

## 7.2. Settings and connected accounts

Recommended future settings layout:

```text
Settings / Sources and accounts

Reddit
Connected account          u/founder
Discovery                  Available
Original post display      Available
Draft generation           Unavailable
Posting                    Turned off
Last successful check      Today at 10:42

[ ] Allow posting on Reddit

Turning this off prevents new replies from earsburning.
It does not remove replies already published.

[Manage connection]                         [Disconnect]
```

This is an illustrative future permission configuration. It does not claim Reddit access is currently available.

The emergency switch should remain reachable from the card's posting-permission explanation as well as Settings. A user should never have to search through billing, developer preferences or nested account menus to stop publishing.

## 7.3. Billing and D14

D14 changes the smoke-test presentation. It does not establish production subscriptions, payment authorization or built entitlements.

The proposed commercial structure is:

| Proposed plan | Monthly price | Discover entitlement hypothesis |
|---|---:|---|
| Starter | $19 | One founder, one product, individual review |
| Pro | $39 | One product, shared team queue, assignment and handoff history |
| Business | $79 | Up to three products, separate rules and queues, cross-product reporting |

All three include the proposed requirement check, change tracking and optional drafting.

Monitor and Showcase remain separately unpriced. Neither is included in the proposed Discover prices.

### Recommended future billing experience

```text
Plan and billing

Discover Starter
Proposed entitlement
1 founder · 1 product

Plan features
  Requirement checks
  Conversation changes
  Optional reply drafting

Monitor                           Pricing undecided
Showcase                          Pricing undecided
```

Once actual billing is authorized, the page should display verified subscription state, applicable amount, payment interval, renewal or end date, available entitlement, and consequences of changing or cancelling.

No production billing controls should be implied by the smoke test.

### Billing decisions to resolve before implementation

| Question | Recommended treatment |
|---|---|
| What happens when a Business customer moves to Starter? | Let them select the retained product and preview affected work before committing. |
| What happens to extra users on downgrade? | Explain the exact loss of access and preserve permitted historical attribution. |
| What if a source disappears during a paid month? | Show the coverage interruption clearly and apply an owner-approved commercial remedy. |
| What happens to drafts after cancellation? | Define retention and exit behavior before charging. |
| Can withdrawal be blocked behind a paid plan? | Keep correction and withdrawal available regardless of payment status. |
| Does a smoke-test click create an account or order? | No. Preserve D14.6 and D14.7 disclosure and no-charge behavior. |

D14's primary metric remains priced checkout intent among qualified visitors. It cannot establish the usability of billing management, retention or willingness to pay for delivered service.

## 7.4. Decision register

The following consolidates the findings across all seven passes. Deferring them invites inconsistent implementation.

| Decision needed | If deferred | Recommendation | Authority |
|---|---|---|---|
| Default application destination | A generic dashboard becomes the home screen. | Open the selected product's Discover queue. | Design |
| Setup completeness | Incomplete product descriptions produce unsupported matches. | Require basic product context and identify unknown facts explicitly. | Design |
| Evidence behavior | Product claims become opaque or overconfident. | Make facts inspectable and show unsupported or unknown values. | Design |
| Queue organization | Reviewed threads remain indistinguishable from new work. | Use To review, Saved and History. | Design |
| Material-change rule | Every new comment competes for attention. | Resurface once for meaningful new decision evidence. | Design |
| Queue cap and freshness | Users receive unexplained omissions or implicit response-time promises. | Define capacity, expected checking cadence and coverage disclosure. | Owner |
| Draft retention | Users lose work or retain material beyond permitted limits. | Adopt per-conversation recovery with approved retention rules. | Design / Owner |
| Unknown posting result | A timeout creates duplicate public comments. | Persist uncertainty and reconcile before retry. | Design |
| Account and source permissions | Account connection is mistaken for publication rights. | Show separate capabilities and block unavailable actions. | Design |
| Source clearance | The application promises unavailable commercial service. | Approve sources and their individual rights before activation. | Owner |
| Notification channels | Unapproved delivery services enter scope. | Start in-app and resolve external delivery independently. | Owner |
| Monitor classification | Mentions become unwanted sales opportunities. | Share the conversation record and separate mention intent. | Design |
| Showcase approval | A quote is published beyond the author's permission. | Require exact placement-specific approval. | Design |
| Publication and withdrawal operations | Revocation cannot be guaranteed. | Establish approved destinations, evidence and removal responsibilities. | Owner |
| Production plan terms | Smoke-test offerings become accidental commitments. | Keep proposed and active subscription states separate. | Owner |
| Team authority | An assignment can authorize the wrong person to publish. | Approve a role and responsibility model before Pro implementation. | Owner |
| Mobile navigation | The detail becomes inaccessible below a long queue. | Use list-to-detail navigation with context restoration. | Design |
| Accessible component variants | The product ships with low-contrast focus and undersized targets. | Amend tokens and effective target specifications. | Design |

---

# Scope reconciliation

## What already exists

Preserve these approved product decisions.

- Segment A remains primary. Segment M remains a separate commercial investigation.
- Discover, Monitor and Showcase remain mandatory, built in that order.
- Each module retains its own demand check and revision path.
- The original post and evidence precede the reply.
- Generate reply is optional and user-initiated.
- Post reply is separate, explicit and under the founder's account.
- No extra confirmation dialog is added to the approved D13 posting flow.
- Known-uncommentable opportunities are excluded from Discover.
- Monitor retains permitted view-only mentions.
- Source rights remain unresolved.
- The concierge pilot has no application and does not measure composer behavior.
- D14's proposed prices apply to Discover only.
- The existing visual identity and static activity indicators remain binding.

## NOT in scope

| Item | Reason |
|---|---|
| An executive analytics dashboard | It does not help the founder complete the primary decision. |
| AI opportunity scores | The evidence does not support a calibrated probability of purchase. |
| Automated or scheduled posting | Excluded by D7 and D13. |
| Voting and direct messaging | Excluded by the CEO plan. |
| Automated testimonial outreach | Requires separate explicit approval and a consent process. |
| Unlicensed source ingestion | No commercial source is cleared. |
| Paid API commitments | Requires source and spending decisions. |
| Messenger or email delivery | External delivery remains unapproved. |
| Production payment processing | D14 is a no-charge smoke test. |
| Agency pricing or additional tiers | Outside the approved three-tier smoke test. |
| Automatic inclusion of Monitor or Showcase in Discover prices | Contradicts D14.3. |
| Removal of any mandatory module | Contradicts D10 and D11. |
| A separate mobile-native application | The requested responsive web application remains sufficient for this review. |

---

# Implementation tasks

These are proposed tasks for the subsequent product and engineering specifications. They are not approved implementation assignments.

Estimates are rough specification and prototype effort, assuming existing product documents and the binding design system. They exclude production integrations, commercial approval, deployment and external testing. CC estimates represent assisted drafting and prototyping effort, with human review still required.

| Task | Priority | Work | Source findings | Human / assisted estimate | Verification |
|---|---|---|---|---|---|
| T1 | P1 | Specify product setup and evidence fields | IA1–IA2, J1 | 4h / 45m | Configure supported, unsupported and unknown capabilities |
| T2 | P1 | Define queue, detail and history navigation | IA3–IA6, AI1 | 5h / 1h | Open, save, close, return and restore position |
| T3 | P1 | Specify source capabilities and differentiated empty states | ST1, ST7, Pass 7 | 4h / 45m | Exercise no sources, no matches and interrupted coverage |
| T4 | P1 | Complete composer and submission state machine | ST2–ST5, ST8–ST9 | 6h / 1.5h | Run D13 safeguards and uncertain-delivery cases |
| T5 | P1 | Define material changes and one-time resurfacing | J2–J4 | 3h / 45m | Replay both case-eight histories and repeat events |
| T6 | P1 | Specify responsive navigation and accessibility | A1–A8 | 6h / 1.5h | Keyboard, narrow viewport, zoom, screen reader and mobile keyboard checks |
| T7 | P1 | Amend component and token specifications | DS1–DS7 | 4h / 1h | Verify light/dark contrast, motion and effective targets |
| T8 | P2 | Specify Monitor's mention and view-only journey | J5–J6 | 3h / 45m | Test tagged mention, recommendation and closed discussion |
| T9 | P2 | Specify Showcase permission lifecycle | J7–J8, ST10 | 5h / 1h | Change destination, revoke permission and test partial removal |
| T10 | P2 | Specify settings, external notification boundaries and billing states | IA7, J9, Pass 7 | 5h / 1h | Verify proposed versus active plans, account identity and switching behavior |

Suggested artifacts for later authorized work are `docs/product/design-review.md`, `docs/product/eng-review.md`, the working CEO plan and `DESIGN.md`. Application file paths should be chosen when the implementation architecture exists.

## Required D13 verification

The CEO plan requires one test per safeguard. The UX review turns those requirements into visible acceptance checks.

| Rule | Acceptance check |
|---|---|
| D13-1 | A known locked thread never appears as an actionable Discover opportunity. Unknown availability is labeled accurately. |
| D13-2 | A permitted locked mention remains readable in Monitor without sending. |
| D13-3 | Current text, account and target discussion are visible before posting, without an extra confirmation window. |
| D13-4 | Editing, generating, navigating and reopening never send a reply. |
| D13-5 | Revoked authorization, generation failure and known posting failure preserve the founder's text and display the reason. |
| D13-6 | Double activation and timeout recovery cannot create duplicate comments. |
| D13-7 | Confirmed success displays a durable source link. Known failure displays an explanation. |
| D13-8 | Forbidden or unconfirmed posting cannot be triggered by mouse, keyboard or stale UI. |
| D13-9 | Turning off one platform blocks its new submissions without changing another platform. |
| D13-10 | Every safeguard has an independently reproducible acceptance case. |

Additional regression cases should cover source deletion, changed requirements during editing, a late generated draft, a switched account and a restored unknown submission.

## Deferred design debt — proposed TODOs

| TODO | Why it matters | Benefit | Cost or risk | Dependency |
|---|---|---|---|---|
| Define draft retention across devices | A founder may resume work on mobile | Continuity | Storage and deletion obligations | Approved data policy |
| Define shared-queue ownership | Pro introduces multiple reviewers | Clear responsibility | Permissions and conflicting edits | Pro scope approval |
| Define source-outage billing treatment | A paid service may lose useful coverage | Commercial trust | Financial commitments | Pricing and source agreements |
| Define controlled publication removal | Showcase depends on revocable permission | Verifiable withdrawal | Operational complexity | Publication architecture and terms |
| Define external notification preferences | Founders may want timely updates | Faster return visits | Cost, interruption and personal data | Authorized delivery channels |

No TODO file was modified.

---

# Design review completion summary

| Review dimension | Initial | After review | Remaining issue |
|---|---:|---:|---|
| Step 0 — Overall impression | 5/10 | 5/10 | Application journey incomplete |
| Pass 1 — Information architecture | 5/10 | 5/10 | Setup, navigation and product context |
| Pass 2 — Interaction states | 4/10 | 4/10 | Recovery and uncertain outcomes |
| Pass 3 — Journey and emotional arc | 5/10 | 5/10 | Return experience and permission lifecycle |
| Pass 4 — AI slop risk | 8/10 | 8/10 | Copy and implementation discipline |
| Pass 5 — Design system | 7/10 | 7/10 | Accessible tokens and missing components |
| Pass 6 — Responsive and accessibility | 3/10 | 3/10 | Mobile navigation and complete accessible behavior |
| Pass 7 — Decision register | Unscored | Unscored | Owner and design decisions pending |
| **Overall gstack score** | **3/10** | **3/10** | Lowest score across Passes 1–6 |

The scores remain unchanged because this is a read-only review. Recommendations have not been approved or incorporated into the governing plan. Awarding higher scores for proposed remedies would overstate progress.

Four primary wireframes and one mobile variation are provided as review evidence. None is an approved visual mockup.

## GSTACK REVIEW REPORT

| Review | Trigger | Status | Findings |
|---|---|---|---|
| CEO Review | `/plan-ceo-review` | Issues open | D1–D13 recorded, existing business decisions outstanding |
| Previous design review | `/plan-design-review` | Superseded for this scope | Landing-only assessment |
| Whole-product design review | `/plan-design-review` | **Issues open** | Initial impression 5/10, minimum dimension 3/10, seven passes evaluated |
| Engineering review | `/plan-eng-review` | Required | Application data flows, permission enforcement, delivery reconciliation and failure behavior require verification |

**Verdict:** The product direction is coherent enough to advance to a detailed engineering review. The application design is not yet complete.

The highest-value next design work is the setup-to-first-decision journey, followed by posting recovery and responsive behavior.

The course's Part 1.2 requirement to show UX friction and resulting scope changes is addressed below. This file is the committed Part 1.2 artifact (#30).

---

# 1. What was cut or changed

These are concrete recommended amendments to the CEO-reviewed plan.

| Original plan or unresolved direction | Recommended change | Reason |
|---|---|---|
| Product facts enter the architecture without a defined setup experience | Add a three-step product setup with evidence and explicit limitations. | Prevent misleading matches at their origin. |
| The product begins conceptually with a queue | Make the selected product's Discover queue the application home. | Give returning founders immediate access to work. |
| Queue behavior is largely implicit | Introduce To review, Saved and History. | Provide a predictable home for every decision. |
| The D9 status line contains several different meanings | Preserve one logical status strip and distinguish requirement evidence, unknowns, activity and changes. | Prevent activity from implying suitability. |
| Warm, Cooling and Closed remain potential application labels | Adopt Still active, Going quiet and Closed with supporting time facts. | Make state readable without learning internal terminology. |
| A card can return after a material change | Specify qualifying events, one-time resurfacing, duplicate suppression and closure reasons. | Protect attention. |
| Draft persistence is an open CEO proposal | Promote draft recovery to an explicit requirement. | Prevent avoidable loss of work. |
| Status refresh during typing is an open proposal | Update evidence without replacing text or moving focus. | Preserve writing context. |
| Posting failure and duplicate protection are specified broadly | Add a durable unknown-submission state before permitting retry. | Prevent duplicate public comments. |
| Posted feedback may rely on a toast | Retain a permanent result and source link on the record. | Make outcomes verifiable later. |
| Source access is treated mainly as a technical constraint | Expose independent discovery, display, processing and publishing permissions. | Prevent false assumptions about connected accounts. |
| Empty queue behavior is undefined | Separate setup incomplete, source unavailable, no matches, interrupted checks and caught-up states. | Protect trust in coverage. |
| Monitor is defined principally by its brand-mention label | Add explicit mention classifications and a shared conversation history. | Avoid duplicate reviews and inappropriate sales suggestions. |
| Showcase minimum is a consent record | Extend it into an approval, publication and withdrawal lifecycle. | Make permission enforceable across destinations. |
| Notification delivery remains open | Start with in-app return information. Defer external channels. | Avoid recreating alert fatigue or introducing unapproved services. |
| Higher pricing tiers are proposed in the smoke test | Separate proposed entitlements from working subscription management. | Avoid accidental commercial commitments. |
| Application layout stacks below 900 px | Specify list-to-detail navigation and context restoration. | Make the core workflow usable on a phone. |
| Existing tokens include small controls and weak dark focus | Add accessible target areas, content typography and theme-specific focus treatment. | Make the same workflow usable across input methods. |
| Loading labels breathe | Remove opacity pulsing. | Honor the owner's no-pulse direction. |

### Explicit cuts from the proposed application experience

- No initial analytics dashboard.
- No generic opportunity or AI confidence score.
- No automatic draft on opening a conversation.
- No notification for an immaterial new comment.
- No new actionable task for an unchanged repost.
- No promotional draft for a known product mismatch.
- No independent duplicate reply history between Discover and Monitor.
- No automatic transformation of a compliment into a public testimonial.
- No production checkout or paid entitlement inferred from D14.
- No additional posting confirmation modal.
- No background publishing or automatic retry of uncertain public submissions.

The three mandatory modules remain intact.

# 2. Proposed decisions

Suggested identifiers use the `UX` prefix to avoid colliding with the existing CEO and landing decision numbers.

1. **UX1.** Open the selected product's Discover queue as the application home.
2. **UX2.** Use a three-step setup covering product and audience, facts and limits, then source availability.
3. **UX3.** Record supported, unsupported and unknown capabilities separately, with inspectable evidence for positive product claims.
4. **UX4.** Allow product setup to finish without a live source and clearly disclose unavailable discovery.
5. **UX5.** Organize Discover into To review, Saved and History, with Posted and Closed accessible from history.
6. **UX6.** Use one canonical conversation record per product and preserve its classifications across Discover and Monitor.
7. **UX7.** Display requirements, evidence, unknowns and material changes before the original post.
8. **UX8.** Use Still active, Going quiet and Closed with time facts throughout the application, retaining the existing internal badge tokens.
9. **UX9.** Keep activity, product suitability and posting availability visually and semantically independent.
10. **UX10.** Resurface a reviewed conversation once for a material decision-changing event and explain the reason.
11. **UX11.** Close resolved or unavailable requests quietly and retain a permitted explanation in history.
12. **UX12.** Preserve unsent drafts per product, conversation and posting identity across navigation, subject to approved data rules.
13. **UX13.** Refresh changed requirements without overwriting user text or interrupting editing.
14. **UX14.** Never insert a late generated draft over intervening user edits without explicit replacement consent.
15. **UX15.** Preserve D13's inline posting preview, explicit Post reply action and absence of an extra confirmation dialog.
16. **UX16.** Persist an unknown-submission state and prevent repeat sending until the previous outcome is established.
17. **UX17.** Retain confirmed posting results, account, time and source link on the conversation.
18. **UX18.** Show a specific explanation for every unavailable posting action.
19. **UX19.** Display source capabilities separately for discovery, display, storage, generation, posting and outcome verification.
20. **UX20.** Distinguish incomplete setup, unavailable sources, no matches, interrupted checks and completed review.
21. **UX21.** Expose a per-platform emergency posting switch and block new sends while its effective state is uncertain.
22. **UX22.** Make in-app changes the initial notification experience and defer external delivery pending approval.
23. **UX23.** Classify Monitor mentions by their actual intent and retain view-only access wherever permitted.
24. **UX24.** Require a deliberate transition from a conversation to a Showcase permission record.
25. **UX25.** Bind Showcase approval to exact quotation, byline and destination, requiring fresh approval for material changes.
26. **UX26.** Separate permission approval from publication and display withdrawal progress per controlled placement.
27. **UX27.** Keep the three D14 tiers explicitly proposed until production commercial terms and entitlements are approved.
28. **UX28.** Keep product identity visible across review, drafting, settings and future multi-product workflows.
29. **UX29.** Use dedicated mobile list and detail states below 900 px with restored focus, filters and scroll position.
30. **UX30.** Provide 44 px effective touch targets, accessible keyboard navigation, screen-reader feedback and reduced-motion equivalents.
31. **UX31.** Add a 16 px reading and editing variant and accessible theme-specific focus and field tokens.
32. **UX32.** Remove breathing loading labels and preserve the static activity indicator.
33. **UX33.** Extend the design system with conversation rows, evidence disclosures, source notices, posting results and permission records.
34. **UX34.** Preserve the staged Discover → Monitor → Showcase roadmap and evaluate each module independently.

# 3. Items that need the owner

1. **Source and processing rights.** Approve which sources may be searched, displayed, stored, processed by AI and used for publishing. No source is currently cleared in the supplied evidence.
2. **Commercial service promise.** Decide coverage, freshness, queue limits, source-outage remedies and the price following a failed payment test.
3. **Production subscriptions.** Approve actual Starter, Pro and Business entitlements, payment terms, cancellation, downgrade and retention behavior. D14 remains a smoke test.
4. **Team authority.** Decide who can view, assign, edit and publish replies under the proposed Pro and Business plans.
5. **Data retention and legal terms.** Approve draft storage, source deletion, account disconnection and handling of permission evidence.
6. **External communication.** Approve any notification channel, paid service, recruitment, permission request or pilot outreach beyond existing authorization.
7. **Showcase publication.** Approve acceptable evidence of consent, supported destinations, attribution terms and withdrawal obligations.
8. **Validation decisions.** Resolve the existing pilot authorization, Monitor and Showcase demand thresholds, D11 revision time box and outstanding course comparator ruling.

**Final recommendation:** Approve the application design direction around the founder's review decision first. The strongest version of earsburning is a tool that helps someone recognize when their product genuinely helps, answer in their own words, and confidently leave the rest alone.
