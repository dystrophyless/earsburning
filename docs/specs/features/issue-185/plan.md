UI: none

## Approach
- In `infra/standing/deploy.py` `build()`, set permissions explicitly as each item is staged, so they no longer depend on the umask:
  - Each staged file: `os.chmod(file, 0o644)` right after `write_bytes`.
  - Each folder from `root/"discover"` down to the file's parent: `os.chmod(dir, 0o755)`. This includes `discover/` itself, because it is the top of the tree that gets copied into the image.
  - Staged `nginx.conf`: `os.chmod(root/"nginx.conf", 0o644)` after `write_text`.
  - The `TemporaryDirectory` root stays at its default 0700 and is never chmod-ed. Docker's `COPY discover/` and `COPY nginx.conf` copy contents with their own modes, so a private root does not block the build.
- No changes to the workflow, `umask 077`, the OIDC token file, Dockerfile/Proxyfile, image users, the source checks, `--network=none` or `--provenance=false`.
- The file 0644 is fixed even when the git mode is `100755`. This matches the spec and removes no runtime need, because the app runs as `python -m discover`.
- No ADR. This is a local bug fix with no architecture decision.

## Interfaces
- `deploy.build(sha: str, repo: str) -> None` keeps the same signature and errors (`ValueError("Invalid source entry")`, `CalledProcessError` from `run`).
- New `infra/standing/smoke.py` is a CLI for Linux with Docker only: `python -B -m infra.standing.smoke <40-hex-sha>`.
  Follow tasks.md for unique resource names, local Git only, nginx entrypoint and cleanup. Before dispatch confirm no pending queue entries, no competing release and zero desired and running tasks.

## Tests
- New `infra/standing/test_staging.py` (unittest, runs on any OS with git; mode checks are skipped on Windows):
  - Set `os.umask(0o077)` and restore it afterwards.
  - Call `d.build(<HEAD sha of a commit with discover/>, "x")`, with `d.run` patched so `git` calls go through and `docker` calls only record what the staged context looks like at that moment.
  - Assert:
    - every folder under `discover/` is 0755
    - every file under `discover/` and `nginx.conf` is 0644
    - the root is 0700
    - the root contains only `discover` and `nginx.conf`
    - nothing is group- or world-writable
  - This test fails on current `main`, where the files are 0600 and the folders 0700.
- Existing `infra/standing/test_deploy.py` stays unchanged and must pass. New test_staging.py covers source rejection.
- CI does not run `infra/standing` tests today (`agent-checks.yml`), and the spec forbids changing gates. QA therefore runs `python -B -m unittest infra.standing.test_staging infra.standing.test_deploy` explicitly, plus the smoke test on Linux.

## Verification per criterion
| Spec criterion | Evidence |
|---|---|
| Pre-merge 1–4 (modes, private root, nothing writable) | `test_staging.py` |
| Pre-merge 5 (fails on main, passes with fix) | QA runs `test_staging.py` on `main` (FAIL) and on the fix SHA (PASS) |
| Pre-merge 6 (source checks unchanged) | negative tests in `test_staging.py` pass, and `git diff` shows no change to the check block |
| Pre-merge 7 (Linux smoke) | `umask 077; python -B -m infra.standing.smoke <full sha of 9d48d4e>` on Linux shows PASS |
| Pre-merge 8 (QA and CI) | independent QA on the exact fix SHA, and required CI green |
| Post-merge 1 (#168 recheck) | orchestrator checks #168 is open, head is `9d48d4e…`, the diff is unchanged and its gates are green |
| Post-merge 2–3 (live rollout) | after owner-approved merge, one standing DEV run with completed rollout, expected `runningCount` and HTTPS `/healthz` 200, or a recorded rollback to zero. No retry. |

## Risks
- Docker `COPY` and folder modes: the folders inside the tree keep their source modes, so 0755 is required. The root's mode is not copied.
- The smoke test needs Linux with Docker and the pinned base images, which it pulls before the network-isolated build. On Windows it is skipped and does not count as a PASS.
- The handoff row only records state. It must not claim that #164 passes.
