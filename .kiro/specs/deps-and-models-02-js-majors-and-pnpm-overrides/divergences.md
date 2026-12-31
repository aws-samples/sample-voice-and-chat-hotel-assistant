# Divergences

Each entry gives the plan, what was found, and what was done.

1. **Nx executors**
   - Plan: move every `@nx/*` package to 24.x; no `project.json` change is mentioned.
   - Found: `@nx/vite` 24 has no executors, and the demo's `bundle`, `serve`, `preview` and `test` targets used them.
   - Done: `bundle` and `test` run `vite build` and `vitest run` through `nx:run-commands`; `serve` and `preview` are
     inferred by `@nx/vite/plugin`. `bundle` no longer writes the 337-byte `package.json` the executor generated.
     `serveStaticTargetName` in `nx.json` is now `serve-static`, because `preview` made it replace the inferred
     `preview` with `@nx/web`, which is not installed.
2. **Nx warns on unknown `dependsOn` entries**
   - Found: Nx 24 prints a warning in every run for `frontend:build` and `constructs:package:python` in
     `packages/infra/project.json`. Neither project exists.
   - Done: removed both entries from the four targets that named them.
3. **`.npmrc`**
   - Plan: only the `pnpm` field moves to `pnpm-workspace.yaml`.
   - Found: pnpm 12 reads only registry and auth settings from `.npmrc`. Three of its four settings are pnpm's
     defaults; `save-exact` is not.
   - Done: deleted `.npmrc` and set `saveExact: true` in `pnpm-workspace.yaml`.
4. **Dependency build scripts**
   - Found: pnpm 12 fails an install when a dependency's build script is neither allowed nor denied. pnpm 10 skipped
     them with a warning.
   - Done: `allowBuilds` denies `lefthook` and `nx`, so the same scripts stay skipped.
5. **Cooldown (task 1.7)**
   - Found: pnpm 12.31 ignores `$XDG_CONFIG_HOME/pnpm/rc` and reads `config.yaml` there. A locked version younger than
     `minimumReleaseAge` makes `pnpm update` fail, where pnpm 10 downgraded it. With every locked version excluded, the
     update passes, keeps young locked versions and takes only new versions older than the cooldown.
   - Done: `deps-cooldown.py pnpm-config` prints that YAML and `weekly-deps.yml` writes it to `config.yaml`.
6. **Node floor**
   - Plan: `engines.node` is `>=22`.
   - Found: jsdom 31 needs Node 22.22.2 or later; the demo tests fail on 22.14.
   - Done: kept `>=22` as decided, and the README states 22.22.2 for the demo tests.
7. **`vite-tsconfig-paths` 6**
   - Found: its dependency `tsconfck` 3 is deprecated and declares a peer of TypeScript 5, so `pnpm peers check`
     reports TypeScript 6. Vite 8 can resolve tsconfig paths itself (`resolve.tsconfigPaths`).
   - Done: kept the plugin, as Requirement 1 names it. It works with TypeScript 6.
8. **Workflow files**
   - Found: the implementing agent's GitHub token has no `workflow` scope, so GitHub refuses its pushes that change
     `.github/workflows/`.
   - Done: the `pr-build.yml` and `weekly-deps.yml` changes of tasks 1.6 and 1.7 are a patch in the PR body, tested
     locally with actionlint. Tasks 1.6, 1.7 and 1.8 stay unticked until it is applied.
