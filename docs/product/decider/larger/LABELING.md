# Labeling guide

Written for [Issue #165](https://github.com/dystrophyless/earsburning/issues/165) and committed with
the labels before any model or rule scored a post. **An agent made every label, not a person.**
The README lists 20 random pairs for a human spot check.

## Unit

A pair is one public post and one product profile in [profiles.py](profiles.py). The label
`eligible` is 1 when a reply naming the product would be an on-topic recommendation to an author
who is still looking, and 0 otherwise.

## Labels per post ([posts.csv](posts.csv))

The assessor read the title and the first part of the text, then set four fields.

| Field | Meaning |
| --- | --- |
| `request` | 1 if the author is asking for a tool, product or alternative to use and has not settled on one. 0 for announcements, show-and-tell, opinions, news, how-to or support questions about a tool already chosen, migration help, rants and discussions. |
| `need` | The kind of product asked for: `notes`, `passwords`, `analytics`, `media` or `other`. `other` covers every request that none of the four profiles serves, such as authenticator apps, bookmark sync, hosting, file sharing or hardware. |
| `excluded` | Products in the four profiles that the author already uses or wants to leave. Recommending them is useless or wrong. |
| `blocked` | Products in the four profiles whose written limits or well-known properties contradict a stated hard requirement of the author, such as "open source only" for a closed-source app, "no cloud account" for a hosted vault, "product funnels" for a traffic-only tool or "public video hosting" for a personal media server. A soft preference does not block. |

## Pair rule

`eligible(product, post) = request = 1 and need = product category and product not in excluded and product not in blocked`

A post that names a product in passing, shares work or asks a how-to is never eligible. A product
from a different category is never eligible, even if the post mentions it.

## Hard mismatches

A pair is a hard mismatch when `request = 1` and `need` equals the product category but the
product is excluded or blocked. These are the pairs a rule layer should reject even though the
topic matches. The comparison reports them separately.

## Limits

- Post text was read once, truncated to a few hundred characters for most posts. Borderline cases
  were decided by the stated requirement, not by guessing the author's intent.
- A single assessor, no second opinion, no inter-rater agreement.
- `blocked` uses the assessor's knowledge of the products, which can be outdated. Obsidian is
  treated as closed source with paid sync, Bitwarden as an account-based vault, Plausible as a
  script-based web analytics service and Jellyfin as personal self-hosted software.
