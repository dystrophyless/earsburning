### move-generator-ignore
- **Goal:** Remove the only path in current `main` that the standing DEV build rejects, without touching the build rule.
  - Delete the tracked file `app/tools/openapi-gen/.gitignore`. Its only rule is `node_modules/`.
  - In the root `.gitignore`, add the line `app/tools/openapi-gen/node_modules/` right after the existing `app/node_modules/` line. Match the neighbors' style, with no leading `/`.
  - Update the V1 app row in `docs/HANDOFF.md`. Replace the sentence "The DEV build rejects current main because of the tracked `app/tools/openapi-gen/.gitignore` ([#329](...))." with a statement that #329 moved that ignore rule to the root `.gitignore`. Say the DEV build's source check accepts `main` again, and the build rule is unchanged and still rejects every dotfile. Then say that one standard DEV release of `main` waits on the owner's separate approval after the merge, with its `/healthz` `X-Preview-SHA` evidence recorded on #329. Change nothing else in the row.
  - Don't edit `infra/standing/deploy.py`.
- **Files:**
  - `.gitignore`
  - `app/tools/openapi-gen/.gitignore` (delete)
  - `docs/HANDOFF.md`
- **Depends:** none
- **Criteria:** 1, 4, 5
- **Tests:** No new test files. Verify by hand:
  - `git ls-files discover app design-system | grep -E '(^|/)\.'` prints nothing.
  - After `npm run gen:api` in `app/`, `git status --porcelain app/tools/openapi-gen` shows nothing new.
  - `git check-ignore app/tools/openapi-gen/node_modules/x` matches the root rule.

### build-source-tests
- **Goal:** Pin the existing, unchanged source check in `infra/standing/deploy.py` `build(sha, repo)` with tests that need no network, Docker, AWS or `gh`.
  - **How `build()` works:**
    - It calls `d.run("git", "ls-tree", "-rz", sha, "--", *d.SOURCES)` and splits the output on NUL characters. Each entry is `"<mode> blob <obj>\t<path>"`.
    - It raises `ValueError("Invalid source entry")` when:
      - the mode isn't `100644` or `100755`;
      - the type isn't `blob`;
      - the path doesn't match `(?:discover|app|design-system)/[\w./-]+`;
      - or any path part starts with `.`.
    - The check runs before that entry's blob is read with `subprocess.check_output(["git", "cat-file", "blob", obj])` and written under a temporary root.
    - After all entries it calls `d.run("docker", "build", ..., tmp)` twice (web, then proxy). The last argument is the temp root.
  - **Where the tests go:**
    - Write a new `class BuildSources(unittest.TestCase)` in a new file `infra/standing/test_build_sources.py`, using `from infra.standing import deploy as d`.
    - Criterion 2 requires these tests to run under `python -B -m unittest infra.standing.test_deploy`. So append exactly one line at the end of `infra/standing/test_deploy.py`: `from infra.standing.test_build_sources import BuildSources  # noqa: E402,F401`. Don't change any existing line or test in that file.
  - **Helpers and stubs:**
    - `listing(*paths, mode="100644")` builds the NUL-joined ls-tree output with a fixed fake object id.
    - Stub `d.run` with `patch.object(d, "run", side_effect=fake)`. The fake returns the listing for `git` and records `docker` calls. At each docker call it also captures the set of file paths under the last argument, relative to it.
    - Stub blob reads with `patch.object(d.subprocess, "check_output", return_value=b"x")`.
  - **Tests:**
    - **Nested `.gitignore` is rejected (criteria 6, 7).** With `app/tools/openapi-gen/.gitignore` alone or first in the listing, `build("1"*40, "repo")` raises `ValueError` with message `"Invalid source entry"`. `check_output` is never called and there are no docker calls.
    - **Nested `.gitignore` after an ordinary file (criteria 6, 7).** With `app/package.json` followed by the `.gitignore`, the same error is raised, `check_output` is called at most once and there are no docker calls.
    - **Other dotfiles are rejected (criteria 6, 8).** Use `subTest` for each of `app/.env`, `discover/.hidden/x.py`, `design-system/.npmrc` and `app/.gitignore`. Each raises `"Invalid source entry"`, with no docker call.
    - **Ordinary sources are staged (criterion 9).** The listing is `discover/app.py`, `app/src/main.ts` and `design-system/tokens.css`, the last with mode `100755`. Assert exactly two docker calls and that all three paths existed under the temp root at the first docker call.
    - **Dry run on `HEAD` (criteria 1, 10).**
      - The fake runs `git` commands for real, with `subprocess.check_output(args)` in the repository checkout, and only records docker.
      - Blob reads stay real.
      - `d.build("HEAD", "repo")` raises nothing and makes two docker calls.
      - As a direct check, the real `HEAD` listing has no path part starting with `.`.
      - This test passes only once the `move-generator-ignore` change is in `HEAD`.
- **Files:**
  - `infra/standing/test_build_sources.py` (new)
  - `infra/standing/test_deploy.py` (append the single import line only)
- **Depends:** move-generator-ignore
- **Criteria:** 1, 2, 6, 7, 8, 9, 10, 11
- **Tests:**
  - nested `.gitignore` rejected before any blob read or docker call
  - nested `.gitignore` after an ordinary file rejected before docker
  - other dotfiles rejected
  - ordinary paths staged and both images built (stubbed)
  - real `HEAD` listing passes the source check

Verify:
- `python -B -m unittest infra.standing.test_deploy` and `python -B -m unittest discover -s infra/standing -t .` pass.
- `ruff check --isolated infra/standing/test_build_sources.py infra/standing/test_deploy.py` is clean.
- `git diff main -- infra/standing/deploy.py` is empty.

These cards differ from the saved plan in one way: the new tests live in a new file, `infra/standing/test_build_sources.py`, instead of being appended to `test_deploy.py` as a class. The task-card rules require new tests in new files. `test_deploy.py` gets only one appended import line, so the tests still run under the module that criterion 2 names, and no existing test changes.
