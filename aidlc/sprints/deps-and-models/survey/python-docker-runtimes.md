# Python / runtime dependency survey: sample-voice-and-chat-hotel-assistant @ 46d96a8

Method: `uv tree --outdated --depth 1 --frozen` and `uv lock --upgrade --dry-run --no-build` per uv root (uv 0.13.9), plus PyPI JSON metadata for the blockers. `git status` was clean afterwards, so no file changed. Date: 2026-12-30.

uv roots: `packages/virtual-assistant` (workspace: chat, common, livekit, messaging-lambda), `packages/hotel-pms-simulation`, `packages/infra`, `packages/chatbot-messaging-backend`, `e2e`. `packages/virtual-assistant/virtual-assistant-messaging-lambda/uv.lock` is a tracked leftover (last touched 39f80dd, 2026-04-06). uv never reads it, and `.github/workflows/weekly-deps.yml:95-96` already skips it. It can be deleted.

## 1. uv projects: direct dependencies

### packages/virtual-assistant (workspace lock)

| Item | File:line | Locked | Latest | Jump | Risk / notes |
|---|---|---|---|---|---|
| strands-agents | virtual-assistant-chat/pyproject.toml:10 | 1.70.0 | 1.71.0 | minor | `uv lock --upgrade` takes it. 1.71 needs mcp<2.4,>=1.23 |
| bedrock-agentcore[strands-agents] | virtual-assistant-chat/pyproject.toml:11 | 1.25.4 | 1.30.0 | minor | Taken by upgrade. Its strands extra pins **mcp<2.0** and pydantic<2.41.3. Needs boto3>=1.44.15 |
| bedrock-agentcore-starter-toolkit (dev) | virtual-assistant-chat/pyproject.toml:32 | 0.3.3 | 0.3.15 | patch (0.x) | **Held back.** `--upgrade-package` would take 0.3.15 but **downgrades livekit-plugins-aws 1.8.6 -> 1.7.1** through an awscrt 0.32 -> 0.36 conflict. Leave it, or drop it from dev deps |
| mcp | virtual-assistant-common/pyproject.toml:11, chat:12 | 1.30.0 | 2.4.1 | **major** | Blocked by bedrock-agentcore[strands-agents] (mcp<2) and strands-agents (mcp<2.4). mcp 2 removed `streamablehttp_client(headers=...)` and `mcp.server.FastMCP` |
| livekit-agents[mcp] | virtual-assistant-livekit/pyproject.toml:9 | 1.8.6 | 1.9.7 | minor | **Blocked.** The 1.9.x `[mcp]` extra needs **mcp>=2.2,<3**, which conflicts with the chat member's mcp<2 in the same workspace lock. The repo pins `<2` because 2.x removed AgentSession and JobProcess |
| livekit-plugins-aws[realtime] | virtual-assistant-livekit/pyproject.toml:10 | 1.8.6 | 1.9.7 | minor | Needs livekit-agents>=1.9.7, so it is blocked with livekit-agents |
| aws_sdk_bedrock_runtime | virtual-assistant-livekit/pyproject.toml:11 | 0.12.0 | 0.16.0 | 0.x minor (breaking) | Capped <0.13 because 0.13 removed AsyncBedrockRuntimeClient, which plugins-aws 1.8 imports. Check whether plugins-aws 1.9 still needs the cap |
| boto3 / botocore | several | 1.43.117 | 1.45.10 | minor | Upgrade only reaches **1.44.23**: aiobotocore 3.11 (from livekit-plugins-aws) pins botocore<1.44.24. The other roots are already on 1.45.x |
| fastapi | virtual-assistant-chat/pyproject.toml:15 | 0.168.4 | 0.170.7 | 0.x minor | No version range set. Taken by upgrade |
| pydantic | several | 2.14.4 | 2.14.4 | none | Already latest |
| aws-lambda-powertools | messaging-lambda/pyproject.toml:9 | 3.42.2 | 3.42.2 | none | Already latest |
| strands-agents-evals | chat/pyproject.toml:19 | 1.14.0 | 1.14.0 | none | |
| anyio, hypothesis, python-dotenv, autopep8 | | | | minor/patch | Routine |
| transitive: sse-starlette | | 4.0.1 | 5.0.1 | **major** (transitive) | Comes with `uv lock --upgrade` (through mcp). Check the MCP SSE paths |
| transitive: typer | | 0.29.5 | 0.33.0 | 0.x minor | |
| transitive: numpy | | 2.5.5 | 2.6.0 | minor | |

