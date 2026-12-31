# Unit: Python 3.15 and build hygiene

Before merging this unit, run unit-completion.

**Description:** Move every Python runtime the repo controls from 3.14 (and 3.13 leftovers) to 3.15: the three
container images (`Dockerfile-chat`, `Dockerfile-livekit`, `Dockerfile-mcp`, `python:3.15-slim`), the 11 Lambda
functions (`Runtime.PYTHON_3_15`), the three bundling `--python-version` flags (`chatbot-messaging-backend`,
`virtual-assistant-messaging-lambda`, `hotel-pms-simulation` `project.json`), CI (`pr-build.yml`, `ci-checks.yml`,
`weekly-deps.yml`, `.github/actions/synth`, `.github/actions/deploy-env`) and `packages/infra/.python-version`.
Replace the `curl | sh` uv install in the Dockerfiles with a pinned `COPY --from=ghcr.io/astral-sh/uv:<version>`.
Refresh `packages/infra` dependencies
(aws-cdk-lib and alpha packages to the newest release, 2.280.1 or later at planning time; it moves the
cloud-assembly-schema 55 -> 56, which needs the CDK CLI Unit 2 bumps). Bump `aws-actions/configure-aws-credentials` to v6.3.3 (pinned by SHA). Add `.github/dependabot.yml` for the
`github-actions` ecosystem only, weekly, covering `/` and `.github/actions/*`. Fix the stale "Python 3.13 … latest"
cdk-nag notes on the repo's own functions and the stale 3.12 classifier; keep cdk-nag suppressions for functions
whose runtime an upstream library sets (for example CDK-provided custom-resource handlers) when that library is not
on 3.15.

**Bounded Context Rationale:** Runtime and CI versions are one cross-cutting concern: images, Lambdas, bundling
targets and CI must name the same Python or wheels built in one place fail in another.

**User Stories:**

- THE SYSTEM SHALL run every repo-owned Lambda, container and CI Python step on Python 3.15, and bundle Lambda
  packages with `--python-version 3.15`.
- THE SYSTEM SHALL install uv in each Dockerfile from a pinned image tag or digest, not from a remote script.
- WHEN an action pinned in a workflow releases a new version THE SYSTEM SHALL get a weekly Dependabot PR that updates
  the SHA and its version comment.
- THE SYSTEM SHALL keep cdk-nag suppressions only where an upstream library controls the runtime, each with a reason
  naming that library; notes on repo-owned functions SHALL state 3.15.
- IF a dependency in the image closure has no cp315 wheel for the image platform THEN THE SYSTEM SHALL keep that image
  on 3.14 and the PR SHALL name the package (Debian slim images, so the musl wheel gap does not apply; LiveKit wheels
  must be checked).

**NFRs:**

- `build` and `Branch env: deploy + e2e` pass on the PR's last commit. That check runs main's deploy-env action,
  setup steps and e2e suite, so this PR's CI changes first run in the Demo deploy after merge; a person confirms
  that run is green.
- Branch envs never deploy LiveKit (`demo-deploy.yml:2-4`), so the PR records
  `docker build --platform linux/arm64 -f packages/virtual-assistant/Dockerfile-livekit packages/virtual-assistant`
  succeeding on 3.15 in the build sandbox (if the sandbox cannot run Docker, the PR says so and the first Demo
  deploy's image build is the proof).
- Image builds are reproducible for the uv step (same uv version on every build).

**Risks:**

- A native wheel (livekit, rpds-py, pydantic-core, onnxruntime-style deps of LiveKit) lacks cp315 aarch64 — mitigate
  by checking PyPI before the bump and holding only that image.
- Lambda `PYTHON_3_15` not available in a deploy region — mitigate by checking the CDK enum and the Lambda runtime
  list in us-east-1.

**Dependencies:** Unit 1 (Python platform: it re-locks the same projects and edits the same Dockerfiles; 3.15 must be
checked against the new closure), Unit 2 (JS majors: the branch env deploys with main's CDK CLI, which must be new
enough for aws-cdk-lib's schema 56), Unit 3 (managed knowledge base: it may add a repo-owned ingestion Lambda that
this unit moves to 3.15).

**Merge hotspots:** `packages/virtual-assistant/Dockerfile-*`, `packages/hotel-pms-simulation/Dockerfile-mcp`,
`.github/workflows/*.yml` (Unit 2 changes pnpm versions), infra constructs with Lambda runtimes (Unit 3 changes
`hotel_pms_stack.py`).

**Suggested steps:**

- Step 1: wheel availability check for 3.15 against the Unit 1 closure; Dockerfiles to 3.15 with pinned uv.
- Step 2: Lambda runtimes, bundling flags, cdk-nag notes, `.python-version`, classifier.
- Step 3: CI Python unified, configure-aws-credentials v6.3.3, `.github/dependabot.yml`, aws-cdk-lib refresh in
  `packages/infra/uv.lock`.

## Implementation Reference

> ⚠ **This section applies only after all units are defined, validated, and
> the HANDOFF phase is reached.** Ignore this section during decomposition.

When ready to implement this unit, create three implementation documents:

1. **`requirements.md`** — Full requirements using EARS notation
2. **`design.md`** — Technical design document
3. **`tasks.md`** — Implementation task breakdown with checkpoints

See the handoff reference for detailed instructions on each document.
