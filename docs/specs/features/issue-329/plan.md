UI: none

## Approach

Two tiny repository edits fix the blocker. A new test class pins the existing rule in place. `infra/standing/deploy.py` stays exactly as it is.

1. Move the nested ignore rule into the repository's root `.gitignore` and delete `app/tools/openapi-gen/.gitignore`. After that, current `main` has no path under the staged folders with a part starting with a dot, so `build()` accepts it unchanged.
2. Add one new test class to `infra/standing/test_deploy.py`. Criterion 2 names that exact module, so the tests must be reachable through `python -B -m unittest infra.standing.test_deploy`. The new class is appended at the end of the file, and the existing classes and tests stay unchanged. The class drives the real `build()` with its command calls stubbed. It proves:
   - dotfiles, including nested `.gitignore`, are still rejected;
   - ordinary paths are staged;
   - the real `HEAD` listing passes.
3. Update the `docs/HANDOFF.md` row. The DEV build no longer rejects `main`. The live release (criterion 3) waits on the owner's separate approval after the merge.

The plan needs no change to the build rule, the release workflow, Terraform or AWS.

## Files to change and why

| File | Change | Why |
| --- | --- | --- |
| `.gitignore` | Add `app/tools/openapi-gen/node_modules/` next to the existing `app/node_modules/` line. | It keeps the generator's installed packages out of Git once the nested ignore file is gone (criterion 5). |
| `app/tools/openapi-gen/.gitignore` | Delete it (`git rm`). | It is the only path in current `main` that the build rejects (dry run at `9d8af84`: 1 of 302 entries). Deleting it covers criteria 1 and 4. |
| `infra/standing/test_deploy.py` | Append a new `class BuildSources(unittest.TestCase)` at the end of the file. Don't change existing lines. | Criteria 2 and 6–10. |
| `docs/HANDOFF.md` | Edit the V1 app row's #314 sentence. | AGENTS.md requires a handoff update when project state changes. |

`infra/standing/deploy.py` isn't edited. Criterion 6 requires the rule to stay exactly as strict.

## Shared interfaces and test design

These are the existing interfaces under test. None of them change.

- `deploy.build(sha: str, repo: str) -> None`.
- It calls `deploy.run("git", "ls-tree", "-rz", sha, "--", *deploy.SOURCES)` and parses entries separated by NUL characters. Each entry looks like `"<mode> blob <obj>\t<path>"`.
- For each entry it raises `ValueError("Invalid source entry")` when:
  - the mode isn't `100644` or `100755`;
  - the type isn't `blob`;
  - the path doesn't match `(?:discover|app|design-system)/[\w./-]+`;
  - or any path part starts with `.`.
- The check happens before that entry's file is written. For accepted entries it calls `subprocess.check_output(["git", "cat-file", "blob", obj])`, writes the file under a temporary root and then calls `deploy.run("docker", "build", ...)` twice (web, proxy).
- `deploy.SOURCES == ("discover/", "app/", "design-system/")`.

The new class `BuildSources` lives in `infra/standing/test_deploy.py`, after the last existing class.

- **Helper `listing(*paths, mode="100644")`** returns the NUL-joined string that `git ls-tree -rz` would print, with a fixed fake object id.
- **Stub for `deploy.run`.** It uses `patch.object(d, "run", side_effect=fake)`. `fake(*args, data=None)` returns the prepared listing when `args[0] == "git"`. When `args[0] == "docker"`, it records the call and the staged files: the last argument is the temp directory, and the stub collects every file path under it relative to that directory.
- **Stub for blob reads.** It uses `patch.object(d.subprocess, "check_output", return_value=b"x")`.
- **Tests:**
  - `test_nested_gitignore_is_rejected_before_staging` (criteria 6, 7). The listing is `app/package.json` followed by `app/tools/openapi-gen/.gitignore`. The test asserts `ValueError` with message `"Invalid source entry"` and no docker call. Blob reads may cover only the earlier ordinary file and never `.gitignore`: assert `check_output` was called at most once.
  - A second case puts `.gitignore` first. It asserts that `check_output` and docker are never called, which proves rejection happens "before writing any file".
  - `test_other_dotfiles_are_rejected` (criteria 6, 8). It uses `subTest` for each of `app/.env`, `discover/.hidden/x.py`, `design-system/.npmrc` and `app/.gitignore`. Each raises `"Invalid source entry"`, with no docker call.
  - `test_ordinary_sources_are_staged` (criterion 9). The listing contains `discover/app.py`, `app/src/main.ts` and `design-system/tokens.css`, the last one with mode `100755`. The test asserts docker was called twice, the first command contains `-f` and ends with the temp root, and all three paths existed under the temp root at the first docker call.
  - `test_head_listing_passes_source_check` (criteria 1, 4, 10). This is the dry run without AWS. The fake passes `git` calls to the real `subprocess.check_output` on `HEAD` in the current checkout, which runs locally with no network. It records docker calls without running them. Blob reads stay real, so files are staged for real into the temp directory. The test calls `d.build("HEAD", "repo")` and asserts no `ValueError` and two docker calls. It also asserts, as a direct check, that no path in the `HEAD` listing has a part starting with `.`.

