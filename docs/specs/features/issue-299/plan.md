UI: none

# Plan for #299: Designer and Design Critic roles

## Approach

The change has three parts. They touch separate files and can be built in parallel.

1. **Process and role documents.** Two new role files (`designer.md`, `design-critic.md`), a `ui-spec.md` template and a design checklist. The planner, reviewer, Dev, QA, `PROCESS.md`, the planning contract and the bb guidance are updated. Together they add the design step between owner approval of the specification and the plan, define `UI: minor`, and record the other roles that exist in the project.
2. **Design in kept code.** A development-only prototype entry point in `app/` finds each feature's prototype module automatically. It renders any screen and state selected by `?feature=&screen=&state=`. A separate build config produces a static prototype bundle for screenshots, and a Python snapshot command renders every screen × state × width into the feature's `design/screens/` folder. The normal `vite build` keeps `index.html` as its only input, so production never contains the prototype.
3. **Role policy.** `.bb/roles.json` gains `designer` and `design_critic`. `orchestrator/bb.py` validates the whole file, including the new author/reviewer pair, but returns only the legacy graph's roles from `routes()`. The legacy graph, its prompts and its `UI: none | UI: required` header stay unchanged.

The Design Critic is kept blind by limiting what it receives, not by trusting it to ignore things:
- `ui-spec.md` has no rationale section, and its revision log records only the owner's feedback and the change made.
- The Designer's reasons go only in its reply to the orchestrator.
- `PROCESS.md` gives a fixed list of what the orchestrator may send the Critic. The Designer's report and thread ID are forbidden.
- Every Critic round is a fresh thread. From round 2 on, the only earlier findings it gets are those of the previous Critic.

The approved design lives only in the Issue worktree. The planner was started in the main checkout for the questions and specification steps, so it cannot see the design there. `PROCESS.md` therefore requires two things:
- The orchestrator commits the approved design to the Issue branch before the plan step.
- Every plan, tasks and revise message to the planner gives the absolute Issue worktree path and the path of `ui-spec.md`, `spec.md` and the screens folder inside it.

The planner reads those files from the worktree. The planner role file says to read planning inputs from the worktree path given in the message, and to stop only when `ui-spec.md` at that path lacks `Status: Approved`.

## Files and why

### Process documents

