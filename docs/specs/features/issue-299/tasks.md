### role-files
- **Goal:** Create the two new role files, the design checklist and the ui-spec template, following plan.md's "Process documents" and "Contracts" sections.
  - `docs/agents/team/designer.md`:
    - **Inputs:** approved `spec.md`, `DESIGN.md`, `design-system/README.md` and `design-system/src` components and tokens, existing `app/src/screens`, and `docs/agents/design-checklist.md`.
    - **Outputs:** `ui-spec.md` from `docs/specs/ui-spec-template.md`; presentational views in `app/src/views/<Name>View.tsx` (typed props in, markup out, no fetch, no `location`, no session, design-system components and tokens only, optional token-only `<name>.css`); `app/src/prototypes/issue-N.tsx` exporting `screens: Record<screenId, { title, states: Record<stateKey, () => ReactElement> }>`; mocks in `app/src/prototypes/issue-N.mocks.ts`; screenshots in `docs/specs/features/issue-N/design/screens/`.
    - **Prototype URL:** `http://127.0.0.1:5190/prototype.html?feature=issue-N&screen=<id>&state=<state>`.
    - **Self-check before every report:** `npm run typecheck`, `npm run build:prototype`, `npm run snap -- issue-N`, then look at every PNG and pass the checklist. Repeat until clean, or list what is unresolved.
    - **Reply contents:** screens, URLs, key screenshots, the reasons for decisions, open questions, unresolved items. The reply is the only place for reasons.
    - **Revisions:** in the same thread; apply exactly what was asked; add one revision log row (feedback and change only).
    - **Never:** rationale in `ui-spec.md`, comments or the log; setting `Status: Approved`; data access in views; raw colors or sizes; edits to `design-system/`, `DESIGN.md` or files outside the design set; commit, push, spawn or GitHub. Reuse or stop an existing dev server on port 5190.
  - `docs/agents/team/design-critic.md`:
    - Read-only, adversarial, not a checklist pass. Its own screenshots stay outside the repository.
    - **Round 1:** open every screenshot and drive the live prototype headless. Visual diagnosis comes first: composition, proportions, hierarchy, typography, density and whitespace, competing elements, generic look, and consistency with the strongest existing screens, which it renders itself. Then flow, states and edge cases, copy, responsive behavior at 320, 390 and 1440, accessibility (keyboard, focus, semantics, axe via `design-system/node_modules/axe-core`), and design-system compliance.
    - Every finding has a concrete fix inside the design system. If the concept is wrong, it proposes two or three directions and picks one. Owner decisions are challenged only for a strong, concrete reason.
    - **Later rounds:** re-verify each earlier finding live, never from a Designer report, and check shared components for regressions.
    - If it cannot inspect the screens, the verdict is `BLOCK`.
    - **Output:** verdict first (`PASS`, `PASS WITH NOTES` or `BLOCK`), a "why it feels wrong" paragraph, the top fixes, then findings by severity (blocker, major, minor) with screen, state, screenshot path, evidence, harm and fix, then a "keep as is" list.
  - `docs/agents/design-checklist.md`: the items listed in plan.md, including the side-by-side match with approved screenshots and `file:line` fixes.
  - `docs/specs/ui-spec-template.md`:
    - Sections in plan order. The status line stands alone: `Status: Draft`, `Status: In review (round N)` or `Status: Approved`.
    - The revision log has exactly four columns: round, date, owner feedback, change made.
    - There is no rationale, reason, why or justification heading. A comment says reasons belong only in the Designer's reply.
  - Name no other project.
- **Files:** `docs/agents/team/designer.md`, `docs/agents/team/design-critic.md`, `docs/agents/design-checklist.md`, `docs/specs/ui-spec-template.md`, `orchestrator/test_ui_spec_template.py`
- **Depends:** none
- **Criteria:** 1, 2, 3, 4, 5, 7, 9, 10, 11, 15, 27, 38
- **Tests:**
  - A filled copy of the template in a temp tree with `Status: Approved` passes `orchestrator.sdd.design_ready`, and a `Status: Draft` copy fails.
  - The template has no heading containing rationale, reason, why or justification.
  - The revision log header has exactly the four columns.

