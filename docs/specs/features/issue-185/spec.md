## Goal
The standing DEV environment for earsburning does not start. The trusted DEV build runs from `main` and takes its Discover source from open PR #168, which is an unrelated docs PR for #167 that supplies only source `9d48d4e`. Run 50203724742 built both images, but neither non-root container could read its own files: the proxy got `Permission denied` on `/etc/nginx/nginx.conf` and the web app got it on `/app/discover/__main__.py`. ECS then rolled the service back to zero tasks. The cause is the `umask 077` set during staging.

A new bug Issue fixes this on its own branch and PR from `main`. The fix sets the staged Discover files and the proxy config to modes the non-root users can read and keeps the temporary root private. After it merges, a standing DEV run on unchanged #168 reaches a healthy running state.

## Acceptance criteria
Pre-merge (on the fix PR):
- [ ] When staging runs under `umask 077`, every subfolder in the staged `discover/` tree has mode 0755.
- [ ] Every staged `discover/` file has mode 0644, and so does the staged `nginx.conf`.
- [ ] The temporary staging root stays private (owner-only access), and nothing outside the items above becomes readable to other users.
- [ ] No staged item becomes group- or world-writable.
- [ ] A new regression test fails on current `main` and passes with the fix. It stages under `umask 077` and checks the modes above.
- [ ] Today's source checks still reject non-blob objects, modes other than 100644/100755, paths outside `discover/` and dot-paths. Existing tests pass without changes.
- [ ] A Linux smoke test builds both images from the staged folder. It starts the web app as `65534:65534` and the proxy as `101`. The web app answers its health check, `nginx -t` passes, the proxy serves the health path, and neither log shows `Permission denied`.
- [ ] Independent QA and the required CI checks pass on the exact fix revision.

Post-merge (live, only after the owner authorizes merging the fix):
- [ ] Before rollout, a fresh check shows #168 still open, still on `9d48d4e` and unchanged, with its required gates still passing.
- [ ] A standing DEV run from `main` with the fix reaches a completed rollout with the expected running count, and the health check passes through the proxy.
- [ ] If that run fails, it rolls back to zero tasks as it does today. Nothing is retried automatically.

## Out of scope
- Changing, rebasing or merging #168, and any work for #167.
- Production, or promoting anything beyond DEV.
- Changes to IAM/OIDC, infrastructure, the ECS service, the nginx config content, the app code or the image users.
- Other hardening or refactoring of the deploy script or workflow.

## Constraints
- 1 new bug Issue → 1 branch from `main` → 1 PR. Only the fix PR is merged, and only with the owner's approval.
- Permission changes are limited to the `discover/` subfolders (0755), the `discover/` files (0644) and `nginx.conf` (0644).
- The private umask stays in place. The OIDC token and other temporary credentials stay readable only by their owner.
- Keep every existing CI/QA gate and the build's CI-source check. Never bypass a failed check.
- Builds stay network-isolated and image provenance settings stay as they are.
- Pre-merge checks and post-merge live verification are reported separately. Do not retry an uncertain DEV run without the owner's approval.
- Credentials, tokens and raw run logs stay out of commits and PR text.
