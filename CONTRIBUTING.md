# Contributing Guidelines

Thank you for your interest in contributing to our project. Whether it's a bug report, new feature, correction, or additional
documentation, we greatly value feedback and contributions from our community.

Please read through this document before submitting any issues or pull requests to ensure we have all the necessary
information to effectively respond to your bug report or contribution.


## Reporting Bugs/Feature Requests

We welcome you to use the GitHub issue tracker to report bugs or suggest features.

When filing an issue, please check existing open, or recently closed, issues to make sure somebody else hasn't already
reported the issue. Please try to include as much information as you can. Details like these are incredibly useful:

* A reproducible test case or series of steps
* The version of our code being used
* Any modifications you've made relevant to the bug
* Anything unusual about your environment or deployment


## Contributing via Pull Requests
Contributions via pull requests are much appreciated. Before sending us a pull request, please ensure that:

1. You are working against the latest source on the *main* branch.
2. You check existing open, and recently merged, pull requests to make sure someone else hasn't addressed the problem already.
3. You open an issue to discuss any significant work - we would hate for your time to be wasted.

To send us a pull request, please:

1. Fork the repository.
2. Modify the source; please focus on the specific change you are contributing. If you also reformat all the code, it will be hard for us to focus on your change.
3. Ensure local tests pass.
4. Commit to your fork using clear commit messages.
5. Send us a pull request, answering any default questions in the pull request interface.
6. Pay attention to any automated CI failures reported in the pull request, and stay involved in the conversation.

GitHub provides additional document on [forking a repository](https://help.github.com/articles/fork-a-repo/) and
[creating a pull request](https://help.github.com/articles/creating-a-pull-request/).

## Development flow

This applies to every contributor, person or coding agent.

### Branch names

Name a branch by the kind of change: `feat/`, `fix/`, `chore/` (dependencies, tooling, CI), or `docs/`. A pull
request that changes only Markdown (outside `hotel_data/`), `documentation/`, `aidlc/` or `.kiro/specs/` skips the
branch environment.

### Checks before you push

Install the tools under Prerequisites in the [README](README.md), then run:

```bash
pnpm install
pnpm exec nx run-many -t lint
pnpm exec nx run-many -t test
pnpm exec nx run infra:synth
```

The synth builds the Lambda packages and container images for arm64 in Docker, and runs cdk-nag
(`AwsSolutionsChecks`). Changes under `.github/` or `e2e/` also run [CI checks](.github/workflows/ci-checks.yml).
With credentials for a sandbox account you can deploy your own stacks (Build and Deploy in the README) and run the
end-to-end tests ([e2e/README.md](e2e/README.md)). This is optional: the pull request runs them for you.

### Security checks (SAST)

Run these before you open a pull request and again before every push to it.

#### Secret scanning

Commits are scanned for secrets with [gitleaks](https://github.com/gitleaks/gitleaks) 8.19 or later, which you need to
install yourself: `brew install gitleaks` on macOS, or the release tarball or `mise use -g gitleaks` on Linux.
`pnpm install` installs the lefthook Git hooks, which run gitleaks on each commit and commit message.

Before pushing, scan the whole branch as PR Build does:

```bash
# In a fork, use a remote for this repository (for example upstream) instead of origin.
git fetch origin +main:refs/remotes/origin/main   # if this fails, the older origin/main scans more commits, not fewer
BASE=origin/main
gitleaks git --log-opts="-m $BASE..HEAD" --config .gitleaks.toml --redact --no-banner
git log --format=%B "$BASE..HEAD" | gitleaks stdin --config .gitleaks.toml --redact --no-banner
```

#### Infrastructure checks

The infra synth above runs cdk-nag; an unsuppressed `AwsSolutions` error fails it.

Optionally, [Automated Security Helper (ASH)](https://github.com/awslabs/automated-security-helper) runs many
scanners in one command. Write its output outside the repository:

```bash
uv tool install git+https://github.com/awslabs/automated-security-helper.git@v3.8.0
ash dependencies install
ash --mode local --output-dir /tmp/ash-output
```

### Pull requests

Open the pull request to `main`, not as a draft. It is done when, on its latest commit:

- **PR Build** (`build`) passes: secret scan, lint, tests and synth.
- **Branch env: deploy + e2e** passes. For a same-repository PR by a user with write permission it deploys
  `pr-<n>-HotelPmsStack` and `pr-<n>-VirtualAssistantStack` and runs the e2e tests. For other PRs a maintainer
  starts it with `/deploy-env <full head sha>` and approves the run; a PR that changes only docs (see
  [Branch names](#branch-names)) needs neither, because the check passes without a deploy. The environment is
  destroyed when the PR closes.
- Both **AI review:** lanes have reported. They are advisory: fix each real finding with a new commit, or reply
  with the reason it does not hold. A maintainer can rerun them with `/ai-review`.

A person approves and merges every pull request. The CI roles and settings are described in
[documentation/cicd-roles.md](documentation/cicd-roles.md).


## Finding contributions to work on
Looking at the existing issues is a great way to find something to contribute on. As our projects, by default, use the default GitHub issue labels (enhancement/bug/duplicate/help wanted/invalid/question/wontfix), looking at any 'help wanted' issues is a great place to start.


## Code of Conduct
This project has adopted the [Amazon Open Source Code of Conduct](https://aws.github.io/code-of-conduct).
For more information see the [Code of Conduct FAQ](https://aws.github.io/code-of-conduct-faq) or contact
opensource-codeofconduct@amazon.com with any additional questions or comments.


## Security issue notifications
If you discover a potential security issue in this project we ask that you notify AWS/Amazon Security via our [vulnerability reporting page](http://aws.amazon.com/security/vulnerability-reporting/). Please do **not** create a public github issue.


## Licensing

See the [LICENSE](LICENSE) file for our project's licensing. We will ask you to confirm the licensing of your contribution.