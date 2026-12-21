# ADR 0016. Vendor affectUI Classic components through a pinned import script and override them only in our stylesheet and adapters

Status: Proposed. Issue #293.

Note (#340): [ADR 0021](0021-use-pinned-classic-defaults.md) revises the visual patch policy below. The pinned import and adapter architecture stay.

## Context
The owner wants official affectUI Classic components instead of hand-built look-alikes. affectUI publishes free MIT items as a shadcn-style registry: one React file per item, with styles injected at runtime through a React 19 `<style href precedence>` element. The Discover server sends `default-src 'self'` without `unsafe-inline`, so runtime style elements are blocked. DESIGN.md decisions (focus ring, contrast, no pulse, matte buttons) and the approved UI specification (no drag on segmented controls, real links in menus) must win over affectUI defaults. CI and local tests must not need the network. The owner wants a report when upstream changes.

## Decision
- **Pinned import.** A manual script in `design-system/` downloads a pinned list of Classic items. It writes each component unchanged except for removing its style element and `css` constant, writes all their CSS to one generated, bundled stylesheet, and records the raw responses and SHA-256 hashes in a lock file. Upstream items have no version, so the content hash is the version.
- **Offline check.** A check mode proves the committed files equal the transform of the recorded responses.
- **Report-only version check.** A separate command compares live hashes with the lock and only reports. Neither command runs in the build, at runtime or in CI.
- **Patch layer.** Visual adjustments live in one hand-written stylesheet loaded after the generated one. It maps `--aui-*` onto our semantic tokens, overrides hard-coded component variables, and adds the focus ring and motion patches, each with a reason listed in a patch table.
- **Behavior through composition.** Behavior conflicts are resolved in the adapters by composition only, never by editing a ported file. The segmented control's pointer drag is blocked through capture-phase event handling. Menu items that are links are rendered as real anchors and portaled into the ported menu's own container.
- **Adapters.** The existing public component names stay as thin adapters, so the application keeps its call sites.
- **Kept hand-built.** Controls with no exact registry pair stay hand-built and are aligned visually.

## Alternatives
- **shadcn CLI or the registry as a build dependency.** This adds tooling and network access to builds and leaves CSP-blocked style elements in place. Out of scope.
- **Allowing `unsafe-inline` or style hashes in the CSP.** This weakens a security boundary for styling convenience, and per-version hashes change with every upstream update.
- **Editing the ported files to apply DESIGN.md or ui-spec rules.** Then the source no longer matches upstream, nobody can tell which differences are ours, and updates turn into manual merges.
- **Rewriting call sites to the registry APIs.** This creates a larger diff across `app/` and the design system for no user-visible gain, and makes later swaps costlier.
- **Turning link items into buttons that imitate modified clicks.** Rejected in review: it loses open-in-new-tab and link semantics.

## Consequences
- An upstream update is a deliberate, reviewable re-import, and the diff shows exactly what changed upstream.
- Our visual adjustments live in one reviewable file, and our behavior adjustments in the adapters.
- The repository carries recorded registry responses and a third-party license notice.
- Upstream changes to the embedding format make the import stop instead of producing a broken port.
- The adapters depend on internal markup of the ported files: the menu containers and item classes, DOM-based row lookup, and drag handled by React handlers on the track. Browser checks guard each of these, so a re-import that changes them fails verification instead of shipping.
- The registry tooltip renders in the top layer, so any explanation that must sit inside its trigger stays hand-built.
- The older OTP port stays outside the pinned list until a separate Issue moves it.
