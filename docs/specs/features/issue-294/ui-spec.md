# UI specification for #294

Status: Approved

The owner approved this layout in chat on 20 December 2026, together with the specification.

## Screen `onboarding-s3-add-competitor`: add a competitor by name on S3

This extends S3 (Competitors & confirm) from [#234](../issue-234/ui-spec.md) and keeps every other part of that screen.

- Below the `Selected` chips, show one text field labeled `Add a competitor` with an `Add` button beside it, built from the existing design-system field and button. The field shows in every S3 state: suggestions found, no suggestions (`empty`) and search failure or not run (`failed`).
- In the `empty` and `failed` states, the field replaces the "add them later in Product" text. The rest of each notice stays as it is.
- `Add` or Enter adds the trimmed name as a `Selected` chip. A typed chip shows the name as plain text without a link and keeps its own remove (`×`) button. The field then clears and keeps focus.
- When a typed name matches a visible suggestion, ignoring letter case and surrounding spaces, that suggestion moves to `Selected` with its link.
- A rejected name stays in the field. One error message shows under the field in the existing field error style and is linked to the field for screen readers. The error clears when the founder edits the field.
- Product-name conflict, approved by the owner in chat on 20 December 2026 after the engineering review: when a selected chip matches the product name, which can happen after renaming the product on S2, a message in the field error style appears under the `Selected` chips: "`<name>` matches your product's name. Remove it to save." `Save and start my feed` then sends nothing and moves focus to that chip's remove button. The message disappears when the chip is removed or the product name changes.
