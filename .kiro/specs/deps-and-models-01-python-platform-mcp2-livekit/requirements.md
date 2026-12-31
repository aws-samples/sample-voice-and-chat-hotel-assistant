# Requirements: Python platform on mcp 2, LiveKit 1.9.7 and Nova 2.5 Sonic

Unit file: [`aidlc/sprints/deps-and-models/units/01-python-platform-mcp2-livekit.md`](../../../aidlc/sprints/deps-and-models/units/01-python-platform-mcp2-livekit.md).
The sprint has no `contracts.md`.

## Goal

Move the four Python uv projects that share the mcp major line (`packages/virtual-assistant`,
`packages/hotel-pms-simulation`, `packages/chatbot-messaging-backend`, `e2e`) to the newest dependency versions they
can share: mcp 2, LiveKit 1.9.7 with Nova 2.5 Sonic for voice, fastmcp 4 for the hotel MCP server, and every other
direct dependency at its latest compatible version. `packages/infra`'s own lock belongs to Unit 5 and is not touched,
except the ECS grant and `BEDROCK_MODEL_ID` in `livekit_ecs_construct.py` that the voice model change needs.

## Measurements (2026-12-31, scratch copies under `/tmp/u01-measure`, uv 0.13.9, Python 3.13)

- **Workspace resolves on mcp 2.** With `bedrock-agentcore>=1.30.0` (no extra), `livekit-agents[mcp]>=1.9.7,<2`,
  `livekit-plugins-aws[realtime]>=1.9.7`, the `aws_sdk_bedrock_runtime<0.13` line removed and
  `virtual-assistant-common` on `mcp>=2.2`, `uv lock --upgrade` resolves: mcp 2.3.0, livekit-agents 1.9.7,
  livekit-plugins-aws 1.9.7, strands-agents 1.72.0, bedrock-agentcore 1.30.0, strands-agents-evals 1.14.1,
  sse-starlette 5.0.1, boto3/botocore 1.44.23, aws-sdk-bedrock-runtime 0.12.0.
- **Remaining caps in that lock, with who imposes them:** mcp stays at 2.3.0 because strands-agents 1.72.0 requires
  `mcp<2.4` (2.4.1 is out). boto3/botocore stay at 1.44.23 because aiobotocore 3.11.0 (from livekit-plugins-aws)
  requires `botocore<1.44.24`. aws-sdk-bedrock-runtime stays at 0.12.0 because livekit-plugins-aws 1.9.7 requires
  `aws-sdk-transcribe-streaming<0.13`, which needs `smithy-http<0.7`, while aws-sdk-bedrock-runtime 0.13+ needs
  `smithy-http>=0.10`; forcing `>=0.13` fails to resolve. So the repo's own `<0.13` cap is redundant and can go, and
  livekit-plugins-aws 1.9.7 imports both the old and the new client names. livekit 2.0 exists only as betas.
- **AgentCore memory works on mcp 2 at import level.** In the mcp 2.3.0 environment these import:
  `bedrock_agentcore.BedrockAgentCoreApp`, `RequestContext`,
  `bedrock_agentcore.memory.integrations.strands.config.AgentCoreMemoryConfig`,
  `...session_manager.AgentCoreMemorySessionManager`, `strands.tools.mcp.MCPClient`, `livekit.agents.mcp`. The voice
  split fallback is not needed unless a runtime test shows otherwise.
- **mcp 2 API changes that hit this repo.** `mcp.client.streamable_http.streamablehttp_client` is gone; the new
  `streamable_http_client(url, *, http_client=None, terminate_on_close=True, max_sse_event_size=...)` takes no
  `headers`, `auth` or `httpx_client_factory` and expects an `httpx2.AsyncClient` (mcp 2 depends on `httpx2` 2.18.4,
  not `httpx`). The repo's `CognitoAuth` (`httpx.Auth`) and `RetryHTTPClient` (`httpx.AsyncClient`) are built on
  `httpx`; `httpx2` exposes the same names (`Auth`, `AsyncClient`, `AsyncHTTPTransport`, `Timeout`, `Request`,
  `Response`, `HTTPStatusError`). `mcp.server.FastMCP` is gone. `mcp.ClientSession` and `mcp.client.session.ClientSession` still import. Running the current suites against
  that lock: every test module in `virtual-assistant-common` (14) and `virtual-assistant-livekit` (4) that reaches
  `streamablehttp_client` fails to import, and `virtual-assistant-chat`'s conftest fails to load for the same reason.
