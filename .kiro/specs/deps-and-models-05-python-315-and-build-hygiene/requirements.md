# Requirements: Python 3.15 and build hygiene

Unit file: [`aidlc/sprints/deps-and-models/units/05-python-315-and-build-hygiene.md`](../../../aidlc/sprints/deps-and-models/units/05-python-315-and-build-hygiene.md).
The sprint has no `contracts.md`. Decisions: [`elaboration-log.md`](../../../aidlc/sprints/deps-and-models/elaboration-log.md).

## Goal

Run every Python runtime the repo controls on 3.15, install uv in the Dockerfiles from a pinned image instead of a
remote script, and refresh the CDK libraries in `packages/infra`.

The unit's `.github/` changes (CI Python 3.15, `aws-actions/configure-aws-credentials` v6.3.3 and
`.github/dependabot.yml`) merged to main in #122, a maintainer's PR, because the factory's token cannot push
`.github/workflows/` (decision: owner, 2026-12-31). The factory's PR leaves `.github/` unchanged.

## Measurements (main at a76758a, after Units 01-03 merged, 2026-12-31)

The `.github/` rows below describe main before #122, which has since moved them to 3.15 and v6.3.3 and added
`.github/dependabot.yml`.

Python 3.14 or 3.13 is named in these places (`git grep`):

| Place | Count | Current |
|---|---|---|
| `FROM public.ecr.aws/docker/library/python:*-slim` in `Dockerfile-chat`, `Dockerfile-livekit`, `Dockerfile-mcp` | 6 (builder and final stage each) | 3.14 |
| `_lambda.Runtime.PYTHON_3_14` in `packages/infra/stack` | 12 sites, 13 functions | 3.14 |
| `--python-version` in `chatbot-messaging-backend`, `virtual-assistant-messaging-lambda`, `hotel-pms-simulation` `project.json` | 7 flags in 3 files | 3.14 |
| `--target-python-version` of `generate-models` in `hotel-pms-simulation/project.json` | 1 | 3.14 |
| `python-version` of `astral-sh/setup-uv` in `pr-build.yml`, `weekly-deps.yml`, `.github/actions/synth` | 3 | 3.14 |
| `python-version` of `astral-sh/setup-uv` in `ci-checks.yml`, `.github/actions/deploy-env` | 2 | 3.13 |
| `packages/infra/.python-version` | 1 | 3.13 |
| `Programming Language :: Python :: 3.12` classifier in `hotel-pms-simulation/pyproject.toml` | 1 | 3.12 |
| `assert function["Runtime"] == "python3.14"` in `packages/infra/tests/test_knowledge_base.py:127` | 1 | 3.14 |

The 13 functions: `HotelPmsApiHandler`, `MessageProcessorLambda`, the six message-buffering functions,
`IngestionOnEvent` and `IngestionIsComplete` (one `_ingestion_function` helper, added by Unit 03),
the messaging-backend handler, `GatewayResponseInterceptor` and `AgentCoreRuntimeUrlFn`. The plan's count of 11
predates Unit 03.

Availability:

