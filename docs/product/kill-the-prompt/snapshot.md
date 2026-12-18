# Scheduled prompt versus the Discover feed · one-session snapshot

18 December 2026 · [Issue #151](https://github.com/dystrophyless/earsburning/issues/151) · follows [Part 1.4](part-1-4.md)

**A single session, one product, no multi-day test.** The feed beat the prompt on behaviours it is built for: it showed a broken source honestly and kept decisions. It did not show fresher or more relevant requests today. The prompt side is pending.

## Setup

| Item | Value |
| --- | --- |
| Product | A social media post scheduler for small teams (`scheduler`) |
| Phrases | social media scheduler · schedule posts · content calendar · Buffer alternative · Hootsuite alternative |
| Discover revision | `main` at `4ac6048`, `python -m discover scheduler <phrases> --once` |
| Sources | Hacker News, Stack Exchange (softwarerecs), Lemmy (lemmy.world) and Reddit without sign-in. Threads and X were off because no operator tokens were configured. |
| Run time | 17 December 2026, 21:53–22:00 UTC |

Prompt for the scheduled task, run once by hand with the same window:

> Find public posts from the last 24 hours where someone asks for a social media post scheduler for a small team, or for a Buffer or Hootsuite alternative. Search Hacker News, Reddit, Stack Exchange, Lemmy, X and Threads. For each post give the link, the platform, when it was posted and one line on what the person needs. If you find nothing, say so.

## Results

| Check | Discover feed | Scheduled prompt |
| --- | --- | --- |
| 1 · Freshness and coverage | 20 cards: 14 HN, 3 Stack Exchange, 3 Lemmy. The newest was 31 days old. 0 under 6 h, 0 under 24 h, 0 under 7 days. Labels: 1 request, 2 promotions, 1 closed and 16 uncertain. | Pending |
| Links | 20/20 posts exist according to each source's own API. Direct page fetches by script returned 403 for Stack Exchange and two Lemmy posts. These blocks were from bot protection, not broken links. | Pending |
| 2 · A failing source | Reddit refused anonymous access. On a fresh database the whole feed was `unavailable` with 0 cards, not "no posts". After a successful refresh, adding Reddit gave `stale` with the 20 previous cards and the last success time of 21:55:23. | A scheduled task has no source state. Check whether its answer separates "found nothing" from "could not search". |
| 3 · Unsupported fit claim | Not testable. The fit check V1-4 ([#101](https://github.com/dystrophyless/earsburning/issues/101)) is not built, so this row is a specification only. | Pending |
| 4 · Repeated run | A `watch` decision on the Stack Exchange request survived a server stop and a new refresh of all 20 cards. `discover/test_decisions*.py` passed 10/10. | A second run returns a new text answer with nowhere to store a decision. |

## What this shows

- **Where the feed is different.** It keeps state between runs: decisions, the last good result and an explicit failure state. A chat answer has none of these. Checks 2 and 4 are working behaviour on `main`.
- **Where it is not better today.** With HN, Stack Exchange and Lemmy, the feed returned old posts and one clear request out of 20. The freshness argument depends on Threads, X and Reddit, which did not run. One failing source also blanks the first result for every source, because a refresh is all or nothing. This is a defect to raise in [#103](https://github.com/dystrophyless/earsburning/issues/103).
- **The fit-check argument is unproven.** It stays a specification until #101 ships.

## Limits

One product, one run and a single session. These counts do not estimate recall, timeliness over days, review time or willingness to pay. They give no advantage over a scheduled assistant that stores its own history, as [Part 1.4](part-1-4.md) already notes.