### role-policy
- **Goal:** Add the two role keys to `.bb/roles.json`, with existing entries unchanged:
  - `designer`: `claude-code` `claude-opus-5-5`, `medium`; fallback `codex` `gpt-6.2-astra`, `medium`.
  - `design_critic`: `codex` `gpt-6.3-astra`, `high`; fallback `claude-code` `claude-sonnet-5-5`, `high`.

  In `orchestrator/bb.py`:
  - Add `MANAGED_ONLY = frozenset({"designer", "design_critic"})`.
  - Add `policy()`. It loads the file, checks the sha256 of `json.dumps(policy, sort_keys=True)` against the re-pinned `POLICY_SHA256`, and requires the keys to equal `set(ROLE_PROMPTS) | MANAGED_ONLY`, otherwise `RuntimeError("Unreviewed role policy")`. It validates every entry and its cross-provider fallback, otherwise `"Invalid role settings"`. It enforces no shared model on any primary or fallback route for `("dev", "qa")`, `("pm", "consistency_review")` and `("designer", "design_critic")`, with an error naming both roles, for example `"designer and design_critic share a model"`.
  - `routes()` returns only the `ROLE_PROMPTS` keys of `policy()`.

  In `orchestrator/__main__.py`:
  - The `roles` command calls `bb.routes()` first, then returns `bb.policy()`.
  - The `bb-check` command calls `bb.routes()` first, then returns `bb.check_catalog(bb.policy())`.
  - The graph preflight's `check_catalog(bb.routes())` stays unchanged.

  Calling `routes()` first keeps the existing tests that patch `bb.routes` to raise (`test_unhandled_error_uses_fixed_message_and_records_once` and `test_preserves_known_operator_message` in `orchestrator/test_cli_diagnostics.py`) exiting with code 1 and the same message. `test_bb_check_incomplete_context_names_the_log`, `test_bb.py` and `test_preflight.py` must also pass unchanged. Do not change `graph.py`, `backend.py`, the legacy `UI:` header or any existing test.
- **Files:** `.bb/roles.json`, `orchestrator/bb.py`, `orchestrator/__main__.py`, `orchestrator/test_design_roles.py`
- **Depends:** none
- **Criteria:** 29, 30, 31, 32, 33
- **Tests:**
  - `policy()` returns eight keys with the specified models and reasoning, and `routes()` returns the six legacy keys.
  - A copy whose `design_critic` fallback model equals the `designer` model, with the digest re-pinned, raises an error naming both roles.
  - Missing `designer` raises "Unreviewed role policy".
  - Shared-model copies for dev/qa and pm/consistency_review still raise.
  - An unpinned digest raises.
  - The `roles` command lists eight roles, and exits 1 when `bb.policy()` raises while `bb.routes()` succeeds.

### prototype
- **Goal:** Add the development-only prototype entry to `app/`, as described in plan.md:
  - **`app/prototype.html`:** loads `/src/prototypes/main.tsx`. It is not an input of the default build.
  - **`app/src/prototypes/types.ts`:** exports `PrototypeScreen = { title: string; states: Record<string, () => ReactElement> }` and `PrototypeModule = { screens: Record<string, PrototypeScreen> }`.
  - **`app/src/prototypes/main.tsx`:**
    - Loads modules with `import.meta.glob(["./issue-*.tsx", "./example.tsx"], { eager: true })`. The feature key is the file name without extension.
    - Reads `?feature=&screen=&state=`. With no screen, it renders an index of links.
    - Sets `window.__EB_PROTOTYPES__ = { [feature]: { [screen]: string[] } }`.
    - Renders inside an error boundary with the design-system styles and the light theme. On success it marks `data-prototype-ready`. For an unknown feature, screen or state, or a render that throws, it shows a message marked `data-prototype-error`.
  - **`app/src/prototypes/example.tsx`:** two screens (`S1`, `S2`) built only from existing `@ds` components, with states `default`, `empty` and `long-text`. No data access.
  - **`app/vite.prototype.config.ts`:** extends `vite.config.ts` with input `prototype.html` and `outDir: "dist-prototype"`.
  - **`app/package.json`:** adds the scripts `"build:prototype": "tsc --noEmit && vite build --config vite.prototype.config.ts"` and `"snap": "python snap.py"`. No new dependencies.
  - **`.gitignore`:** adds `app/dist-prototype/`.
  - **`app/README.md`:** documents the prototype URL, `build:prototype` and `snap`.

  `App` must not import prototypes, and the default `vite build` input stays `index.html`.
