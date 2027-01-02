## Goal

A founder understands within seconds how much and how well people talk about their product compared with competitors, and can go straight to the matching posts, including posts about their own product, on desktop and on a phone.

Today Brand Signals shows share of voice and a feed of competitor mentions only. It does not show how people feel about each product or what changed, and the founder cannot read the mentions of their own product.

## Acceptance criteria

- [ ] The page shows each product's share of mentions for the last 30 days, with the founder's own product clearly marked.
- [ ] Each product shows its number of mentions and the change against the previous 30 days; when that comparison is not available, the page does not invent one.
- [ ] Each product, including the founder's own, shows how many mentions are positive, neutral and negative.
- [ ] The founder can show only mentions of their own product, of one competitor or of all competitors.
- [ ] Choosing a product or a mood shows exactly the matching posts, and the numbers shown agree with the posts listed.
- [ ] On a 1440x900 screen the first post is visible without scrolling, and post text runs to at most 70 characters per line.
- [ ] On a phone the founder looks at one product at a time and filters its posts by mood from the same summary.
- [ ] Loading, empty and error states work at 1440 and 390 pixels wide in light and dark themes, with no horizontal scrolling from 320 pixels up.
- [ ] A founder only ever receives mentions that belong to their own account.
- [ ] The design rules in the repository describe analytics placed directly on the page background, without a tray around cards, charts or tables.
- [ ] Posts that name the founder's product as a whole word in the last 30 days are listed under "Your product"; a post that names no competitor does not appear under "All competitors" or under any competitor.
- [ ] A post that names several products has a separate mood for each one: a single-product view uses the mood towards that product, and "All competitors" lists the post once, using and naming the mood towards the first of its named competitors in the founder's list.
- [ ] Every counted post can be reached in the list, with no separate limit on the list; when the source has more posts for a product than were checked, its number is marked as a lower bound and the page says so.
- [ ] With up to 15 competitors, the share, number, available change, mood and posts of every one can be reached on the page, including competitors grouped as "others".
- [ ] A product with no mentions shows zero and cannot be filtered by a mood; when no product has any mentions, the page says so without shares; when the competitor list is empty, the page asks the founder to add competitors.
- [ ] When a refresh fails, the last successful results stay, with a notice that sources could not be reached, or an error with a way to check again if there are none; numbers and posts never mix results of different checks.

## Out of scope

- New mention sources. Mentions keep coming from the sources used today.
- Replying to posts or a reply queue on this page.
- The phone bottom navigation labels, tracked in #22.
- Charts or history beyond the comparison with the previous 30 days.
- Judging the mood of posts from the previous 30 days, or listing those posts.
- Letting the founder correct a mood.
- Raising how many source results are checked per product.
- Changes to how the competitor list is edited.

## Constraints

- No new paid service.
- The existing competitor list, its limit and its editing keep working.
- The full specification is kept with this Issue's planning files.

**Design**
- The page follows the owner-approved desktop and phone design, including its behaviour between phone and desktop widths. The sample posts and sources in the prototype are not product data.
- The heading does not repeat the numbers printed in the share band. No highlight sits behind product names.
- The current post cards and the sorting by latest or oldest stay.

**Counting**
- The founder's product and competitors are counted the same way: same sources, whole-word match ignoring case, and the same number of results checked per product as today.
- Share is a product's mentions divided by the mentions of all listed products, the founder's included. When any number is a lower bound, shares are described as shares of counted mentions.
- A post counts once for each product it names. The number for "All competitors" is the number of different posts listed, so it can be lower than the sum of the competitors' numbers.
- For each product, positive, neutral and negative add up to its number.
- A post shows the passage that names the product being viewed.

**Comparison with the previous 30 days**
- The previous period is the 30 days directly before the current 30, counted the same way.
- A product's change is not available when either period has more posts than were checked, or the previous period could not be fetched. "All competitors" has a change only when every competitor has one.
- An unavailable change is left out, never shown as zero or "same". When no change is available, the page does not say it compares with the previous 30 days.
- A failure that affects only the previous period still shows the current results.

**Mood and cost**
- The founder's own mentions are judged the same way as competitor mentions. Each mood stays marked as judged by AI or estimated from wording.
- A post already judged for a product is not sent for judging again while the service keeps running.
- Each refresh makes at most one paid judging request, covering at most 100 new judgments, which is no more than today's maximum. Posts not yet judged, and all posts when judging fails or is not configured, are estimated from wording at no cost.
- The previous 30 days are only counted, so they add no paid work.
- Expected extra cost for judging the founder's own mentions is below 0.01 USD per account per month (about 100 posts). Reusing judgments is expected to lower total mood cost compared with today.

**Privacy and isolation**
- The account is taken only from the signed-in session, never from anything else in the request. Signed-out requests receive no mentions.
- Saved results and mood judgments are kept per account. After a change of product or competitor list, results for the old setup are not shown as current.

Track: full
UI class: required
Owner pictures: yes