These tests use no network, Docker, AWS or `gh`. Every test runs `build()` against a temporary directory created by `build()` itself.

Error behavior is unchanged: one rejected entry aborts the whole build with `ValueError("Invalid source entry")`, and no image is built.

## Risks and edge cases

- **The release can't load a fix from the PR branch.** `deploy.py` runs "from the trusted default branch only", so nothing about the release path changes before the merge. That's why criterion 3 is evidence collected after the merge.
- **CI doesn't run `infra.standing` tests.** `agent-checks.yml` doesn't run them, so QA must run `python -B -m unittest infra.standing.test_deploy` locally. Adding them to CI is out of scope (workflow change). Mention it in the PR as remaining work.
- **Generator packages could show up as untracked files.** If the new root rule is wrong, `npm run gen:api` creates `app/tools/openapi-gen/node_modules/`, and it appears in `git status`. Criterion 5 checks this. Prefix the rule with `/` (`/app/tools/openapi-gen/node_modules/`) only if consistent with neighboring lines. The neighbors don't use `/`, so match them.
- **The `HEAD` test depends on the checkout.** It reads the checkout's own `HEAD`. On a shallow clone `git ls-tree HEAD` still works. On a tree that isn't a Git checkout it fails loudly, which is acceptable for an infra test run from the repository root.
- **The `HEAD` test reads every blob.** It covers about 300 small files, so it runs in about a second locally.
- **Windows file permissions.** `build()` calls `os.chmod`. That's harmless on Windows, and tests may run there.
- **Another dotfile in the future.** Someone could add a nested `.gitignore` under `app/`, `discover/` or `design-system/` later. The `HEAD` test then fails locally, and the build still rejects it, as the spec intends.
- **No pre-merge evidence of a real image build.** That's covered by criterion 3 after the merge.

## Verification per criterion

1. Before the merge: `test_head_listing_passes_source_check` reaches both docker build calls on the branch `HEAD`. After the merge: confirmed by the release in criterion 3.
2. `python -B -m unittest infra.standing.test_deploy` passes and includes `BuildSources`.
3. After the merge, the owner separately approves one standard DEV release of `main`. The Platform, SRE & Load Lead runs it from the trusted runner. Then `curl -sI https://dev.earsburning.app/healthz` shows `X-Preview-SHA` equal to the merge commit, and the result is recorded on #329.
4. `git ls-files app/tools/openapi-gen/.gitignore` prints nothing. `git ls-files discover app design-system | grep -E '(^|/)\.'` prints nothing.
5. In `app/`, run `npm run gen:api`. Then `git status --porcelain app/tools/openapi-gen` shows nothing new, and `git check-ignore app/tools/openapi-gen/node_modules/x` matches the root rule.
6. `git diff main -- infra/standing/deploy.py` is empty. The reject tests pass.
7. `test_nested_gitignore_is_rejected_before_staging` passes.
8. `test_other_dotfiles_are_rejected` passes.
9. `test_ordinary_sources_are_staged` passes.
10. `test_head_listing_passes_source_check` passes. The PR description records the dry-run result (current: 0 rejected entries after the fix).
11. `python -B -m unittest discover -s infra/standing -t .` passes, and so does `ruff check --isolated infra/standing/test_deploy.py`.

No ADR needed: this reuses the existing strict source rule and only moves an ignore entry, so there's no new architectural decision.
