# UI specification for #144

Status: Approved

The owner approved these states and texts in chat on 18 December 2026.

## Screen `discover-feed-match` — Discover feed card

Use the existing gauge badge and tooltip in the card’s metrics row. Preserve its placement, typography, focus behavior and band colors. Each card displays one of these four states.

| State | Badge | Tooltip |
|---|---|---|
| Checked | `{percentage}% match` | `{band label}. {main reason} {confirmed} of {total} requirements confirmed.` |
| No requirements | `No requirements` | `The post names no requirement to check against your product facts.` |
| Not checked | `Not checked yet` | `Not checked against your product facts yet.` |
| Off | `Not checked yet` | `The fit check is off.` |

Use **Strong match** above 80, **Good match** from 70 through 80, **Moderate match** from 50 through 69 and **Weak match** below 50. Use the existing neutral style for all unnumbered states. Expose the tooltip on hover and keyboard focus.

For a buyer whose mandatory free-plan LinkedIn requirement conflicts with a paid-only integration, four other confirmed requirements out of five produce a **49% match** badge. Its tooltip reads “Weak match. Asks for LinkedIn on the free plan, but your product offers it only on paid plans. 4 of 5 requirements confirmed.” At the default 70% minimum this card is hidden. A card with an unnumbered badge remains visible.

Keep the card limited to the badge and its tooltip. Omit requirement and fact lists and the legacy Fits, Partial, No fit and Unknown labels.
