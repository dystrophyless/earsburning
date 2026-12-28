### release-prepare
- Goal: Give `release()` in `infra/server/release.py` an optional server-configuration step, used later by the automatic releaser.
  - New keyword parameter: `prepare: Callable[[], None] | None = None`. With `None`, the commands run, messages and exit codes (`0`, `1`, `2`, `3`) stay as they are, including for the manual command.
  - Call `prepare()` once, under the lock already held, after the pre-release backup and before `up -d --wait postgres` and migration. On a release with no previous version, call it at the same point.
  - If it raises `common.Refused`, the release returns `2`.
  - If `prepare` was called, even if it raised, and the outcome is not `0`, call it exactly once more after the checkout is restored, so the previous configuration comes back. On a rollback, do this after the previous containers are started and checked, so the site returns first. A failure in this second call is printed without command output and does not change the exit code.
  - `prepare` is never called if the backup fails or anything earlier refuses the release.
- Files: `infra/server/release.py`, `infra/server/test_release_prepare.py`
- Depends: none
- Criteria: 2, 3, 5, 6
- Tests: Success calls `prepare` once, after the backup and before migration. A failed backup calls neither `prepare`, migrate nor `up`. A failed health check calls it a second time after the checkout is restored, with exit `1` unchanged even if that call raises. A raising first call returns `2`.

### releaser
- Goal: Create `infra/server/autorelease.py`, one timer tick that releases the head of `main` without anyone acting. Use only the standard library and the existing `common`, `backup` and `release` modules.
  - **Where it runs:** the code runs from `/opt/earsburning-releaser`, a copy kept at the head of `main`. It releases into the live checkout, so `main()` uses `dataclasses.replace(common.load_settings(), repo_dir=Path("/opt/earsburning"))`.
  - **Interface:** `tick(settings, run=subprocess.run, release_fn=release.release, notify=send_alert) -> int`, returning `0` when the tick completed, whatever the release outcome.
  - **Steps:**
    1. Do nothing if `common.current_release(settings)` is `None`.
    2. Fetch `origin main` in `settings.repo_dir`. The target is `origin/main`.
    3. Do not release if the target is already handled. Mark it handled without releasing if `git diff --name-only <running> <target>` touches none of `app/`, `design-system/`, `discover/`, `pilot/`, `infra/server/` (excluding `aws/` and `test_*.py`) or a file ending in `.dockerignore`. Both cases still refresh the status. Never filter out a migration or server file.
    4. Run `common.compose(settings, target, "pull", "app", "proxy")`. If it fails, wait, so no backup is taken.
    5. In the live checkout, remove a stale `.git/index.lock` and run `git reset --hard`.
    6. For each `*.env.example` in `common.SERVER_DIR`, append to the matching file in `settings.config_dir` every key that is absent there and has a non-empty default. Never change an existing line, even an empty one, and keep mode `0600`.
    7. Call `release_fn(target, settings, run=run, prepare=...)`. Pass `prepare` only if the diff touches `infra/server/bootstrap.sh`, or a `*.service`, `*.timer` or `*.env.example` file there; otherwise pass `None`. `prepare` runs `bash <settings.repo_dir>/infra/server/bootstrap.sh` and raises `common.Refused` on a non-zero exit.
  - **Outcomes:**
    - `0`, or nothing to release: state `live`, target handled.
    - `1`: state `failed`, handled, email that the previous version is back.
    - `3`: state `broken`, handled, email **in the same tick** that the site needs attention.
    - `2`, or a failed fetch, diff or pull: state `waiting`. Try on each tick for 6 attempts, then every 12th tick (hourly). Email once at the sixth attempt. A new target resets the count.
    - Unexpected exception: `failed` if `common.healthy(settings, running)` passes, else `broken`. Email and mark handled.
  - **State:** `<state_dir>/autorelease.json` holds the handled target, attempt and tick counts, the last status and any unsent email.
  - **Status:** `<state_dir>/public/release.json` with keys `live`, `target`, `state`, `reason`, `at`. Replace it atomically, mode `0644`, directory `0755` (set both explicitly, the service umask is `0077`). `live` is always read from `common.current_release` after the attempt. `reason` is fixed text, never command output, paths or configuration values.
  - **Email:** `send_alert(settings, subject, text) -> bool` posts to `https://api.resend.com/emails` with `RESEND_API_KEY` and `EB_MAIL_FROM` from `app.env`, to `EB_ACME_EMAIL` from `server.env`, with `User-Agent: earsburning-release`. It never raises or prints a secret. Each problem is emailed once. An unsent email is retried on the next tick.
