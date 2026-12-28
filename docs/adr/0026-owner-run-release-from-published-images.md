# ADR 0026. Release from published images by an owner command on the server

Status: Superseded by [ADR 0030](0030-server-releases-main-itself.md). Issue #377.

## Context

Releases need the owner's explicit action. Administrative access to the server is restricted, and a 2 GB server should not build the front end.

## Decision

- A manually started workflow builds, scans and publishes images tagged with the commit to GHCR, as public packages.
- The owner releases by running one script on the server. It checks settings, backs up, migrates, switches, checks health and restores the previous images on failure.
- A free external monitor checks the site and expects a heartbeat after each successful backup.

## Alternatives

- Deploying from GitHub over SSH: needs the admin port open to changing runner addresses and a key stored in GitHub.
- Building on the server: slow, memory-heavy and unscanned.
- A paid registry or monitor: not allowed by the specification.

## Consequences

- GitHub holds no cloud or server credential.
- The owner needs shell access to release.
- Rollback is image-only, so schema changes must stay compatible with the previous version.
- GHCR and the monitor become new external services.
