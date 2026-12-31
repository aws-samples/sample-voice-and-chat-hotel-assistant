# Tasks: JS majors, pnpm overrides and a single JS test runner

## Autonomy contract

Work the tasks in order without asking. Tick each task as it finishes. Stop only for a decision that changes the
unit's scope or needs access you lack (you have a Bedrock sandbox and no deploy access). When the code disagrees
with this plan, create `divergences.md` next to this file with each entry as Plan, Found, Done, and carry on.

## How the work is checked

- Locally, after each step: `pnpm install`, `pnpm exec nx run-many -t lint`, `pnpm exec nx run-many -t test` and
  `pnpm exec nx run infra:synth` (CONTRIBUTING.md). Changes under `.github/` also need
  `python3 -m unittest discover -s .github/scripts/tests -v` and actionlint, as `ci-checks.yml` runs them.
- Done-check: on the PR's last commit, `build` and `Branch env: deploy + e2e` pass and both `AI review:` lanes have
  reported (AGENTS.md). Branch env deploys with main's `.github/actions/deploy-env`, so this unit's change to that
  action first runs in the Demo deploy after merge; the PR asks the person who merges to check that run.
- Run the gitleaks branch scan from CONTRIBUTING.md before opening the PR and before every push. Branch:
  `feat/deps-and-models-02-js-majors-and-pnpm-overrides`. Open the PR to `main`, not as a draft; a person merges.

## Step 0: Baseline

- [x] 0.1 On main's tree, record for the PR: the demo bundle size (`pnpm exec nx run @virtual-assistant/demo:bundle`,
  total size of `dist/packages/demo` assets), and the full JSON output of `pnpm audit --prod --json` and
  `pnpm audit --json`, saved outside the repository so Step 4.3 can compare advisory IDs.
  _Requirements: NFR-2, NFR-3_

## Step 1: Jest removal, Nx 24, pnpm 12, engines and workflows

- [x] 1.1 Remove `jest`, `ts-jest` and `@types/jest` from the root `package.json`, and the `jest.config.[jt]s` and
  `jest.preset.js` entries from `nx.json`. _Requirements: 2.1, 2.2_
- [x] 1.2 Remove `lint-staged` with its `package.json` block, and `rimraf`. In `pnpm-workspace.yaml` list only
  `packages/demo`. Point the root scripts that target `frontend` (`dev`, `build`, `test`, `preview`) at
  `@virtual-assistant/demo`, and remove `test:load`. _Requirements: 5.1, 5.2, 5.3_
- [x] 1.3 Move `nx` and every `@nx/*` package to the same 24.x version. _Requirements: 1.2_
- [x] 1.4 Set `packageManager` to the newest `pnpm@12.x.y`, remove the `pnpm` devDependency and `engines.pnpm`, set
  `engines.node` to `>=22`, and set `@types/node` to `^22`. _Requirements: 3.1, 4.1, 4.2_
- [x] 1.5 Move the 10 overrides unchanged from `package.json`'s `pnpm` field to `overrides:` in
  `pnpm-workspace.yaml` and delete the `pnpm` field, so pnpm 12 applies them until Step 4 prunes them. Regenerate
  `pnpm-lock.yaml` with pnpm 12. _Requirements: 6.1, 3.2_
- [ ] 1.6 In `pr-build.yml`, `weekly-deps.yml`, `.github/actions/synth/action.yml` and
  `.github/actions/deploy-env/action.yml`, remove `version:` from each `pnpm/action-setup` step so it reads
  `packageManager`. Replace the comment at `weekly-deps.yml:73-74` with one saying the version comes from
  `packageManager` and the overrides live in `pnpm-workspace.yaml`. _Requirements: 3.2, 3.3, 3.5_
- [ ] 1.7 Find where pnpm 12 reads global settings (measure with `pnpm config get minimumReleaseAge` against a
  generated file). If it is no longer the ini file `$XDG_CONFIG_HOME/pnpm/rc`, change `deps-cooldown.py pnpm-config`
  and the `weekly-deps.yml` step to write the format and path pnpm 12 reads, update the docstring, and update
  `.github/scripts/tests/test_deps_cooldown.py`. Confirm that `pnpm update -r --no-save --lockfile-only
  --ignore-scripts` with that file keeps a locked version that is younger than the cooldown. _Requirements: 3.4_
- [ ] 1.8 Checkpoint: `pnpm install --frozen-lockfile`, lint, test, `infra:synth`, the `.github/scripts` unit tests
  and actionlint pass; `pnpm --version` matches `packageManager`; no `jest` package in any `package.json`.