### packages/hotel-pms-simulation

| Item | File:line | Locked | Latest | Jump | Risk / notes |
|---|---|---|---|---|---|
| fastmcp | pyproject.toml:29 | 3.4.17 | 4.2.12 | **major** | Upgrade takes only 3.4.18. fastmcp 4 needs mcp>=2.3, which the repo's `mcp<2` cap blocks (line 30) |
| mcp | pyproject.toml:30 | 1.30.0 | 2.4.1 | **major** | Capped `<2` on purpose (mcp.server.FastMCP and streamablehttp_client were removed) |
| boto3 / botocore | :22 | 1.45.7 | 1.45.10 | patch | |
| aws-lambda-powertools[all] | :23 | 3.42.2 | 3.42.2 | none | The range floor `>=2.43.0` is stale but harmless |
| datamodel-code-generator (dev) | :122 | 0.116.0 | 0.118.0 | 0.x minor | |
| transitive: sse-starlette | | 4.0.1 | 5.0.1 | **major** | Comes with upgrade |
| classifier | pyproject.toml:18 | "Python :: 3.12" | n/a | n/a | Stale classifier. requires-python is >=3.13 and the runtime is 3.14 |

### packages/infra

| Item | File:line | Locked | Latest | Jump | Risk / notes |
|---|---|---|---|---|---|
| aws-cdk-lib | pyproject.toml:9 | 2.279.0 | 2.280.1 | minor | |
| aws-cdk-aws-bedrock-agentcore-alpha / lambda-python-alpha / bedrock-alpha | :10, :15 | 2.279.0a0 | 2.280.1a0 | minor (alpha) | Alpha APIs can break on any minor release |
| aws-cdk-cloud-assembly-schema (transitive) | | 55.7.0 | 56.4.0 | **major** | Moves with aws-cdk-lib. The CLI must be new enough (2.1153.0 is the latest) |
| cdk-nag | :12 | 2.38.2 | 3.1.0 | **major** | Blocked: cdklabs-generative-ai-cdk-constructs 0.1.323 (latest) pins cdk-nag<3 |
| cdklabs-generative-ai-cdk-constructs | :14 | 0.1.323 | 0.1.323 | none | |
| boto3 | :13 | 1.45.7 | 1.45.10 | patch | |
| .python-version | packages/infra/.python-version:1 | 3.13 | 3.15 | minor | The only .python-version in the repo. CI uses 3.14 for build and 3.13 for ci-checks |

### packages/chatbot-messaging-backend

| Item | File:line | Locked | Latest | Jump | Risk / notes |
|---|---|---|---|---|---|
| boto3 | pyproject.toml:10 | 1.45.7 | 1.45.10 | patch | |
| aws-lambda-powertools[parser] | :9 | 3.42.2 | 3.42.2 | none | |
| pydantic | :11 | 2.14.4 | 2.14.4 | none | |
| dev: autopep8, boto3-stubs-lite, python-dotenv | | | | patch/minor | |

### e2e

| Item | File:line | Locked | Latest | Jump | Risk / notes |
|---|---|---|---|---|---|
| mcp | e2e/pyproject.toml:9 | 1.30.0 | 2.4.1 | **major** | Capped `<2` (streamablehttp_client(headers=...) was replaced) |
| boto3 | :8 | 1.45.9 | 1.45.10 | patch | |
| sse-starlette (transitive) | | 5.0.0 | 5.0.1 | patch | |

requires-python is `>=3.13,<4` in every pyproject.

## 2. Dockerfiles

| Item | File:line | Current | Latest stable | Jump | Risk / notes |
|---|---|---|---|---|---|
| chat base (builder + runtime) | packages/virtual-assistant/Dockerfile-chat:4,55 | public.ecr.aws/docker/library/python:3.14-slim (floating tag, Debian) | 3.15-slim (3.15.3); 3.14 is at 3.14.11 | minor | Tag is not pinned by digest. Debian/glibc, so the musl wheel risk does not apply. cp315 manylinux aarch64 wheels exist for rpds-py 2026.12.2 and pydantic-core 2.50.5 |
| livekit base | packages/virtual-assistant/Dockerfile-livekit:4,55 | python:3.14-slim | 3.15-slim | minor | Same as chat. Check that livekit/livekit-rtc publish cp315 aarch64 wheels before moving to 3.15 |
| MCP server base | packages/hotel-pms-simulation/Dockerfile-mcp:4,44 | python:3.14-slim | 3.15-slim | minor | Same |
| uv in images | Dockerfile-chat:13-14, Dockerfile-livekit:13-14, Dockerfile-mcp (same pattern) | `curl https://astral.sh/uv/install.sh \| sh`, **unpinned** | uv 0.14.0 (repo host: 0.13.9) | minor (0.x) | Every build gets whatever uv is latest, so builds are not reproducible and depend on an unpinned remote script. Recommend `COPY --from=ghcr.io/astral-sh/uv:0.14.0` (or a digest) |
| Alpine images | n/a | none used | | | 3.15-alpine exists. The musl wheel risk is not relevant today |

