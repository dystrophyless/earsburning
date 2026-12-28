# ADR 0030: Release automatically by having the server pull from main

Status: Proposed. Issue #384. Supersedes ADR 0026.

## Context

Every merged change, server configuration included, must reach production without an owner command. The team holds no server or cloud credential. The server must not be able to delete its backups.

## Decision

- Pushes to `main` publish images. A server timer releases the head of `main` with the existing backup, migration, health check and rollback steps.
- Server files are applied automatically. `bootstrap.sh` runs after the backup when host configuration changed, and again for the previous version on rollback.
- The releaser runs from its own copy of the head of `main`, so merging a fix repairs it.
- A public status file records what is live. The server emails the owner through the existing mail provider.
- Deleting user data is decided by the owner before merge, not filtered at release.

## Alternatives

- Deploy from GitHub over SSH: needs a stored server key and an open admin port.
- Hold server files or unusual migrations for the owner: rejected by the owner, who wants no release commands.
- Run the releaser from the released version: a broken releaser could not receive its own fix.
- Keep a last known good releaser and fall back to it: more state and code than following `main`.

## Consequences

- No new credential, service or cost.
- Releases start a few minutes after a merge.
- Merged code has full rights on the server, so checks and review are the only protection. Backups remain undeletable from it.
- A change that breaks the release units or the host needs server repair.
- Cloud resources remain outside automatic release.
