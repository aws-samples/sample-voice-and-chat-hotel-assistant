# Requirements: JS majors, pnpm overrides and a single JS test runner

Unit file: [`aidlc/sprints/deps-and-models/units/02-js-majors-and-pnpm-overrides.md`](../../../aidlc/sprints/deps-and-models/units/02-js-majors-and-pnpm-overrides.md).
The sprint has no `contracts.md`. Decisions: [`elaboration-log.md`](../../../aidlc/sprints/deps-and-models/elaboration-log.md).

## Goal

Move the JS toolchain and the demo app to current majors, make Vitest the only JS test runner, drop each pnpm
override the lockfile no longer needs, and move the pnpm version to one place (`packageManager`) that CI reads.

## Measurements (main at 38bdca0, 2026-12-31)

Peer ranges, read with `npm view <pkg> peerDependencies`:

| Package (latest) | Peer range that matters |
|---|---|
| `nx` 24.2.1, `@nx/vite` 24.2.1 | `typescript: ^5.9.0 \|\| ^6.0.0` |
| `typescript-eslint` 8.79.0 | `typescript: >=4.8.4 <6.1.0`, `eslint: ^8.57 \|\| ^9 \|\| ^10` |
| `@nx/eslint` 24.2.1 | `eslint: ^9 \|\| ^10` (`@nx/jest` optional) |
| `@vitejs/plugin-react` 6.4.0 | `vite: ^8.0.0` |
| `vitest` 5.1.2 | `vite: ^6.4 \|\| ^7 \|\| ^8`, `@types/node: ^22 \|\| >=24` |
| `@testing-library/jest-dom` 8.0.0 | `vitest: >=5 <6` |
| `@testing-library/react` 16.3.3 | `react`, `@types/react`: `^18 \|\| ^19` |
| `@cloudscape-design/components` 3.0.1443, `react-oidc-context` 3.3.1, `@tanstack/react-router` 1.172.1 | accept React 19 |
| `eslint-plugin-react-hooks` 7.1.1, `eslint-plugin-react-refresh` 0.5.8 | accept ESLint 10 |
| `aws-cdk` 2.1153.0 | `engines.node: >= 22.0.0` |
| `pnpm` 12.31.0 | `engines.node: >=18` |

TypeScript 7.1.2 is outside the range of both Nx 24 and typescript-eslint 8, so the newest usable TypeScript is
6.0.3. This is the blocker the unit's risk names.

Overrides: main's manifests resolved fresh with the `pnpm.overrides` field removed (pnpm 11.29, which ignores the
field) put these versions inside an override's vulnerable range:

| Override range | Resolved | Pulled by |
|---|---|---|
| `minimatch@<5.1.8` | 3.1.5 | `eslint` 9, `@eslint/config-array`, `@eslint/eslintrc`, `glob` 7, `test-exclude` 6 |
| `minimatch@>=9.0.0 <9.0.7` | 9.0.3 | `nx` 21, `@nx/devkit` 21 |
| `picomatch@>=4.0.0 <4.0.4` | 4.0.2 | `@nx/js`, `@nx/vite`, `@nx/workspace` 21 |

The other seven ranges (ajv, handlebars, both brace-expansion, `picomatch@<2.3.2`, both yaml) resolved outside the
vulnerable range. The three that hit come from ESLint 9, Nx 21 and Jest's dependencies, which this unit replaces, so
the check is repeated after the upgrades (Requirement 6).

Unused tooling: no Jest test or config exists (elaboration log, Question 4); `nx.json` still names
`jest.config.[jt]s` and `jest.preset.js`. lefthook runs only gitleaks, so the `lint-staged` block is never run; no
script uses `rimraf`. `pnpm-workspace.yaml` lists `packages/frontend` and `packages/load-test`, and the root scripts
`dev`, `build`, `test`, `preview` and `test:load` target projects named `frontend` and `load-test`; none of these
exist. Every `pnpm/action-setup` step (`pr-build.yml`, `weekly-deps.yml`, `.github/actions/synth`,
`.github/actions/deploy-env`) passes `version: '10'`.

## Requirements