## 3. CDK runtimes and platforms

| Item | File:line | Current | Latest | Jump | Risk / notes |
|---|---|---|---|---|---|
| Lambda runtime (all Python functions) | hotel_pms_stack.py:55; message_processing_construct.py:98; message_buffering_construct.py:118,137,152,167,182,197; messaging_backend_construct.py:194; agentcore_gateway.py:79; agentcore_runtime_url.py:40 | Runtime.PYTHON_3_14 | PYTHON_3_15 (in aws-cdk-lib since at least 2.279.0) | minor | Moving one needs the matching `--python-version 3.14` in the bundling commands changed too: chatbot-messaging-backend/project.json:73-74, messaging-lambda/project.json:67-69, hotel-pms-simulation/project.json:75-76 |
| Lambda architecture | same files | ARM_64 everywhere except agentcore_runtime_url.py:35-43 | | | `AgentCoreRuntimeUrlFn` sets no architecture, so it runs on x86_64. It uses inline code, so nothing breaks |
| Lambda bundling platform | project.json lines above | aarch64-manylinux_2_34, py 3.14 | | | Matches ARM_64 and PYTHON_3_14 |
| No Node.js Lambdas | n/a | none | | | |
| Stale cdk-nag suppression text | message_processing_construct.py:140; messaging_backend_construct.py:223 | "Python 3.13 ... latest available" | | | Wrong text; the code uses 3.14. Cosmetic |
| ECS task platform (LiveKit) | livekit_ecs_construct.py:249-251; image platform :131 | Fargate, ARM64, LINUX | | | |
| AgentCore runtime: chat agent | backend_stack.py:171-178 | AgentRuntimeArtifact.from_asset, LINUX_ARM64, ProtocolType.HTTP | | | |
| AgentCore runtime: MCP server | hotel_assistant_mcp_construct.py:57,68,82 | from_ecr_repository, LINUX_ARM64, ProtocolType.MCP | | | |
| aws-cdk-lib | packages/infra/pyproject.toml:9 | 2.279.0 (range >=2.233.0) | 2.280.1 | minor | |
| aws-cdk CLI | package.json:51 | 2.1152.0 (exact pin; needs node>=22) | 2.1153.0 | minor | package.json:82 says `node >=18.0.0`, but the CLI's engines field says >=22. Stale |

## 4. Python and Node versions in CI

| Item | File:line | Current | Notes |
|---|---|---|---|
| pr-build | .github/workflows/pr-build.yml:53 | python 3.14 (setup-uv v10.4.2, SHA-pinned); node 22 at :49 | |
| ci-checks | .github/workflows/ci-checks.yml:36 | python **3.13** | Differs from pr-build (3.14) and the runtimes (3.14) |
| weekly-deps | .github/workflows/weekly-deps.yml:87 | python 3.14; node 22 at :82; pnpm 10 at :78 | |
| Local dev | packages/infra/.python-version | 3.13 | The only .python-version file. The other packages follow uv's default within >=3.13 |

## Summary of what blocks the big moves

1. **mcp 2.x** is blocked by bedrock-agentcore[strands-agents] 1.30 (mcp<2) and strands-agents 1.71 (mcp<2.4). The same block stops livekit-agents/plugins-aws 1.9 (whose mcp extra needs >=2.2) and fastmcp 4 (needs mcp>=2.3).
2. **boto3 in the virtual-assistant workspace** is held at 1.44.x by aiobotocore 3.11 through livekit-plugins-aws.
3. **cdk-nag 3** is blocked by cdklabs-generative-ai-cdk-constructs (cdk-nag<3).
4. **Python 3.15** is available for the Lambda runtime, the slim images, and the main wheels (rpds-py, pydantic-core). Moving to it needs coordinated edits to the Runtime enum, the three project.json bundling commands, the Dockerfiles and CI. Check the livekit wheels first.
5. A plain `uv lock --upgrade` on each root is safe within current ranges: minor and patch updates, plus the transitive sse-starlette 4 -> 5 major jump.
