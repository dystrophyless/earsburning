# ADR 0006. Generate the app's API types from docs/specs/openapi.yaml and block drift in CI

Status: Proposed. Issue #283.

## Context
The app's API types were written by hand in `app/src/api.ts`, and nothing tied them to `docs/specs/openapi.yaml`, which `docs/specs/check_openapi.py` already keeps in line with the server's routes. Parallel tracks change the API often, so silent drift between the contract and the frontend is likely. The app builds with TypeScript 7, the native port with no JS compiler API. `openapi-typescript`, the standard OpenAPI 3.1 type generator, needs TypeScript 5's JS API and declares `typescript ^5.x` as a peer dependency.

## Decision
- `docs/specs/openapi.yaml` is the source of truth for the app's wire types.
- The generated types are committed at `app/src/generated/openapi.ts`, produced by `npm run gen:api` in `app/`.
- The generator, a pinned `openapi-typescript` together with TypeScript 5, lives in its own package with its own lockfile at `app/tools/openapi-gen/`. This keeps the app on TypeScript 7 and its runtime bundle unchanged.
- `app/src/api.ts` aliases the generated types and keeps the existing fetch wrapper. Where the contract and the app's real usage disagree, a narrow hand-written type with an `OpenAPI mismatch` comment stays until a separate Issue fixes the specification or the app.
- A CI job, "OpenAPI type drift", regenerates the types and fails on any difference.

## Alternatives
- Keep the hand-written types and trust review. Rejected: it gives no drift signal.
- Install `openapi-typescript` in the app's own dependencies. Rejected: the peer conflict with TypeScript 7, and the generator needs a JS compiler API that TypeScript 7 lacks.
- Use a typed runtime client (`openapi-fetch`). Rejected by the owner for now: it adds runtime code and rewrites the session and error handling.
- Generate at build time without committing the output. Rejected: diffs and reviews could not show contract changes, and every build would depend on the generator.

## Consequences
- Any PR that changes `openapi.yaml` must also commit the regenerated file, or the drift check fails.
- Reviewers see contract changes as type diffs.
- The generator's TypeScript 5 pin is maintained separately from the app's TypeScript.
- Mismatch overrides are visible debt with an owner and a follow-up Issue.
- Moving to a typed client later remains possible on top of the same generated file.
