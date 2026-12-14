# Inside the Bazzly workflow

14 December 2026 · [Business and evidence review](README.md) · [Filip Panoski's 8 June demo](https://youtu.be/yrZYlf1WX4g)

We inspected the 3:39 video using sampled frames and its English caption track. Timestamps below point to the supplied recording. The demo project is LLMTest. The founder is demonstrating software, not reporting a controlled customer outcome. December documentation describes additional behavior that the June screen recording does not establish.

## Follow one project

| Video checkpoint | Observed in June | Why it matters |
| --- | --- | --- |
| [00:12](https://youtu.be/yrZYlf1WX4g?t=12) | The dashboard shows 12 live comments, seven on Google-ranking threads, estimated reach around 7,100 per month, three upvotes and zero DMs for the displayed activity window. The narration describes setup from a URL. | The clip starts after setup. The audience estimate is easy to confuse with actual visits. |
| [00:52](https://youtu.be/yrZYlf1WX4g?t=52) | Recent and Top-Ranked tabs, relevance sorting, a stale-post warning and match explanations. A question about combining multiple AI models in one plan shows 98% fit. Another about choosing a coding tool shows 94%. | Even very similar scores describe different choices. Neither score is a calibrated probability of purchase. |
| [01:12](https://youtu.be/yrZYlf1WX4g?t=72) | A suggested reply appears under the question. The user can edit it and choose their own account or provider delivery. | The customer can retain editorial control or delegate execution. |
| [01:52](https://youtu.be/yrZYlf1WX4g?t=112) | The queue distinguishes pending, posted and removed comments. The narrator warns delivery can take hours. | Discovery speed and time to a live answer are separate. |
| [02:12](https://youtu.be/yrZYlf1WX4g?t=132) | Autopilot offers relevance choices, voting controls and reply instructions. Panoski says it generates several candidates and selects one. | The quality claim lacks a blind comparison. |
| [02:32](https://youtu.be/yrZYlf1WX4g?t=152) | Custom Task accepts a user-supplied Reddit URL. | A customer can skip discovery entirely. |
| [02:52](https://youtu.be/yrZYlf1WX4g?t=172) | Leads show an author, fit explanation, source discussion and message action. | The working unit changes from a thread to a person. |
| [03:20](https://youtu.be/yrZYlf1WX4g?t=200) | The connected extension shows 136 queued messages, eight sent and zero failed. | Queued messages have not reached recipients. The overview has a time filter. We cannot reconcile the two screens or infer replies. |

## What happens between screens

### 1. Build a profile that can reject a plausible match

[Setup](https://www.bazzly.ai/help/setting-up-your-first-project) starts with the product URL. The customer edits audience, competitors, up to five pain points and five benefits, six features and ten keywords. A project can watch up to ten subreddits and fifteen Google searches. There is no dedicated country filter.

The scorer and writer accept separate instructions of up to 1,500 characters each. This separation matters. A requirement like native TikTok publishing changes eligibility. A preference about how to describe a free plan changes wording. Confusing them produces polished answers to unsuitable requests.

### 2. Maintain two candidate lists

| | Recent | Top-Ranked |
| --- | --- | --- |
| Trigger | A new community post. The vendor claims discovery within minutes. | A Reddit page appears for a tracked Google query. |
| Likely beneficiary | The author still making a choice | Future readers with the same problem |
| Ordering | Relevance or discovery time | Match or estimated Google traffic. Recency uses original publication date. |
| After a scoring edit | New matches use it. Existing cards keep their old scores. | Unanswered threads can be rescored on the next search check, sometimes days later. |
| Failure mode | Too late, already solved, missing a mandatory feature | Search rank decays, a thread closes or a reply is removed |

[Opportunities](https://www.bazzly.ai/help/finding-and-acting-on-opportunities) use a default 80% minimum, an explanation and category filters. A separate Own account view includes higher-risk communities for which provider posting is unavailable. Users can dismiss stale cards. Single skips have no immediate undo. The documentation establishes editable instructions and state. We found no evidence that every skip automatically retrains the scorer.

[Autopilot](https://www.bazzly.ai/help/reply-autopilot-going-hands-off) applies a second threshold. The recommended level is 85%. The 90% option excludes generic pain descriptions, keeping explicit requests, comparisons and dissatisfaction with alternatives. Community restrictions can suppress an otherwise good match. The Target section distinguishes recent posts up to seven days old from older Google results and permits either or both. An earlier sentence describes a blanket seven-day cutoff. We used the more specific Target section. Exact live behavior remains untested.

### 3. Deliver and check again

[Reply Queue](https://www.bazzly.ai/help/understanding-the-reply-queue) tracks delivery failures and later removals. Bazzly describes hourly checks for two days, then six-hour checks through week one, daily checks through month one and less frequent checks up to six months. A removed comment can cause a conditional credit return within 48 hours. The monitoring burden continues well after the initial match.

[Managed posts](https://www.bazzly.ai/help/managed-reddit-posts-beta) go further. The beta bundles a new discussion, a recommendation, supporting comments, votes and follow-up responses. This can make coordinated promotion look like independent agreement. [Reddit prohibits vote manipulation](https://support.reddithelp.com/hc/en-us/articles/360043066412-Disrupting-Communities). Its [spam policy](https://support.reddithelp.com/hc/en-us/articles/360043504051-Spam) also covers repeated or unsolicited mass engagement. Bazzly's [terms](https://www.bazzly.ai/terms) disclaim responsibility for Reddit account sanctions. No evidence supports a risk-free promise. Keep paid voting, undisclosed endorsements and bulk unsolicited messages outside EarsBurning.

### 4. Remember people and track the brand

[Leads](https://www.bazzly.ai/help/finding-leads-and-sending-dms) group relevant posts by author. Previously contacted users are excluded from suggestions. The [extension](https://www.bazzly.ai/help/installing-the-browser-extension) handles the user's own account. An authorization to draft text would not authorize sending it.

[Brand Signals](https://www.bazzly.ai/help/how-bazzly-works) covers a rolling 30 days for the product and [up to ten competitors](https://www.bazzly.ai/about). Sentiment and relative mention counts sit beside the source context. Bazzly excludes its own placements from the incoming feed but includes and labels them in share of voice. A later mention in the same thread can be shown alongside the prior placement. A discussion after a placement may be a response to it. Calling all of those mentions unsolicited discovery would overstate organic interest.

### 5. Measure distribution without fabricating conversion

The [dashboard definition](https://www.bazzly.ai/help/how-bazzly-works) sums estimated Google traffic to distinct ranking threads where a comment survived at least 24 hours. A reader could visit the page without scrolling to that comment. The 7,100 on the demo cannot stand in for comment views, clicks, trials or paying customers. The founder's video description claims over 100 high-intent visitors a week. No source-level analytics in the inspected screens verify that claim.

The missing measurement chain is delivery, continued visibility, qualified visit, signup, payment and renewal. Each step needs its own evidence. A customer reporting a sale is useful qualitative evidence. An estimated audience cannot fill the missing steps.

## How much can a prompt replace?

The [free Bazzly research connection](https://www.bazzly.ai/help/connecting-chatgpt-and-claude) gives ChatGPT or Claude read-only Reddit research with a free Bazzly account and 30 calls per day. It can find communities, threads and rules. It cannot access customer projects, lead history or billing, or perform publishing. The [project API](https://www.bazzly.ai/docs/api) is a different integration. The [privacy policy](https://www.bazzly.ai/privacy) describes connection records and short-lived caching. We did not connect an assistant or inspect private data.

A one-off prompt can reproduce much of the judgment on supplied facts. A scheduled assistant plus a log can handle periodic search and previous decisions. The costly questions are whether it obtains the same coverage, notices an important change in time, records the outcome and saves enough owner work. Provider delivery also depends on people, accounts and platform rules. These public materials do not establish Bazzly's supplier contract, ingestion architecture, model, recall or enforcement rates.
