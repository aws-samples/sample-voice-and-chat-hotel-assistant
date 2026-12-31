# Unit: Python platform — mcp 2, LiveKit 1.9.7, Nova 2.5 Sonic

Before merging this unit, run unit-completion.

**Description:** Move the Python services to the newest dependency versions they can share. In the
`packages/virtual-assistant` uv workspace, replace `bedrock-agentcore[strands-agents]` with plain `bedrock-agentcore`
(the extra is the only mcp<2 cap; strands-agents allows `mcp>=1.23,<2.4`), raise `livekit-agents[mcp]` and
`livekit-plugins-aws[realtime]` to >=1.9.7, drop the `aws_sdk_bedrock_runtime<0.13` cap, and re-lock (resolver
check: mcp 2.3.0, livekit 1.9.7, strands-agents 1.71.0, bedrock-agentcore 1.30.0). Port `virtual-assistant-common`,
the chat agent and the LiveKit agent to mcp 2. Switch the voice agent to Nova 2.5 Sonic
(`RealtimeModel.with_nova_sonic_2_5`, model `amazon.nova-2-5-sonic`) and grant it in
`livekit_ecs_construct.py`. Move `hotel-pms-simulation` to fastmcp 4 / mcp 2.3 and lift the `mcp<2` caps there and
in `e2e`. Refresh every other direct Python dependency to its latest compatible version in the four lockfiles this
unit owns (`packages/virtual-assistant`, `packages/hotel-pms-simulation`, `packages/chatbot-messaging-backend`,
`e2e`). Delete the unused member lockfile `packages/virtual-assistant/virtual-assistant-messaging-lambda/uv.lock`.

**Bounded Context Rationale:** These four uv projects share the mcp major line: the chat agent, the voice agent and
the e2e client all talk to the hotel MCP server, and `virtual-assistant-common` is shared by chat and voice. Moving
mcp in one place and not the others breaks the client/server pair, so they move together. `packages/infra` has its
own lock and is left to Unit 5.

**User Stories:**

- THE SYSTEM SHALL resolve `packages/virtual-assistant/uv.lock` with mcp >= 2.2, livekit-agents and
  livekit-plugins-aws at the newest stable release (1.9.7 at planning time), and without the
  `bedrock-agentcore[strands-agents]` extra.
- THE SYSTEM SHALL NOT install strands-agents or bedrock-agentcore in the LiveKit voice image (`Dockerfile-livekit`
  installs only `--package virtual-assistant-livekit`).
- WHEN a voice call starts THE SYSTEM SHALL open the Nova 2.5 Sonic realtime session (`amazon.nova-2-5-sonic`) with
  the current voice, temperature, turn detection and MCP tools, and the ECS task role SHALL be allowed to invoke it.
- WHEN the chat agent runs on AgentCore THE SYSTEM SHALL load MCP tools and AgentCore memory as today under mcp 2.
- WHEN a client calls the hotel MCP server THE SYSTEM SHALL serve the same tools and prompts on fastmcp 4 / mcp 2.3,
  including the knowledge-base `retrieve` tool.
- IF the AgentCore memory integration (`bedrock_agentcore.memory.integrations.strands`) does not work on mcp 2 THEN
  THE SYSTEM SHALL move `virtual-assistant-livekit` into its own uv project with its own lock (keeping
  `virtual-assistant-common` as a path dependency) so voice gets LiveKit 1.9.7 and chat stays on mcp 1, and the PR
  SHALL say why.
- THE SYSTEM SHALL keep every other direct dependency in the four owned lockfiles at its latest version that the
  resolver accepts, and the PR SHALL list each remaining cap with the package that imposes it (for example boto3 held
  below 1.44.24 by aiobotocore).

**NFRs:**

- `build` and `Branch env: deploy + e2e` pass on the PR's last commit, including the e2e chat and PMS gateway tests.
- Branch envs never deploy LiveKit (`demo-deploy.yml:2-4`, `backend_stack.py:414-415`), so before merge the PR
  records `docker build --platform linux/arm64 -f packages/virtual-assistant/Dockerfile-livekit
  packages/virtual-assistant` succeeding in the build sandbox (if the sandbox cannot run Docker, the PR says so and
  the first Demo deploy's image build is the proof). After merge a person checks the Demo deploy's voice agent
  (agent connects and the Nova 2.5 Sonic session opens, from ECS logs) as the unit's post-merge check.
- `Branch env: deploy + e2e` runs main's e2e suite, so this PR's e2e changes first run in the Demo deploy after
  merge; a person confirms that run is green.
- No new `# noqa`, skipped tests or widened version caps without a stated reason in the PR.

**Risks:**

- mcp 2 removed client APIs the code uses (Dependabot #74 showed `ImportError: streamablehttp_client`) — mitigate by
  porting imports to the mcp 2 names and running the unit and e2e suites; fall back to the voice split above.
- fastmcp 4 is a major release — mitigate by running the hotel-pms-simulation tests and the e2e MCP gateway tests.
- Nova 2.5 Sonic voice names or turn-detection options differ from Nova 2 Sonic — mitigate by reading
  `with_nova_sonic_2_5` in livekit-plugins-aws 1.9.7 and keeping the current voice if it still exists.
- Main's e2e client (mcp 1.30) must talk to the PR's fastmcp 4 / mcp 2.3 server in the PR's own branch-env check —
  mitigate by keeping the server wire-compatible with mcp 1 clients; if it is not, the PR shows the failing pair and
  the person decides how to land it.
- `sse-starlette` 4 -> 5 comes in transitively — mitigate by exercising the MCP SSE paths in tests.

**Dependencies:** None (foundational unit)

**Merge hotspots:** `packages/hotel-pms-simulation/hotel_pms_simulation/mcp/server.py` (certain conflict: Unit 3
changes the `retrieve` call), `packages/infra/stack/stack_constructs/livekit_ecs_construct.py` (Unit 5 changes runtimes nearby),
`packages/virtual-assistant/Dockerfile-*` (Unit 5 changes the base image and uv install).

**Suggested steps:**

- Step 1: workspace re-lock (drop the extra, LiveKit 1.9.7, drop the aws_sdk cap), port `virtual-assistant-common`
  and the chat agent to mcp 2, unit tests green.
- Step 2: LiveKit agent on 1.9.7 with Nova 2.5 Sonic, ECS grant and `BEDROCK_MODEL_ID`, LiveKit README fixed.
- Step 3: hotel-pms-simulation on fastmcp 4, `e2e` and `chatbot-messaging-backend` re-locked, member lockfile removed;
  open the PR and get `Branch env: deploy + e2e` green.

## Implementation Reference

> ⚠ **This section applies only after all units are defined, validated, and
> the HANDOFF phase is reached.** Ignore this section during decomposition.

When ready to implement this unit, create three implementation documents:

1. **`requirements.md`** — Full requirements using EARS notation
2. **`design.md`** — Technical design document
3. **`tasks.md`** — Implementation task breakdown with checkpoints

See the handoff reference for detailed instructions on each document.
