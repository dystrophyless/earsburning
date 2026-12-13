# Which publishing requests deserve an alert?

[Issue #14](https://github.com/dystrophyless/earsburning/issues/14) · [44 product decisions](screen.csv) · [Independent review form](review.html) · [Invitation drafts](invitations.md)

**Ask where the content starts before asking about budget.** In this replay, a manager scheduling five venues from one dashboard and a creator posting in the native apps need different products. Only one of the 22 requests made both shortlists.

This is a desk assessment on 14 December 2026. **Zero founders have rated these examples.** No live product tests, automated replies or sales were involved. The judgments below are predictions to check with the teams.

## Estimated review load

Each team sees the same 22 historical requests under the category baseline. A second baseline shows only the five with a positive spending signal in #12. The proposed filter surfaces only `review` rows. It holds `check` rows for clarification and excludes `skip` rows.

| Product | Category | Paid only | Review now | Check | Skip | Paid among review | Review without paid signal |
|---|---:|---:|---:|---:|---:|---:|---:|
| Post Bridge | 22 | 5 | 6 | 6 | 10 | 2 | 4 |
| Repurpose.io | 22 | 5 | 3 | 12 | 7 | 0 | 3 |

- Feeding only the shortlist to a founder would remove 16/22 and 19/22 cards respectively. If the founder must also resolve every uncertainty, they still see **12 and 15**. The amount of time saved is unknown.
- The five paid signals map to two reviews, one check and two skips for Post Bridge. For Repurpose.io they map to four checks and one skip. A paid-only feed would hide seven of nine proposed reviews across the two teams. These nine decisions concern eight distinct posts.
- The strongest shared exclusion is the four requests for sustained free use. The teams would also both skip the how-to question, the unified inbox request and the sign-off workflow under these rules.
- This is a filter on an already screened pool. It does not measure discovery recall, the value of a reply, whether a post is still open, or whether founders would pay for EarsBurning.

## What the founder would see

| Request | Post Bridge | Repurpose.io |
|---|---|---|
| [Five venues, three networks each](https://www.reddit.com/r/digital_marketing/comments/1y9544m/reasonably_priced_social_media_scheduling_platform/) | **Review.** Fifteen accounts fit the $39 monthly tier. Ask about volume per venue. | **Check.** Can the marketer supply a connected source and work within the scheduling limits? |
| [Publish directly from AI tools](https://www.reddit.com/r/vibecoding/comments/1y9e80s/whats_your_favourite_social_media/) | **Review.** Scheduling and network-specific captions are available programmatically. Check media types. | **Check.** A scheduled workflow alone does not establish direct API control. |
| [Native TikTok and Instagram first](https://www.reddit.com/r/automation/comments/1yfefwp/crosspost_automatically_when_i_publish_in_the/) | **Skip.** A fresh upload breaks the requested workflow. | **Review.** Video can flow to Shorts, Threads and LinkedIn. Confirm video scope and acceptable delay. |
| [Try Shorts to Reels with captions](https://www.reddit.com/r/SocialMediaManagers/comments/1yflseu/tool_to_republish_youtube_shorts_as_instagram/) | **Skip.** The user wants to pick up new Shorts automatically. | **Check.** YouTube input needs a paid plan. The trial preference and caption requirement remain unresolved. |
| [Agency manager switching accounts](https://www.reddit.com/r/SocialMediaMarketing/comments/1xxu2yn/what_software_do_agency_social_media_managers_use/) | **Review.** Multiple connected accounts fit. Avoid promising approval tools. | **Review.** A client can connect once for distribution. Confirm whether the manager needs more than publishing. |

## How the replay works

Use the [frozen #12 request table](https://github.com/dystrophyless/earsburning/blob/a201d1466066862afb241d2cc1c373ac968b6049/docs/product/problem-search/requests.csv) in file order where `product = Post Bridge`. This field identifies the search category. No requester had to name Post Bridge. The [four search queries](https://github.com/dystrophyless/earsburning/blob/a201d1466066862afb241d2cc1c373ac968b6049/docs/product/problem-search/queries.csv) cover 13 November through 12 December UTC. Keep each canonical post once, including case 5 with two cross-posts. Cases 7 and 15 have only search evidence. The other 20 had public post text or saved excerpts. The form uses summaries, with links for context.

One assessor applied the [interview findings](../cusdev-synthesis.md) retrospectively. The products represent two different workflows, publishing from a dashboard and redistributing media from a connected source. Current documentation may differ from what each service offered when the author posted.

1. **G — eligibility.** Hold title-only cases. Skip requests for instructions alone. Check that the author still has a choice to make at the time of the post. Keep original payment labels for comparison.
2. **Skip** when the requested workflow conflicts with a documented limit. An ongoing free requirement excludes trials. Treat sign-off and a shared inbox as required when they are central to the problem.
3. **Check** when a core capability or input remains unverified. A preference for a trial is negotiable. A stated lack of budget is binding. Missing evidence alone never establishes incompatibility.
4. **Review** when the core task has a documented route. Include caveats such as network limits, the exact AI client or the buyer's budget. A review is an invitation to inspect a historical example. Live use would require checking freshness, existing answers and community rules.

### Product evidence

The basis codes in [screen.csv](screen.csv) refer to these first-party pages. Claims are limited to the capabilities used in the decision.

| Code | Evidence |
|---|---|
| P1 | [Pricing](https://www.post-bridge.com/pricing) and [trial](https://www.post-bridge.com/cross-posting) cover 15 accounts at $39/month, supported networks and seven trial days. |
| P2 | [Account management](https://www.post-bridge.com/manage-multiple-social-media-accounts) and [scheduler](https://www.post-bridge.com/social-media-scheduler) cover bulk media, calendar, multiple accounts and lack of sign-off and unified inbox. The pages differ on client separation, so do not promise it. |
| P3 | [Agent tools](https://www.post-bridge.com/mcp/docs) document scheduling, multiple targets and per-network overrides. |
| P4 | [Cross-posting rules](https://support.post-bridge.com/social-media-connections/how-post-bridge-handles-cross-posting-to-multiple-platforms) require fresh uploads for previously published material. |
| R1 | [Pricing](https://repurpose.io/pricing/) and [plan limits](https://support.repurpose.io/en/article/understanding-plan-limitations-s0aon1/) cover ten free publications and exclude YouTube input on free accounts. |
| R2 | [Platform roles and trial limits](https://support.repurpose.io/en/article/supported-platforms-roles-and-media-types-j22278/) distinguish sources from destinations and supported formats. |
| R3 | [Scheduling](https://support.repurpose.io/en/article/how-scheduling-works-in-repurpose-setup-and-limits-iyhn5d/) and [auto publishing](https://support.repurpose.io/en/article/how-auto-publishing-works-in-repurpose-aktmnm/) cover connected sources, existing and future media, polling delay and five daily slots for the relevant scheduled workflows. |
| R4 | [Image support](https://support.repurpose.io/en/article/image-support-for-posts-and-stories-knx7ju/) covers TikTok slideshows and Instagram's ten-image destination limit. |
| R5 | [Workflow builder](https://repurpose.io/post-one-reach-everywhere/) supports distributing new material from one source to several destinations. |
| R6 | [Calendar](https://support.repurpose.io/en/article/calendar-view-114r1jj/) covers scheduled items and video previews. |
| R7 | [Agency workflows](https://repurpose.io/repurpose-io-vs-later/) describe one-time client connections and exclude approval workflows and an engagement inbox. |

## Independent check

Start with the [three neutral examples](invitations.md). Record any responses separately as qualitative feedback. The examples were selected to expose different decisions and cannot estimate accuracy.

For a complete comparison, give a developer who handles acquisition only the downloaded [review.html](review.html). Open locally and select the correct product. The form contains no ratings or answer key. Ask for a decision as of each posting date, a reason and any prior discovery through their own search. Export before closing. Keep individual answers private. Record which examples they previously saw.

Join each export to the matching product column by `post_id`. For each of the three filters, report how many surfaced cards the reviewer would answer, how many they would pass over, and how many reply-worthy cards were withheld. Show undecided and missing answers separately. Compare on the same rated posts, and flag any prior exposure. A missing rating is never a pass. A second reviewer, fresh requests and observed behavior would be needed to test generalization.
