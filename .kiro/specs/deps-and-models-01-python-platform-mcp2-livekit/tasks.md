# Tasks: Python platform on mcp 2, LiveKit 1.9.7 and Nova 2.5 Sonic

Requirements: [requirements.md](requirements.md). Unit file:
[`aidlc/sprints/deps-and-models/units/01-python-platform-mcp2-livekit.md`](../../../aidlc/sprints/deps-and-models/units/01-python-platform-mcp2-livekit.md).
Branch: `feat/deps-and-models-01-python-platform-mcp2-livekit`.

## Autonomy contract

Work the tasks in order without asking, and tick each box as it finishes. Stop only for a decision that changes the
unit's scope (for example taking the voice split in 1.5) or for access you lack. Your sandbox can call Bedrock but
cannot deploy or read other AWS resources; deploy and e2e evidence comes from the PR's CI checks and, after merge,
from a person. When the code disagrees with this plan, create `divergences.md` next to this file (each entry as Plan,
Found, Done), fix it, and carry on.

## Done-check and where it runs

- **PR CI:** `build` (secret scan, lint, tests, infra synth) and `Branch env: deploy + e2e` pass on the PR's last
  commit. The branch env runs main's e2e suite (mcp 1.30 client) against this PR's fastmcp 4 server, so it is the
  mcp 1 to mcp 2 interop check. Branch envs do not deploy LiveKit.
- **Build sandbox:** the arm64 LiveKit image build (task 2.6), or a PR note that the sandbox cannot run Docker.
- **After merge, a person:** Demo deploy is green (the first run of this PR's e2e changes), and the voice agent's ECS
  logs show it connecting and the Nova 2.5 Sonic session opening.

Local checks for every group: in each changed package, `uv run ruff check --fix . && uv run ruff format .`, then
`pnpm exec nx run <project>:test` (projects: `virtual-assistant-common`, `virtual-assistant-chat`,
`virtual-assistant-livekit`, `hotel-pms-simulation`, `chatbot-messaging-backend`).

## Step 1: workspace re-lock, virtual-assistant-common and chat on mcp 2

Approach: mcp 2's `streamable_http_client(url, *, http_client=...)` takes no `headers`, `auth` or
`httpx_client_factory`; it takes a ready `httpx2.AsyncClient`. Build that client in `virtual-assistant-common` with
the Cognito auth and retry behaviour, by moving `CognitoAuth` and `RetryHTTPClient` from `httpx` to `httpx2` (same
class names). Keep the public `cognito_mcp_client(...)` signature so callers do not change. A client passed to
`streamable_http_client` replaces mcp's default one and its timeouts, so give every new `httpx2.AsyncClient` (here,
in 2.1 and in 3.5) explicit connect and read timeouts that match today's `timeout` and `sse_read_timeout` values.

- [x] 1.1 Edit the workspace pyprojects: plain `bedrock-agentcore>=1.30.0` in `virtual-assistant-chat`;
  `livekit-agents[mcp]>=1.9.7,<2` and `livekit-plugins-aws[realtime]>=1.9.7` in `virtual-assistant-livekit` with the
  `aws_sdk_bedrock_runtime<0.13` line removed; `mcp>=2.2` and `httpx2` in `virtual-assistant-common`. Run
  `uv lock --upgrade` in `packages/virtual-assistant` and confirm mcp 2.x and livekit 1.9.7 in `uv.lock`.
  _Requirements: 1.1–1.4, 6.1_
- [x] 1.2 Delete `packages/virtual-assistant/virtual-assistant-messaging-lambda/uv.lock`. _Requirements: 1.5_
- [x] 1.3 Port `virtual_assistant_common/cognito_mcp/` (`cognito_auth.py`, `cognito_mcp_client.py`) and
  `virtual_assistant_common/http/retry_client.py` to `httpx2` and `streamable_http_client`; check
  `hotel_pms_operations.py`, `mcp/prompt_loader.py` and `hotel_pms_mcp_client.py` against mcp 2's `ClientSession`.
  Update `tests/test_cognito_mcp_client.py`, `tests/test_cognito_mcp_retry.py` and any other test that patches the
  old names. _Requirements: 2.1, 2.3_
