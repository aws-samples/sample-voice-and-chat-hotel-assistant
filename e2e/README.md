# End-to-end tests

These tests call a deployed hotel assistant: `HotelPmsStack` and `VirtualAssistantStack`, with the simulated
messaging backend (no EUM Social context). CI runs them after every demo and branch environment deploy. They are
a separate uv project and not part of the Python workspaces under `packages/`.

| File | Checks |
| --- | --- |
| `test_auth.py` | The PMS REST API, the messaging API and the Gateway MCP endpoint refuse calls without a token; the PMS API answers a machine token and the messaging API a signed-in user (positive controls) |
| `test_pms_gateway.py` | Through the AgentCore Gateway with a client-credentials token: `tools/list` has the PMS tools; list hotels, check availability, quote, create a reservation and read it back |
| `test_chat.py` (`model`) | A message to the agent through the messaging API gets a reply, within 120 s, that names a hotel from `hotel_data/hotel_pms_data/hotels.csv` (compared without case or accents); repeated for each model in the demo's picker except Amazon Ergo 1.0. A model ID that does not exist gets an error reply, so the picked model is the one called |
| `test_knowledge.py` (`model`) | A question in Spanish about a hotel restaurant's chef gets a reply, within 120 s, that names him; the name is only in that hotel's documents under `hotel_data/hotel-knowledge-base/`, so the answer came from the knowledge base |
| `test_offline.py` (`offline`) | The helpers in `hotel_e2e.py`; no deployment or credentials needed |

Tests marked `model` call Amazon Bedrock and cost a little each run.

## Run locally

With AWS credentials for the account and the Region set:

```bash
export AWS_REGION=us-east-1
uv run --project e2e pytest e2e                    # the demo stacks
HOTEL_PMS_STACK=pr-123-HotelPmsStack VIRTUAL_ASSISTANT_STACK=pr-123-VirtualAssistantStack \
  uv run --project e2e pytest e2e
uv run --project e2e pytest e2e -k "not picker"    # skip the models other than the default
uv run --project e2e pytest e2e -m "not model"     # skip the Bedrock calls
uv run --project e2e pytest e2e -m offline         # no deployment needed
```

The full suite needs access in Amazon Bedrock to every model in the demo's picker except Amazon Ergo 1.0, which the
suite skips until the deploy accounts have access to it (Activate Models in the [README](../README.md)).

To pick a profile, note that boto3 reads `AWS_DEFAULT_PROFILE` before `AWS_PROFILE` (the AWS CLI does the
opposite), so when your shell sets `AWS_DEFAULT_PROFILE`, set it to the same profile.

What the session reads and does:

- Stack outputs `ApiEndpointUrl`, `GatewayUrl` and `CognitoDiscoveryUrl` (PMS) and `MessagingApiUrl`,
  `MessagingUserPoolId` and `MessagingUserPoolClientId` (virtual assistant): `cloudformation:DescribeStacks`.
- Secrets `<PMS stack>/mcp-credentials` (machine client for the Gateway) and
  `<VA stack>/messaging-machine-client` (the agent's recipient ID): `secretsmanager:GetSecretValue`.
- A throwaway user in the messaging pool, deleted at the end of the session: `cognito-idp:AdminCreateUser`,
  `AdminSetUserPassword`, `AdminInitiateAuth` and `AdminDeleteUser`.
- The booking test leaves one reservation (guest `e2e-...@example.com`) in the PMS tables; branch environments
  are deleted with their data.

A change to this suite first runs in CI on the next pull request after it merges, because the deploy workflows
run the suite from the default branch.