- **Files:** `app/prototype.html`, `app/src/prototypes/main.tsx`, `app/src/prototypes/types.ts`, `app/src/prototypes/example.tsx`, `app/vite.prototype.config.ts`, `app/package.json`, `app/README.md`, `.gitignore`
- **Depends:** none
- **Criteria:** 11, 12
- **Tests:** none here. The `snapshot` task's tests prove this task's behavior.

### snapshot
- **Goal:** Add `app/snap.py`, run as `python snap.py <feature> [--out DIR]`.
  - The default output is `../docs/specs/features/<feature>/design/screens/`. The feature `example` requires `--out`.
  - It serves `app/dist-prototype/` on a random 127.0.0.1 port, as `design-system/verify.py` does, and reads `window.__EB_PROTOTYPES__[feature]`.
  - For every screen × state × width (desktop 1440×900, mobile 390×844), it waits for `data-prototype-ready` or `data-prototype-error` and saves a full-page `<screen>--<state>--<desktop|mobile>.png` into a temporary folder. It replaces the output folder only if every capture succeeds.
  - Exit codes: 2 for a missing `dist-prototype` or unknown feature; 1 for any error marker, timeout or zero states; 0 otherwise, with the count printed.
  - Expose a capture function the tests can call for a single screen and state. No network access beyond 127.0.0.1. Uses Playwright for Python, as `app/e2e.py` does.
- **Files:** `app/snap.py`, `app/test_snap.py`, `app/test_prototype_build.py`
- **Depends:** prototype
- **Criteria:** 12, 13, 14
- **Tests:**
  - After `npm run build:prototype`, `snap.py example --out <tmp>` exits 0 with 12 non-empty PNGs of the right widths.
  - An unknown feature exits 2 and leaves an existing `--out` untouched.
  - Capturing a non-existent state reports failure, and the command exits 1 without replacing the output.
  - After `npm run build`, `app/dist` has no `prototype.html` and no asset containing `data-prototype` or `__EB_PROTOTYPES__`.

### role-updates
- **Goal:** Update the existing role files for the design step, as described in plan.md:
  - **`pm.md`:**
    - The specification's Constraints ends with one line, `UI class: none`, `UI class: minor` or `UI class: required`. `UI: minor` is defined as small edits on existing components without a layout change (copy, a label, an icon swap). It is never used for a new screen, state, component or layout change.
    - In the plan, tasks and revise steps, read `spec.md`, `ui-spec.md` and `design/screens/` from the absolute Issue worktree path given in the orchestrator's message, never from the checkout where the thread started.
    - The plan's first line is `UI: none`, `UI: minor` or `UI: required`, matching the approved class. For `UI: required`, stop and produce no plan or tasks when the message gives no worktree path or when `ui-spec.md` at that path lacks `Status: Approved`.
    - `UI: required` task cards cite screen IDs and never list Designer-owned files: `app/src/views/*`, `app/src/prototypes/issue-N*`, `ui-spec.md`, `design/screens/`.
  - **`reviewer.md`:** blocks on a header that differs from the approved class, on `UI: minor` misuse, on cards for `UI: required` without an Approved `ui-spec.md`, and on a card listing a Designer-owned file.
  - **`dev.md`:** never changes the markup, classes or styles of an approved view, and wires it from a screen container. When real data cannot fit, it stops and reports `DESIGN CHANGE NEEDED` with the reason, without editing the view.
  - **`qa.md`:**
    - For `UI: required` and `UI: minor`, runs `docs/agents/design-checklist.md`.
    - Renders the implemented routes in every reachable state at 1440 and 390 with the local Discover server and fakes, as `app/e2e.py` does. Screenshots stay outside the repository.
    - Compares them side by side with `design/screens/` and confirms that approved view files are unchanged since the design approval commit.
    - An unapproved visible difference is a `FAIL` with a `file:line` fix. For `UI: minor`, it attaches screenshots of the affected screens.
