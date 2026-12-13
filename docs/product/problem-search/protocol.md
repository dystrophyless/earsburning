# Protocol: problem-phrased purchase requests (#12)

Fixed before the volume collection on 13 December 2026. The pilot used the `in_pilot` queries and preceded this file.

## Products

Eight products from the [TrustMRR](https://trustmrr.com/) leaderboard and recent listings, chosen for different buyers: consumer health, bookkeeping, developers, solo marketers, focus, test prep, insurance agents and agencies. The problem statement for each comes from its TrustMRR page. See [queries.csv](queries.csv).

## Collection

- **Source.** Reddit post search (`type=posts`, `t=month`, default relevance order) in a signed-in browser. Window 13 November–12 December 2026 UTC by post timestamp.
- **Queries.** Four per product, fixed in [queries.csv](queries.csv). Queries describe the buyer's task and do not name any product.
- **Depth.** The results shown after the page loads and two scrolls. No pagination beyond that.
- **Pace.** One query at a time. Stop on any CAPTCHA, login wall or empty page and record it as unavailable, not as zero.
- **X.** Not part of the volume count. The pilot showed an account challenge after several rapid searches. At most three searches per session.

## Judging

One assessor reads the title and preview, opening the post when unclear.

A post is a **direct request** when all of the following hold:

1. The author is looking for a tool, service or app for the product's task, or asks how to do the task where a tool is the natural answer.
2. The choice is open. The author has not settled on a specific product.
3. The author is not selling or launching a solution.
4. The post falls inside the window.

The same request posted in several communities counts once. Each direct request gets one willingness-to-pay label:

| Label | Meaning |
|---|---|
| `paid_ok` | Mentions a budget, already pays for a tool or accepts paid options |
| `free_only` | Asks only for free options |
| `advice` | Wants a method or advice rather than a tool |
| `unclear` | No signal either way |

## Outputs

[requests.csv](requests.csv) lists every direct request with product, query, date, community, link and label. Counts in the README use unique requests. Raw page captures stay outside the repo.