- [x] 1.4 Run the chat agent's tests and fix what mcp 2 or strands-agents 1.72 breaks in `agent_factory.py` and
  `agent.py` (MCP tools via `strands.tools.mcp.MCPClient`, memory via
  `bedrock_agentcore.memory.integrations.strands`). _Requirements: 2.2, 2.4_
- [x] 1.5 If AgentCore memory fails on mcp 2 at runtime (not just a test fixture to update), stop and report: the
  fallback (voice in its own uv project, chat on mcp 1) changes the unit's scope. Otherwise skip. _Requirements: 2.5_
- [x] 1.6 Checkpoint: ruff clean, and `nx run virtual-assistant-common:test` and `nx run virtual-assistant-chat:test`
  pass. Commit. _Requirements: 2.4_

## Step 2: LiveKit agent on 1.9.7 with Nova 2.5 Sonic

Approach: `RealtimeModel.with_nova_sonic_2_5` takes the same arguments as `with_nova_sonic_2`; swap the call and keep
the arguments. In infra, add a grant next to the existing ones and keep Nova 2 for rollback.

- [x] 2.1 Port `virtual_assistant_livekit/hotel_pms_mcp_server.py` to `streamable_http_client` with an
  `httpx2.AsyncClient` (or the common helper from 1.3). Update `tests/test_hotel_pms_mcp_server.py`.
  _Requirements: 3.2_
- [x] 2.2 In `virtual_assistant_livekit/agent.py`, replace `RealtimeModel.with_nova_sonic_2(...)` with
  `with_nova_sonic_2_5(...)`, keeping `voice="tiffany"`, temperature, turn detection and `tool_choice="auto"`; update
  the log lines and comments to Nova 2.5 Sonic. Update `tests/test_model_configuration.py`. _Requirements: 3.1, 3.5_
- [x] 2.3 In `packages/infra/stack/stack_constructs/livekit_ecs_construct.py`, grant
  `BedrockFoundationModel("amazon.nova-2-5-sonic")` invoke to the task role, keep the Nova 2 Sonic grant, and set
  `BEDROCK_MODEL_ID` to `amazon.nova-2-5-sonic`. Do not change `packages/infra/uv.lock`. _Requirements: 3.3_
- [x] 2.4 Fix the model names in `virtual-assistant-livekit/README.md` (it still says `amazon.nova-sonic-v1:0`).
  _Requirements: 3.5_
- [x] 2.5 Confirm the voice image installs neither strands-agents nor bedrock-agentcore:
  `uv tree --package virtual-assistant-livekit --frozen` lists neither (`Dockerfile-livekit` syncs only that
  package). _Requirements: 3.4_
- [x] 2.6 Run `docker build --platform linux/arm64 -f packages/virtual-assistant/Dockerfile-livekit
  packages/virtual-assistant` and keep the result for the PR body. If the sandbox cannot run Docker, note it for the
  PR. _Requirements: 7.2_
- [x] 2.7 One Bedrock call from the sandbox: open a Nova 2.5 Sonic bidirectional stream (session start, a short text
  or audio turn, session end) with the locked livekit-plugins-aws, and record whether it answered. If the sandbox
  role is denied, record that. _Requirements: 3.1_
- [x] 2.8 Checkpoint: ruff clean; `nx run virtual-assistant-livekit:test` passes; `pnpm exec nx run infra:synth`
  passes (cdk-nag clean). Commit. _Requirements: 3.6_

## Step 3: hotel MCP server on fastmcp 4, e2e and messaging backend, PR

Approach: replace `from mcp.server import FastMCP` with `from fastmcp import FastMCP`. fastmcp 4's constructor no
longer takes `host` or `stateless_http`; pass `host="0.0.0.0"`, `stateless_http=True` and the transport to `run()`.
Tool and prompt decorators keep their names.

- [x] 3.1 In `packages/hotel-pms-simulation/pyproject.toml`, require `fastmcp>=4` and `mcp>=2.3` (remove the `<2`
  cap and its comment); `uv lock --upgrade`. _Requirements: 4.1, 6.1_