## Step 2: React 19, Vite 8, Vitest 5, jsdom and Testing Library

- [x] 2.1 Move `react`, `react-dom`, `@types/react` and `@types/react-dom` to 19. Fix the demo code and tests that
  fail to type-check or run. _Requirements: 1.1, 7.1_
- [x] 2.2 Move `vite` to 8, `@vitejs/plugin-react` to 6 and `vite-tsconfig-paths` to 6; update
  `packages/demo/vite.config.ts` for any changed options. _Requirements: 1.1_
- [x] 2.3 Move `vitest` to 5, `jsdom` to 31 and `@testing-library/jest-dom` to 8 (root and
  `packages/demo/package.json`), plus `@testing-library/react` and `@testing-library/user-event` to their newest
  versions. Update `src/test-setup.ts` and `tsconfig*.json` `types` if the matcher or globals imports changed.
  _Requirements: 1.1, 2.3_
- [x] 2.4 Checkpoint: lint, test (all 16 demo test files pass under Vitest, including `ChatInput.test.tsx` and
  `Chatbot.test.tsx` for the model picker and chat) and the demo `compile` and `bundle` targets pass.
  _Requirements: 1.5, 7.1_

## Step 3: TypeScript, ESLint 10 and the remaining bumps

- [x] 3.1 Move `typescript` to the newest version inside both Nx 24's and typescript-eslint's peer range (6.0.x
  when measured). Re-read both ranges first; if TypeScript 7 is now accepted by both, take it. Record the blocking
  ranges for the PR. _Requirements: 1.3, 1.6_
- [x] 3.2 Move `eslint` and `@eslint/js` to 10, `eslint-plugin-react-hooks` to 7, `eslint-plugin-react-refresh` to
  0.5 and `typescript-eslint` to its newest 8.x. Fix `eslint.config.js` and the code for any new rule errors.
  _Requirements: 1.1_
- [x] 3.3 Move `aws-cdk` to the newest 2.x (2.1153.0 or newer) and the other direct dependencies to their newest
  versions in range or within their current major (`@cloudscape-design/*`, `@tanstack/*`, `axios`, `prettier`,
  `prettier-plugin-tailwindcss`, `react-oidc-context`, `lefthook`, remark/rehype). _Requirements: 1.4_
- [x] 3.4 Checkpoint: lint, test, demo `compile` and `bundle`, and `infra:synth` pass.

## Step 4: Prune the overrides

- [x] 4.1 For each of the 10 overrides in turn: remove it, run `pnpm install --lockfile-only`, and list the
  resolved versions of that package in `pnpm-lock.yaml`. If none falls inside the override's vulnerable range,
  leave it removed; otherwise restore it and note which package pulls the old version (`pnpm why`). Record each
  result for the PR. _Requirements: 6.2, 6.3, 6.4_
- [x] 4.2 If no override survives, remove the `overrides:` key from `pnpm-workspace.yaml`. _Requirements: 6.3_
- [x] 4.3 Checkpoint: `pnpm install --frozen-lockfile`, lint, test, `infra:synth`; `pnpm audit --prod` and
  `pnpm audit` show no high or critical advisory ID missing from the Step 0 outputs; none of the 10 override
  ranges matches a version in the final `pnpm-lock.yaml`, kept overrides aside; bundle size is within 10% of the
  baseline. _Requirements: NFR-2, NFR-3_

## After the tasks: the pull request

These are not tasks, because they happen after the last commit a box could be ticked in.

- The PR body gives the version table (before and after), the TypeScript 7 blocker if one remains, the override
  table (removed with lockfile evidence, kept with the package that pulls the old version), the `pnpm audit --prod`
  and `pnpm audit` outputs for main and for the branch (in collapsed sections, with the high and critical advisory
  IDs listed above them), the bundle sizes, and a note asking the person who merges to check the next Demo deploy
  run for the `deploy-env` pnpm change.
  _Requirements: 1.3, 6.4, NFR-2, NFR-3, NFR-4_
- The work is done when `build` and `Branch env: deploy + e2e` pass on the latest commit and both `AI review:`
  lanes have reported. Fix each real finding with a new commit, or reply on the PR with the reason it does not
  hold. _Requirements: 7.2, NFR-1_

## Findings

See [`divergences.md`](divergences.md) for the premises that proved wrong. No override survived Step 4.