### 1. Current majors build, lint, type-check and test the demo

**User story:** As a maintainer, I want the demo on current JS majors, so that it keeps receiving fixes.

- THE SYSTEM SHALL depend on React and React DOM 19 with `@types/react` and `@types/react-dom` 19, Vite 8,
  `@vitejs/plugin-react` 6, `vite-tsconfig-paths` 6, Vitest 5, jsdom 31, `@testing-library/jest-dom` 8, ESLint 10
  with `@eslint/js` 10, `eslint-plugin-react-hooks` 7 and `eslint-plugin-react-refresh` 0.5.
- THE SYSTEM SHALL pin `nx` and every `@nx/*` package to the same 24.x version.
- THE SYSTEM SHALL use the newest TypeScript that Nx and typescript-eslint both accept (6.0.x as measured), and the
  PR SHALL name the peer range that blocks TypeScript 7.
- THE SYSTEM SHALL take the newest in-range versions of the remaining direct dependencies (for example
  `@cloudscape-design/components`, `@tanstack/*`, `typescript-eslint`, `prettier`, `axios`).
- WHEN `pnpm exec nx run-many -t lint` and `pnpm exec nx run-many -t test` run THE SYSTEM SHALL pass, with the
  demo's `compile` (tsc) and `bundle` (Vite) targets green.
- IF a major cannot be taken because a plugin does not support it yet THEN THE SYSTEM SHALL use the newest version
  the plugins support and the PR SHALL name the blocking package and range.

### 2. Vitest is the only JS test runner

**User story:** As a contributor, I want one JS test runner, so that I do not wonder which one a test uses.

- THE SYSTEM SHALL have no `jest`, `ts-jest` or `@types/jest` in any `package.json`.
- THE SYSTEM SHALL have no Jest file names in `nx.json` inputs.
- WHEN the demo tests run THE SYSTEM SHALL run every JS test under Vitest.

### 3. One pnpm version, named in `packageManager`

**User story:** As a maintainer, I want CI and local installs to use the same pnpm, so that the lockfile is read the
same way everywhere.

- THE SYSTEM SHALL declare `packageManager` as `pnpm@12.<minor>.<patch>` in the root `package.json`, and SHALL
  remove the `pnpm` devDependency and `engines.pnpm`.
- WHEN `pnpm install --frozen-lockfile` runs in PR Build, `.github/actions/synth`, `.github/actions/deploy-env` or
  `weekly-deps.yml` THE SYSTEM SHALL succeed with the pnpm version in `packageManager`.
- THE SYSTEM SHALL take the pnpm version for every `pnpm/action-setup` step from `packageManager`, so no workflow
  names a pnpm version of its own.
- WHEN `weekly-deps.yml` runs THE SYSTEM SHALL still apply the 7-day cooldown, and its check that pnpm read the
  cooldown SHALL pass with the new pnpm.
- THE SYSTEM SHALL replace the comment at `weekly-deps.yml:73-74` with one that matches where the overrides now
  live.

### 4. Node engine

- THE SYSTEM SHALL declare `engines.node` as `>=22`, matching CI and the aws-cdk CLI.
- THE SYSTEM SHALL use `@types/node` 22, matching that floor.

### 5. Stale tooling and workspace entries removed

- THE SYSTEM SHALL remove `lint-staged` with its `package.json` block, and `rimraf`.
- THE SYSTEM SHALL list only existing packages in `pnpm-workspace.yaml`.
- THE SYSTEM SHALL have no root script that targets a project which does not exist; a script SHALL either target
  the demo project or be removed.

### 6. pnpm overrides only where the lockfile still needs them

**User story:** As a maintainer, I want each security override to stay only while it is needed, so that the tree is
not pinned for no reason.

- THE SYSTEM SHALL remove the `pnpm` field from `package.json`.
- WHEN an override is removed THE SYSTEM SHALL resolve no version inside that override's vulnerable range in
  `pnpm-lock.yaml`.
- IF, without an override, the lockfile resolves a version inside its vulnerable range THEN THE SYSTEM SHALL keep
  that override in `pnpm-workspace.yaml` under `overrides:`.
