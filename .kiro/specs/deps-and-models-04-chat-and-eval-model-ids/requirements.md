# Requirements: Chat and eval model IDs

Unit file: [`aidlc/sprints/deps-and-models/units/04-chat-and-eval-model-ids.md`](../../../aidlc/sprints/deps-and-models/units/04-chat-and-eval-model-ids.md).
The sprint has no `contracts.md`. Decisions: [`elaboration-log.md`](../../../aidlc/sprints/deps-and-models/elaboration-log.md).
Spec type: quick (requirements and tasks). The done-check and the eval role grants are written here.

## Goal

Every chat-model ID in the app's code, tests, config and docs comes from one model set, the newest Bedrock offers
(a `global.` inference profile where one exists). The chat agent can answer with each model in the set. The eval
harness evaluates the same set with two judges and correct prices, and `model-eval.yml` (PR #118) can run it
against the demo stacks.

## Measurements (main at a0cefbc, the blueprint deploy account, us-east-1, 2026-12-31)

`aws bedrock list-inference-profiles` lists every `global.` ID below. No newer Luna (6.1/6.2 are Sol/Astra only),
Terra, Grok, Haiku or Sonnet exists. Each model then ran one Strands 1.72.0 turn (`BedrockModel` + `Agent` with one
tool the prompt asks the agent to use), as `AgentFactory.create_agent` builds it:

| Model | ID | No temperature | `temperature=0.2` | Reply blocks |
|---|---|---|---|---|
| Amazon Nova Micro | `us.amazon.nova-micro-v1:0` (no global profile) | tool used, 1.0 s | ok | text |
| Amazon Nova 2 Lite | `global.amazon.nova-2-lite-v1:0` | tool used, 1.2 s | ok | text |
| Claude Haiku 5.5 | `global.anthropic.claude-haiku-5-5` | tool used, 1.3 s | ValidationException: "`temperature` is deprecated for this model" | text |
| GPT-6 Luna | `global.openai.gpt-6-luna` | tool used, 0.9 s | ValidationException: "This model doesn't support the temperature field" | text |
| GPT-6.1 Terra | `global.openai.gpt-6.1-terra` | tool used, 0.9 s | same as Luna | text |
| Amazon Ergo 1.0 | `global.amazon.ergo-1.0` | tool used, 2.5 s | same as Luna | reasoningContent (redacted), text |
| Grok 4.7 | `global.xai.grok-4.7` | tool used, 1.4 s | same as Luna | reasoningContent, text |
| Claude Sonnet 5.6 | `global.anthropic.claude-sonnet-5-6` | tool used, 2.7 s | same as Haiku 5.5 | text |
| Gemma 3 27B | `google.gemma-3-27b-it` (runtime, no profile) | answers, **no tool call** ("Please provide me with access to the tool") | ok | text |

Gemma 4 (`google.gemma-4-26b-a4b`, `google.gemma-4-31b`) is listed on the Bedrock Mantle endpoint
(`bedrock-mantle.us-east-1.api.aws/v1/models`, SigV4 service `bedrock-mantle`). `/v1/chat/completions` returns 400
"model ... isn't supported on this route", `/v1/responses` times out after 60 s, and runtime Converse returns "The
provided model identifier is invalid".

Code facts:

- The chat agent always sends a temperature: `agent.py:368` uses `request.temperature` or `MODEL_TEMPERATURE`
  (default 0.2), and the demo sends `'0.2'` by default (`Chatbot.tsx:35`). So 6 of the 9 models fail every turn today.
- The reply path (`agent.py`, `stream_async` loop) keeps only `text` blocks, so reasoning blocks never reach the user.
- The eval harness calls `factory.create_agent(model_id, callback_handler=None)` with no temperature.
- The eval harness makes these AWS calls: CloudFormation `DescribeStacks` (`VirtualAssistantStack`,
  `HotelPmsStack`), SSM `GetParameter` on the `MCPConfigParameterName` output (through `MCPConfigManager`), Secrets
  Manager `GetSecretValue` on the MCP client-credentials secret, DynamoDB `Query` on the reservations table's
  `guest-email-index` and `BatchWriteItem` delete on that table, and Bedrock `ConverseStream`/`Converse`
  (`bedrock:InvokeModel*`) for the agents, both judges and the simulator. The MCP gateways are called over HTTPS
  with a Cognito bearer token, not IAM.
- The demo role trusts only `job_workflow_ref` `.../demo-deploy.yml@refs/heads/main`, has a 1-hour maximum
  session (`documentation/cicd-roles.md`), and has none of the SSM, DynamoDB or Bedrock grants above.
- The AgentCore chat runtime role grants `bedrock:InvokeModel*` on `*` (`backend_stack.py`), which covers every
  model in the set. Mantle needs no grant because Gemma is left out (Requirement 3).

## Model set

| Label | ID | Input / output price per 1M tokens (USD) | Temperature |
|---|---|---|---|
| Amazon Nova Micro | `us.amazon.nova-micro-v1:0` | 0.035 / 0.14 | accepted |
| Amazon Nova 2 Lite (default) | `global.amazon.nova-2-lite-v1:0` | 0.30 / 2.50 | accepted |
| Claude Haiku 5.5 | `global.anthropic.claude-haiku-5-5` | 0.10 / 0.50 | not sent |
| GPT-6 Luna | `global.openai.gpt-6-luna` | 0.10 / 0.50 | not sent |
| GPT-6.1 Terra | `global.openai.gpt-6.1-terra` | 1.00 / 5.00 | not sent |
| Amazon Ergo 1.0 | `global.amazon.ergo-1.0` | 1.00 / 3.00 | not sent |
| Grok 4.7 | `global.xai.grok-4.7` | 2.00 / 6.00 | not sent |
| Claude Sonnet 5.6 | `global.anthropic.claude-sonnet-5-6` | 2.00 / 10.00 | not sent |

Retired IDs: Nova 1 Lite and Pro (`*amazon.nova-lite-v1:0`, `*amazon.nova-pro-v1:0`), Claude 3, 3.5 and 4.5 Haiku,
and Sonnet 4.6.

## Requirements

### Requirement 1: Demo picker and defaults

**User story:** As a demo user, I want the model picker to offer the current model set, so that I can try each
model the blueprint supports.

- THE SYSTEM SHALL offer exactly the eight models of the model set, with these labels, in `ChatInput.tsx`, ordered
  by input price.
- THE SYSTEM SHALL keep `global.amazon.nova-2-lite-v1:0` as the default in `Chatbot.tsx`, `agent.py`,
  `backend_stack.py`, `.env.example` and the chat README.
- WHEN the selected model does not accept temperature THE SYSTEM SHALL disable the demo's Temperature field and send
  no temperature for that model.
- THE SYSTEM SHALL keep the picker's component tests passing, with a test that the Temperature field is disabled for
  a model that does not accept temperature and enabled for Nova 2 Lite.

### Requirement 2: The chat agent answers with every model

**User story:** As a demo user, I want any model I pick to answer, so that no picker choice fails.

- WHEN the chat agent creates an agent for a model that does not accept temperature THE SYSTEM SHALL not pass a
  temperature to `BedrockModel`, whatever the request or `MODEL_TEMPERATURE` says.
- THE SYSTEM SHALL decide which models accept temperature in one place in `virtual-assistant-chat`, used by both
  `AgentFactory.create_agent` and the eval harness, with a unit test for an accepting and a non-accepting ID.
- WHEN a model returns `reasoningContent` blocks THE SYSTEM SHALL send the user only the text blocks (today's
  behaviour), covered by a unit test.
- WHEN the build sandbox runs one Strands turn per model in the set THE SYSTEM SHALL answer each and call the tool;
  the PR records the eight results.
- THE SYSTEM SHALL add an e2e test (`e2e/test_chat.py`, marker `model`) that sends one chat turn per picker model,
  each in its own conversation with that `modelId`, and expects a reply within the existing 120 s timeout. The
  test reads the model list from one place the picker also follows, or lists it in the test with a comment naming
  `ChatInput.tsx`.

### Requirement 3: Gemma is left out

**User story:** As the blueprint owner, I want only models that can use the hotel tools in the set, so that every
model can look up rooms and book.

- THE SYSTEM SHALL leave Gemma out of the picker, the eval and the docs, because Gemma 4 has no route that answers
  and Gemma 3 27B answers without calling tools.
- THE PR SHALL show the failed Gemma 4 Mantle calls and the Gemma 3 27B turn without a tool call.

### Requirement 4: No retired ID remains

**User story:** As a maintainer, I want no retired model ID left, so that the code and docs agree with the model set.

- WHEN `git grep` runs for the retired IDs outside `.kiro/specs` and `aidlc/` THE SYSTEM SHALL find none in code,
  tests, fixtures, `.env.example` or READMEs. This covers at least `ConversationStateManagement.test.tsx`,
  `ChatInput.test.tsx`, `virtual-assistant-chat/tests/integration/test_agent_factory.py`,
  `tests/test_agent_factory.py`, `tests/test_agent_error_handling.py`, the other chat and common test files that
  use `amazon.nova-lite-v1:0`, `agent_factory.py` docstrings, `virtual-assistant-chat/README.md:178` and
  `virtual-assistant-livekit/README.md:110,213` (which still names `amazon.nova-sonic-v1:0`).
- Opaque test strings that are not Bedrock IDs (`"claude-3-haiku"`, `"claude-3"`, `"claude-3-sonnet"`) SHALL become
  an ID from the model set too, so the grep stays empty.
- The AI review lanes (`.github/ai-review/`) and `scripts/bedrock_subscribe.py`'s help example are out of scope.

### Requirement 5: Eval harness on the model set

**User story:** As the blueprint owner, I want the eval to compare the model set with two judges, so that Unit 6
can pick the default model from fair, priced results.

- THE SYSTEM SHALL set `MODELS` in `run_evaluation.py` to the eight models of the model set.
- THE SYSTEM SHALL use `global.anthropic.claude-haiku-5-5` as the simulator.
- THE SYSTEM SHALL score each case with two judges, `global.anthropic.claude-sonnet-5-6` and
  `global.openai.gpt-6.1-terra`, with one instance of each evaluator per judge, and SHALL report each score per
  judge and the average of the two in the per-model files and `summary.json`.
- THE SYSTEM SHALL price every model, judge and simulator from the model set table in both `run_evaluation.py` and
  `analyze_metrics.py`, from one shared table, so every model's cost is non-zero.
- WHEN `run_evaluation.py` gets a `--models` list THE SYSTEM SHALL evaluate only those models, and SHALL reject an ID
  outside the model set.
- THE SYSTEM SHALL keep the eval README in step: model count, judges, simulator, `--models`.

### Requirement 6: The eval runs under `model-eval.yml` with the demo role grants

**User story:** As a maintainer, I want to run the eval from GitHub Actions against the demo stacks, so that the
result is reproducible and needs no local credentials.

`.github/workflows/model-eval.yml` is not part of this unit. It is in PR #118 (owner decision, to keep the
`.github/` code-owner review out of this unit's PR), which this unit depends on. It runs on main in the `demo`
environment, shares the `demo` concurrency group, has `timeout-minutes: 60`, and runs
`uv run --frozen --no-sync python eval/run_evaluation.py` from `packages/virtual-assistant`, adding
`--models "<input>"` when its `models` input is set. It uploads `packages/virtual-assistant/eval/results/`.

- THE SYSTEM SHALL make `run_evaluation.py` accept what `model-eval.yml` passes: `--models` with a comma-separated
  list (Requirement 5), and no arguments for the whole set.
- WHEN any model's evaluation fails THE SYSTEM SHALL exit `run_evaluation.py` non-zero, so the workflow run shows
  the failure (today it always ends with `os._exit(0)`).
- THE SYSTEM SHALL fit an all-model run in the demo role's 1-hour session; WHEN a run would not fit THE PR SHALL say
  so and give the largest subset that does.
- IF this unit needs a change to `model-eval.yml` THEN the build agent SHALL put it as a patch in its PR
  description and ask @jstrunk, and SHALL not change `.github/` itself.
- THE SYSTEM SHALL update `documentation/cicd-roles.md`: the demo role's trust policy adds
  `.../model-eval.yml@refs/heads/main` to `job_workflow_ref`, and the demo role gains SSM `GetParameter` on the MCP
  config parameter, DynamoDB `Query` (on the `guest-email-index`) and `BatchWriteItem` on the demo reservations
  table, and `bedrock:InvokeModel` and `bedrock:InvokeModelWithResponseStream` on the model set's inference profiles
  and their foundation models. The existing `DescribeStacks` and `secretsmanager:GetSecretValue` on `<stack>/*`
  grants are checked against the MCP secret's name, and a grant is added if the name does not match.
- THE PR SHALL list every AWS call the harness makes and which grant covers it. The maintainers apply the trust
  and grant changes in the account (the roles live outside this repo).

### Non-functional requirements

- NFR-1: `build` and `Branch env: deploy + e2e` pass on the PR's last commit.
- NFR-2: each model answers within the chat agent's existing timeout in the sandbox calls (all took under 3 s at
  measurement).
