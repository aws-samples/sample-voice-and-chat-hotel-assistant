# Tasks: Python 3.15 and build hygiene

Requirements: [requirements.md](requirements.md). Unit file:
[`aidlc/sprints/deps-and-models/units/05-python-315-and-build-hygiene.md`](../../../aidlc/sprints/deps-and-models/units/05-python-315-and-build-hygiene.md).
Branch: `feat/deps-and-models-05-python-315-and-build-hygiene`.

## Autonomy contract

Work the tasks in order without asking, and tick each box as it finishes. Stop only for a decision that changes the
unit's scope or for access you lack. Your sandbox can call Bedrock but cannot deploy or read other AWS resources;
deploy and e2e evidence comes from the PR's CI checks and, after merge, from a person. Leave `.github/` unchanged:
if you find a `.github/` change you need, comment on your issue naming the file and the change, and go on with every
task that does not depend on it (Requirement 6). If Requirement 2 holds an image or bundle on 3.14, the tasks and
checks that move things to 3.15 skip that item. When the code disagrees with this plan, create `divergences.md`
next to this file (each entry as Plan, Found, Done), fix it, and carry on.

## Done-check and where it runs

- **PR CI:** `build` (secret scan, lint, tests, infra synth with cdk-nag) and `Branch env: deploy + e2e` pass on the
  PR's last commit. The branch env builds the chat and MCP images and the Lambda bundles from this PR on 3.15, and
  deploys them with main's CDK CLI 2.1153.0, so it is also the cloud-assembly schema 56 check. Branch envs do not
  deploy LiveKit.
- **Build sandbox:** the arm64 LiveKit image build (task 1.4), or a PR note that the sandbox cannot run Docker.
- **After merge, a person:** @jstrunk confirms the next Demo deploy is green, LiveKit image build and service
  included.

Local checks for every group (CONTRIBUTING.md): in each changed Python package,
`uv run ruff check --fix . && uv run ruff format .`; then `pnpm exec nx run-many -t lint`,
`pnpm exec nx run-many -t test` and `pnpm exec nx run infra:synth`. The synth builds images and bundles in Docker;
if the sandbox has no Docker, run `uv run pytest` in `packages/infra` and the package tests instead, and say so in
the PR.

## Step 1: wheel check, Dockerfiles on 3.15 with pinned uv

- [x] 1.1 Re-run the wheel check on the current locks: for every locked package in `packages/virtual-assistant`,
  `packages/hotel-pms-simulation`, `packages/chatbot-messaging-backend`, `packages/infra` and `e2e` that has no
  `py3-none-any` wheel, confirm `uv.lock` has a `manylinux` aarch64 wheel tagged `cp315`, `abi3` or `py3-none` (for
  example `livekit-1.3.0-py3-none-manylinux_2_28_aarch64.whl`). `pywin32` is Windows-only and does not count.
  Record any gap for the PR; a gap holds only the image or bundle that needs it. _Requirements: 2.1, 2.2_
- [x] 1.2 In `Dockerfile-chat`, `Dockerfile-livekit` and `Dockerfile-mcp`, change both `FROM` lines to
  `public.ecr.aws/docker/library/python:3.15-slim`. _Requirements: 1.1_
- [x] 1.3 In the same three files, replace the `curl … astral.sh/uv/install.sh` step with
  `COPY --from=ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f /uv /uvx /bin/`
  (or the newest uv release and its index digest, the same in all three), and remove the `/root/.local/bin` `PATH`
  line. Keep `curl` in the final stages, which use it for health checks. _Requirements: 3.1, 3.2, NFR-4_
- [x] 1.4 Run
  `docker build --platform linux/arm64 -f packages/virtual-assistant/Dockerfile-livekit packages/virtual-assistant`
  and, in the image, `/app/.venv/bin/python -c "import sys, livekit.agents, livekit.plugins.aws; print(sys.version)"`.
  Record the result for the PR. If the sandbox cannot run Docker, record that instead. _Requirements: NFR-2_
- [x] 1.5 Checkpoint: the local checks above pass, and `grep -rn "install.sh\|3\.14" packages/*/Dockerfile*
  packages/virtual-assistant/Dockerfile*` prints nothing.

## Step 2: Lambda runtimes, bundling, cdk-nag, `.python-version`, classifier

- [x] 2.1 In `packages/infra/stack`, change all 12 `_lambda.Runtime.PYTHON_3_14` sites (13 functions) to
  `PYTHON_3_15`, and update the runtime assertion in `packages/infra/tests/test_knowledge_base.py` to `python3.15`.
  _Requirements: 1.2_
- [x] 2.2 In the `project.json` of `chatbot-messaging-backend`, `virtual-assistant-messaging-lambda` and
  `hotel-pms-simulation`, change every `--python-version 3.14` to `3.15`. _Requirements: 1.3_