- Lambda lists `python3.15` (Amazon Linux 2023) as a supported runtime
  ([Lambda runtimes](https://docs.aws.amazon.com/lambda/latest/dg/lambda-runtimes.html)); every supported runtime
  supports arm64.
- `aws-cdk-lib` 2.279.0 (locked) and 2.280.1 (latest) both define `Runtime.PYTHON_3_15`.
- `public.ecr.aws/docker/library/python:3.15-slim` has a `linux/arm64` image; it runs Python 3.15.3.
- Every locked package with native wheels in the five uv locks (`e2e`, `chatbot-messaging-backend`,
  `hotel-pms-simulation`, `infra`, `virtual-assistant`) has a manylinux aarch64 wheel that installs on CPython 3.15
  (tag `cp315`, `abi3` or `py3-none`). The only exception is `pywin32`, which is Windows-only. Checked wheels
  include `livekit` 1.3.0 (`py3-none-manylinux_2_28_aarch64`), `livekit_blingfire` 1.2.1, `numpy` 2.6.0, `pydantic_core` 2.50.5 and `rpds_py` 2026.12.2.
- `datamodel-code-generator` 0.118.0 (locked) accepts `--target-python-version 3.15`.
- A scratch copy of `packages/virtual-assistant` with `Dockerfile-livekit` on `python:3.15-slim` and uv from
  `COPY --from=ghcr.io/astral-sh/uv:0.14.0` built with
  `docker build --platform linux/arm64 -f Dockerfile-livekit .` (exit 0, 2 min). In the image,
  `import livekit.agents, livekit.plugins.aws` ran on Python 3.15.3.

CDK:

- `uv lock --upgrade` in `packages/infra` moves `aws-cdk-lib` 2.279.0 to 2.280.1, the three alpha packages
  (`lambda-python`, `bedrock-agentcore`, `bedrock`) to 2.280.1a0 and `aws-cdk-cloud-assembly-schema` 55.7.0 to 56.4.0,
  plus patch releases of boto3, attrs, autopep8 and python-dotenv.
- The CDK CLI on main is `aws-cdk` 2.1153.0 (Unit 02). Its bundled cloud-assembly schema is revision 56, so it reads
  what aws-cdk-lib 2.280.1 writes.
- `cdk-nag` stays at 2.38.2 although 3.1.0 is out: `cdklabs-generative-ai-cdk-constructs` 0.1.323 holds it. A cdk-nag
  major is not in this unit.
- cdk-nag's `AwsSolutions-L1` rule passes when a function's runtime is the newest of its family in the
  `Runtime.ALL` list of the installed aws-cdk-lib (`LambdaLatestVersion.ts`). With `PYTHON_3_15` the newest Python
  in 2.280.1, the repo's own functions pass the rule on 3.15 without a suppression.
- Of the 15 `AwsSolutions-L1` suppressions, 7 are on the repo's own functions (`hotel_pms_stack.py:72`,
  `message_processing_construct.py:139`, `message_buffering_construct.py:335`, `knowledge_base_construct.py:194`,
  `messaging_backend_construct.py:222`, `agentcore_gateway.py:165`, `agentcore_runtime_url.py:55`). Their notes say
  3.13 or 3.14 is "the latest", or that the move is "a separate change". The other 8 sit on handlers that CDK
  provides (`BucketDeployment`, `DeployTimeSubstitutedFile`, the custom-resource singleton, the `cr.Provider`
  framework).

uv and Actions:

- All three Dockerfiles install uv with `curl -LsSf https://astral.sh/uv/install.sh` and put `/root/.local/bin` on
  `PATH`. The newest uv is 0.14.0; `ghcr.io/astral-sh/uv:0.14.0` has index digest
  `sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f`.
- `aws-actions/configure-aws-credentials` is pinned at v6.3.0 (`e1253824…`) in `branch-env-destroy.yml`,
  `branch-env-reaper.yml`, `ai-review-lane.yml` and twice in `.github/actions/deploy-env`. v6.3.3 is the newest
  release; its tag points at commit `789683517d297d8e6dae7a179e3ab5483a61a739`.
- No `.github/dependabot.yml` exists. Composite actions live in `.github/actions/deploy-env` and
  `.github/actions/synth`.

## Requirements

### 1. Python 3.15 everywhere the repo sets the version

**User story:** As a maintainer, I want images, Lambdas, bundling and CI on one Python, so that a wheel built in one
place runs in the others.

- THE SYSTEM SHALL use `python:3.15-slim` in both stages of `Dockerfile-chat`, `Dockerfile-livekit` and
  `Dockerfile-mcp`.
- THE SYSTEM SHALL set `Runtime.PYTHON_3_15` on all 13 repo-owned Lambda functions.
- THE SYSTEM SHALL bundle every Lambda package with `--python-version 3.15`.
- THE SYSTEM SHALL generate the hotel PMS models with `--target-python-version 3.15`, and SHALL commit
  `api_models.py` as `generate-models` writes it.
- THE SYSTEM SHALL use Python 3.15 in `packages/infra/.python-version`. The CI `setup-uv` steps moved to 3.15 in
  PR #122.
- THE SYSTEM SHALL list `Programming Language :: Python :: 3.15` in place of the 3.12 classifier in
  `hotel-pms-simulation/pyproject.toml`.
- THE SYSTEM SHALL keep `requires-python = ">=3.13,<4"` in every `pyproject.toml`, so the locks stay valid and the
  workspaces still install on 3.13 and 3.14.
- WHEN `git grep -nE "3[._]1[34]"` runs over Dockerfiles, `packages/infra/stack`, `packages/infra/tests`,
  `project.json` files and `.python-version` THE SYSTEM SHALL match no Python version setting.

### 2. A missing wheel holds only the image that needs it

- IF a package in an image's lock closure has no wheel that installs on CPython 3.15 for `linux/arm64` glibc (tag
  `cp315`, `abi3`, `py3-none-manylinux…_aarch64` or `py3-none-any`) THEN
  THE SYSTEM SHALL keep that image on 3.14, and the PR SHALL name the package and version.
- IF the same holds for a Lambda bundle THEN THE SYSTEM SHALL keep that bundle and its functions on 3.14, with the
  same note in the PR.

### 3. uv from a pinned image

**User story:** As a maintainer, I want the image build to fetch a known uv, so that builds repeat and no remote
script runs during the build.

- THE SYSTEM SHALL install uv in each Dockerfile with
  `COPY --from=ghcr.io/astral-sh/uv:<version>@sha256:<index digest> /uv /uvx /bin/`, using the same version and
  digest in all three files.
- THE SYSTEM SHALL contain no `astral.sh/uv/install.sh` and no `/root/.local/bin` `PATH` entry in any Dockerfile.

### 4. cdk-nag runtime notes match the code

**User story:** As a reviewer, I want each runtime suppression to be true, so that a real finding is not hidden.

- THE SYSTEM SHALL remove the `AwsSolutions-L1` suppression from each of the 7 repo-owned functions, because they
  pass the rule on 3.15. The other suppressions on those functions stay.
- THE SYSTEM SHALL keep the `AwsSolutions-L1` suppressions on CDK-provided handlers, each with a reason that names
  the CDK construct that sets the runtime.
