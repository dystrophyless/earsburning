# Can a founder rely on Hacker News for recurring alerts?

12 December 2026 · [Issue #5](https://github.com/dystrophyless/earsburning/issues/5) · [Approved memo](../../memos/earsburning.md) · [Frozen cohort and rules](https://github.com/dystrophyless/earsburning/commit/2a76a87eb7991c2660e5f3b5499b0ec1d89e8b6a)

**Stop the HN-only subscription experiment.** The threshold was 10 products out of 30 with useful questions in separate threads on separate UTC dates. **0/30 passed.** One product had one qualifying question. With every uncertain case included, only Kagi would pass (1/30). No inference about Reddit, X, global demand or willingness to pay follows.

## The funnel

| Step | Observed | Unit |
|---|---:|---|
| [Baseline](cohort.csv), 13 Oct–11 Nov | 30 | Products with at least one dated HN mention, across 24 distinct task descriptions |
| [Search](queries.csv), 12 Nov–11 Dec | 43,496 | Index hits across 96 searches before deduplication |
| Unique after pooling | 36,081 | Distinct story or comment IDs |
| [Screen](screen.csv) | 309 | IDs with a question mark and a matching route, in 199 root stories |
| Product matches | 343 | Product–item pairs. One item can match several tools |
| [Results](results.csv) | 25 → 20 → 1 → 0 | Products with any candidate → candidates in different threads on different days → any qualifying question → repeat qualifying questions |

The screen contains 22 stories and 287 comments. Of the 309 IDs, 285 did not present an apparent need in the question excerpts. Twenty-two warranted closer review of context and replies. Two other explicit exclusions were a duplicate and a food reference to “umami”. Across all IDs there were 13 answered requests, 4 uncertain, 4 mismatches, 1 promotional poll, 1 duplicate and 1 accepted question in addition to the 285 screened out. Rows in the CSV repeat for each matched product. Count distinct item URLs before summing dispositions.

| Retrieval route | Unique IDs | Product–item pairs | Qualifying threads |
|---|---:|---:|---:|
| A · Named product | 75 | 76 | 1 |
| B · Competitor and switching language | 190 | 200 | 0 |
| C · Description of the task | 53 | 73 | 0 |

Routes overlap. C added **51 IDs** beyond A and B, yielding **zero additional qualifying threads**. All 24 task groups had zero products crossing the bar. The outcome is insensitive to counting multiple products in a single category. SourceHut alone contributed 105 candidate items, partly because GitHub is mentioned in many unrelated comparisons.

## Decisions that mattered

| Example | Disposition | Evidence |
|---|---|---|
| [Kagi at work, 2 Dec](https://news.ycombinator.com/item?id=50737498) | Count | The user needed a workable way to use private search on a work PC. The [only reply](https://news.ycombinator.com/item?id=50739853) pointed back to an option the user had already considered. [Session links](https://help.kagi.com/kagi/privacy/private-browser-sessions.html) make the question relevant. No inference about employer approval. |
| [Kagi search quality](https://news.ycombinator.com/item?id=50620591) | Answered | A [reply](https://news.ycombinator.com/item?id=50624298) describes two ways to get the desired result. |
| [Mail hosting outside the US](https://news.ycombinator.com/item?id=50682080) | Answered | The request names Fastmail. An [existing reply](https://news.ycombinator.com/item?id=50682723) offers a Swiss provider. |
| [Analytics platform poll](https://news.ycombinator.com/item?id=50805153) | Exclude | Same author as the [launch](https://news.ycombinator.com/item?id=50796125), no purchasing obstacle. |
| [Slack to Campfire](https://news.ycombinator.com/item?id=50555019) | Uncertain | Wants migration experience with a particular alternative. A general open-source preference alone cannot establish a match to Zulip. |

## Reproduction and scope

1. Use the [protocol](protocol.md) and [HN Search](https://hn.algolia.com/api) endpoint `/api/v1/search_by_date` with each literal in `queries.csv`, tags `(comment,story)`, `hitsPerPage=1000` and numeric filters `created_at_i>=1794441600,created_at_i<1797033600`. Bisect the timestamp range until each response contains all hits reported for that slice. Do not sum search hit counts as unique messages.
2. Pool by object ID. Join title, story text and comment text, strip markup, decode entities, strip HTTP(S) and www links, normalize whitespace. Test all products against the pooled text, using the name, competitor and first two pipe-separated phrases. Require an ASCII question mark. Case-insensitive boundaries exclude adjoining letters a–z or digits. The switching expression was `\b(?:alternative\w*|replac\w*|switch\w*|migrat\w*|instead of|mov(?:e|ing|ed) from|other than|versus|vs|compar\w*)\b`.
3. The first review used shuffled question excerpts without route columns (seed 20261212). Product names in the text can reveal a route. One model screened the excerpts, examined shortlisted items and checked replies. The [official HN API](https://github.com/HackerNews/API) supplied all 309 IDs, dates and direct reply counts. Relevant parents, replies and siblings were checked selectively. No second independent annotation pass. Long messages, later replies, unstated constraints and indirect requests can change the classification. The index and threads can change.
4. To audit the calculation, filter the screen to `qualifies`, retain the earliest date per product and root, then count distinct dates per product. Include zero rows from the cohort. Repeat adding `uncertain` for the sensitivity result. A reader can inspect each source without downloading a mirror of user content.

**CSV correction.** In the frozen commit, Buttondown and Migadu each had a third phrase in a stray field. The 96 primary searches used the first two phrases as specified. The current cohort repairs the delimiter. A separate check of [both extra phrases](supplement.csv) added one candidate about mail routing with an existing reply. The corrected 98-term sensitivity check also yields **0/30**. Both reviewers received the primary counts.

**Scope limits.** These are specialist products, including hosted open-source editions, with visible mentions. Team size and the author's intent to buy are unknown. A link, a self-hosted reference or an automated message can satisfy baseline inclusion. The sample is selected for visibility. A literal query can miss synonyms, questions without punctuation and products used only in URLs. The historical windows overlap previous exploratory research. These are counts for a fixed retrieval method, not a census of the market.

## Fallback check · seven days after a launch

Re-examined a separate [48-launch sample](launch-recheck.csv) from the [earlier investigation](https://github.com/dystrophyless/earsburning/blob/0bda155093b8215985d0d91e9c5877cd852c84a8/docs/product/office-hours.md). Two consecutive groups of 24 recent Show HN launches with at least 20 comments before 5 December UTC had seven days of follow-up. They include noncommercial projects. The sample was already seen, so this is exploratory.

- Of 941 external top-level comments in week one, 283 contained “?” and 84 had no direct reply. Earlier labels identified 16 possible user obstacles in 10 launches. Rechecking IDs and timestamps found 9 after hour 24 in 5 launches. Two [similar](https://news.ycombinator.com/item?id=50731226) [questions](https://news.ycombinator.com/item?id=50740360) concern the same exercise. Counts are before semantic deduplication.
- Of six launches with a first-day candidate, **only one had another on days 2–7**. Four launches had only later candidates. A free audit that shows a problem on day one would miss those four as sales opportunities.
- Counting both possible questions and possible founder promises broadens that overlap to **3 of 9**. The latter are weak signals. Of 24 possible promises, two had direct follow-ups from the founder ([one](https://news.ycombinator.com/item?id=50816320), [two](https://news.ycombinator.com/item?id=50816309)). The rest may have been fulfilled elsewhere. The four time buckets contain space-separated HN IDs, measured from submission, not first front-page exposure.

**Decision.** The prior sample offers little support for charging for the *next* week. Investigate whether a team already struggles to track promised fixes and return to the original conversation. Check that behavior during customer interviews before making it a feature. [Independent review](../review-k.md).
