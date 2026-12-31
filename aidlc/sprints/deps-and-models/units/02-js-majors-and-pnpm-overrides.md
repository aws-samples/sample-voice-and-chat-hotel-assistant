# Unit: JS majors, pnpm overrides and a single JS test runner

Before merging this unit, run unit-completion.

**Description:** Move the JS toolchain and the demo app to current majors: React and React DOM 19 (with their
types), Vite 8 with `@vitejs/plugin-react` and `vite-tsconfig-paths` majors, Vitest 5, Nx 24 with every `@nx/*`
package on the same version, TypeScript 7, ESLint 10 with `@eslint/js` and `eslint-plugin-react-hooks`, jsdom 31,
`@testing-library/jest-dom` 8, `@types/node`, lint-staged, rimraf, pnpm 12, the aws-cdk CLI pin (2.1153 or newer) and
in-range bumps such as `@cloudscape-design/components`. Remove the unused `jest`, `ts-jest` and `@types/jest`, so
Vitest is the only JS test runner. Remove each of the 10 pnpm overrides in `package.json` (minimatch, ajv,
handlebars, brace-expansion, picomatch, yaml) whose vulnerable range no longer appears in the lockfile; move any that
must stay to `pnpm-workspace.yaml`, the place pnpm 11+ reads. Set `engines.node` to `>=22` and add a
`packageManager` field. Update CI and `weekly-deps.yml` to the pnpm major the repo now uses (the comment at
`weekly-deps.yml:73-74` pins pnpm 10 because pnpm 11 ignores package.json overrides).

**Bounded Context Rationale:** The pnpm lockfile and the root `package.json` are one artifact; any two units that
change them in parallel conflict on every rebase. The demo is the only JS app, so its code changes for React 19 and
the lint/type majors ride with the lockfile.

**User Stories:**

- THE SYSTEM SHALL build, lint, type-check and test the demo with React 19, Vite 8, Vitest 5, Nx 24, TypeScript 7 and
  ESLint 10.
- THE SYSTEM SHALL have no Jest packages in any `package.json`, and every JS test SHALL run under Vitest.
- WHEN `pnpm install --frozen-lockfile` runs in CI or in `weekly-deps.yml` THE SYSTEM SHALL succeed with the pnpm
  major named in `packageManager`.
- THE SYSTEM SHALL keep a pnpm override only when, without it, the lockfile resolves a version inside the
  override's vulnerable range; the PR SHALL list each removed override with the lockfile evidence and each kept one
  with the package that still pulls the old version.
- IF an override must stay THEN THE SYSTEM SHALL declare it in `pnpm-workspace.yaml`, not in `package.json`.
- THE SYSTEM SHALL declare `engines.node` as `>=22`, matching CI and the aws-cdk CLI requirement.
- THE SYSTEM SHALL keep sign-in, chat and the model picker working as before: the demo's component tests cover
  them in `build`, and `Branch env: deploy + e2e` signs in and chats against the deployed stack.

**NFRs:**

- `build` and `Branch env: deploy + e2e` pass on the PR's last commit.
- `pnpm audit --prod` and `pnpm audit` report no high or critical advisory that main does not already have.
- Demo production bundle size does not grow by more than 10% (report before/after from `nx build demo`).

**Risks:**

- TypeScript 7 or ESLint 10 may not yet be supported by an Nx or typescript-eslint plugin — mitigate by taking the
  newest version the plugins support and naming the blocker in the PR.
- React 19 removes legacy APIs used by a dependency (for example Cloudscape or react-oidc-context) — mitigate by
  checking their peer ranges first.
- pnpm 12 changes lockfile or settings format — mitigate by regenerating the lockfile with the pinned pnpm and
  updating every workflow's `pnpm/action-setup` version together.

**Dependencies:** None (foundational unit)

**Merge hotspots:** `packages/demo/src/components/chatbot/ChatInput.tsx` and its tests (Unit 4 changes the model
list), `.github/workflows/*.yml` (Unit 5 changes Python and action versions).

**Suggested steps:**

- Step 1: Jest removal, Nx 24 alignment, pnpm 12 with `packageManager` and `engines`, workflow pnpm version.
- Step 2: React 19, Vite 8, Vitest 5, jsdom and testing-library majors, demo code and tests fixed.
- Step 3: TypeScript 7, ESLint 10, remaining majors and in-range bumps, aws-cdk CLI pin.
- Step 4: override removal one by one with lockfile evidence; survivors to `pnpm-workspace.yaml`.

## Implementation Reference

> ⚠ **This section applies only after all units are defined, validated, and
> the HANDOFF phase is reached.** Ignore this section during decomposition.

When ready to implement this unit, create three implementation documents:

1. **`requirements.md`** — Full requirements using EARS notation
2. **`design.md`** — Technical design document
3. **`tasks.md`** — Implementation task breakdown with checkpoints

See the handoff reference for detailed instructions on each document.
