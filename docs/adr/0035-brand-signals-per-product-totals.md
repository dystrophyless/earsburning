# ADR 0035. Brand Signals returns per-product totals and judges each post and product once

Status: Accepted. Issue #50.

## Context
The page must show share, change and mood for every product, list every counted post, and keep the numbers equal to the list. A post can name several products with a different mood for each. Judging is paid, and today every refresh judges the same posts again.

## Decision
- `GET /api/discover/signals` returns `products`, `all_competitors` and `posts`, with a mood and excerpt per (post, product). It replaces `counts`, `items` and `partial` with no compatibility fields.
- The server computes all totals from the posts it returns.
- Judgments are kept in memory per account, keyed by post id and product name. Each refresh sends at most one request with at most 100 unjudged pairs; the rest are estimated from wording.
- The previous 30 days are searched on each refresh and only counted.

## Alternatives
- Compute totals in the browser: duplicates the counting rules and cannot know the previous window.
- Store judgments in the database: survives restarts, but adds a migration and account-purge work for a saving under 0.01 USD per account per month.
- Store monthly snapshots for the change: no history for new accounts or newly added competitors.
- Keep the old fields beside the new ones: only helps tabs left open across one release.

## Consequences
- A tab running the old app must be reloaded after release.
- Search requests per refresh double.
- A restart judges posts again.
- The response grows with the number of mentions, up to about 1,600 posts.