- The PR SHALL list each removed override with the lockfile evidence (the resolved versions) and each kept override
  with the package that still pulls the old version.

### 7. The app keeps working

**User story:** As a demo user, I want sign-in, chat and the model picker to behave as before.

- WHEN `build` runs THE SYSTEM SHALL pass the demo's component tests, which cover sign-in, chat and the model
  picker.
- WHEN `Branch env: deploy + e2e` runs on the PR THE SYSTEM SHALL sign in and chat against the deployed stacks.

### 8. The plan's branch line

- THE SYSTEM SHALL name this unit's branch `feat/deps-and-models-02-js-majors-and-pnpm-overrides` in `plan.md`
  (Unit 2 entry and the branch-naming table), per CONTRIBUTING.md's branch names. The spec PR makes this change.

## Non-functional requirements

- **NFR-1 CI:** `build` and `Branch env: deploy + e2e` pass on the PR's last commit.
- **NFR-2 Audit:** `pnpm audit --prod` and `pnpm audit` report no high or critical advisory that main does not
  already have. The PR reports both outputs for main and for the branch.
- **NFR-3 Bundle size:** the demo production bundle grows by no more than 10%. The PR reports the before and after
  sizes from the demo's `bundle` target.
- **NFR-4 Evidence source:** the factory has only a Bedrock sandbox, so deploy and e2e evidence comes from the PR's
  `Branch env: deploy + e2e` job. Branch env deploys with main's `deploy-env` action, so the `deploy-env` pnpm change
  first runs in the Demo deploy after merge, which a named person checks.

## Requirements Coverage Check — Unit 02

| Source | Item | Covered | Notes |
|--------|------|---------|-------|
| User Story | Build, lint, type-check and test the demo on React 19, Vite 8, Vitest 5, Nx 24, TypeScript 7, ESLint 10 | ✅ | Req 1; TypeScript 7 replaced by 6.0.x per the measured blocker and the unit's own risk mitigation |
| User Story | No Jest packages; every JS test under Vitest | ✅ | Req 2 |
| User Story | `pnpm install --frozen-lockfile` succeeds in CI and weekly-deps with the pnpm in `packageManager` | ✅ | Req 3 |
| User Story | Keep an override only when the lockfile otherwise resolves a vulnerable version; PR lists evidence | ✅ | Req 6 |
| User Story | Kept overrides live in `pnpm-workspace.yaml` | ✅ | Req 6 |
| User Story | `engines.node >=22` | ✅ | Req 4 |
| User Story | Sign-in, chat and model picker work; component tests in `build`, e2e in `Branch env` | ✅ | Req 7 |
| NFR | `build` and `Branch env: deploy + e2e` green on last commit | ✅ | NFR-1 |
| NFR | No new high/critical audit advisory | ✅ | NFR-2 |
| NFR | Bundle growth ≤ 10%, before/after reported | ✅ | NFR-3 |
| Risk | TypeScript 7 / ESLint 10 unsupported by a plugin | ✅ | Measured: TS 7 blocked, ESLint 10 supported; Req 1 last bullet |
| Risk | React 19 removes APIs a dependency uses | ✅ | Peer ranges measured (all accept 19); Req 1, Req 7 |
| Risk | pnpm 12 changes lockfile or settings format | ✅ | Req 3 (one version source, cooldown check), Req 6 (overrides in `pnpm-workspace.yaml`) |
| Decision | Migrate any Jest tests to Vitest; single JS test platform (Question 4) | ✅ | Req 2; no Jest tests exist |
| Decision | Dependabot PRs out of scope | ✅ | Not addressed; Req 6 fixes their root cause as a side effect |
| Decision | Factory has no deploy access; evidence from PR CI or a named person after merge | ✅ | NFR-4 |
| Decision | Branch `feat/deps-and-models-02-...` per CONTRIBUTING.md | ✅ | Req 8 |
| Decision | TS 6.0.x, remove unused lint-staged/rimraf/pnpm devDep/engines.pnpm, fix stale workspace entries and scripts, `@types/node` 22 (person, 2026-12-31) | ✅ | Req 1, 3, 4, 5 |

Result: All covered ✅
