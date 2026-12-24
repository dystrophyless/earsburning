## Goal
A founder setting up earsburning reaches the "Choose competitors to track" step. Right now they can only tap competitors that the automatic search suggested. When the search misses a real competitor, finds nothing or fails, they have to finish onboarding and add it later on another page. The founder should be able to type a competitor's name on this step and add it straight away. Typed competitors are saved with the profile in the same way as selected suggestions. Brand Signals then tracks them from the first visit.

## Acceptance criteria
- [ ] The competitors step shows a text input labeled for adding a competitor by name, with an add action, whenever the search returned suggestions.
- [ ] The same input shows when the competitor search found nothing, and the text "You can add them later in Product." no longer appears in that state.
- [ ] The same input shows when the competitor search failed or did not run, and the text telling the founder to add competitors later in Product no longer appears in that state.
- [ ] Typing a valid name and adding it, with the add action or the Enter key, puts it among the selected competitors as a chip without a link and clears the input.
- [ ] Pressing Enter in the input adds the name and does not save the profile or leave the step.
- [ ] A typed competitor can be removed from the selected competitors. Unlike a removed suggestion, it does not reappear among the suggestions.
- [ ] Typing a name that matches a visible suggestion, ignoring letter case and surrounding spaces, selects that suggestion with its link instead of creating a second chip.
- [ ] A name that is empty or only spaces is not added, and the input shows an error message.
- [ ] A name longer than 80 characters after trimming is not added, and the input shows an error message that states the 80-character limit.
- [ ] A name equal to the product name, ignoring letter case and surrounding spaces, is not added, and the input shows an error message.
- [ ] A name that is already among the selected competitors, ignoring letter case, is not added a second time, and the input shows an error message.
- [ ] Once 15 competitors are selected, adding another one is refused with an error message that states the limit of 15. Removing one allows adding again.
- [ ] After the founder confirms, the saved profile contains every selected competitor, typed and tapped, each recorded as a founder choice.
- [ ] After onboarding with typed competitors, Brand Signals lists those names as tracked competitors without any further edit.
- [ ] An input error is announced to screen readers, and the input is reachable and usable with the keyboard alone.
- [ ] Onboarding with no competitors, whether typed or selected, still completes and opens the feed, as it does today.

## Out of scope
- Entering a website or any other detail for a typed competitor.
- Editing a chip's text after it is added. The founder removes it and adds it again instead.
- Autocomplete or new search requests while typing.
- Changes to the competitor search itself, its suggestions or its wording beyond the notices named above.
- Changes to competitor editing on the Brand Signals page or in Product settings.
- Changing the existing competitors of accounts that are already set up.

## Constraints
- Name rules must match the existing Brand Signals competitor validation: 1–80 characters after trimming, at most 15 unique names, duplicates detected without regard to letter case, and not the product's own name. A list accepted during onboarding must never be rejected by Brand Signals.
- The saved profile format and API contract stay backward compatible. Typed and tapped competitors use the existing founder-sourced competitor entry.
- The step follows the approved onboarding design from ADR 0004 and the existing design-system components, chips, field and error styles. The layout changes need an owner-approved UI spec before planning.
- Typed text is shown as plain text only. Nothing the founder types is rendered as HTML or turned into a link.
- Error and helper text is in English and in the same tone as the current onboarding text.
- The website-first path and the manual path both get the same behavior on this step.
