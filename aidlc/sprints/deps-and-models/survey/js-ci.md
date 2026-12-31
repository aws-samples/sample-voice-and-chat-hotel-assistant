# JS / CI dependency survey: sample-voice-and-chat-hotel-assistant @ 46d96a8

Read-only. Sources: `pnpm outdated -r --format list` (run locally), `gh pr view/diff`, `gh run view --log-failed`, `gh api repos/<action>/releases/latest`, all live on 2026-12-30.

## 1. Package manifests

Two package.json files: `/package.json` (all real deps, as devDependencies) and `packages/demo/package.json` (3 testing libs). Lockfile `pnpm-lock.yaml` is lockfileVersion 9.0 and carries the `overrides:` block.

| item | file:line | current | latest | notes |
|---|---|---|---|---|
| packageManager field | package.json | absent | n/a | No `packageManager`. CI pins `pnpm/action-setup` `version: '10'` (pr-build.yml:46, weekly-deps.yml:78, actions/synth:26, actions/deploy-env:70) |
| engines.node | package.json:82 | `>=18.0.0` | n/a | CI uses Node 22 everywhere. Node 18 is EOL; `>=22` would match CI |
| engines.pnpm | package.json:83 | `>=8.0.0` | n/a | Stale: repo needs pnpm 10 because pnpm 11+ ignores the `"pnpm"` field |
| `pnpm.overrides` | package.json:85-97 | 10 security overrides | n/a | pnpm 11+ ignores this field (local pnpm warns). Moving them to `pnpm-workspace.yaml` `overrides:` would survive a pnpm 11 move and fix the Dependabot failures below |
| pnpm (devDep) | package.json | 10.32.1 | 12.31.0 | MAJOR x2; see overrides note |

### Deps behind latest (pnpm outdated)

| package | current | wanted | latest | jump | notes |
|---|---|---|---|---|---|
| react / react-dom | 18.3.1 | 18.3.1 | 19.3.1 | MAJOR | with @types/react 18.3.27 -> 19.3.4, @types/react-dom 18.3.7 -> 19.3.0 |
| vite | 6.4.2 | 6.4.6 | 8.4.6 | MAJOR x2 | @vitejs/plugin-react 4.7.0 -> 6.4.0 (MAJOR), vite-tsconfig-paths 5.1.4 -> 6.1.1 (MAJOR) |
| vitest | 3.2.4 | 3.2.7 | 5.1.2 | MAJOR x2 | Dependabot #103 targets 4.1.11 |
| nx / @nx/eslint / @nx/vite | 21.3.10 | pinned | 24.2.1 | MAJOR x3 | @nx/workspace 21.4.1 (version skew with nx 21.3.10). Dependabot #71 targets nx 22.7.10 only, leaving @nx/* on 21 |
| typescript | 5.9.3 | 5.9.3 | 7.1.2 | MAJOR x2 | TS 7 is the Go port; typescript-eslint 8.57.1 -> 8.79.0 (minor) |
| eslint | 9.39.4 | 9.39.5 | 10.17.0 | MAJOR | @eslint/js 9.32.0 (pinned) -> 10.0.1; eslint-plugin-react-hooks 5.2.0 -> 7.1.1 (MAJOR); eslint-plugin-react-refresh 0.4.26 -> 0.5.8 (0.x minor = breaking) |
| @cloudscape-design/components | 3.0.1163 | 3.0.1442 | 3.0.1442 | patch-in-range | 279 builds behind, no major |
| @cloudscape-design/global-styles | 1.0.49 | 1.0.73 | 1.0.73 | in range | |
| @tanstack/react-router | 1.143.3 | 1.172.0 | 1.172.1 | minor | router-plugin 1.143.3 -> 1.170.3 |
| @tanstack/react-query | 5.87.4 | pinned | 5.109.0 | minor | exact pin |
| @testing-library/jest-dom | 6.9.1 | | 8.0.0 | MAJOR x2 | root + demo |
| @testing-library/react | 16.3.1 | 16.3.3 | 16.3.3 | patch | root + demo |
| @testing-library/user-event | 14.6.1 | pinned | 14.6.15 | patch | demo only, exact pin |
| jest / @types/jest | 29.7.0 / 29.5.14 | | 30.5.2 / 30.0.0 | MAJOR | ts-jest 29.4.6 -> 29.4.16. Check whether jest is still used (vitest is the runner) |
| jsdom | 25.0.1 | | 31.3.0 | MAJOR x6 | |
| @types/node | 20.19.27 | 20.19.43 | 26.6.12 | MAJOR | CI runs Node 22; @types/node 22 would match |
| lint-staged | 15.5.2 | | 17.7.1 | MAJOR x2 | lefthook is the hook runner; lint-staged block may be unused |
| rimraf | 5.0.10 | | 6.1.7 | MAJOR | |
| prettier | 3.7.4 | 3.10.3 | 3.10.3 | minor | prettier-plugin-tailwindcss 0.5.14 -> 0.8.1 (0.x, breaking) |
| axios | 1.13.6 | 1.23.0 | 1.23.0 | minor | |
| react-oidc-context | 3.3.0 | 3.3.1 | 3.3.1 | patch | |
| aws-cdk, lefthook | missing locally | 2.1152.0 / 2.3.3 | same | n/a | not installed in this checkout's node_modules; not outdated |