- **Files:** `docs/agents/team/pm.md`, `docs/agents/team/reviewer.md`, `docs/agents/team/dev.md`, `docs/agents/team/qa.md`
- **Depends:** role-files
- **Criteria:** 20, 21, 22, 23, 24, 25, 26, 27, 28
- **Tests:** none. QA checks each criterion against the text.

### process-docs
- **Goal:** Update the process and the bb guidance, as described in plan.md:
  - **`PROCESS.md` roles tables:** add Designer (`designer`, edits only its design files) and Design Critic (`design_critic`, edits nothing). Add a second table of the other roles and why each is not a process role: intake and incident (legacy graph); the gstack CEO, engineering and design plan reviews (manual skills); Design QA (part of QA through the checklist); red-team QA (manual `eb-redteam-qa`); and `eb-groom-issue` and `eb-qa-evidence` (legacy QA skills).
  - **`PROCESS.md` lifecycle:** add the design step for `UI: required`, between Issue creation and the plan, to the diagram and the steps:
    1. The Designer runs in the Issue worktree.
    2. A fresh Critic runs with only the allowed inputs.
    3. On `BLOCK`, its findings go to the same Designer, then a new Critic runs. A second `BLOCK` goes to the owner.
    4. The owner reviews the live prototype and screenshots. Revisions go to the same Designer, one log row each.
    5. Only after the owner's explicit approval does the orchestrator write `Status: Approved` and the approval block and commit the design to the Issue branch, and it does so before sending the plan step.
  - **Planner messages:** for the plan, tasks and revise steps, every message includes the absolute Issue worktree path and the `spec.md`, `ui-spec.md` and `design/screens/` paths inside it, using the planner message template from plan.md.
  - **Other `PROCESS.md` sections:**
    - A Critic input contract. Allowed: paths of `spec.md` and `ui-spec.md`, the screens folder, the prototype URLs, the owner's decisions verbatim, and the previous Critic's findings. Forbidden: the Designer's reply or any excerpt, Designer thread IDs, and any paraphrase of reasons. Include a message template.
    - The orchestrator checks the revision log for rationale before each Critic round.
    - `UI: minor` handling.
    - The `DESIGN CHANGE NEEDED` route back to the Designer and owner.
    - Artifact rows for `ui-spec.md` and `design/screens/`.
    - Run `python -B -m orchestrator roles` before starting roles.
  - **`docs/specs/README.md`:** the three UI classes, the template, the orchestrator recording `Status: Approved` after owner approval and committing it before the plan step, and the screens folder.
  - **`AGENTS.md` and `.bb/AGENTS.md`:** only Dev and the Designer edit files, each limited to its own file set.
  - **eb-workflow skill:** the design step, committing the design before the plan, the worktree paths in planner messages, and the new keys.
  - **`docs/agents/BB.md`:** the new keys and the designer/critic separation.
  - **`docs/agents/GRAPH.md`:** one sentence saying the legacy graph still has no design stage.
  - Name no other project.
- **Files:** `docs/agents/PROCESS.md`, `docs/specs/README.md`, `AGENTS.md`, `.bb/AGENTS.md`, `.bb/skills/eb-workflow/SKILL.md`, `docs/agents/BB.md`, `docs/agents/GRAPH.md`
- **Depends:** role-files
- **Criteria:** 6, 8, 16, 17, 18, 19, 23, 34, 35, 36, 37, 38
- **Tests:** none. QA checks each criterion against the text, confirms the commit-before-plan rule and the worktree-path rule, and greps the whole diff for the other project's name.
