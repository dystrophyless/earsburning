# ADR 0021. Use pinned Classic defaults for registry controls

Status: Proposed. Issue #340.

## Context

ADR 0016 established a reproducible pinned affectUI import and a later project stylesheet. That stylesheet replaced neutral colours, sizing and motion across the vendored controls. The owner approved using the pinned Classic appearance and retaining a defined set of app-specific treatments.

## Decision

Use the pinned Classic stylesheet as the source for registry geometry, neutral colours, visual states and skeleton motion. Keep the project stylesheet for Inter, accessible text, functional and badge colours, coarse-pointer input text, browser autofill paint, keyboard focus and documented integration rules.

Classic supplies its own fine- and coarse-pointer sizing. The keyboard ring retains the existing 3:1 threshold. Map the existing OTP port’s edge colours to the pinned text-field palette. Keep the Warm live dot static and hide the Classic skeleton sheen with reduced motion.

Use the pinned Classic text field for the Invite link and Minimum match score. The current pin has no checkbox item. Keep the feed source checkboxes native and apply the approved styling in project CSS. This revises the visual patch policy of [ADR 0016](0016-affectui-registry-vendoring.md) and retains its import and adapter architecture.

## Alternatives

- Continue replacing the registry’s neutral appearance with app-wide tokens. This would preserve the customised edges and sizes the owner chose to restore.
- Add a registry item for the checkbox. This would change the pinned inventory, generated bundle and lock.
- Ship the prototype styles as production styles. This would bring simulated state selectors into production.

## Consequences

Review any future registry re-import against the approved exceptions. Check the legacy OTP mapping against the pinned text-field palette. The patch table records each retained app rule, and browser checks cover native checkbox behaviour in both themes.