Not in the repo at all: aws-amplify, tailwindcss (only the prettier plugin), livekit-client, @livekit/*.

## 2. Open Dependabot PRs (live)

All four show `mergeable: UNKNOWN`. No `.github/dependabot.yml` exists, so these come from Dependabot **security updates** (repo setting; vulnerability-alerts API returns 204 = enabled). PR bodies link the security-updates docs.

| PR | change | build | other checks | cause of failure |
|---|---|---|---|---|
| #103 | vitest 3.2.7 -> 4.1.11 | FAILURE | ai-review-tests SUCCESS, CodeQL NEUTRAL, reviewer/lanes SKIPPED | `ERR_PNPM_LOCKFILE_CONFIG_MISMATCH`: Dependabot's pnpm (11+) dropped the `overrides:` block from pnpm-lock.yaml (diff removes it); `pnpm install --frozen-lockfile` with pnpm 10 then rejects it |
| #71 | nx 21.3.10 -> 22.7.10 | FAILURE | same | same `ERR_PNPM_LOCKFILE_CONFIG_MISMATCH` |
| #84 | dnspython 2.8.0 -> 2.9.2 (hotel-pms-simulation uv) | SUCCESS | Branch env: deploy + e2e ACTION_REQUIRED (gate waits for approval of bot PR), **License compliance check FAILURE**, ai-review-tests SUCCESS | license policy check fails (detail link points at GitHub enterprise license-policy docs) |
| #74 | opentelemetry-api 1.44.0 -> 1.45.2 (virtual-assistant uv) | FAILURE | same as #103 | uv.lock re-resolve churned many packages (some downgraded, e.g. 1.25.4 -> 1.12.0); tests fail with `ImportError: cannot import name 'streamablehttp_client' from 'mcp.client.streamable_http'` across virtual-assistant-common tests |

Takeaway: #103 and #71 cannot pass until the overrides live where pnpm 11 reads them (`pnpm-workspace.yaml`) or are regenerated by a human with pnpm 10. #74 needs a targeted `uv lock --upgrade-package opentelemetry-api` instead of Dependabot's re-resolve.

## 3. Workflow actions

All third-party actions are SHA-pinned with a version comment. Latest from `gh api .../releases/latest`.

| action | where (file:line) | pinned | latest | jump |
|---|---|---|---|---|
| actions/checkout | ai-review-command.yml:29, ai-review-lane.yml:58, branch-env-destroy.yml:71, branch-env-reaper.yml:38, branch-env.yml:71/205/282, ci-checks.yml:20, demo-deploy.yml:30/62, pr-build.yml:18/89, weekly-deps.yml:53 | 3d3c42e v7.0.1 | v7.0.1 | current |
| actions/setup-node | pr-build.yml:47, weekly-deps.yml:80, actions/synth:27, actions/deploy-env:71 | 8fccf15 v7.2.0 | v7.2.0 | current |
| actions/upload-artifact | branch-env-closed.yml:23, demo-deploy.yml:39, pr-build.yml:74 | cf430e0 v7.0.2 | v7.0.2 | current |
| actions/download-artifact | branch-env-destroy.yml:36, branch-env.yml:224, demo-deploy.yml:65 | 9000827 v8.0.2 | v8.0.2 | current |
| astral-sh/setup-uv | ci-checks.yml:33, pr-build.yml:51, weekly-deps.yml:85, actions/synth:31, actions/deploy-env:75 | 36300ba v10.4.2 | v10.4.2 | current |
| pnpm/action-setup | pr-build.yml:44, weekly-deps.yml:76, actions/synth:24, actions/deploy-env:68 | 73e4699 v6.1.1 | v6.1.1 | current |
| aws-actions/configure-aws-credentials | ai-review-lane.yml:95, branch-env-destroy.yml:79, branch-env-reaper.yml:46, actions/deploy-env:91/149 | e125382 v6.3.0 | v6.3.3 | patch |
| gitleaks (curl binary, sha256-checked) | pr-build.yml:24 | v8.30.1 linux_arm64 | not checked | |
| docker/* | none | n/a | n/a | not used |
| local | ./.github/workflows/ai-review-lane.yml, ./.github/actions/synth, ./.github/actions/deploy-env | n/a | n/a | |

### Runtime versions in CI

| setting | where | value | notes |
|---|---|---|---|
| node-version | pr-build.yml:49, weekly-deps.yml:82, synth:29, deploy-env:73 | 22 | consistent; Node 24 is current LTS line |
| pnpm version | pr-build.yml:46, weekly-deps.yml:78, synth:26, deploy-env:70 | 10 | deliberate (comment weekly-deps.yml:73-74: pnpm 11+ ignores `"pnpm"` field) |
| python-version | pr-build.yml:53, weekly-deps.yml:87, synth:33 | 3.14 | |
| python-version | ci-checks.yml:36, deploy-env:77 | 3.13 | **inconsistent** with the 3.14 above; deploy runs on 3.13 while build/synth test 3.14 |
| uv version | none | setup-uv default (latest) | unpinned |

## 4. Dependabot configuration

No `.github/dependabot.yml` (none in git history either). Version updates are not configured for any ecosystem: npm, uv, github-actions and docker are all uncovered. Only security updates run (repo setting), which is what produced #71/#74/#84/#103. GitHub Actions pins are therefore updated only by hand.

## 5. weekly-deps.yml

Every Monday 06:23 UTC (and workflow_dispatch), on main only:
- `pnpm update -r --no-save --lockfile-only --ignore-scripts` with pnpm 10 and a 7-day `minimumReleaseAge` cooldown: refreshes **pnpm-lock.yaml within existing package.json ranges** (no majors, no exact-pin moves, no package.json edits).
- For every `uv.lock` that is a uv project/workspace root: `uv lock --upgrade --exclude-newer <7 days ago>` with keep-args from `.github/scripts/deps-cooldown.py`, then `uv lock --check` and a verify step. Skips member lockfiles (e.g. virtual-assistant-messaging-lambda/uv.lock).
- Fails if any non-lockfile changed. Pushes `chore/weekly-deps-<date>` with DEPS_UPDATE_TOKEN, opens a PR, waits up to 4 h for `build`, `checks` and `Branch env: deploy + e2e`, and opens/comments issue "Weekly dependency update failed" on failure.
- Does NOT touch: GitHub Actions SHAs, gitleaks version, Node/Python/pnpm versions, package.json ranges/pins, Docker base images.

## Suggested updates (not done)
1. Move `pnpm.overrides` to `pnpm-workspace.yaml` so Dependabot (pnpm 11+) keeps them; then rebase #103/#71.
2. Add `.github/dependabot.yml` for `github-actions` (root + `.github/actions/*`), and optionally docker; keep npm/uv to security-only if weekly-deps covers ranges.
3. Bump configure-aws-credentials v6.3.0 -> v6.3.3.
4. Align python-version (3.13 in ci-checks.yml:36 and deploy-env:77 vs 3.14 elsewhere).
5. Fix engines (`node >=22`, `pnpm >=10 <11`) and nx/@nx/* version skew (21.3.10 vs 21.4.1); bump nx and all @nx/* together.
6. Majors worth separate PRs: react 19, vite 8 + plugin-react 6, vitest 4/5, eslint 10 + react-hooks 7, typescript 7, jsdom, jest-dom 8.