- [x] 2.3 In `hotel-pms-simulation/project.json`, change `generate-models` to `--target-python-version 3.15`, run
  `pnpm exec nx run hotel-pms-simulation:generate-models`, and commit `api_models.py` as it is written.
  _Requirements: 1.4_
- [x] 2.4 Set `packages/infra/.python-version` to `3.15`, and replace the `Programming Language :: Python :: 3.12`
  classifier in `hotel-pms-simulation/pyproject.toml` with `3.15`. Leave every `requires-python` as it is.
  _Requirements: 1.5, 1.6, 1.7_
- [x] 2.5 Remove the `AwsSolutions-L1` entry from the suppressions of the 7 repo-owned functions
  (`hotel_pms_stack.py`, `message_processing_construct.py`, `message_buffering_construct.py`,
  `knowledge_base_construct.py` `_ingestion_function`, `messaging_backend_construct.py`, `agentcore_gateway.py`,
  `agentcore_runtime_url.py` `AgentCoreRuntimeUrlFn`). Keep their other suppressions. On the 8 suppressions for
  CDK-provided handlers, make each reason name the construct that sets the runtime (`BucketDeployment`,
  `DeployTimeSubstitutedFile`, the custom-resource singleton, `cr.Provider`). _Requirements: 4.1, 4.2_
- [x] 2.6 Checkpoint: the local checks pass, cdk-nag reports no unsuppressed error in the synth, and
  `git grep -nE "3[._]1[34]" -- 'packages/infra/stack' 'packages/infra/tests' '**/project.json' '**/.python-version'`
  matches no Python version setting. _Requirements: 1.8, 4.3_

## Step 3: CDK libraries and docs

- [x] 3.1 In `packages/infra`, run `uv lock --upgrade`. Confirm `aws-cdk-lib` is 2.280.1 or later, the
  `lambda-python`, `bedrock-agentcore` and `bedrock` alpha packages are at the matching `a0` release, and
  `aws-cdk-cloud-assembly-schema` is 56.x. Leave `cdk-nag` on 2.x (held by `cdklabs-generative-ai-cdk-constructs`).
  Fix any deprecation the new aws-cdk-lib turns into a synth error. _Requirements: 5.1_
- [x] 3.2 Update `README.md` (the `uv python install` line) and `documentation/architecture.md` (the Lambda runtime
  lines) to Python 3.15. Leave the "Python 3.13+" minimums. _Requirements: 7.1_
- [x] 3.3 Checkpoint: the local checks pass, and the pre-push checks below pass on a commit of the work so far.
  _Requirements: 6.1_

## After the tasks: the pull request

These are not tasks, because they happen after the last commit a box could be ticked in.

- **Pre-push checks, before every push (the first one and each review fix):** commit, then confirm
  `git status --porcelain` prints nothing and `git diff --name-only --no-renames origin/main...HEAD` lists nothing under
  `.github/` or `aidlc/sprints/` (if it does, fix it with a new commit), and run the gitleaks branch scan from
  CONTRIBUTING.md. Then push the branch. _Requirements: 6.1_
- Open the PR to `main`, not as a draft, with `Fixes #` and the issue number. The body gives the versions before
  and after (Python per place, uv, aws-cdk-lib and alpha packages, cloud-assembly schema), the wheel check result
  (1.1), the arm64 LiveKit result (1.4), the removed and reworded cdk-nag suppressions, and the post-merge check for
  @jstrunk (Demo deploy green, LiveKit included). _Requirements: 2.1, NFR-2, NFR-3_
- The work is done when `build` and `Branch env: deploy + e2e`
  pass on the latest commit and both `AI review:` lanes have reported. Fix each real finding with a new commit, or
  reply on the PR with the reason it does not hold. _Requirements: 5.2, NFR-1_

## Findings

- 1.1: no gap in the five locks; `pywin32` is the only package without a CPython 3.15 aarch64 wheel. Nothing is held
  on 3.14.
- 1.4: the factory sandbox has no Docker, so the LiveKit image was not built there. On the sandbox (aarch64 Linux,
  Python 3.15.0), the Dockerfile's `uv sync --frozen --no-dev --no-editable --package virtual-assistant-livekit` and
  the import check passed. The first Demo deploy is the proof of the image.
- 2.3: `generate-models` writes the same `api_models.py` for 3.15 as for 3.14, so the file has no diff.
- 2.6, 3.3: `infra:synth` ran without Docker, because `cdk synth` only hashes the image assets. With the voice agent
  enabled, `cdk synth` needs an availability-zone lookup the sandbox role may not make; main fails there the same way.
  Its cdk-nag report has no unsuppressed error, and the synth tests build that variant (without cdk-nag).
- 2.5: see [divergences.md](divergences.md) for the `DeployTimeSubstitutedFile` suppressions and `MessageProcessorLambda`.