- Files: `infra/server/autorelease.py`, `infra/server/test_autorelease.py`
- Depends: release-prepare
- Criteria: 1, 2, 3, 4, 5, 6
- Tests: A new target is released once, and unrelated changes or an unreleased server release nothing. Results `1` and `3` set the status, email once and are not retried, and an unsent email is retried. Waiting backs off and emails once, and a failed pull calls no release. `live` follows `release.env`, not the target. Env defaults are added without overwriting, and `prepare` is passed only for host-configuration changes.

### server-setup
- Goal: Install the timer that updates the releaser copy and runs it.
  - `infra/server/eb-release.service` has these `[Service]` lines: `Type=oneshot`, `TimeoutStartSec=1h`, `UMask=0077`, journal output, and exactly:
    ```ini
    WorkingDirectory=/opt/earsburning-releaser
    ExecStartPre=-/bin/rm -f /opt/earsburning-releaser/.git/index.lock
    ExecStartPre=/usr/bin/git fetch --quiet origin main
    ExecStartPre=/usr/bin/git reset --quiet --hard origin/main
    ExecStart=/usr/bin/python3 /opt/earsburning-releaser/infra/server/autorelease.py
    ```
  - `[Unit]` uses `After=docker.service network-online.target` and `Wants=docker.service network-online.target`. Do **not** use `Requires=docker.service`: a Docker upgrade during a release would then stop the releaser.
  - `eb-release.timer`: `OnBootSec=5min`, `OnUnitInactiveSec=5min`, `Unit=eb-release.service`, `WantedBy=timers.target`.
  - `bootstrap.sh`: create `/var/lib/earsburning/public` with `install -d -m 0755`. If `/opt/earsburning-releaser/.git` is missing, clone it from the `origin` URL of `/opt/earsburning`. Install both units, run `daemon-reload` and `systemctl enable --now eb-release.timer`.
  - The releaser runs `bootstrap.sh` from inside `eb-release.service`, so the script stays safe to re-run and never starts, stops or restarts that service. Keep LF line endings and the existing journald lines that `test_bootstrap.py` pins.
- Files: `infra/server/eb-release.service`, `infra/server/eb-release.timer`, `infra/server/bootstrap.sh`, `infra/server/test_release_units.py`
- Depends: none
- Criteria: 1, 5, 6
- Tests: The unit and timer lines above are pinned, with no `Requires=`. `bootstrap.sh` creates the public directory, clones only when missing, installs and enables the timer, and never controls the service.

### status-page
- Goal: Serve the release status at `https://<domain>/release.json`.
  - In `compose.yaml`, mount `${EB_STATE_DIR:-/var/lib/earsburning}/public:/usr/share/nginx/status:ro` into `proxy` only.
  - In the apex HTTPS server of `site.conf.template`, add `location = /release.json` with `root /usr/share/nginx/status` and `add_header` lines, each with `always`: `Cache-Control "no-store"`, `Strict-Transport-Security "max-age=31536000"`, `X-Frame-Options "DENY"`, `X-Content-Type-Options "nosniff"`.
  - No proxying and no directory listing. A missing file gives `404`. Do not change other locations or the server-level headers.
- Files: `infra/server/compose.yaml`, `infra/server/site.conf.template`, `infra/server/test_release_status.py`
- Depends: none
- Criteria: 4
- Tests: The mount is read-only and only on `proxy`. The location serves the file with `no-store` and HSTS.

