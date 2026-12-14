# What breaks when founders publish proof?

14 December 2026 · [Issue #21](https://github.com/dystrophyless/earsburning/issues/21) · [First four alternatives](direct.md) · [Source log](sources.csv) · [Review decisions](reviews.csv) · [Social decisions](social.csv)

**Three Testimonial.to reviewers described limited control over how testimonials look on their own sites.** The strongest consequence in this sample came from a different problem. A paying Senja customer reported exporting their data and cancelling after unanswered support follow-ups. Neither result shows that founders would buy EarsBurning.

## Expand the shortlist by job

Start with the [suite comparison](../competitive-analysis.md) and [pricing review](../discovery-pricing-review.md). Include adjacent Reddit tools even where customer evidence is sparse. These are search targets, with overlapping jobs. The grouping describes why we looked. A mention of a tool does not establish that it offers every workflow.

| Search target | Reason to include | Use reports | Of which 1–3 stars |
|---|---|---:|---:|
| EmbedSocial | Suite spanning all three jobs | 5 | 1 |
| Senja | Showcase | 6 | 0 |
| Testimonial.to | Showcase and Monitor | 6 | 2 |
| StoryProof | Showcase | 0 | 0 |
| Xquik | Monitor | 0 | 0 |
| Mention Drop | Monitor and Discover | 0 | 0 |
| [Redreach](https://redreach.ai/), RedShip, Reppit AI | Discover | 0 | 0 |
| [ReplyAgent](https://replyagent.ai/), [Prospy](https://prospy.io/), [ReddFox](https://reddfox.ai/), [HeyOP](https://heyop.ai/) | Discovery and outreach alternatives | 0 | 0 |

Count a specific limitation or failure described in use, including setup, in a mixed or positive review or an unrated post. Count one source entry once even with several problems. Keep wishes, generic caveats, supplier comparisons, reader objections and unconfirmed use outside. Decisions are judgments. Different URLs may represent the same person. Zero means no qualifying entry in the captured material. Coverage differs sharply by product.

## What the reports change

- **Showcase.** On [G2](https://www.g2.com/products/testimonial/reviews), g2-1, g2-3 and g2-6 concern design control. All three were invited reviews. Only g2-3 scored 3 or below. Another user reported that setup identified the hosting platform Coda as the business and stopped there without contacting support. A [Product Hunt reviewer](https://www.producthunt.com/products/testimonial/reviews) limited use because of a policy on social iframe tracking. This describes their policy, with no independent tracker audit.
- **Reliability and recovery.** [Senja](https://www.producthunt.com/products/senja/reviews) p1-5 describes cancellation and p1-7 describes slow embeds and unreachable support. Other reviewers praise support. [EmbedSocial](https://www.g2.com/products/embedsocial/reviews) g0-3 reports trouble changing templates and delayed support. [One user regenerated widgets](https://x.com/rrmdp/status/1847660931553099970) after Instagram feeds stopped. The cause is unknown. A useful test would compare a static, editable proof card with an embed when the upstream post disappears. Verify permission and withdrawal handling before publication.
- **Discover.** A [Redreach comparison](https://www.reddit.com/r/microsaas/comments/1qw6hpw/i_tested_every_reddit_marketing_tool_in_2026_so/) discusses search ranking versus buyer intent. Vendors participate. A [Redreach reader](https://www.reddit.com/r/algotrading/comments/1t8013r/update_roast_my_options_strategy_again_now_with_4/okya68a/) and a [ReddFox reader](https://www.reddit.com/r/IndieGaming/comments/1y7eszo/why_a_roguelites_first_20_minutes_tell_you_if_the/19tbbw4ir61gg/) object to promotional replies. Neither establishes lost sales or a customer's experience. Keep the [earlier relevance test](direct.md) and leave the decision to reply with the founder.
- **Monitor.** A [Mention Drop discussion](https://www.reddit.com/r/SideProject/comments/1rz1k9z/i_built_a_google_alerts_replacement_because_it/) includes missed mentions attributed to Google Alerts and a question about coverage behind logins. Neither is a reported Mention Drop failure. Senja's filtering issue concerns retrieving testimonials already collected. No new case here measures the value of faster mention alerts.

## Payment and substitution

[One author reports spending $70/month on Testimonial.to](https://x.com/thejustinwelsh/status/1482136995375812611). [Another cites price as a reason to display nothing](https://x.com/dagorenouf/status/1838550092455846293) and names both Senja and Testimonial.to. These are historical statements, with no verified transactions, current price check or measured lost revenue. [A Senja user suggests building the display with Claude](https://x.com/adrian_spataru/status/1838685300270289164). Their estimate is untested. A single prompt can generate markup. Keeping it in sync and recovering from failures require additional work. This evidence does not establish demand for that work as a subscription.

## Collection boundaries

Browser Use in Edge, public pages only. Follow the exact URLs in the source log. Card IDs use source key and one-based visible order. G2 dates use month/day/year. Ranking may change. No individual score was inferred from a page average or from sentiment.

- G2 showed 105 EmbedSocial, 22 Senja and 14 Testimonial reviews. The Testimonial reviews explicitly reference Testimonial.to. We screened ten visible cards per product including the dislike sections. Adding `?page=2#reviews` for each product and pages 3–11 for EmbedSocial repeated the initial dates in order. The EmbedSocial one-star filter returned g0-3 again. Product Hunt showed 1, 9, 10 and 1 readable cards for EmbedSocial, Senja, Testimonial and StoryProof respectively, against 1, 28, 10 and 2 listed. Ignore AI summaries and related product cards. Some text may be collapsed.
- [WordPress](https://wordpress.org/plugins/search/embedsocial/) lists two plugins from the publisher. EmbedAlbum Pro has one low rating among five. The [settings review](https://wordpress.org/support/topic/install-activate-nothing-no-settings-nor-controls/) and [Google reviews support topic](https://wordpress.org/support/topic/google-reviews-not-showing-2/) are leads only. EmbedStories shows three five-star ratings. Edge timed out reconnecting for topic bodies and replies. No WordPress entries counted. The [Shopify listing](https://apps.shopify.com/embedsocial-shoppable-ugc/reviews?locale=en) showed no reviews. Trustpilot provided no usable pages. A failed slug on Product Hunt, AppSumo or G2 leaves availability unknown.
- Reddit comment searches used relevance (r) and new (rn), with brand and domain variants. X Latest (x) combined names with use, switching and failure terms. Five scrolls on X, rendered search results on Reddit, excerpts only. Deduplicate by platform ID and keep all matching search keys. The social ledger covers 107 Reddit comment links and 39 X posts. Ten selected Reddit threads supplied context from 81 visible comment elements including repeats. We screened for relevant exchanges, without treating these elements as additional independent observations. Parent posts, collapsed replies and X conversation trees were not systematically captured.
- This adds 13 candidates to the [earlier screen](direct.md). Keep the [original 102 reviews](README.md), Bazzly and Hootsuite separate. No single product here reaches 100 complaints. This expansion cannot satisfy that course threshold or establish willingness to pay for EarsBurning.

## Recount

Run from this directory with Python 3.

```python
import csv
from collections import Counter

def read(name):
    with open(name + '.csv', encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))

sources, reviews, social = map(read, ['sources', 'reviews', 'social'])
keys = {s['key'] for s in sources}
assert len(keys) == len(sources)
assert len({s['product'] for s in sources}) == 13
assert len({r['card'] for r in reviews}) == len(reviews) == 51
assert all(r['card'].split('-')[0] in keys for r in reviews)
assert all(set(r['queries'].split()) <= keys for r in social)
assert len({r['url'].strip('/').split('/')[-1] for r in social}) == len(social) == 146
assert sum('reddit.com/' in r['url'] for r in social) == 107
assert sum(int(s['result'].split()[0]) for s in sources if s['key'].startswith('thread')) == 81
reports = [r for r in reviews + social if r['decision'] == 'report']
low = [r for r in reports if r.get('stars') and 1 <= float(r['stars']) <= 3]
assert Counter(r['product'] for r in reports) == {'EmbedSocial': 5, 'Senja': 6, 'Testimonial.to': 6}
assert Counter(r['product'] for r in low) == {'EmbedSocial': 1, 'Testimonial.to': 2}
print(len(reports), len(low))
```