| File | Change |
|---|---|
| `docs/agents/team/designer.md` (new) | Inputs: the approved `spec.md`, `DESIGN.md`, `design-system/README.md`, `design-system/src` components and tokens, the existing `app/src/screens`, and the design checklist. Outputs: `ui-spec.md` from the template, views, prototype module, mocks and screenshots. Self-check: `npm run typecheck`, `npm run build:prototype` and `npm run snap -- issue-N`, then looking at every PNG and passing the checklist, repeating until clean or listing what is unresolved. The reply to the orchestrator holds the screens, the prototype URLs, the key screenshot paths, the reasons for decisions, open questions and what is unresolved. Revisions go to the same thread, apply exactly what was asked and add one revision log row with feedback and change only. Never: write rationale in `ui-spec.md`, code comments or the log; set `Status: Approved`; fetch data or read the URL inside a view; add raw colors or sizes; edit `design-system/`, `DESIGN.md` or files outside its design file set; commit, push, spawn threads or contact GitHub. |
| `docs/agents/team/design-critic.md` (new) | Read-only and adversarial, not a checklist pass. Round 1 opens every screenshot and drives the live prototype headless. The visual diagnosis comes first: composition, proportions, hierarchy, typography, density and whitespace, competing elements, generic look, and consistency with the strongest existing screens, which it renders itself. Then flow and states, edge cases, copy, responsive behavior at 320, 390 and 1440, accessibility (keyboard, focus, semantics, axe through the design-system `axe-core`), and design-system compliance. Every finding has a concrete fix inside the design system. If the concept itself is wrong, it proposes two or three directions and picks one. Later rounds re-verify each earlier finding live, never from a Designer report, and check shared components for regressions. Owner decisions are challenged only for a strong, concrete reason. Its own screenshots stay outside the repository. If it cannot inspect the screens, the verdict is `BLOCK`. Output: verdict first (`PASS`, `PASS WITH NOTES` or `BLOCK`), one "why it feels wrong" paragraph, the top fixes, then findings by severity (blocker, major, minor), each with screen, state, screenshot path, evidence, harm and fix. Ends with a short "keep as is" list. |
| `docs/agents/design-checklist.md` (new) | The written design checklist, used by the Designer's self-check, by QA, and as a floor for the Critic. Items: screens and states match `ui-spec.md`; only design-system components and tokens; copy matches the ui-spec exactly; every state is present and reachable; 1440 and 390 look right with no horizontal page scroll and the primary action reachable on mobile; one primary action per view; accessibility (axe clean, keyboard path, visible focus, labels, live regions, touch targets ≥ 40 px); and for implemented work, a side-by-side match with the approved screenshots, each difference reported with a `file:line` fix. |
| `docs/specs/ui-spec-template.md` (new) | Sections, in order: a status line (`Status: Draft`, `Status: In review (round N)` or `Status: Approved`, always alone on its line), screens table, per-screen layout regions, exact copy table, state table, interactions, responsive notes, test hooks, components, typed props contract, open questions, revision log and approval block. The screens table has ID, route, layout, purpose and prototype key. Layout regions name the components. The state table has the `?state=` key, what the user sees and the trigger in the real page. Test hooks are roles, labels and `data-testid`. A new component needs a justification of need. The revision log columns are round, date, owner feedback and change made. The approval block records the date and the screenshots folder. A comment tells the Designer that reasons go in its reply, not in this file. There is no rationale section. |
| `docs/agents/team/pm.md` | Specification step: Constraints ends with one line `UI class: none`, `UI class: minor` or `UI class: required`, with the `UI: minor` definition. Plan, tasks and revise steps: read `spec.md`, `ui-spec.md` and the screens from the Issue worktree path given in the message, not from the checkout where the thread started. Plan step: the first line is `UI: none`, `UI: minor` or `UI: required` and must match the approved class. For `UI: required`, stop and produce nothing else when the message gives no worktree path or when `ui-spec.md` at that path lacks `Status: Approved`. Tasks step: `UI: required` cards cite screen IDs and never list Designer-owned files. |
| `docs/agents/team/reviewer.md` | New blockers: a plan header that differs from the approved UI class; `UI: minor` used for a new screen, state, component or layout change; task cards for `UI: required` when `ui-spec.md` is not `Status: Approved`; a card that lists a Designer-owned file. |
| `docs/agents/team/dev.md` | Never change the markup, classes or styles of an approved view. Wire it from a screen container. If real data cannot fit the approved view, stop and report `DESIGN CHANGE NEEDED` with the reason, without editing the view. |
| `docs/agents/team/qa.md` | For `UI: required` and `UI: minor`, run the design checklist. Render the implemented routes in every reachable state at 1440 and 390, using the local Discover server with fake mailer and source, as `app/e2e.py` does. Keep the screenshots outside the repository. Compare them side by side with `design/screens/`. Confirm that `git diff` shows no change to approved view files since the design approval commit. An unapproved visible difference is a `FAIL` with a `file:line` fix. For `UI: minor`, attach screenshots of the affected screens and check them against the checklist. |
| `docs/agents/PROCESS.md` | Roles table adds Designer (`designer`, edits only its design files) and Design Critic (`design_critic`, edits nothing). A new table lists the other roles and why each is not a process role: intake and incident (legacy graph); the gstack CEO, engineering and design plan reviews (manual skills); Design QA (part of QA through the checklist); red-team QA (manual `eb-redteam-qa` skill); and `eb-groom-issue` and `eb-qa-evidence` (legacy QA skills). The lifecycle diagram and steps gain step 3a, "Design (UI: required)": the Designer starts in the Issue worktree after the Issue is created; a fresh Critic with the allowed inputs only; on `BLOCK`, its findings go to the same Designer, then a new Critic; a second `BLOCK` goes to the owner; the owner reviews the live prototype and screenshots; revisions go to the same Designer; after explicit approval the orchestrator writes `Status: Approved` and the approval block and commits the design wave to the Issue branch **before** the plan step. Steps 4, 5 and the revise path: every message to the planner includes the absolute Issue worktree path and the `spec.md`, `ui-spec.md` and screens paths in it. New sections: the Critic input contract (allowed and forbidden lists, and a message template), the revision-log rationale check before each Critic round, `UI: minor` handling, the Dev `DESIGN CHANGE NEEDED` route back to the Designer and owner, and artifact rows for `ui-spec.md` and `design/screens/`. Run `python -B -m orchestrator roles` before starting roles. |
| `docs/specs/README.md` | The three UI classes. `ui-spec.md` follows `ui-spec-template.md`, and the orchestrator records `Status: Approved` after explicit owner approval and commits it before the plan step. Screenshots live in `docs/specs/features/issue-N/design/screens/`. |
| `.bb/AGENTS.md`, `AGENTS.md` | "Only Dev edits files" becomes "Only Dev and the Designer edit files: Dev only its task card's files, the Designer only its design files." |
| `.bb/skills/eb-workflow/SKILL.md` | Adds the design step, committing the design before the plan, giving the worktree paths to the planner, and the `designer` and `design_critic` keys. The description mentions the Designer and Design Critic. |
| `docs/agents/BB.md` | Lists the new keys and the designer/critic separation. |
| `docs/agents/GRAPH.md` | Adds one sentence: the Markdown process has a design step, and the legacy graph still has none. |
| `docs/HANDOFF.md` | The matching row, updated by the orchestrator at delivery. |

