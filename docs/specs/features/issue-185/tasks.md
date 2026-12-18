### fix-staging-permissions
- Goal: Fix DEV staging for #185 without making permissions depend on the umask.
  - In `deploy.build(sha, repo)`, keep the signature and errors and change only modes:
    - after each staged file is written, `os.chmod(file, 0o644)`
    - `os.chmod(d, 0o755)` for each folder from `root/"discover"` down to the file's parent
    - after the staged `nginx.conf` is written, `os.chmod(..., 0o644)`
    - never chmod the `TemporaryDirectory` root, which stays at 0700
  - Do not change the source checks, the docker build arguments, the workflow, `umask 077`, the OIDC handling, Dockerfile, Proxyfile, `nginx.conf` or `test_deploy.py`.
  - Add `infra/standing/smoke.py`, a Linux-only CLI: `python -B -m infra.standing.smoke <40-hex-sha>`.
    1. It rejects a SHA that is not 40-hex, or not present locally (`git cat-file -e <sha>^{commit}`), with a clear error. It uses local git only and never fetches, and never contacts GitHub or AWS.
    2. It makes one unique suffix per run (`uuid4().hex[:12]`). The image repo is `eb-smoke-<suffix>`, which gives tags `:web` and `:proxy`. The containers are `eb-smoke-<suffix>-web` and `eb-smoke-<suffix>-proxy`.
    3. It calls `deploy.build(sha, image_repo)`.
    4. It checks that the image users are `65534:65534` and `101` with `docker image inspect`.
    5. It starts the web container, then runs `docker run --rm --network container:<web> --entrypoint nginx <proxy image> -t`, then starts the proxy with `--network container:<web>`.
    6. It polls `127.0.0.1:8767/` and `127.0.0.1:8080/healthz` from inside the shared namespace with a bounded timeout and requires HTTP 200 on both.
    7. It fails if either container's logs (stdout and stderr) contain `Permission denied`.
    8. In `finally`, it removes only the containers and images it created, by their exact names.
    - Exit 0 means PASS. Any other result exits non-zero with a short reason.
  - Update the DEV row in `docs/HANDOFF.md`: #185 fixes non-root staging permissions after the failed standing DEV run, and live verification is pending the owner-approved merge and a rerun on unchanged #168 (`9d48d4e`). Do not claim that #164 passes.
- Files: `infra/standing/deploy.py`, `infra/standing/test_staging.py`, `infra/standing/smoke.py`, `docs/HANDOFF.md`
- Depends: none
- Criteria: pre-merge 1–7
- Tests (new `infra/standing/test_staging.py`, run with `python -B -m unittest infra.standing.test_staging infra.standing.test_deploy`):
  - Staging regression, skipped on Windows. Set `umask 077` and restore it afterwards. Build from a local commit that contains `discover/`, with `d.run` patched so docker calls only record the staged tree. Then assert:
    - every `discover/` folder is 0755
    - every `discover/` file and `nginx.conf` is 0644
    - the root is 0700 and contains only `discover` and `nginx.conf`
    - nothing is group- or world-writable
    - the test fails on `main`
  - Negative source checks. Patch `git ls-tree` output and assert that `ValueError("Invalid source entry")` is raised, with no docker call, for:
    - a non-blob entry
    - mode `120000`
    - a path outside `discover/`
    - a dot-path segment
  - Smoke-CLI input checks. A bad SHA and a missing local commit both exit non-zero before any docker call.
  - Linux smoke, run manually by QA: `umask 077; python -B -m infra.standing.smoke <local full sha of 9d48d4e>`.
