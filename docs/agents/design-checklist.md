# Design checklist

Used by the Designer's self-check, by QA, and as a floor for the Design Critic. Passing it is necessary, not sufficient.

1. **Match the spec.** Every screen and state in `ui-spec.md` exists, with the listed route, layout and prototype key.
2. **Design system only.** Views use only existing design-system components and tokens. No raw colors, sizes or radii.
3. **Copy.** Text matches the `ui-spec.md` copy table exactly.
4. **States.** Every state is present and reachable by its `?state=` key in the prototype and by its trigger in the real page.
5. **Widths.** 1440 and 390 look right. No horizontal page scroll. The primary action is reachable on mobile.
6. **One primary action** per view.
7. **Accessibility.**
   - axe reports no violations.
   - The whole flow works from the keyboard, and focus is visible.
   - Controls have labels, and status changes use live regions.
   - Touch targets are at least 40 px.
8. **Implemented work only: side-by-side match.** Render the implemented routes in every reachable state at 1440 and 390 and compare them with the approved screenshots in `design/screens/`. Report each difference with a `file:line` fix. A difference without a recorded design approval (the owner when `Owner pictures: yes`, the team when `no`) is a failure.
