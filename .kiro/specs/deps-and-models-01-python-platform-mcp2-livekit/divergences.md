# Divergences: Python platform on mcp 2, LiveKit 1.9.7 and Nova 2.5 Sonic

## `CognitoAuth` blocked on event streams

- **Plan:** Move `CognitoAuth` from `httpx` to `httpx2` with no other change.
- **Found:** It set `requires_response_body = True`, so the HTTP client read each response to the end before returning
  it. On mcp 2, a Strands `Agent` opens a `subscriptions/listen` event stream that never ends, so creating the first
  agent of a chat session waited 15 seconds for a timeout.
- **Done:** Removed the setting; the auth flow reads only the status code. Agent creation against the local server went
  from 15.2 to 0.3 seconds. A unit test fails if auth reads the body.

## `cognito_mcp_client` yields two values

- **Plan:** Keep the public signature so callers do not change.
- **Found:** mcp 2 yields `(read, write)` and has no session-id callback to pass on.
- **Done:** The parameters are unchanged. The context yields the pair, and the callers that unpacked three values now
  unpack two.

## The knowledge-base tool is not called `retrieve`

- **Plan:** Assert that the server lists the `retrieve` tool.
- **Found:** The tool is `query_hotel_knowledge`; it calls the Bedrock `retrieve` API.
- **Done:** The test asserts `query_hotel_knowledge`, its parameters and the three prompt names. fastmcp 4 also adds
  parameter descriptions and `additionalProperties: false` to the tool's input schema.

## fastmcp 4 calls pypi.org at startup

- **Plan:** Pass host, `stateless_http` and the transport to `run()`.
- **Found:** `run()` prints a banner that checks pypi.org for a newer version.
- **Done:** `run()` also gets `show_banner=False`. `handler()` now starts the same HTTP server; it called `run()` with
  no transport, which means stdio.

## e2e would have ignored tool errors

- **Plan:** Port only the client connection in `e2e/hotel_e2e.py`.
- **Found:** `tool_json` read `getattr(result, "isError", False)`. mcp 2 names it `is_error`, so failed calls would
  have looked successful.
- **Done:** It reads `result.is_error`, and the offline tests use the new name.

## One more cap

- **Plan:** Three caps remain (mcp, botocore, aws-sdk-bedrock-runtime).
- **Found:** The dev dependency `bedrock-agentcore-starter-toolkit` stays at 0.3.3 (0.3.15 is out), as on `main`. Newer
  versions need a `botocore[crt]` whose `awscrt` conflicts with the `smithy-http<0.7` that livekit-plugins-aws brings.
- **Done:** Left as is and listed in the PR.

## Nothing reads `BEDROCK_MODEL_ID` in the voice agent

- **Plan:** Set the ECS task's `BEDROCK_MODEL_ID` to `amazon.nova-2-5-sonic` and keep the Nova 2 Sonic grant for rollback.
- **Found:** The agent picks the model in code and has never read the variable, so changing it does not roll back.
- **Done:** The variable is set as planned. The LiveKit README no longer lists it as a setting and says where the model is
  chosen. A rollback changes the factory call in `agent.py`.