- **hotel-pms-simulation and e2e resolve higher.** With `fastmcp>=4` and `mcp>=2.3`, hotel-pms-simulation locks
  fastmcp 4.2.12 and mcp 2.4.1; e2e with `mcp>=2.3` locks mcp 2.4.1. `chatbot-messaging-backend` re-locks with only
  minor bumps. fastmcp 4's `FastMCP()` no longer accepts `host`; host, port and `stateless_http` move to `run()`.
- **mcp 1 client to fastmcp 4 server works.** Main's e2e environment (mcp 1.30.0, `streamablehttp_client` with
  `headers=`) connected to a local fastmcp 4.2.12 server running `transport="streamable-http", stateless_http=True`
  and completed initialize, `list_tools`, `call_tool` and `get_prompt`. This was local HTTP, not through the
  AgentCore gateway.
- **Nova 2.5 Sonic.** `RealtimeModel.with_nova_sonic_2_5` in livekit-plugins-aws 1.9.7 takes the same arguments as
  `with_nova_sonic_2` (voice, temperature, top_p, max_tokens, tool_choice, region, turn_detection,
  generate_reply_timeout), types voice as `SONIC2_VOICES`, defaults to `tiffany`, and uses model
  `amazon.nova-2-5-sonic` with `modalities="mixed"`. The planning survey lists `amazon.nova-2-5-sonic` as an
  ON_DEMAND foundation model; a bidirectional stream call has not been made.

## Requirements

### 1. Shared workspace on mcp 2 and LiveKit 1.9.7

**User story:** As a maintainer, I want the `packages/virtual-assistant` workspace on mcp 2 and the newest stable
LiveKit, so that chat and voice share current libraries in one lock.

1. THE SYSTEM SHALL depend on plain `bedrock-agentcore` (no `[strands-agents]` extra) in
   `virtual-assistant-chat/pyproject.toml`.
2. THE SYSTEM SHALL require `livekit-agents[mcp]` and `livekit-plugins-aws[realtime]` at `>=1.9.7` (still `<2`
   for livekit-agents) and SHALL NOT list `aws_sdk_bedrock_runtime` as a direct dependency.
3. THE SYSTEM SHALL require `mcp>=2.2` in `virtual-assistant-common`.
4. WHEN `uv lock` runs in `packages/virtual-assistant` THE SYSTEM SHALL resolve mcp 2.x (2.3.0 today) and
   livekit-agents and livekit-plugins-aws at their newest stable release (1.9.7 today).
