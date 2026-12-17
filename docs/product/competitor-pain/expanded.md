# What breaks when founders publish proof?

14 December 2026 · [Issue #21](https://github.com/dystrophyless/earsburning/issues/21) · [First four alternatives](direct.md) · [Source log](sources.csv) · [Review decisions](reviews.csv) · [Social decisions](social.csv)

**Three Testimonial.to reviewers described limited control over how testimonials look on their own sites.** The strongest consequence in this sample came from a different problem. A paying Senja customer reported exporting their data and cancelling after unanswered support follow-ups. Neither result shows that founders would buy earsburning.

## Updated after checking G2 pagination on 14 December 2026

**88 distinct EmbedSocial cards screened out of 105 listed on G2.** The [38 public views](g2-views.csv) contain 307 card appearances, including all 20 previously seen cards. The [68 additional decisions](g2-extra.csv) yield six concrete consequences, 20 other limitations and 42 exclusions. Every additional rating was above three. These overlapping views deliberately sample different industries, regions, company sizes and roles. They cannot estimate prevalence.

| Scope across sources | Broad use problems | With a consequence | Rated 1–3 |
|---|---:|---:|---:|
| EmbedSocial alone | 40 | 13 | 2 |
| All 13 targets | 52 | 16 | 4 |

The two narrower columns can overlap. Contextual ReddFox remains separate. Even assigning a new use problem to every one of the 17 unseen G2 cards would raise EmbedSocial to only 57 across these sources. This bound assumes the displayed total and current deduplication. It says nothing about unexamined sources elsewhere. Stop the count here for the course decision.

### Why page two was missing

Browser Use in Edge showed a signed-out G2 page. Direct navigation to [page two](https://www.g2.com/products/embedsocial/reviews?page=2#reviews) lost the page parameter and showed page one. The numbered link had a login modal handler. A mouse click on 2 left the current indicator at 1 and the visible text unchanged at 2, 9 and 19 seconds. No visible sign-in dialog confirmed a requirement. A separate scripted click with Most Recent selected eventually left the review section empty. The navigation failure is reproducible in this session. Its cause remains unconfirmed.

Instead, open the public first-page URLs in the view log. Start with Highest Rated, Most Helpful and the five-star filter. Use the displayed industry, role, company size and region filters, then Most Recent and Most Helpful in the larger groups. Check the selected options and wait for review cards. Two initially blank views rendered on a longer wait. No sign-in or account creation. The star filter can return half-star scores. Use each card's displayed rating.

For each visible card inspect the dislike field. Match the US date, score and trimmed dislike text across views. Identical dates and ratings alone would merge different accounts. For example, three five-star reviews on July 12, 2023 have different text. IDs E21–E88 start with the first new appearance in the logged order. Earlier IDs refer to the three frozen ledgers below. Repeated appearances retain the same ID. The files preserve decisions and positions, not full review text, so the recount tests the recorded join. A reviewer must reopen the views to challenge identity or interpretation. Sorting, excerpts and translations can change.

### Signals for Showcase and Monitor

- **Removal.** [E23, July 2023](https://www.g2.com/products/embedsocial/reviews?order=highest_rated#reviews) reports that videos appeared to persist after deletion. [E44, November 2023](https://www.g2.com/products/embedsocial/reviews?filters%5Bindustry%5D%5B%5D=282#reviews) requests automatic removal after Instagram deletion and calls it minor. Both gave five stars. Neither establishes a current defect, explicit permission withdrawal or willingness to pay. Test source deletion separately from an explicit withdrawal.
- **Customization.** E73 describes manual code and CSS work after an AI assistant fell short. E80 reports lost ordering when copying settings. E30 describes broken playback controls. E35, E45 and E66 include support intervention, with positive outcomes reported for the latter two. Count each card once.
- **Monitoring.** E49 wanted email for ratings below three stars but found manual checking acceptable. One historical request for review alerts cannot establish demand for a paid discussion monitor.

## Frozen screen before the G2 pagination check

**Stop mining these 13 products for the single-competitor threshold.** We found 26 directly attributed use problems including four rated 1–3 stars. Ten describe a concrete consequence under the test below. The separate ReddFox case would bring the broad total to 27. EmbedSocial accounts for 14 direct reports, seven with consequences and two with low ratings. Even the broad count falls 86 short for that vendor. This tells us about the accessible sample, not the total number of dissatisfied customers.

### What happened to the user?

Apply this retrospective rule across the whole expansion. Require an explicit blocked action, broken output, corrective work, cancellation or switch to an alternative. A feature limitation, inconvenience or complaint about appearance alone stays in the second group. The unit is a source report, even when it describes multiple symptoms. Ratings are a separate axis. This is one assessor's coding with no adjudication.

| Product | Consequence and ledger ID | Other limitations |
|---|---|---|
| EmbedSocial | Template change blocked (g0-3), manual replacement (gf04-2), playlist delay (gf04-6), widgets regenerated ([X](https://x.com/rrmdp/status/1847660931553099970)), uninstall (wpd0), save failure (wpd8), wrong feed (wpd9) | g0-2, g0-5, g0-7, gf04-5, wpd5, wpd10, gdate-7 |
| Senja | Cancellation (p1-5), site affected by embeds (p1-7) | g1-1, g1-2, g1-7, g1-9 |
| Testimonial.to | Setup blocked (g2-5) | g2-1, g2-2, g2-3, g2-6, p2-2 |

Borderlines matter. We kept policy-limited use (p2-2) and unspecified intake changes (g1-2) in the second group because the specific failed action or workaround is unclear. Moving both would give 12. All three Testimonial.to design comments are G2 invites, so recurrence may reflect how reviewers were recruited. The cases give no comparative defect rates or proof of payment intent.

### Last Edge pass

[Source log and card order](closeout.csv) · [Original cards](reviews.csv) · [Follow-up](followup.csv) · [Social](social.csv)

- G2 returned the same one-star review and no cards under two or three stars. Lowest first yielded a one-star card followed by four-star cards. Most recent returned ten cards and both the page-two URL and clicking 2 repeated that sequence. Match repeated cards by date, score and dislike text. Combined with the earlier passes this covers 20 distinct cards of 105 displayed on the profile. Three new cards were gold-10 (19 November 2024, 4.5, no downside), gdate-7 (8 January 2026, 5, Mac Safari widget display trouble with no specific outcome) and gdate-8 (21 December 2025, 5, stopped to focus elsewhere). Count only gdate-7. No inference about the remaining 85.
- [TrustRadius](https://www.trustradius.com/products/embedsocial/reviews) and [GetApp UK](https://www.getapp.co.uk/software/2061377/embedsocial) displayed zero reviews. The US GetApp page ended in a redirect loop. [Capterra](https://www.capterra.com/p/166495/EmbedSocial/) showed zero comparison subratings and no readable product reviews. Its reviews route returned a verification page. Category statistics and search summaries were excluded.
- **Discover remains a hypothesis.** No directly attributable use report from the seven discovery and outreach tools establishes that ranking beats drafting. The contextual reply motivates testing the two tasks separately. The new evidence is about display.

## Frozen second pass before the last three G2 cards

**25 directly attributed reports across 13 targets, four with 1–3 stars.** EmbedSocial accounts for 13, Senja six and Testimonial.to six. Including the contextual ReddFox reply below gives 26. The [follow-up ledger](followup.csv) records the second Edge pass. The original sample below stays frozen so the change can be reproduced.

The clearest substitute is manual publication. A [four-star EmbedSocial reviewer](https://www.g2.com/products/embedsocial/reviews?filters%5Bnps_score%5D%5B%5D=4#reviews) on November 3, 2025 said their team received too few reviews to justify the cost and decided to upload the best ones manually. This is a decision about volume and cost. It does not identify a viable monthly price. Ask how often the proof changes before treating sync as a reason to subscribe.

| Source | What changed |
|---|---|
| G2 four-star filter | Eight cards including one repeat. Three additional reports concern manual substitution, free layout limits and a day-long playlist update delay. Dates and card order identify the reviews. |
| WordPress | Eight reviews and three support topics across two plugins yielded five reports. The [one-star filter](https://wordpress.org/support/plugin/embedalbum-pro/reviews/?filter=1) identifies the reviewer who uninstalled after finding no controls. The remaining four reviews for this plugin and all three EmbedStories reviews were five-star by elimination from the histograms. One user accepted a link back in exchange for a useful free version. |
| WordPress support | The [missing menu](https://wordpress.org/support/topic/plugin-not-showing-17/) was intentional according to the plugin author. Count setup confusion. The [two-feed thread](https://wordpress.org/support/topic/multiple-feed-widgets-in-a-page/) contains a request for details and another symptom from the same user. Count one case, resolution unknown. The [Google reviews thread](https://wordpress.org/support/topic/google-reviews-not-showing-2/) describes a save failure, cause unknown. These three topics are included in the five above. They date back years and cannot establish current defects. |
| Reddit parent posts | The [ReplyAgent reviewer](https://www.reddit.com/r/GrowthHacking/comments/1y7rpwf/replyagent_review_pros_cons_after_30_days/) claims a trial, criticises cost and output, and promotes HeyOP in the post and a comment. Keep this one possible report outside both totals. Commercial affiliation is unknown. The comparison author sells Subreddit Signals. |
| X and Trustpilot | Four X detail pages yielded only the four known posts in the captured results. Reply coverage remains unknown. Six Trustpilot loads returned empty bodies including two locales for ReplyAgent. We could not substantiate the Reddit author's Trustpilot claims. |

This pass deliberately targeted lower ratings and support discussions for EmbedSocial. The larger count cannot rank its reliability against less thoroughly covered products.

## Original screen by job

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

## What a second pass through the replies changed

The original table covers 17 reports with direct attribution. The [reply ledger](replies.csv) adds **one contextually attributed ReddFox case**. The original screen missed it because the product name appears in the parent. The zero for ReddFox above applies only under the stricter attribution rule.

1. A [reader named ReddFox](https://www.reddit.com/r/IndieGaming/comments/1y7eszo/comment/19tbbw4ir61gg/) and criticised a promotional post. The [direct reply](https://www.reddit.com/r/IndieGaming/comments/1y7eszo/comment/19tbjrec5nbog/) reports pausing a campaign, finding relevant comments useful and finding the full posts generic. The reply never explicitly names the tool. [Another reply](https://www.reddit.com/r/IndieGaming/comments/1y7eszo/comment/19tbi4v14xo0y/) from the same account repeats the pause. Count this once. Neither the reason for pausing nor payment is established.
2. A [Subreddit Signals user](https://www.reddit.com/r/microsaas/comments/1qw6hpw/comment/o3sg9jv/) reports more opportunities than they can check and still reviews and replies manually. The overall verdict is positive. This is outside the 13 products. It gives no basis to label the unseen leads irrelevant.

For Discover, score finding a thread separately from writing a reply. In a replay, keep the candidate threads fixed and compare how many suitable requests reach the top of the list under a fixed review budget. The ReddFox exchange shows why a poor post alone cannot settle whether finding conversations was useful. Neither exchange establishes demand for paid ranking.

The second pass used the same ten saved thread captures. All 81 comment IDs were distinct, eight also occurred in the search ledger and five repeated earlier text exactly. These checks overlap in principle. The parent field records the Reddit reference when present. A blank means no reference was captured. Exclusions are relative to the shortlist. No new traffic, customer responses or live experiments are implied.

## What the reports change

- **Showcase.** On [G2](https://www.g2.com/products/testimonial/reviews), g2-1, g2-3 and g2-6 concern design control. All three were invited reviews. Only g2-3 scored 3 or below. Another user reported that setup identified the hosting platform Coda as the business and stopped there without contacting support. A [Product Hunt reviewer](https://www.producthunt.com/products/testimonial/reviews) limited use because of a policy on social iframe tracking. This describes their policy, with no independent tracker audit.
- **Reliability and recovery.** [Senja](https://www.producthunt.com/products/senja/reviews) p1-5 describes cancellation and p1-7 describes slow embeds and unreachable support. Other reviewers praise support. [EmbedSocial](https://www.g2.com/products/embedsocial/reviews) g0-3 reports trouble changing templates and delayed support. [One user regenerated widgets](https://x.com/rrmdp/status/1847660931553099970) after Instagram feeds stopped. The cause is unknown. A useful test would compare a static, editable proof card with an embed when the upstream post disappears. Verify permission and withdrawal handling before publication.
- **Discover.** A [Redreach comparison](https://www.reddit.com/r/microsaas/comments/1qw6hpw/i_tested_every_reddit_marketing_tool_in_2026_so/) discusses search ranking versus buyer intent. Vendors participate. A [Redreach reader](https://www.reddit.com/r/algotrading/comments/1t8013r/update_roast_my_options_strategy_again_now_with_4/okya68a/) and a [ReddFox reader](https://www.reddit.com/r/IndieGaming/comments/1y7eszo/why_a_roguelites_first_20_minutes_tell_you_if_the/19tbbw4ir61gg/) object to promotional replies. Neither establishes lost sales or a customer's experience. Keep the [earlier relevance test](direct.md) and leave the decision to reply with the founder.
- **Monitor.** A [Mention Drop discussion](https://www.reddit.com/r/SideProject/comments/1rz1k9z/i_built_a_google_alerts_replacement_because_it/) includes missed mentions attributed to Google Alerts and a question about coverage behind logins. Neither is a reported Mention Drop failure. Senja's filtering issue concerns retrieving testimonials already collected. No new case here measures the value of faster mention alerts.

## Payment and substitution

[One author reports spending $70/month on Testimonial.to](https://x.com/thejustinwelsh/status/1482136995375812611). [Another cites price as a reason to display nothing](https://x.com/dagorenouf/status/1838550092455846293) and names both Senja and Testimonial.to. These are historical statements, with no verified transactions, current price check or measured lost revenue. [A Senja user suggests building the display with Claude](https://x.com/adrian_spataru/status/1838685300270289164). Their estimate is untested. A single prompt can generate markup. Keeping it in sync and recovering from failures require additional work. This evidence does not establish demand for that work as a subscription.

## Original collection boundaries before the follow-up

Browser Use in Edge, public pages only. Follow the exact URLs in the source log. Card IDs use source key and one-based visible order. G2 dates use month/day/year. Ranking may change. No individual score was inferred from a page average or from sentiment.

- G2 showed 105 EmbedSocial, 22 Senja and 14 Testimonial reviews. The Testimonial reviews explicitly reference Testimonial.to. We screened ten visible cards per product including the dislike sections. Adding `?page=2#reviews` for each product and pages 3–11 for EmbedSocial repeated the initial dates in order. The EmbedSocial one-star filter returned g0-3 again. Product Hunt showed 1, 9, 10 and 1 readable cards for EmbedSocial, Senja, Testimonial and StoryProof respectively, against 1, 28, 10 and 2 listed. Ignore AI summaries and related product cards. Some text may be collapsed.
- [WordPress](https://wordpress.org/plugins/search/embedsocial/) lists two plugins from the publisher. EmbedAlbum Pro has one low rating among five. The [settings review](https://wordpress.org/support/topic/install-activate-nothing-no-settings-nor-controls/) and [Google reviews support topic](https://wordpress.org/support/topic/google-reviews-not-showing-2/) are leads only. EmbedStories shows three five-star ratings. Edge timed out reconnecting for topic bodies and replies. No WordPress entries counted. The [Shopify listing](https://apps.shopify.com/embedsocial-shoppable-ugc/reviews?locale=en) showed no reviews. Trustpilot provided no usable pages. A failed slug on Product Hunt, AppSumo or G2 leaves availability unknown.
- Reddit comment searches used relevance (r) and new (rn), with brand and domain variants. X Latest (x) combined names with use, switching and failure terms. Five scrolls on X, rendered search results on Reddit, excerpts only. Deduplicate by platform ID and keep all matching search keys. The social ledger covers 107 Reddit comment links and 39 X posts. Ten selected Reddit threads supplied context from 81 visible comment elements including repeats. We screened for relevant exchanges, without treating these elements as additional independent observations. Parent posts, collapsed replies and X conversation trees were not systematically captured.
- This adds 13 candidates to the [earlier screen](direct.md). Keep the [original 102 reviews](README.md), Bazzly and Hootsuite separate. No single product here reaches 100 complaints. This expansion cannot satisfy that course threshold or establish willingness to pay for earsburning.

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

replies = read('replies')
def key(row):
    return row['url'].rstrip('/').split('/')[-1]

assert len(replies) == len(set(map(key, replies))) == 81
search_ids = set(map(key, social))
assert all((key(r) in search_ids) == (r['in_search'] == 'yes') for r in replies)
assert len(search_ids.intersection(map(key, replies))) == 8
assert Counter(r['thread'] for r in replies) == {
    s['key']: int(s['result'].split()[0]) for s in sources if s['key'].startswith('thread')
}
assert Counter(r['decision'] for r in replies) == {
    'repeat': 5, 'contextual': 1, 'same case': 1, 'exclude': 74
}
case, = [r for r in replies if r['decision'] == 'contextual']
assert case['parent'] == 't1_19tbbw4ir61gg' and key(case) == '19tbjrec5nbog'
extra = read('followup')
assert len(extra) == len({r['key'] for r in extra}) == 32
new = [r for r in extra if r['decision'] == 'report']
assert len({(r['url'], r['date']) for r in new}) == len(new) == 8
assert Counter(r['product'] for r in reports + new) == {'EmbedSocial': 13, 'Senja': 6, 'Testimonial.to': 6}
low += [r for r in new if r['stars'] and 1 <= float(r['stars']) <= 3]
assert len(low) == 4
print('Direct, low, including contextual attribution', len(reports + new), len(low), len(reports + new) + 1)

pages = {r['source']: r['cards_in_order'].split() for r in read('closeout')}
assert pages['gl1'] == ['g0-3'] and not pages['gl2'] and not pages['gl3']
assert pages['gd2'] == pages['gdate'] == pages['gclick']
prior = {r['card'] for r in reviews if r['card'].startswith('g0-')}
prior.update(r['key'] for r in extra if r['key'].startswith('gf04-') and r['decision'] != 'repeat')
assert len(prior) == 17
assert set().union(*pages.values()) - prior == {'gold-10', 'gdate-7', 'gdate-8'}
owners = {r.get('card') or r.get('key') or key(r): r['product'] for r in reports + new}
owners['gdate-7'] = 'EmbedSocial'
impact = 'g0-3 gf04-2 gf04-6 1847660931553099970 wpd0 wpd8 wpd9 p1-5 p1-7 g2-5'.split()
assert Counter(owners[k] for k in impact) == {'EmbedSocial': 7, 'Senja': 2, 'Testimonial.to': 1}
assert len(owners) == 26 and list(owners.values()).count('EmbedSocial') == 14
print('Final direct, consequence, other, low', len(owners), len(impact), len(owners)-len(impact), len(low))

views, extra_cards = read('g2-views'), read('g2-extra')
seen = [k for v in views for k in v['cards_in_order'].split()]
assert len({v['url'] for v in views}) == len(views) == 38
assert len(seen) == 307
known = prior | {'gold-10', 'gdate-7', 'gdate-8'}
added = {r['id'] for r in extra_cards}
assert len(extra_cards) == len(added) == 68
assert set(seen) == known | added and len(set(seen)) == 88
assert all(float(r['stars']) > 3 for r in extra_cards)
counts = Counter(r['decision'] for r in extra_cards)
assert counts == {'consequence': 6, 'limitation': 20, 'exclude': 42}
increment = counts['consequence'] + counts['limitation']
vendor = list(owners.values()).count('EmbedSocial') + increment
print('Updated direct, impact, vendor, vendor ceiling', len(owners)+increment,
      len(impact)+counts['consequence'], vendor, vendor+105-len(set(seen)))
```