### images
- Goal: Publish images for every push to `main` in `.github/workflows/release-images.yml`.
  - Add `push: branches: [main]` and keep `workflow_dispatch` with its `ref` input.
  - Set `REF: ${{ inputs.ref || github.sha }}`.
  - Keep the main-branch condition, commit verification, Trivy scan, concurrency group, pinned actions and permissions. Add no secret, cloud or server access, and no deploy step.
- Files: `.github/workflows/release-images.yml`, `infra/server/test_release_images.py`
- Depends: none
- Criteria: 1, 5
- Tests: The workflow runs on pushes to `main`, falls back to the pushed commit and references no `secrets.`.

### process-docs
- Goal: Update the team's instructions for automatic release.
  - **Reporting rule**, in `PROCESS.md`: after merging a change that affects the site, check `https://earsburning.app/release.json` for up to 30 minutes.
    - Say "on the site" only if `git merge-base --is-ancestor <merge commit> <live>` succeeds.
    - If the address does not exist yet, before first setup, say "ready, not yet live".
    - If the change does not appear, or the state is `failed` or `broken`, say so, check the image build and fix it with a new Issue.
    - If a site that was set up cannot be reached, tell the owner it needs attention.
  - Replace every "not yet live until #384" statement, including the intro, merge rule step 5, delivery step 9, the diagram, `SKILL.md` and `AGENTS.md`. Agents still never deploy by hand. Rollback of a bad change is a revert through a new Issue.
  - **Deleting user data:** before merging a change that deletes it (migration, code or server file), ask the owner in plain words and record the answer. No release filter catches it afterwards. In `reviewer.md`, make the existing final-review `BLOCK` on this cover those three sources.
  - State that a change needing a new secret is planned as a one-time owner action before merge, and that `infra/server/aws` changes are not released automatically.
  - `orchestrator/test_owner_rules.py` and `test_watchdog_rules.py` must still pass. Do not use their banned phrases, such as "owner decides" or "owner approves".
- Files: `docs/agents/PROCESS.md`, `docs/agents/team/reviewer.md`, `.bb/skills/eb-workflow/SKILL.md`, `AGENTS.md`
- Depends: none
- Criteria: 4, 6
- Tests: No new tests. Run `python -B -m unittest discover -s orchestrator -t .`.

### product-docs
- Goal: Document the automatic release as built, and remove statements that releases are manual. Match the merged code of the other tasks. Do not claim the site is live: production setup has not been done.
  - **`docs/infra/server.md`:**
    - Merges publish images and the server releases them within minutes. The manual `release.py` command is used for the first release only.
    - `bootstrap.sh` also creates the releaser copy and timer.
    - Describe the steps, `release.json` states, emails and retry timing.
    - A broken releaser is fixed by merging a fix. A broken release unit or host needs server repair. Undo a bad change by merging a revert; database changes stay.
    - A new secret blocks releases until the owner issues it. `infra/server/aws` is not released.
    - Add the one-time setup list from the plan, with making both image packages public after the first build.
    - Add pending live checks: a small merge appears in `release.json`; one test email, sent with a documented command that calls `autorelease.send_alert`, arrives; no server key or AWS session remains on the laptop.
  - **`README.md`, `docs/PROJECT.md`, `docs/HANDOFF.md`, `docs/agents/PHONE.md`:** replace "manual until #384" wording, including the README diagram and tables. Keep the phone bridge paused.
  - Include no keys, private paths, personal addresses or account names. `orchestrator/test_owner_rules.py` must still pass.
- Files: `docs/infra/server.md`, `README.md`, `docs/PROJECT.md`, `docs/HANDOFF.md`, `docs/agents/PHONE.md`
- Depends: releaser, server-setup, status-page, images
- Criteria: 4, 5
- Tests: No new tests. Run `python -B -m unittest discover -s orchestrator -t .`.