5. THE SYSTEM SHALL delete `packages/virtual-assistant/virtual-assistant-messaging-lambda/uv.lock` (a workspace
   member's lock that uv ignores).

### 2. virtual-assistant-common and the chat agent on mcp 2

**User story:** As a hotel guest using chat, I want the chat agent to keep its tools and memory after the upgrade, so
that nothing changes for me.

1. THE SYSTEM SHALL open authenticated MCP connections with mcp 2's `streamable_http_client`, passing the Cognito
   bearer token and the retry behaviour through an `httpx2.AsyncClient` instead of the removed `headers` argument.
2. WHEN the chat agent runs on AgentCore THE SYSTEM SHALL load MCP tools through `strands.tools.mcp.MCPClient` and
   AgentCore memory through `bedrock_agentcore.memory.integrations.strands` as it does today.
3. THE SYSTEM SHALL keep the prompt loader (`virtual_assistant_common/mcp/prompt_loader.py`) and
   `hotel_pms_operations.py` working on mcp 2's `ClientSession`.
4. WHEN the unit tests of `virtual-assistant-common` and `virtual-assistant-chat` run THE SYSTEM SHALL pass them.
5. IF the AgentCore memory integration fails on mcp 2 at runtime THEN THE SYSTEM SHALL move
   `virtual-assistant-livekit` into its own uv project and lock (keeping `virtual-assistant-common` as a path
   dependency), keep chat on mcp 1, and the PR SHALL say why.

### 3. Voice agent on LiveKit 1.9.7 and Nova 2.5 Sonic

**User story:** As a caller, I want the voice agent on Nova 2.5 Sonic with the same voice and behaviour, so that
calls use the current model.

1. WHEN a voice call starts THE SYSTEM SHALL create the session with `RealtimeModel.with_nova_sonic_2_5` and keep
   voice `tiffany`, the configured temperature, the configured turn detection, `tool_choice="auto"` and the MCP
   servers.
2. THE SYSTEM SHALL connect the LiveKit agent's MCP server (`hotel_pms_mcp_server.py`) with mcp 2's client API.
3. THE SYSTEM SHALL let the ECS task role invoke `amazon.nova-2-5-sonic` in `livekit_ecs_construct.py`, set the
   task's `BEDROCK_MODEL_ID` to it, and keep the Nova 2 Sonic grant for rollback.
4. THE SYSTEM SHALL install neither strands-agents nor bedrock-agentcore in the voice image
   (`Dockerfile-livekit` installs only `--package virtual-assistant-livekit`).
5. THE SYSTEM SHALL update the model names and log lines in the LiveKit agent and its README to Nova 2.5 Sonic.
6. WHEN the `virtual-assistant-livekit` unit tests run THE SYSTEM SHALL pass them.

### 4. Hotel MCP server on fastmcp 4

**User story:** As an MCP client (chat, voice, e2e), I want the hotel MCP server to serve the same tools and prompts
on fastmcp 4, so that clients see no change.

1. THE SYSTEM SHALL build the server in `hotel_pms_simulation/mcp/server.py` on `fastmcp.FastMCP` (fastmcp `>=4`)
   with mcp `>=2.3`, removing the `mcp<2` cap.
2. WHEN a client lists tools or prompts THE SYSTEM SHALL return the same tool names, parameters and prompt names as
   before, including the knowledge-base `retrieve` tool.
3. THE SYSTEM SHALL keep serving stateless streamable HTTP on `0.0.0.0` as AgentCore Runtime needs.
4. THE SYSTEM SHALL stay usable by an mcp 1 client (main's e2e uses mcp 1.30 in the PR's branch-env check).
5. WHEN the hotel-pms-simulation tests run THE SYSTEM SHALL pass them, including the MCP SSE/streamable paths.

### 5. e2e and chatbot-messaging-backend

**User story:** As a maintainer, I want the e2e client and the messaging backend on current libraries, so that no
project in the mcp family stays behind.

1. THE SYSTEM SHALL require `mcp>=2.3` in `e2e/pyproject.toml` and port `e2e/hotel_e2e.py` to
   `streamable_http_client` with an `httpx2.AsyncClient` carrying the bearer token.
2. THE SYSTEM SHALL re-lock `packages/chatbot-messaging-backend` at the latest compatible versions.

### 6. Latest compatible versions and stated caps

**User story:** As a maintainer, I want every direct dependency current and every remaining cap explained, so that
the next refresh knows what holds each one.

1. THE SYSTEM SHALL lock every direct dependency in the four owned lockfiles at the newest version the resolver
   accepts (`uv lock --upgrade`).
2. THE SYSTEM SHALL list each version cap that remains in the PR with the package that imposes it (at least: mcp <2.4
   by strands-agents, botocore <1.44.24 by aiobotocore, aws-sdk-bedrock-runtime 0.12 by livekit-plugins-aws).
3. THE SYSTEM SHALL add no new `# noqa`, skipped test or widened cap without a reason stated in the PR.

### 7. Verification and evidence

**User story:** As the person who merges, I want deploy and voice evidence from CI and from a named person, so that I
can merge without the factory deploying anything.

1. THE SYSTEM SHALL pass `build` and `Branch env: deploy + e2e` on the PR's last commit, including the e2e chat and
   PMS gateway tests.
2. THE PR SHALL record `docker build --platform linux/arm64 -f packages/virtual-assistant/Dockerfile-livekit
   packages/virtual-assistant` succeeding in the build sandbox, or say that the sandbox cannot run Docker and that the
   first Demo deploy's image build is the proof.
3. THE PR SHALL name the post-merge checks a person makes: Demo deploy green (its e2e run is the first run of this
   PR's e2e changes), and the ECS logs showing the voice agent connecting and the Nova 2.5 Sonic session opening.
4. THE SYSTEM SHALL NOT rely on the build agent deploying or reading AWS resources; its sandbox has Bedrock access
   only.

## Non-functional requirements

- **Security:** the bearer token stays in request headers built by the HTTP client and is never logged; the new IAM
  grant names one foundation model.
- **Compatibility:** the server stays wire-compatible with mcp 1 clients until main's e2e moves to mcp 2.

## Requirements Coverage Check: Unit 01 Python platform

| Source | Item | Covered | Notes |
|--------|------|---------|-------|
| User Story | Workspace lock with mcp >= 2.2, LiveKit 1.9.7, no `[strands-agents]` extra | ✅ | 1.1–1.4 |
| User Story | Voice image without strands-agents or bedrock-agentcore | ✅ | 3.4 |
| User Story | Voice call opens Nova 2.5 Sonic with current voice, temperature, turn detection, MCP tools; ECS role allowed | ✅ | 3.1–3.3 |
| User Story | Chat agent loads MCP tools and AgentCore memory on mcp 2 | ✅ | 2.1–2.4 |
| User Story | Hotel MCP server serves same tools and prompts on fastmcp 4 / mcp 2.3, incl. `retrieve` | ✅ | 4.1–4.2, 4.5 |
| User Story | Voice split fallback if AgentCore memory breaks on mcp 2 | ✅ | 2.5 (measurement says imports work) |
| User Story | Other direct deps at latest; PR lists each cap with its source | ✅ | 6.1–6.2 |
| NFR | `build` and `Branch env: deploy + e2e` pass on last commit | ✅ | 7.1 |
| NFR | arm64 LiveKit image build recorded pre-merge; post-merge voice check by a person | ✅ | 7.2–7.3 |
| NFR | PR's e2e changes first run in Demo deploy; person confirms | ✅ | 7.3 |
| NFR | No new noqa, skipped tests or widened caps without reason | ✅ | 6.3 |
| Risk | mcp 2 removed client APIs (`streamablehttp_client`) | ✅ | 2.1, 3.2, 5.1; measured |
| Risk | fastmcp 4 major release | ✅ | 4.1–4.5; `host` moved to `run()` measured |
| Risk | Nova 2.5 Sonic voice / turn-detection differ | ✅ | 3.1; measured same signature, `tiffany` valid |
| Risk | Main's mcp 1.30 e2e client vs PR's fastmcp 4 server | ✅ | 4.4; measured locally |
| Risk | sse-starlette 4 -> 5 | ✅ | 4.5 |
| Decision | Keep one workspace, drop extra, split voice only if AgentCore memory breaks (elaboration log Q2) | ✅ | 1.1, 2.5 |
| Decision | Factory has no deploy access; evidence from PR CI and a person after merge | ✅ | 7.1–7.4 |
| Decision | Unit owns four uv locks; infra lock is Unit 5's | ✅ | Goal; only the ECS grant touched |
| Decision | Pieces of the unit are "steps"; branch `feat/deps-and-models-01-python-platform-mcp2-livekit` | ✅ | tasks.md; plan.md branch line fixed in the spec PR |

Result: All covered ✅