- WHEN `packages/infra` synthesizes with cdk-nag THE SYSTEM SHALL report no unsuppressed error.

### 5. CDK libraries refreshed

- THE SYSTEM SHALL lock `aws-cdk-lib` 2.280.1 or later, and the `lambda-python`, `bedrock-agentcore` and `bedrock`
  alpha packages at the matching `a0` release, in `packages/infra/uv.lock` (`uv lock --upgrade`).
- WHEN `Branch env: deploy + e2e` deploys with main's CDK CLI (2.1153.0) THE SYSTEM SHALL deploy without a
  cloud-assembly schema error.

### 6. `.github/` stays out of the factory's PR

- THE SYSTEM SHALL leave `.github/` unchanged in the factory's PR. CI Python 3.15, configure-aws-credentials v6.3.3
  (`789683517d29…`, every use) and `.github/dependabot.yml` (`github-actions` only, `/` and `/.github/actions/*`,
  weekly, 7-day cooldown) merged in #122.
- IF the factory finds a `.github/` change it needs THEN it SHALL comment on its issue naming the file and the
  change, and SHALL go on with every task that does not depend on that change. It SHALL not push the change or put
  a patch in its PR.

### 7. Docs name the runtime the code uses

- THE SYSTEM SHALL update the Python versions in `README.md` (the `uv python install` line) and
  `documentation/architecture.md` (the Lambda runtime lines) to 3.15. The "Python 3.13+" minimums stay, because
  `requires-python` stays.

### 8. The plan's branch line

- THE SYSTEM SHALL name this unit's branch `feat/deps-and-models-05-python-315-and-build-hygiene` in `plan.md` (the
  Unit 5 entry and the branch-naming table), per CONTRIBUTING.md's branch names. The spec PR makes this change.

## Non-functional requirements

- **NFR-1 CI:** `build` and `Branch env: deploy + e2e` pass on the PR's last commit. Branch env builds the chat and
  MCP images from this PR's Dockerfiles, so those two images on 3.15 are proven there.
- **NFR-2 LiveKit image:** branch envs never deploy LiveKit (`demo-deploy.yml:2-4`). The PR records
  `docker build --platform linux/arm64 -f packages/virtual-assistant/Dockerfile-livekit packages/virtual-assistant`
  passing on the final Dockerfile. The factory sandbox has no Docker (Unit 01 finding), so in that case the PR says
  so, and the first Demo deploy's image build is the proof.
- **NFR-3 Evidence after merge:** the Demo deploy after merge is the first full run on 3.15 runtimes, LiveKit
  included. @jstrunk confirms that run is green.
- **NFR-4 Reproducible uv:** every image build uses the same uv binary (Requirement 3).

## Requirements Coverage Check — Unit 05

| Source | Item | Covered | Notes |
|--------|------|---------|-------|
| User Story | Every repo-owned Lambda, container and CI Python step on 3.15; bundling with `--python-version 3.15` | ✅ | Req 1; CI steps in PR #122 |
| User Story | uv from a pinned image tag or digest, not a remote script | ✅ | Req 3 |
| User Story | Weekly Dependabot PR updating the SHA and its version comment | ✅ | PR #122 (Req 6) |
| User Story | L1 suppressions only where an upstream library sets the runtime, reason naming it; repo-owned notes state 3.15 | ✅ | Req 4; repo-owned suppressions removed instead of reworded, since the rule passes on 3.15 |
| User Story | Missing cp315 wheel keeps that image on 3.14, PR names the package | ✅ | Req 2; measured: no gap today |
| NFR | `build` and `Branch env: deploy + e2e` green; Demo deploy confirmed by a person | ✅ | NFR-1, NFR-3 |
| NFR | arm64 LiveKit build recorded, or Demo deploy as proof | ✅ | NFR-2 |
| NFR | Same uv version on every build | ✅ | NFR-4 |
| Risk | Native wheel lacks cp315 aarch64 | ✅ | Measured over all five locks; Req 2 |
| Risk | `PYTHON_3_15` missing from CDK or Lambda | ✅ | Measured: in aws-cdk-lib 2.279.0 and 2.280.1; Lambda lists python3.15 |
| Description | aws-cdk-lib and alpha refresh, schema 55 -> 56, CLI from Unit 02 | ✅ | Req 5; CLI 2.1153.0 reads schema 56 |
| Description | configure-aws-credentials v6.3.3 by SHA | ✅ | PR #122 (Req 6) |
| Description | Stale 3.12 classifier | ✅ | Req 1 |
| Decision | Keep upstream-owned L1 suppressions (Question 4) | ✅ | Req 4 |
| Decision | Dependabot for Actions, weekly | ✅ | PR #122 (Req 6) |
| Decision | Factory has no deploy access; evidence from PR CI or a named person after merge | ✅ | NFR-1 to NFR-3 |
| Decision | Workflow changes go in a maintainer PR, not a patch in the factory PR (owner, 2026-12-31) | ✅ | Req 6, PR #122 |
| Decision | Branch `feat/deps-and-models-05-...` per CONTRIBUTING.md | ✅ | Req 8 |

Result: All covered ✅
