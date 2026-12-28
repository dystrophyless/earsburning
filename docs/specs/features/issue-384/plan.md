UI: none

# Plan for #384: automatic production release

## Approach

The server pulls releases itself. Merging to `main` is the team's only release access.

1. Every push to `main` builds, scans and publishes the images.
2. Every 5 minutes a server timer updates a separate releaser copy to the head of `main`, then runs `autorelease.py` from it.
3. The releaser applies that head to the live checkout with the existing `release.py` steps: pull, backup, migrate, health check and rollback. Server files are applied too.
4. The server publishes `release.json`, which the team reads before saying "on the site". It emails the owner when a release fails or stays stuck.

Releases go one at a time. Changes merged close together go out in one release. There is no hold list and no owner command after first setup.

**A broken releaser recovers by merging a fix.** Its code always comes from the head of `main`, not from the released version. Only the small systemd unit that starts it has to keep working, and a test pins it.

**Settings are versioned.** A new or changed setting goes in `compose.yaml` or code, so it is applied with the release and rolls back with it. The `*.env.example` files only seed first setup and hold secrets' names. The releaser never edits the server's env files, and a test pins the templates.

## Files

| File | Change |
| --- | --- |
| `.github/workflows/release-images.yml` | Add `push: branches: [main]`. Use `REF: ${{ inputs.ref \|\| github.sha }}`. No new permissions or secrets. |
| `infra/server/autorelease.py` (new) | One tick: find the target, release it, publish status, email the owner. |
| `infra/server/release.py` | Start from the recorded release, and add an optional `prepare` step. |
| `infra/server/eb-release.service`, `eb-release.timer` (new) | Update the releaser copy and run it every 5 minutes. |
| `infra/server/bootstrap.sh` | Create the releaser copy at `/opt/earsburning-releaser` if missing and `/var/lib/earsburning/public` (`0755`). Install and enable the release timer. |
| `infra/server/compose.yaml` | Mount `${EB_STATE_DIR:-/var/lib/earsburning}/public:/usr/share/nginx/status:ro` into `proxy`. |
| `infra/server/site.conf.template` | Add `location = /release.json` with `no-store` and HSTS. |
| `infra/server/test_*.py` (new files only) | Offline tests for the release steps, the tick, units, status page and workflow. |
| `docs/infra/server.md` | Automatic release, status file, recovery and first setup. |
| `docs/agents/PROCESS.md`, `docs/agents/team/reviewer.md`, `.bb/skills/eb-workflow/SKILL.md`, `AGENTS.md` | Reporting rule, settings rule, and the owner decision before merging anything that deletes user data. |
| `README.md`, `docs/PROJECT.md`, `docs/HANDOFF.md`, `docs/agents/PHONE.md` | Remove statements that releases are manual. |

The orchestrator also marks ADR 0026 `Superseded by 0030`. No existing test changes.

## Interfaces

### Timer and service

```ini
[Service]
Type=oneshot
TimeoutStartSec=1h
WorkingDirectory=/opt/earsburning-releaser
ExecStartPre=-/bin/rm -f /opt/earsburning-releaser/.git/index.lock
ExecStartPre=-/usr/bin/git fetch --quiet origin main
ExecStartPre=-/usr/bin/git reset --quiet --hard origin/main
ExecStart=/usr/bin/python3 /opt/earsburning-releaser/infra/server/autorelease.py
```

A failed fetch or reset does not stop the run. The existing releaser code runs, its own fetch fails, and the attempt is counted and reported.

Timer: `OnBootSec=5min`, `OnUnitInactiveSec=5min`, `WantedBy=timers.target`.

### `infra/server/release.py`

`release(..., prepare: Callable[[], None] | None = None) -> int`. Exit codes stay the same.

- **Recorded release first.** Under the lock, once the target is confirmed on `origin/main`, and if `release.env` records a release: remove a stale `.git/index.lock` and run `git checkout --force --detach <recorded commit>`. If that fails, return `2`. Every later restore and rollback returns to that commit, so an interrupted run cannot become the "previous version". This applies to the manual command too.
- `prepare` runs after the pre-release backup and before postgres and migration.
- If it raises `common.Refused`, the release returns `2`.
- If it ran and the outcome is not `0`, it runs once more after the checkout is restored, so the previous configuration comes back. On rollback this happens after the previous containers are up and checked, and a failure returns `3` so the owner gets the attention alert. On earlier refusal paths, a failure keeps exit `2`.

### `infra/server/autorelease.py`

`tick(settings, run=subprocess.run, release_fn=release.release, notify=send_alert) -> int`

`settings.repo_dir` is the live checkout `/opt/earsburning`, not the releaser copy.

A saved `recover` value means the last release did not settle. It is `broken` after a failed rollback, and `interrupted` while a release is running or if it was cut off.

The tick:

