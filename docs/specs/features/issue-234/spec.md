## Goal
A founder starts a relevant feed by entering a website and confirming an AI-prepared profile without a search questionnaire.

## Acceptance criteria
- [ ] S1 centers the EarsBurning logo, welcome heading and short explanation above a single labeled website field, helper and wide analysis button.
- [ ] Use existing EarsBurning typography, colors, spacing, input and primary button without gradient.
- [ ] Read the public page and prefill editable product name and generated description on S2.
- [ ] Find competitors on the open web even when absent from the product site. Each suggestion has a name and website URL.
- [ ] S2 shows two wrapping groups using EarsBurning typography, colors and spacing.
- [ ] Initially nothing is selected. Present each suggestion as a dashed rounded + Name button.
- [ ] Pressing a suggestion moves it to selected as a light gray filled Name × chip.
- [ ] Selected names link to their websites. A separate × returns the choice to suggestions. Repeated moves never duplicate entries.
- [ ] Save only explicit selections. Allow zero. Distinguish no results and search failure and allow confirmation in both cases.
- [ ] AI prepares capabilities, audience, phrases and communities used for discovery after confirmation without mandatory manual entry.
- [ ] For unreadable or insufficient pages allow retry, correcting the URL or providing only name and brief description for AI analysis.
- [ ] Model outage offers retry and retains URL, name and description.
- [ ] Only explicit confirmation saves the edited profile and selected competitors and opens the feed.

## Out of scope
Feed and settings redesign, ranking changes and a separate search settings editor.

## Constraints
Keep existing page fetch safeguards. Use Bazzly only for layout hierarchy and Novio only for selection behavior and chip appearance. Both paths avoid a long form.
