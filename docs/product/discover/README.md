# Discover on Ask HN · search comparison

13 December 2026 · [Approved decision](../../memos/discover-search.md) · [Protocol committed before retrieval](https://github.com/dystrophyless/earsburning/blob/f8fc89005a94f8c341a63b4ef90936efe1bd560c/docs/product/discover/protocol.md) · [All 148 product–thread judgments](pairs.csv)

**Stop this ranking for this sample.** At ten cards per product, the rule-based Discover proxy produced one eligible match. Ordinary search produced eight. Discover's only useful match was also in ordinary search. No product reached three separate useful days under either method.

| Approved condition | Required | Discover | Ordinary search |
|---|---:|---:|---:|
| Products with three eligible threads on separate days | ≥5/10 | 0/10 | 0/10 |
| Eligible cards / shown | ≥70% | 1/100 | 8/100 |
| Relative gain in eligible pairs | ≥30% | (1 − 8) / 8 = −87.5% | 8 pairs |

The count of useful opportunities depends on the unit. Eight product matches came from **two actual requests**. One discussion can fit several alternatives. Never report this as eight buyers, responses or conversions. The absolute difference was seven fewer pairs and one fewer distinct eligible discussion.

## Results by category and product

| Category | Method | Eligible pairs / cards | Eligible roots / distinct roots shown | Products with three days |
|---|---|---:|---:|---:|
| Coding assistants | Ordinary | 8/50 | 2/10 | 0/5 |
| Coding assistants | Discover | 1/50 | 1/18 | 0/5 |
| Managed app hosting | Ordinary | 0/50 | 0/10 | 0/5 |
| Managed app hosting | Discover | 0/50 | 0/13 | 0/5 |
| Both, deduplicated by root | Ordinary | 8/100 | 2/19 | 0/10 |
| Both, deduplicated by root | Discover | 1/100 | 1/30 | 0/10 |

| Product | Ordinary eligible / 10 | Discover eligible / 10 | Distinct eligible days, ordinary / Discover |
|---|---:|---:|---:|
| Claude Code | 1 | 0 | 1 / 0 |
| Codex | 2 | 0 | 2 / 0 |
| Cursor | 1 | 0 | 1 / 0 |
| GitHub Copilot | 2 | 0 | 2 / 0 |
| Zed | 2 | 1 | 2 / 1 |
| DigitalOcean App Platform | 0 | 0 | 0 / 0 |
| Heroku | 0 | 0 | 0 / 0 |
| Koyeb | 0 | 0 | 0 / 0 |
| Railway | 0 | 0 | 0 / 0 |
| Render | 0 | 0 | 0 / 0 |

## Why the filter lost

1. **It filtered out the alternatives.** A [request for a better Claude Code setup](https://news.ycombinator.com/item?id=50820748) ranked sixth in ordinary search. “Better than” was a choice cue but did not qualify as strong. The four alternative tools lacked a product-specific cue, so Discover excluded them. A buyer who wants an alternative often names only the incumbent.
2. **It rewarded the incumbent.** A [Cursor user looking for another AI editor](https://news.ycombinator.com/item?id=50752017) appeared ninth in ordinary search. Discover ranked it fourth for both Cursor and Zed. Only Zed was eligible of those two. Copilot ranked 11th, Claude Code and Codex 18th. We counted editors with assistance and editor extensions as valid options based on [Zed](https://zed.dev/ai), [Copilot](https://code.visualstudio.com/docs/editing/ai-powered-suggestions), [Claude Code](https://code.claude.com/docs/en/vs-code) and [Codex](https://openai.com/index/introducing-upgrades-to-codex/). No claim that any tool performs better was required or verified.
3. **The hosting category was too broad.** A [VPS replacement request](https://news.ycombinator.com/item?id=50645784) ranked in the top five for every hosting product. None of the five evaluated offers established a matching VPS. Even counting all five as eligible would give Discover 6/100, 0/10 recurring and −25% lift. This sensitivity check does not change the recorded labels.

A future challenger could distinguish the tool being replaced from the requested capabilities. Compare it on unseen data before reconsidering a subscription. Reranking these two known examples would only demonstrate a fit to this sample.

## Audit trail and limits

- **Archive.** The [HN search index](https://hn.algolia.com/api) reported 976 Ask HN records for 13 November through 12 December 2026 UTC. The two 15-day blocks returned 465 and 511 records, 976 unique IDs, with all 30 dates represented. The index's ask_hn tag includes non-question posts. They remained in the comparison. No comments were searched.
- **Integrity.** SHA-256 of lexicographically sorted decimal IDs with one LF after each was `8b9412c4eeba19c59f53729191e2a0b9e427b265e927cccdbcf1d150291775ad`. The live index may change. No post bodies or author handles are published here.
- **Scoring.** Apply the [frozen rules](protocol.md) to the input. The CSV columns ordinary and discover are one-based ranks. A blank means the item was outside that method's displayed set. Each of the 52 shared pairs was judged once. The 200 slots yielded 148 distinct pairs across 37 roots. One assessor read shuffled thread groups with product names visible and ranks and method hidden, then joined decisions to the rankings. No independent labeling pass was performed.
- **Limits.** This was a simple keyword and ranking experiment using prominent products. Only displayed results were judged. Total market frequency, recall, small-founder behavior, other languages and platforms, response quality, acquisition and willingness to pay are unknown. The English search window overlaps [earlier research](../hn/README.md). The data support a decision about this specific search method only. No posts or messages were sent.