1. Does nothing if there is no `release.env`. The first release is part of setup.
2. Reads `origin/main` as the target.
3. Stops, after refreshing the status, if the target was already handled.
4. Every new head of `main` is released (no path filter). When `recover` is unset, `git diff --name-only --no-renames -z <running> <target>` (split on NUL) is used only to decide whether to run `bootstrap.sh`. **With `recover` set, it always passes `prepare` even if the diff is empty.**
5. Saves `recover` (keeping `broken` if already set), then calls `release_fn`, which pulls the images under the lock before any backup. `prepare` runs `bash /opt/earsburning/infra/server/bootstrap.sh`. It is passed if `recover` was already set, or `running..target` touches `bootstrap.sh`, a `*.service` or a `*.timer` file.

| Outcome | Status | What happens |
| --- | --- | --- |
| Returns 0 | `live` | Clear `recover`, mark handled. |
| Returns 1 | `failed` | Previous version restored and healthy. Clear `recover`, mark handled, email. |
| Returns 3 | `broken` | `recover = broken`, mark handled, email **in the same run**: the site needs attention. |
| Fetch fails, or returns 2 | `waiting` | Put `recover` back as it was. Retry each tick 6 times, then hourly. Email once at the sixth. |
| Unexpected exception | `failed` or `broken` | `failed` if the running version passes the health check, keeping `recover = interrupted`. Otherwise `broken`. Email. |

While `recover` is `broken`, the status stays `broken`, whatever a retry returns. Only results 0 and 1, both ending in a passed health check, clear it.

- **State:** `<state>/autorelease.json` holds the handled target, `recover`, try counts and the unsent alert queue (`pending_alerts`).
- **Status:** `<state>/public/release.json` (`0644`, replaced atomically) has `live`, `target`, `state`, `reason` and `at`. `live` comes from `release.env`, which is written only after a passed health check. `reason` is fixed text, never command output.
- **Email:** Resend's HTTP API with `RESEND_API_KEY` and `EB_MAIL_FROM`, sent to `EB_ACME_EMAIL`, with an explicit `User-Agent`. Every undelivered alert is kept in `pending_alerts` until sent (a later alert never overwrites or drops an earlier one) and retried on the next tick. No new keys or services.

### Reporting rule for chats

After merging a change, check `https://earsburning.app/release.json` for up to 30 minutes.
- Say **"on the site"** only if `git merge-base --is-ancestor <merge commit> <live>` succeeds and the state is not `broken`.
- If the address does not exist yet, say **"ready, not yet live"**.
- If the change does not appear, or the state is `failed` or `broken`, say so. Check the image build and fix it with a new Issue.
- If a site that was set up cannot be reached, tell the owner it needs attention.

## Risks and edge cases

- **Merged code has full server rights.** A faulty change can damage the server or database, as the owner has accepted. The backup is taken before server configuration or migrations are applied, and the server cannot delete backups.
- **Rollback does not undo everything.** It restores images, Compose file and host configuration. Database changes stay, and packages or files added by `bootstrap.sh` are not removed.
- **Cannot fix itself:** a merged change that breaks the release units or the host, or a database that is down so no backup can be taken. The server then needs repair.
- **A releaser that crashes sends no email.** The chat sees that its change never appears and fixes it.
- **Local edits** in the server's live checkout are discarded once a release is recorded.
- **A new secret** must be typed in by the owner, so releases wait until then. Plan it as a one-time owner action before merging.
- **Cloud resources (`infra/server/aws`) are not part of release.** Neither the server nor the team has a cloud credential.
- **Build or scan failure:** no images, so the old version stays and the owner is emailed after about 30 minutes.
- **Email depends on the server.** The external uptime monitor independently reports a dead site.

## Verification

| Criterion | Offline | After first setup |
| --- | --- | --- |
| 1 | One release per target, backup before migration, health check after. A held lock waits. Every new head of `main` is released (no path filter); `bootstrap.sh` triggers on host-file changes including moves and non-ASCII names. | Merge a small change and see it in `release.json`. |
| 2 | A failing backup runs no `prepare`, migration or `up`. | None needed. |
| 3 | Results 1 and 3 set status, email once and do not retry. After 3, an empty-diff revert still releases and `broken` clears only on a passed health check. | Trigger one test email. |
| 4 | `live` changes only after a passed health check. The reporting rule is reviewed. | `release.json` answers over HTTPS. |
| 5 | The workflow uses no secrets. Host-file changes run `prepare`, and rollback reapplies the previous ones. Existing Terraform tests keep the server's key upload-only. | Owner confirms no server key or AWS session remains on the laptop. |
| 6 | No migration or server file is filtered out. Templates are pinned and env files are never edited. An interrupted run followed by a failed health check restores the recorded version, and an interrupted checkout with invalid Compose configuration recovers. The data-deletion rule is reviewed. | None needed. |

The live checks are `pending live`, so the PR says `Refs #384` until they are recorded.

## One-time actions only the owner can do

1. Sign in to the new AWS account, run Terraform (this starts the server at about $12 a month) and create the upload-only backup key.
2. Add the website address and email records at Name.com.
3. Create new Resend and OpenRouter keys and type them straight into the server.
4. Set up the free external monitor and the backup heartbeat.
5. After this PR merges and the first images are built, make the two image packages public.
6. On the server: download the code, run `bootstrap.sh`, fill in the settings and run `release.py` once.
7. Sign out of AWS and leave no unlocked server key on the laptop.
