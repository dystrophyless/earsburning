# ADR 0030: Release automatically by having the server pull from main

Status: Accepted. Issue #384. Supersedes ADR 0026.

## Context

Every merged change, server configuration included, must reach production without an owner command. The team holds no server or cloud credential. The server must not be able to delete its backups.

## Decision

- Pushes to `main` publish images. A server timer releases every new head of `main` (no path filter) with the existing backup, migration, health check and rollback steps.
- Server files are applied automatically. `bootstrap.sh` runs after the backup when host configuration changed (checked with `git diff --name-only --no-renames -z`), and again for the previous version on rollback; if restoring host configuration after rollback fails, the release returns `3` so the owner gets the attention alert.
- Every release starts from the last successful commit. An unsettled release is retried even if `main` shows no difference from it.
- Settings are versioned in `compose.yaml` or code. Release never edits the server's env files.
- The releaser runs from its own copy of the head of `main`, so merging a fix repairs it.
- A public status file records what is live. The server emails the owner through the existing mail provider, keeping every undelivered alert until it is sent.
- Deleting user data is decided with the owner before merge, not filtered at release.

## Alternatives

- Deploy from GitHub over SSH: needs a stored server key and an open admin port.
- Hold server files or unusual migrations for the owner: rejected by the owner, who wants no release commands.
- Run the releaser from the released version: a broken releaser could not receive its own fix.
- Merge new template defaults into server env files: needs staging and restore to stay reversible.

## Consequences

- No new credential, service or cost.
- Releases start a few minutes after a merge.
- Merged code has full rights on the server, so checks and review are the only protection. Backups remain undeletable from it.
- A change that breaks the release units, host or database needs server repair.
- A new secret still needs the owner once. Cloud resources remain outside automatic release.