- [x] 3.2 Port `hotel_pms_simulation/mcp/server.py` to fastmcp 4 as above. Leave the `retrieve` tool's Bedrock call as
  it is (Unit 3 changes it). _Requirements: 4.1, 4.3_
- [x] 3.3 Add or extend a test in `tests/test_mcp_server.py` that lists tools and prompts through an in-memory
  fastmcp client and asserts the same tool names, parameters and prompt names as before, including `retrieve`.
  Update `tests/post_deploy/mcp_gateway_utils.py` and `test_mcp_runtime_integration.py` to mcp 2's client.
  _Requirements: 4.2, 4.5_
- [x] 3.4 Check mcp 1 interop locally: start the ported server with `transport="streamable-http"` and connect with
  an mcp 1.30 client (main's `e2e` environment, `streamablehttp_client(url, headers=...)`): initialize, `list_tools`,
  `get_prompt`. Record the result for the PR. _Requirements: 4.4_
- [x] 3.5 In `e2e/pyproject.toml`, require `mcp>=2.3` (remove the cap and comment), re-lock, and port
  `e2e/hotel_e2e.py` to `streamable_http_client` with an `httpx2.AsyncClient` carrying the bearer token.
  _Requirements: 5.1_
- [x] 3.6 `uv lock --upgrade` in `packages/chatbot-messaging-backend`. _Requirements: 5.2_
- [x] 3.7 Run `uv lock --upgrade` once more in all four projects and write down each version cap still in force and
  the package that imposes it (expected: mcp <2.4 by strands-agents in the workspace; botocore <1.44.24 by
  aiobotocore; aws-sdk-bedrock-runtime 0.12 by livekit-plugins-aws). If this changes a lock, repeat 2.5, 2.6, 2.7
  and 3.4 so the PR's evidence matches the committed versions. _Requirements: 6.1, 6.2_
- [x] 3.8 Checkpoint: `pnpm exec nx run-many -t lint`, `pnpm exec nx run-many -t test`, `pnpm exec nx run
  infra:synth`, and the gitleaks branch scan from CONTRIBUTING.md all pass. Confirm no new `# noqa`, skipped test or
  widened cap without a reason. Commit and push the branch. _Requirements: 6.3_
- [ ] 3.9 Open the PR to `main` (not a draft). In the body: the caps list (3.7), the arm64 image result (2.6), the
  Nova 2.5 Sonic call (2.7), the interop result (3.4), and the post-merge checks for a person (Demo deploy green; ECS
  logs show the voice agent connecting and the Nova 2.5 Sonic session opening). Run the gitleaks scan before every
  push. Wait for `build` and `Branch env: deploy + e2e` on the last commit and for both `AI review:` lanes; fix each
  real finding with a new commit or reply why it does not hold. _Requirements: 7.1–7.4_

## Findings

- 1.3: mcp 2's `streamable_http_client` yields `(read, write)` with no session-id callback, so `cognito_mcp_client`
  yields a pair too. See [divergences.md](divergences.md).
- 1.4: `CognitoAuth` read whole response bodies, which delayed the first agent of every chat session by 15 seconds on
  mcp 2. Fixed; see divergences.md.
- 1.5: skipped. `AgentCoreMemorySessionManager` saved and restored a conversation on mcp 2.3.0 with a live Nova 2 Lite
  model and stubbed AgentCore Memory APIs. The branch env's chat test covers the real service.
- 2.6: the sandbox has no Docker. The Dockerfile's final `uv sync` passed there on arm64 with Python 3.14, the agent
  imported, and neither strands-agents nor bedrock-agentcore was installed. The image build itself is still unproven.
- 2.7: Nova 2.5 Sonic answered with text and 3.5 seconds of audio. It needs a running audio input stream: a text turn
  with no audio input times out.
- 3.3: the hotel MCP server's knowledge-base tool is `query_hotel_knowledge`; `retrieve` is the Bedrock API it calls.
- 3.5: mcp 2 renames result attributes to snake case, so `e2e/hotel_e2e.py` had to read `is_error`. See divergences.md.
- 3.7: one more cap than expected: `bedrock-agentcore-starter-toolkit` (dev) stays at 0.3.3. See divergences.md.
