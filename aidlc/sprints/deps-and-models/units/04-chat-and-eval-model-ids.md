# Unit: Chat and eval model IDs

Before merging this unit, run unit-completion.

**Description:** Bring every chat-model ID in code, config, tests and docs to the sprint's model set, and prepare
the eval harness for the comparison run. The model set (survey/bedrock-models.md, prices per 1M tokens, global
profile where one exists):

| Label | ID | In / out |
|---|---|---|
| Amazon Nova Micro | `us.amazon.nova-micro-v1:0` (no global profile) | 0.035 / 0.14 |
| Amazon Nova 2 Lite (default) | `global.amazon.nova-2-lite-v1:0` | 0.30 / 2.50 |
| Claude Haiku 5.5 | `global.anthropic.claude-haiku-5-5` | 0.10 / 0.50 |
| GPT-6 Luna | `global.openai.gpt-6-luna` | 0.10 / 0.50 |
| GPT-6.1 Terra | `global.openai.gpt-6.1-terra` | 1.00 / 5.00 |
| Amazon Ergo 1.0 | `global.amazon.ergo-1.0` | 1.00 / 3.00 |
| Grok 4.7 | `global.xai.grok-4.7` | 2.00 / 6.00 |
| Claude Sonnet 5.6 | `global.anthropic.claude-sonnet-5-6` | 2.00 / 10.00 |
| Gemma (newest that answers) | Gemma 4 on Bedrock Mantle (`google.gemma-4-26b-a4b`) or `google.gemma-3-27b-it` | 0.13 / 0.40 (Gemma 4 26B) or 0.23 / 0.38 (Gemma 3 27B); use the price of the model that ships |

Changes: the demo picker (`ChatInput.tsx`) and its tests; every test fixture, README and `.env.example`
that names a retired ID, found by `git grep` (at planning time: `ConversationStateManagement.test.tsx`,
`virtual-assistant-chat/tests/integration/test_agent_factory.py`, `tests/test_agent_factory.py:186`,
`tests/test_agent_error_handling.py:37,48`, `virtual-assistant-chat/README.md:178`,
`virtual-assistant-livekit/README.md:110,213`);
the eval harness `MODELS`, the pricing tables in `run_evaluation.py` and `analyze_metrics.py`, the simulator (Haiku
5.5) and multiple judges (Claude Sonnet 5.6 and GPT-6.1 Terra, one evaluator instance per judge, scores reported per
judge). Global profiles are preferred for cost, not required, and Bedrock Mantle models are allowed.

**Bounded Context Rationale:** Model choice is configuration that crosses the demo, the chat agent and the eval
harness; one unit keeps the list identical in all three. It changes no dependency and no lockfile.

**User Stories:**

- THE SYSTEM SHALL offer exactly the model set above in the demo picker, with Nova 2 Lite selected by default, and no
  retired ID (Nova 1 Lite, Claude 3/3.5/4.5 Haiku, Sonnet 4.6) SHALL remain in the app's code, tests, config or
  docs outside `.kiro/specs` history. The AI review lanes (`.github/ai-review/`, Opus 5.6 and GPT-6.2 Sol) are CI
  tooling, not the app, and are out of scope.
- WHEN a user picks any model in the demo THE SYSTEM SHALL answer a chat message through the chat agent with that
  model. Before merge the PR records one Strands call per model from the build sandbox (Bedrock only, no deployed
  stack); the unit also adds an e2e test that sends one chat turn per picker model, which first runs in the Demo
  deploy after merge (CI runs main's e2e suite).
- THE SYSTEM SHALL add `.github/workflows/model-eval.yml`: `workflow_dispatch`, `environment: demo`, assumes the demo
  role, runs `packages/virtual-assistant/eval/run_evaluation.py` against the demo stacks and uploads
  `eval/results/<timestamp>/` as a workflow artifact. The PR SHALL list every AWS call the harness makes
  (CloudFormation `DescribeStacks`, Bedrock invoke for agents, judges and simulator, SSM, Secrets Manager, the
  reservations table) and add the grants the demo role lacks to `documentation/cicd-roles.md`; the maintainers apply
  them in the account (the roles live outside this repo).
- THE SYSTEM SHALL let the chat agent invoke every model in the set, including GPT and Grok, under the AgentCore
  runtime role (today `bedrock:InvokeModel*` on `*`), and Mantle-routed models with the extra permission they need.
- IF no Gemma route answers a call through Strands (Mantle `/v1/chat/completions` rejected Gemma 4 and
  `/v1/responses` timed out at planning time) THEN THE SYSTEM SHALL leave Gemma out of the set and the PR SHALL show
  the failed call.
- WHEN the eval harness runs THE SYSTEM SHALL evaluate every model in the set, score each case with both judges
  (Sonnet 5.6 and GPT-6.1 Terra), report per-judge and averaged scores, and use Haiku 5.5 as the simulator.
- THE SYSTEM SHALL price each model in the eval from the table above so cost per model is non-zero and correct.

**NFRs:**

- `build` and `Branch env: deploy + e2e` pass on the PR's last commit.
- Each picker model answers within the chat agent's existing timeout in the sandbox calls; after merge a person
  confirms the per-model e2e test is green in the Demo deploy.
- `model-eval.yml` can only run once it is on main (`workflow_dispatch` reads the default branch), so its first run
  is after merge: a person dispatches it once with one model as a smoke test and records the run in the PR.

**Risks:**

- Reasoning models (Ergo, GPT) return `reasoningContent` blocks the agent or the demo may not render — mitigate by
  testing a turn per model and filtering reasoning blocks from the reply.
- Some models do not accept a temperature parameter or tool choice the demo sends — mitigate by per-model handling
  in the chat agent where the call fails.
- Claude models in us-east-1 can need a Bedrock data-retention setting (Opus 5.6 failed with "data retention mode
  'default'") — Haiku 5.5 and Sonnet 5.6 answered without it at planning time.

**Dependencies:** Unit 1 (Python platform: the eval and chat agent run on the mcp 2 workspace), Unit 2 (JS majors:
the picker and its tests move to React 19 and Vitest 5 there).

**Merge hotspots:** `packages/demo/src/components/chatbot/ChatInput.tsx`, `packages/virtual-assistant/eval/*`
(Unit 6 uses its results), `.github/workflows/` (Unit 5 changes Python and action versions; `model-eval.yml` follows
the same pins).

**Suggested steps:**

- Step 1: Gemma route proof through Strands (Bedrock runtime or Mantle), result in the PR.
- Step 2: demo picker, defaults, fixtures, docs; sandbox call per model; per-model e2e test.
- Step 3: eval harness model list, prices, simulator, multiple judges with per-judge reporting (a `models` input
  lets one run cover a subset).
- Step 4: `model-eval.yml` and the demo-role grants in `documentation/cicd-roles.md`.

## Implementation Reference

> ⚠ **This section applies only after all units are defined, validated, and
> the HANDOFF phase is reached.** Ignore this section during decomposition.

When ready to implement this unit, create three implementation documents:

1. **`requirements.md`** — Full requirements using EARS notation
2. **`design.md`** — Technical design document
3. **`tasks.md`** — Implementation task breakdown with checkpoints

See the handoff reference for detailed instructions on each document.