### Prototype and snapshots (`app/`)

| File | Change |
|---|---|
| `app/prototype.html` (new) | A development entry that loads `/src/prototypes/main.tsx`. It is not an input of the default build. |
| `app/src/prototypes/main.tsx` (new) | Loads modules with `import.meta.glob(["./issue-*.tsx", "./example.tsx"], { eager: true })`. With no `screen`, it lists features, screens and states as links. It sets `window.__EB_PROTOTYPES__` to `{ [feature]: { [screen]: string[] } }`. Each render is wrapped in an error boundary. On success the root gets `data-prototype-ready`. For an unknown feature, screen or state, or a render that throws, it shows a message with `data-prototype-error`. It applies the design-system styles and the light theme. |
| `app/src/prototypes/types.ts` (new) | The module contract, below. |
| `app/src/prototypes/example.tsx` (new) | A two-screen fixture built from existing `@ds` components, with states `default`, `empty` and `long-text`. It is the documented example for Designers and the snapshot test target. It imports nothing from screens with data access. |
| `app/vite.prototype.config.ts` (new) | Extends `vite.config.ts` with `build.rollupOptions.input = prototype.html` and `outDir: "dist-prototype"`. |
| `app/package.json` | Adds the scripts `"build:prototype": "tsc --noEmit && vite build --config vite.prototype.config.ts"` and `"snap": "python snap.py"`. No new dependencies. |
| `app/snap.py` (new) | Usage: `python snap.py <feature> [--out DIR]`. The default output is `../docs/specs/features/<feature>/design/screens/`; `example` requires `--out`. It serves `dist-prototype/` on a random local port, as `design-system/verify.py` does, and reads `__EB_PROTOTYPES__[feature]`. For each screen × state × width (desktop 1440×900, mobile 390×844) it waits for ready or error and saves a full-page `<screen>--<state>--<desktop or mobile>.png`. It writes into a temporary folder and replaces the output only when every capture succeeds. Exit codes: 2 for a missing `dist-prototype` or unknown feature; 1 if any capture shows the error marker, times out, or the feature has no states; 0 otherwise, with a count printed. It makes no network access beyond 127.0.0.1. |
| `app/test_snap.py` (new) | Tests for the snapshot command (see Verification). |
| `app/test_prototype_build.py` (new) | Tests that the production build has no prototype (see Verification). |
| `app/README.md` | Documents the prototype URL, `build:prototype` and `snap`. |
| `.gitignore` | Adds `app/dist-prototype/`. |

### Role policy

