# Decision-model pilot for the fit check

18 December 2026 · [Issue #149](https://github.com/dystrophyless/earsburning/issues/149) · Pilot only, not a decision

**A decision model separated eligible product–discussion pairs well on a
small labeled set, but the set has only eight eligible pairs from two
discussions.** The model answers typed questions with probabilities instead
of writing text, so a fit check could rank posts without generating replies.

## Method

- **Model.** `perplexity/pplx-decider-flash-v1.3:free` through the OpenRouter
  Decisions API (`POST /api/v1/decisions`), version
  `pplx-decider-flash-v1.3-20261112`.
- **Labels.** The 148 product–thread pairs in
  [pairs.csv](../discover/pairs.csv): 37 Ask HN discussions, ten products,
  eight eligible pairs. The labels predate this pilot.
- **Input.** One call per pair. The state holds a one-sentence public
  description of the product and the post title with up to 1,500 characters
  of its text. Descriptions and questions are in [pilot.py](pilot.py).
- **Questions.** `request` is a choice between an open request and anything
  else. `fit` is a true/false judgment of whether the product is an on-topic
  recommendation that is not the tool the author wants to leave.
- **Score.** `p_request × p_fit`. Per-pair scores without post text are in
  [scores.csv](scores.csv).

## Results

| Measure | `p_fit` | `p_request × p_fit` |
| --- | ---: | ---: |
| AUC | 0.978 | 0.982 |
| Precision at 10 | 0.60 | 0.60 |
| Selected at ≥ 0.5 | 34 | 13 |
| Precision at ≥ 0.5 | 0.24 | 0.62 |
| Recall at ≥ 0.5 | 1.00 | 1.00 |

Each call used about 270 input tokens and 2 output tokens. The free variant
charged $0. Median latency was 342 ms and p90 422 ms.

- **Incumbents.** The model rejected the tool the author wanted to replace.
  For [Is there something better than Claude Code?](https://news.ycombinator.com/item?id=50820748)
  Claude Code scored `p_fit` 0.05 while Codex, Cursor and Copilot scored
  0.90–0.94. For a [Cursor user seeking another IDE](https://news.ycombinator.com/item?id=50752017)
  Cursor scored 0.04.
- **Non-requests.** No other discussion scored above 0.33.
- **False positives.** All five came from
  [Best VPS Hosting in 2026?](https://news.ycombinator.com/item?id=50645784),
  labeled ineligible because a VPS was requested rather than an app platform.
  The five platforms scored 0.84–0.95. Adding one limit sentence, "it is not
  a VPS or virtual server; there is no root access to a machine", lowered
  their `p_fit` to 0.35–0.67 (Railway 0.35, Heroku 0.48, Koyeb 0.57,
  Render 0.66, DigitalOcean 0.67). Profiles need explicit limits.

## Limits

- Eight eligible pairs from two discussions cannot establish precision or
  recall. One assessor labeled the pairs.
- The pairs come from lists that a search method had already retrieved.
  The pilot measures separation, not retrieval. It is not comparable with
  the 1% precision of the earlier feed.
- The descriptions were written for this pilot, not by the products' owners.
- The free variant has no published price, rate limit or data policy. Send
  only public posts and public descriptions. It may change or disappear.
- Probabilities can shift between model versions. Rescore before comparing.

## Reproduce

    python docs/product/decider/pilot.py evaluate
    OPENROUTER_API_KEY=... python docs/product/decider/pilot.py score

`score` refetches the public posts, rewrites scores.csv and takes about ten
minutes on the free tier. Keep the key in the environment.

## Next

Issue #149 requires a set of at least 200 posts for three to five products
with written limits and at least 30 eligible pairs, and a comparison with
dictionary rules built from the same profiles.
