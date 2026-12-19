## Goal

When a founder onboards in production, Automatic Profile Drafting fails and the founder fills in the profile by hand. This work points production at the existing designated model secret, so that a founder who enters a public website gets an AI-drafted profile to review. Nothing else in the application or its limits changes.

## Acceptance criteria

Before release:
- [ ] A read-only preflight records whether the service references the model secret and which model ID is set. It confirms from secret metadata alone that the designated production secret has a current version, without retrieving the secret's contents.
- [ ] If the secret or its current version is missing, the work stops before any change and no credential is created or rotated.
- [ ] Any execution-role policy change is the only change in its plan, adds only that secret, and is applied after owner approval.
- [ ] The deploy plan creates a new task definition revision and updates the service. Apart from normal release mechanics, it changes only the web app's model secret reference and model ID.
- [ ] The fit check, spending limits, the per-account draft limit and the model stay unchanged.
- [ ] Offline tests confirm the existing recovery messages.

After a separately human-approved release:
- [ ] The active web configuration references the secret by name only, and the fit check is off.
- [ ] One live draft attempt on a public website returns a ready draft. The draft is not saved.
- [ ] The handoff states separately whether the change is prepared, released and verified, and claims each status only after it holds.

## Out of scope

- Application changes or new features.
- The fit check.
- New, rotated or copied credentials.
- Changes to limits or the model.
- New tooling.
- DEV.
- More than one live attempt.

## Constraints

- Follow the documented procedure and the Issue → branch → PR workflow, with minimal repository changes.
- Secret values never appear anywhere.
- If a check fails or a plan shows something unexpected, stop and report. Never retry uncertain writes.
- Repository documents use role names only.