| File | Change |
|---|---|
| `.bb/roles.json` | Adds `designer` (`claude-code` `claude-opus-5-5`, reasoning `medium`; fallback `codex` `gpt-6.2-astra`, `medium`) and `design_critic` (`codex` `gpt-6.3-astra`, `high`; fallback `claude-code` `claude-sonnet-5-5`, `high`). Existing entries stay byte-identical in content. |
| `orchestrator/bb.py` | Adds `MANAGED_ONLY = frozenset({"designer", "design_critic"})` and `policy()`, which loads, checks the digest, requires the keys to equal `set(ROLE_PROMPTS) \| MANAGED_ONLY`, validates every entry and the cross-provider fallback, and checks the pairs `("dev", "qa")`, `("pm", "consistency_review")` and `("designer", "design_critic")`. `routes()` returns `{k: v for k, v in policy().items() if k in ROLE_PROMPTS}`. `POLICY_SHA256` is re-pinned. `live_routes()` and the graph keep calling `routes()`. |
| `orchestrator/__main__.py` | The `roles` command calls `bb.routes()` first and then returns `bb.policy()`. The `bb-check` command calls `bb.routes()` first and then returns `bb.check_catalog(bb.policy())`. Calling `routes()` first keeps the existing diagnostics tests, which patch `bb.routes` to raise, failing with exit code 1 as they expect. The graph preflight (`check_catalog(bb.routes())`) is unchanged. |
| `orchestrator/test_design_roles.py` (new) | Tests for the new policy rules (see Verification). |

## Contracts

```ts
// app/src/prototypes/types.ts
import type { ReactElement } from "react";
export type PrototypeScreen = {
  title: string;                             // matches the ui-spec screen ID and name, e.g. "S1 Paste URL"
  states: Record<string, () => ReactElement>; // keys equal the ui-spec ?state= keys
};
export type PrototypeModule = { screens: Record<string, PrototypeScreen> }; // keyed by screen ID, e.g. "S1"
```

- **Feature key.** The module file name without extension, for example `issue-312.tsx` becomes `issue-312`.
- **URL.** `/prototype.html?feature=<feature>&screen=<id>&state=<state>`, served by `npm run dev` at `http://127.0.0.1:5190`.
- **Designer file set for Issue N.**
  - `app/src/views/<Name>View.tsx`, presentational: typed props in, markup out, no fetch, no `location`, no session.
  - Optional `app/src/views/<name>.css`, using tokens only.
  - `app/src/prototypes/issue-N.tsx` and `app/src/prototypes/issue-N.mocks.ts`.
  - `docs/specs/features/issue-N/ui-spec.md` and `docs/specs/features/issue-N/design/screens/*.png`.
- **Views are kept.** Dev imports the approved views from `app/src/screens/*` containers. Mocks and prototype modules are imported only by `main.tsx`.
- **Policy.**
  - `bb.policy() -> dict`: all eight keys, or `RuntimeError("Unreviewed role policy")` / `RuntimeError("Invalid role settings")` / `RuntimeError("designer and design_critic share a model")`.
  - `bb.routes() -> dict`: the six legacy keys, with the same errors.
- **Planner message for the plan, tasks and revise steps** (in `PROCESS.md`):
  - `Step: <plan | tasks | revise>.`
  - `Worktree: <absolute path>.`
  - `Read <worktree>/docs/specs/features/issue-N/spec.md, ui-spec.md and design/screens/.`
  - The orchestrator sends it only after the design commit exists on the Issue branch.
- **Critic message template** (in `PROCESS.md`):
  - `Read docs/agents/team/design-critic.md and act only as that role.`
  - Issue number, round number.
  - Allowed inputs: paths of `spec.md` and `ui-spec.md`, the screens folder, the prototype URL list, the owner's decisions quoted verbatim, and the previous Critic's findings from round 2 on.
  - Forbidden inputs: the Designer's reply or any excerpt of it, Designer thread IDs, and any paraphrase of reasons.

## Risks and edge cases

