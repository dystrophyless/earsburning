UI: none

# Plan for #384: automatic production release

## Approach

The server pulls releases itself. Merging to `main` is the team's only release access.

1. Every push to `main` builds, scans and publishes the images.
2. Every 5 minutes a server timer updates a separate releaser copy to the head of `main`, then runs `autorelease.py` from it.
3. The releaser applies that head to the live checkout with the existing `release.py` steps: pull, backup, migrate, health check and rollback. Server files are applied too.
4. The server publishes `release.json`, which the team reads before saying "on the site". It emails the owner when a release fails or stays stuck.

Releases go one at a time. Changes merged close together go out in one release. There is no hold list and no owner command after first setup.

**A broken releaser recovers by merging a fix.** The releaser's code always comes from the head of `main`, not from the released version. If it crashes, the next tick after the fix is merged runs the fixed code. Only the small systemd unit that fetches and starts it has to keep working, and a test pins it.

## Files

| File | Change |
| --- | --- |
| `.github/workflows/release-images.yml` | Add `push: branches: [main]`. Use `REF: ${{ inputs.ref \|\| github.sha }}`. No new permissions or secrets. |
| `infra/server/autorelease.py` (new) | One tick: find the target, release it, publish status, email the owner. |
| `infra/server/release.py` | Add an optional `prepare` step for server configuration. |
| `infra/server/eb-release.service`, `eb-release.timer` (new) | Update the releaser copy and run it every 5 minutes. |
| `infra/server/bootstrap.sh` | Create the releaser copy at `/opt/earsburning-releaser` if missing and `/var/lib/earsburning/public` (`0755`). Install and enable the release timer. |
| `infra/server/compose.yaml` | Mount `${EB_STATE_DIR:-/var/lib/earsburning}/public:/usr/share/nginx/status:ro` into `proxy`. |
| `infra/server/site.conf.template` | Add `location = /release.json` with `no-store` and HSTS. |
| `infra/server/test_autorelease.py` (new) | Offline tests for the tick, `prepare` and the unit files. |
| `docs/infra/server.md` | Automatic release, status file, recovery and first setup. |
| `docs/agents/PROCESS.md`, `docs/agents/team/reviewer.md`, `.bb/skills/eb-workflow/SKILL.md`, `AGENTS.md` | Reporting rule. Plain-language owner decision before merging anything that deletes user data, and a final-review `BLOCK` without it. |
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
ExecStartPre=/usr/bin/git fetch --quiet origin main
ExecStartPre=/usr/bin/git reset --quiet --hard origin/main
ExecStart=/usr/bin/python3 /opt/earsburning-releaser/infra/server/autorelease.py
```

Timer: `OnBootSec=5min`, `OnUnitInactiveSec=5min`, `WantedBy=timers.target`.

### `infra/server/release.py`

`release(..., prepare: Callable[[], None] | None = None) -> int`. Exit codes and the manual command stay the same.

- `prepare` runs after the pre-release backup and before postgres and migration.
- If it raises `common.Refused`, the release returns `2`.
- If it ran and the outcome is not `0`, it runs once more after the checkout is restored, so the previous configuration comes back. A failure in this second run does not change the exit code.

### `infra/server/autorelease.py`

`tick(settings, run=subprocess.run, release_fn=release.release, notify=send_alert) -> int`

`settings.repo_dir` is the live checkout `/opt/earsburning`, not the releaser copy. The tick:

1. Does nothing if there is no `release.env`. The first release is part of setup.
2. Reads `origin/main` as the target.
3. Skips a release if the target was already handled, or if `running..target` touches none of `app/`, `design-system/`, `discover/`, `pilot/`, `infra/server/` (excluding `aws/` and tests) or a `.dockerignore` file. It still refreshes the status.
4. Pulls the images. If they are not ready, it waits, so no backup is taken.
5. In the live checkout, removes a stale `.git/index.lock` and runs `git reset --hard`, so an interrupted run cannot block later ones.
6. Appends to the server's env files any key that is missing and has a non-empty default in the target's `*.env.example`. It never changes existing values.
7. Calls `release_fn`. If `running..target` touches `bootstrap.sh`, a `*.service`, `*.timer` or `*.env.example` file, `prepare` runs `bash /opt/earsburning/infra/server/bootstrap.sh` from the checked-out target.

| Outcome | Status | What happens |
| --- | --- | --- |
| Returns 0, or nothing affects the site | `live` | Mark handled. |
| Returns 1 | `failed` | Previous version restored. Email, do not retry this target. |
| Returns 3 | `broken` | Email **in the same run**: the site needs attention. |
| Fetch or pull fails, or returns 2 | `waiting` | Retry each tick 6 times, then hourly. Email once at the sixth. |
| Unexpected exception | `broken` or `failed` | `broken` unless the previous version passes the health check. |

- **State:** `<state>/autorelease.json` holds the handled target, try count and which email was sent.
- **Status:** `<state>/public/release.json` (`0644`, replaced atomically) has `live`, `target`, `state`, `reason` and `at`. `live` comes from `release.env`, which is written only after a passed health check. `reason` is fixed text, never command output.
- **Email:** Resend's HTTP API with `RESEND_API_KEY` and `EB_MAIL_FROM`, sent to `EB_ACME_EMAIL`, with an explicit `User-Agent`. A failed send is retried next tick. No new keys or services.

### Reporting rule for chats

After merging a change that affects the site, check `https://earsburning.app/release.json` for up to 30 minutes.
- Say **"on the site"** only if `git merge-base --is-ancestor <merge commit> <live>` succeeds.
- If the address does not exist yet, say **"ready, not yet live"**.
- If the change does not appear, or the state is `failed` or `broken`, say so. Check the image build and fix it with a new Issue.
- If a site that was set up cannot be reached, tell the owner it needs attention.

