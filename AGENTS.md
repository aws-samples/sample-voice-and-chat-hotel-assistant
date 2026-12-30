# Agent guide

This applies to any coding agent working in this repository.
[CONTRIBUTING.md](CONTRIBUTING.md) describes the full flow.

- **Specs** for features live in `.kiro/specs/<spec>/` (`requirements.md`,
  `design.md`, `tasks.md`). When a premise in a spec proves wrong, record it in
  the spec rather than working around it silently.
- **Before you push**, run the checks you can for what you changed: lint, tests
  and the infra synth (commands in CONTRIBUTING.md). If you can deploy to a
  sandbox account, you can also run the end-to-end tests in `e2e/`.
- **Run the secret scan before you open the PR and before every push to it.**
  The lefthook hooks that `pnpm install` sets up run gitleaks on each commit;
  scan the whole branch as CONTRIBUTING.md shows.
- **Done is decided on the PR.** Open a PR to `main` (not a draft, so the AI
  review runs) and wait on the latest commit until `build` and
  `Branch env: deploy + e2e` pass and both `AI review:` lanes have reported. Fix
  each real AI review finding with a new commit, or reply with the reason it
  does not hold.
- **A person approves and merges every PR.** Do not merge or change repository
  settings.