- **Rationale leaking through the revision log or comments.** Blocked by the template columns and the Designer's "never" list. In each round, the orchestrator checks the log before starting a Critic. A rationale row is returned to the Designer to remove.
- **The planner missing the design.** The design exists only in the Issue worktree. This is solved by committing the design before the plan step and passing the worktree paths in every later planner message. Without a worktree path, a `UI: required` plan stops instead of guessing.
- **Prototype leaking into production.** The default build input stays `index.html`, and `App` never imports prototypes. `test_prototype_build.py` guards this, and `discover/__main__.py` serves only `dist/`.
- **Dev port conflict.** `strictPort: 5190` means the Designer or owner may already have a dev server running in another checkout. `snap.py` uses the static bundle on a random port, so only live review needs 5190. The role file says to reuse a running server or stop it first.
- **Repository size from PNG files.** Two widths per screen × state. Only the approved set is committed, by the orchestrator at approval. QA and Critic screenshots stay outside the repository.
- **Clash with the pending roles.json change.** Whichever change merges second rebases, keeps both sets of entries, re-pins the digest and re-runs the policy tests. The pairs stay valid: the Critic set {`gpt-6.3-astra`, `claude-sonnet-5-5`} and the Designer set {`claude-opus-5-5`, `gpt-6.2-astra`} do not overlap. If the pending change moves Dev to `gpt-6.2-astra`, Dev and the Designer would share a model. That is allowed, because they are not an author/reviewer pair.
- **Existing tests that touch the policy or the CLI.** No existing test is modified, and each still passes for the reason below.
  - `test_roles` asserts that `routes()` has exactly six keys, which still holds.
  - `test_policy_drift_before_dispatch` and `test_policy_requires_cross_provider_fallback_and_separate_dev_qa` write legacy-only policies and expect `RuntimeError`, which they still get.
  - `test_unhandled_error_uses_fixed_message_and_records_once` and `test_preserves_known_operator_message` in `test_cli_diagnostics.py` patch `bb.routes` to raise and run `roles`. The command still calls `bb.routes()` first, so it still exits 1 with the same message.
  - `test_bb_check_incomplete_context_names_the_log` still fails in the catalog check with the same message.
  - `test_preflight.py` patches `routes` and `check_catalog` for the graph preflight, which is unchanged.
- **A view that cannot take real data.** Dev stops with `DESIGN CHANGE NEEDED`. The orchestrator sends the report to the same Designer and then to the owner, and Dev's task waits.
- **A Critic that cannot run a browser.** It returns `BLOCK` with "cannot inspect", never a verdict from text alone.

## Verification

| Criteria | How |
|---|---|
| 1–8, 15–28, 34–37 | Document review by QA against each criterion: every required section, rule and forbidden-input line is present in the named files. QA also confirms that `PROCESS.md` commits the design before the plan step and passes the worktree paths to the planner. QA greps the template for headings containing "rationale", "reason", "why" or "justification", which must find none, and checks that the revision log header has exactly the four columns. |
| 9, 10 | `orchestrator/test_ui_spec_template.py`: a filled template with `Status: Approved` passes `orchestrator.sdd.design_ready`, and a `Status: Draft` copy fails. |
| 11, 12 | `app/test_snap.py`: the example module renders through the prototype entry for every state. A grep confirms that `example.tsx` and the documented view rule contain no `fetch`, `location` or session import. |
| 13 | `app/test_prototype_build.py`: after `npm run build`, `app/dist` has no `prototype.html` and no asset containing `data-prototype` or `__EB_PROTOTYPES__`. |
| 14 | `app/test_snap.py`. Success: `npm run build:prototype` then `snap.py example --out <tmp>` exits 0 with 12 PNGs (2 screens × 3 states × 2 widths), each non-empty and of the right width. Failure: an unknown feature exits 2 and an empty `--out` stays untouched. A capture of a non-existent state is reported as failed, and the command exits 1 without replacing the existing output. |
| 29–32 | `orchestrator/test_design_roles.py`: `policy()` returns all eight keys with the specified models and reasoning; the designer and critic model sets do not overlap; `routes()` still returns six keys. With the digest re-pinned for each mutated copy: a policy where `design_critic.fallback.model` equals `designer.model` raises an error naming both; missing `designer` or `design_critic` raises "Unreviewed role policy"; dev/qa and pm/consistency_review shared-model copies still raise; an unpinned digest raises. |
| 33 | `ruff check --isolated orchestrator .agents/skills/eb-groom-issue .agents/skills/eb-qa-evidence`, `python -B -m unittest discover -s orchestrator -t .` (including the unchanged `test_cli_diagnostics.py`, `test_bb.py` and `test_preflight.py`), `python -B -m orchestrator proof`, `python -B -m orchestrator roles` (eight roles listed) and `node --test .github/scripts/issue-workflow.test.mjs` all pass. `graph.py` and `backend.py` show no diff. |
| 38 | QA greps the diff for the other project's name and its distinctive identifiers. There must be no match. |

App commands for the change, run from `app/`:

```sh
npm ci
npm run typecheck
npm run build
npm run build:prototype
python -B -m unittest test_snap test_prototype_build
```

Playwright for Python with Chromium or Chrome is required, as for `e2e.py`.