## Risks and edge cases

- **Merged code has full server rights.** A faulty change can damage the server or database, as the owner has accepted. The backup is taken before server configuration or migrations are applied, and the server cannot delete backups.
- **Rollback does not undo everything.** It restores images, Compose file and server configuration. Database changes stay, and packages or files added by `bootstrap.sh` are not removed.
- **Cannot fix itself:** a merged change that breaks the release units or the host. CI tests pin the unit lines. Beyond that, the server needs repair.
- **A broken releaser sends no email.** The chat sees that its change never appears and fixes it.
- **A new secret** has no default, so releases wait until the owner issues it. Plan such a change as a one-time owner action before merging.
- **Cloud resources (`infra/server/aws`) are not part of release.** Neither the server nor the team has a cloud credential. Changing them is a separate owner decision.
- **Build or scan failure:** no images, so the old version stays and the owner is emailed after about 30 minutes.
- **Releases cause short downtime,** so changes that do not affect the site restart nothing.
- **Email depends on the server.** The external uptime monitor independently reports a dead site.

## Verification

| Criterion | Offline | After first setup |
| --- | --- | --- |
| 1 | One release per target, backup before migration, health check after. A held lock waits. Unrelated changes restart nothing. | Merge a small change and see it in `release.json`. |
| 2 | A failing backup runs no `prepare`, migration or `up`. | None needed. |
| 3 | Results 1 and 3 set status, email once and do not retry. An unsent email is retried. | Trigger one test email. |
| 4 | `live` changes only after a passed health check. The reporting rule is reviewed. | `release.json` answers over HTTPS. |
| 5 | The workflow uses no secrets. Server-file changes run `prepare`, and rollback reapplies the previous ones. Existing Terraform tests keep the server's key upload-only. | Owner confirms no server key or AWS session remains on the laptop. |
| 6 | No migration or server file is filtered out. Env defaults are added without overwriting. The process and reviewer rules on deleting user data are reviewed. | None needed. |

The live checks are `pending live`, so the PR says `Refs #384` until they are recorded.

## One-time actions only the owner can do

1. Sign in to the new AWS account, run Terraform (this starts the server at about $12 a month) and create the upload-only backup key.
2. Add the website address and email records at Name.com.
3. Create new Resend and OpenRouter keys and type them straight into the server.
4. Set up the free external monitor and the backup heartbeat.
5. After this PR merges and the first images are built, make the two image packages public.
6. On the server: download the code, run `bootstrap.sh`, fill in the settings and run `release.py` once.
7. Sign out of AWS and leave no unlocked server key on the laptop.