- NFR-3: the software factory has only a Bedrock sandbox. It cannot deploy or read AWS resources, so deploy and e2e
  evidence comes from the PR's CI jobs. After merge, a person confirms the per-model e2e test is green in Demo
  deploy, applies the role changes (only after this unit merges, so a dispatch never runs the old model list), and dispatches `model-eval.yml` once with one model as a smoke test; the run is
  recorded on the PR.
- NFR-4: this unit changes no file under `.github/` (CODEOWNERS covers `/.github/`, and the factory's token
  cannot push `.github/workflows/` changes).

### Requirement 7: Branch

- THE SYSTEM SHALL build on `feat/deps-and-models-04-chat-and-eval-model-ids` (CONTRIBUTING.md).

## Requirements Coverage Check — Unit 04

| Source | Item | Covered | Notes |
|--------|------|---------|-------|
| User Story | Picker offers exactly the set, Nova 2 Lite default, no retired ID outside `.kiro/specs` | ✅ | Req 1, Req 4; Gemma left out per Req 3 |
| User Story | Any picked model answers; sandbox Strands call per model; per-model e2e test | ✅ | Req 2 |
| User Story | `model-eval.yml`, AWS call list, demo-role grants in `cicd-roles.md` | ✅ | Req 6; the workflow moved to PR #118 (owner decision); trust policy change added (measured) |
| User Story | Chat agent can invoke every model under the runtime role, Mantle with extra permission | ✅ | Measured: `bedrock:InvokeModel*` on `*` covers all; no Mantle model ships (Req 3) |
| User Story | No Gemma route answers → leave Gemma out, PR shows failed call | ✅ | Req 3; owner chose to drop Gemma 3 27B too (no tool use) |
| User Story | Eval on every model, two judges, per-judge and averaged, Haiku 5.5 simulator | ✅ | Req 5 |
| User Story | Price each model from the table | ✅ | Req 5 |
| NFR | `build` and `Branch env: deploy + e2e` green | ✅ | NFR-1 |
| NFR | Each model answers within the timeout; person confirms per-model e2e after merge | ✅ | NFR-2, NFR-3 |
| NFR | `model-eval.yml` first run after merge, one-model smoke run recorded | ✅ | NFR-3 |
| Risk | Reasoning models return `reasoningContent` | ✅ | Measured: Ergo and Grok do; reply path already filters; Req 2 adds a test |
| Risk | Models reject temperature or tool choice | ✅ | Measured: 6 of 8 reject temperature, all accept tools; Req 1, Req 2 |
| Risk | Claude data-retention setting | ✅ | Measured: Haiku 5.5 and Sonnet 5.6 answer without it; no Opus in the set |
| Decision | Latest models with a `global.` profile, verified in the deploy account | ✅ | Measurements |
| Decision | Factory has no deploy access; evidence from PR CI or a named person after merge | ✅ | NFR-3 |
| Decision | Factory cannot push workflow changes; patch in PR description for @jstrunk | ✅ | NFR-4, Req 6 |
| Decision | Unit 6's eval runs through `model-eval.yml` added here | ✅ | Req 6 |
| Decision | Branch `feat/deps-and-models-04-...` | ✅ | Req 7 |
