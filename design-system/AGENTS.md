# Building with the EarsBurning design system

These rules apply to every agent that builds or changes EarsBurning screens,
including Sonnet sessions that implement application features. The root
[AGENTS.md](../AGENTS.md) workflow still applies: one Issue, one branch, one PR.

## Roles

| Work | Model and effort |
| --- | --- |
| Design authoring: new components, tokens, layouts, changes to `DESIGN.md` | Opus 5.5 Medium |
| Independent design critique of a concept or a working prototype | Opus 5.5 Medium, in a separate session that did not author the work |
| Implementing a screen or feature from existing tokens and components | Sonnet |

An implementer who needs something the system does not have stops and asks
for a design change. Do not invent it inside a feature.

## Source of truth

1. [DESIGN.md](../DESIGN.md) decides. Its front matter holds every token value.
2. `src/styles/tokens.css` repeats those values. `npm test` fails on drift.
3. The catalog (`npm run dev`) shows every component and state. Match it.

Change a token only together with `DESIGN.md` and a new Decisions Log row.

## Rules

Use:
- only semantic tokens (`var(--ink)`, `var(--space-md)`, `var(--radius-card)`), never raw hex values or layer-1 names (`--c-*`);
- components from `src/ui` and `src/discover`; compose them before writing new CSS;
- Inter only, weight 400 for text and 500 for headings and labels; feed post titles are semibold (600);
- `reading` (16/24) for other people's words and for anything the user writes;
- the tray–card structure: content in white cards, actions on the tray head or foot;
- plain labels: Still active, Going quiet, Closed, each with a time fact;
- a platform logo, community, author and age opposite a compact Match badge, then a linked title, excerpt, matte context tags and Skip and Reply actions;
- custom hover and focus explanations for each logo and post detail. Keep sample data explicitly illustrative.

Never:
- use red (`brand`) for buttons, links or errors — red indicates activity or a weak match;
- use amber except for Going quiet and moderate matches (50% through 69% inclusive). Good matches from 70% through 80% and strong matches above 80% use green and weak matches below 50% use red;
- add pill shapes, gradients, glow, gloss or decorative shadows;
- use invented metrics outside illustrative prototypes;
- promise or imply publishing from EarsBurning while no posting connection is approved;
- add a second panel that repeats the post: read, judge and answer in place;
- put the mascot near a decision (posting, consent, settings) or on working screens other than empty states;
- suggest, copy or replace text without an explicit press; Enter never sends anything;
- hide why an action is unavailable: keep it focusable and show the reason;
- animate anything that is not feedback to the user's own action or loading.

## Required states

Every list or card ships with: loading (skeleton plus status text), each
distinct empty state, error with the user's text kept, success that stays on
the record, partial or unavailable data with the reason, and a read-only
variant when the thread no longer accepts replies. Drafts use
`src/discover/composer.ts`, keyed by product, post and author; extend its
tests before changing behaviour.

## Accessibility

- Text 4.5:1, field edges and focus 3:1 in both themes (`npm test` checks the tokens).
- 44 × 44 px effective targets: use `.hit` on small controls, keep 8 px apart.
- Landmarks, one `h1` per screen, a skip link, visible labels, no information in placeholders.
- Polite announcements through `useFeedback().announce`; `role="alert"` only for failures and uncertain outcomes.
- Opening an inline editor moves focus into it; closing it returns focus to the control that opened it without moving the page.
- Reduced motion: no animation at all.

## Checklist before review

- [ ] Only tokens and existing components; any new component is in the catalog with its states.
- [ ] Light and dark themes checked.
- [ ] 320, 390, 899, 900, 1199, 1200 and 1440 px checked.
- [ ] Keyboard only: every action reachable, focus visible, Escape closes overlays and returns focus.
- [ ] `npm test`, `npm run build` and `npm run verify` pass; add `verify.py` checks for new flows.
- [ ] Copy is plain and specific; no category clichés.
