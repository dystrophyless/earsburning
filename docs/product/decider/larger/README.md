# Decision model against dictionary rules on a larger labeled set

18 December 2026 · [Issue #165](https://github.com/dystrophyless/earsburning/issues/165) (continues #149) · Recommendation for V1

**Use both. The decision model ranks and decides, and a small rule layer overrides the pairs the
model gets wrong because of a hard limit.** The model separated eligible pairs far better than
rules (AUC 0.990 against 0.905), but its precision at the 0.5 threshold was only 0.48 because it
treats a stated hard requirement as a preference. The rules I wrote caught 9 of 23 such
mismatches and also blocked 6 of 46 eligible pairs, so they need rework before they may override.

**Labels were made by one agent, not a person.** See [LABELING.md](LABELING.md) and the 20 pairs for
a human spot check below. The labels were committed before any scoring and not changed afterwards.

## Set

- **Posts.** 228 public posts: 101 Hacker News (Algolia), 39 Stack Exchange (softwarerecs) and 88
  Lemmy (lemmy.world), the sources the Discover feed may read. They were found by searching each
  product's category, its competitors and request phrases, then sampled at random by source and category.
  147 are open requests. Only post IDs and labels are stored ([posts.csv](posts.csv)); text is fetched at run time.
- **Products.** Obsidian, Bitwarden, Plausible Analytics and Jellyfin, with written profiles that include
  limits and competitors ([profiles.py](profiles.py)). Public requests are plausible for all four.
- **Pairs.** 228 posts × 4 products = 912 pairs, **46 eligible** (Obsidian 9, Bitwarden 15, Plausible 15,
  Jellyfin 7), meeting the 30 minimum. 23 more are hard mismatches: the topic fits but the author already uses
  the product or states a requirement the product cannot meet.
- **Caveat.** Eligible pairs come from 46 posts, each with one eligible product, so per-product numbers
  rest on 7 to 15 pairs. 78 of the 147 requests ask for something none of the four serves. Obsidian and
  Jellyfin figures are weak.

## Method

- **Model.** `perplexity/pplx-decider-flash-v1.3:free` (version `pplx-decider-flash-v1.3-20261112`) through the
  OpenRouter Decisions API with the pilot's two questions ([pilot.py](../pilot.py)). Score `p_request × p_fit`.
  Two variants: the description plus the written limits ([scores_limits.csv](scores_limits.csv)) and the description
  alone ([scores_plain.csv](scores_plain.csv)). Post text was truncated to 1,500 characters.
- **Rules.** A request pattern on the title and opening text, a count of capability and competitor terms, and a
  gate that zeroes the score when the post says it wants to leave the product ("alternative to X") or
  mentions a limit term ([scores_rules.csv](scores_rules.csv), [compare.py](compare.py)). Threshold 0.4.
- **Both.** Model score multiplied by 0 when the rule gate fires.
- Thresholds were fixed before scoring (0.5 model, 0.4 rules). Rule terms were written from the profiles and
  not tuned on the results.

## Results

Limits variant, 912 pairs, 46 eligible.

| Measure | `p_fit` | Model | Rules | Both |
| --- | ---: | ---: | ---: | ---: |
| AUC | 0.992 | 0.990 | 0.905 | 0.869 |
| Selected at threshold | 133 | 94 | 79 | 77 |
| Precision | 0.35 | 0.48 | 0.46 | 0.51 |
| Recall | 1.00 | 0.98 | 0.78 | 0.85 |
| Precision at 10 | 0.80 | 0.80 | 0.70 | 0.70 |
| Hard mismatches selected (of 23) | 16 | 16 | 13 | 12 |
| Best F1 (threshold) | 0.82 (0.95) | 0.76 (0.85) | 0.61 (0.60) | 0.73 (0.85) |

- **Limits in the profile help only a little.** Without them the model gets AUC 0.989, precision 0.46 and selects
  17 hard mismatches, against 16 with them. The pilot's gain from one limit sentence did not repeat here.
- **Raising the threshold helps.** Model precision and recall are 0.48 and 0.98 at 0.5, 0.56 and 0.98 at 0.7, 0.64 and 0.93 at 0.85, and 0.83 and 0.65 at 0.95. I did not choose
  the threshold on this set, so treat the best-F1 column as an upper bound.
- **By product (AUC model / rules / both).** Obsidian 0.985 / 0.848 / 0.789, Bitwarden 0.988 / 0.937 / 0.924,
  Plausible 0.996 / 0.978 / 0.996, Jellyfin 0.979 / 0.746 / 0.584.
- **Cost and latency per post and product.** The model used about 490 input tokens and 2 output tokens per
  pair, charged $0 on the free tier, with median latency 321 ms and p90 347 ms. Rules took a median of 0.8 ms
  and cost nothing. All 912 pairs took about 46 minutes because calls were paced 3 s apart.
- **Precision at 10** is on all 912 pairs. Each product's top 10 averages 0.70 for the model and 0.45 for rules.

## Errors

Model false positives at 0.5: 49 of 94 selected. 16 are hard mismatches, 25 are requests for something else
and 8 are not requests.

- **Ignored hard requirement.** [Real alternative to 1Password standalone](https://softwarerecs.stackexchange.com/questions/48264)
  wants no cloud account; Bitwarden scored 0.98. [Alternatives to Google Analytics](https://news.ycombinator.com/item?id=32111965)
  wants all data in the author's own system; Plausible scored 0.97.
- **Fits the topic but labeled other.** [Seeking recommendations for apps](https://lemmy.world/post/27502960)
  asks for several privacy apps and scored Bitwarden 0.99. [What self hosting services do people recommend?](https://news.ycombinator.com/item?id=22361244)
  scored Bitwarden 0.90 and Jellyfin 0.83. Many of the 25 are arguable, so some of the loss in precision is the
  label rule (one product category per request), not the model.
- **Neighbor products.** The authenticator requests [Google Authenticator Alternative](https://lemmy.world/post/27628882)
  and [Recommended two-factor authenticator app](https://news.ycombinator.com/item?id=29633414) scored Bitwarden 0.87 and 0.91, though the
  profile says it is not an authenticator on its own.

Rule errors:

- **False positives.** [Notes App for Android & Linux](https://lemmy.world/post/10167748) (Obsidian already tried
  and rejected for paid sync) and [HTML preview note editor](https://softwarerecs.stackexchange.com/questions/53556)
  both matched note and Markdown terms.
- **Misses.** [How to organize math notes?](https://softwarerecs.stackexchange.com/questions/49833),
  [HTML variants of markdown editors](https://softwarerecs.stackexchange.com/questions/75124),
  [Password manager recommendations](https://softwarerecs.stackexchange.com/questions/91545) and
  [What's your ubiquitous media solution?](https://news.ycombinator.com/item?id=14868287) scored 0 because their phrasing
  fits no request pattern or the gate fired on a limit term. The rule gate fired on 6 of 46 eligible pairs.

## Recommendation for V1

1. **Rank with the decision model's `p_request × p_fit`.** It is the only scorer that finds requests phrased
   in many ways, at AUC 0.99, 0.3 s per pair and no cost on the free tier. Show the top of the list rather than
   a hard cut, because precision at 0.5 is 0.48.
2. **Add a rule layer for hard mismatches only.** Rules should override to zero when the author names the
   product as the tool to leave or states a limit the profile lists. My gate is too blunt (it removed 6 of 46
   eligible pairs and caught 9 of 23 mismatches). Treat the competitor-leaving pattern and the limit terms
   separately, and measure each on a fresh set before shipping.
3. **Do not use rules alone.** AUC 0.905, recall 0.78 and per-product precision at 10 of 0.45.
4. **Pick the threshold on held-out posts.** 0.85 looks better than 0.5 here but was not chosen in advance.
5. **Keep the free variant behind an interface.** It has no published price, rate limit or data policy, and
   probabilities move between model versions. Rescore before comparing versions.

## Limits

- One assessor (an agent) and 46 eligible pairs. Differences of a few points are noise.
- Posts about one need, such as "recommend apps" lists, are labeled `other`; a person might label them eligible.
- Retrieval is not measured. The set was searched by product category, so it is easier than the live feed.
- The profiles were written for this study, not by the products' owners. Rules were written by the same agent that
  labeled the set, which may flatter them.
- Only public posts and public descriptions went to the provider. The key stayed in the environment.

## Human spot check

Check these 20 pairs drawn at random with a fixed seed (ten eligible and ten not eligible among open requests).
Mark any label you disagree with. The rule is in [LABELING.md](LABELING.md).

1. [hn:8780392](https://news.ycombinator.com/item?id=8780392) | Bitwarden | eligible=0
2. [lemmy:lemmy.world:29764854](https://lemmy.world/post/29764854) | Obsidian | eligible=0
3. [lemmy:lemmy.world:25423074](https://lemmy.world/post/25423074) | Bitwarden | eligible=1
4. [se:softwarerecs:75124](https://softwarerecs.stackexchange.com/questions/75124) | Obsidian | eligible=1
5. [se:softwarerecs:83360](https://softwarerecs.stackexchange.com/questions/83360) | Obsidian | eligible=1
6. [se:softwarerecs:37546](https://softwarerecs.stackexchange.com/questions/37546) | Bitwarden | eligible=1
7. [se:softwarerecs:76979](https://softwarerecs.stackexchange.com/questions/76979) | Jellyfin | eligible=0
8. [lemmy:lemmy.world:10167748](https://lemmy.world/post/10167748) | Jellyfin | eligible=0
9. [hn:7767578](https://news.ycombinator.com/item?id=7767578) | Plausible Analytics | eligible=0
10. [lemmy:lemmy.world:25253318](https://lemmy.world/post/25253318) | Obsidian | eligible=0
11. [lemmy:lemmy.world:1677924](https://lemmy.world/post/1677924) | Plausible Analytics | eligible=0
12. [hn:13687384](https://news.ycombinator.com/item?id=13687384) | Bitwarden | eligible=1
13. [hn:9561127](https://news.ycombinator.com/item?id=9561127) | Plausible Analytics | eligible=1
14. [hn:18070319](https://news.ycombinator.com/item?id=18070319) | Plausible Analytics | eligible=1
15. [hn:36059921](https://news.ycombinator.com/item?id=36059921) | Plausible Analytics | eligible=1
16. [lemmy:lemmy.world:16425446](https://lemmy.world/post/16425446) | Obsidian | eligible=0
17. [lemmy:lemmy.world:7469606](https://lemmy.world/post/7469606) | Plausible Analytics | eligible=0
18. [se:softwarerecs:19144](https://softwarerecs.stackexchange.com/questions/19144) | Plausible Analytics | eligible=0
19. [hn:17844974](https://news.ycombinator.com/item?id=17844974) | Obsidian | eligible=1
20. [hn:14868287](https://news.ycombinator.com/item?id=14868287) | Jellyfin | eligible=1

## Reproduce

    python docs/product/decider/larger/compare.py rules
    OPENROUTER_API_KEY=... python docs/product/decider/larger/compare.py model limits
    python docs/product/decider/larger/compare.py model plain
    python docs/product/decider/larger/compare.py evaluate limits
    python docs/product/decider/larger/compare.py errors limits
    python docs/product/decider/larger/compare.py spotcheck

Post text is fetched into a cache directory (`EB_CACHE`, default a temp folder) and is not stored in the
repository. `model` takes about 46 minutes per variant and resumes after an interruption.
