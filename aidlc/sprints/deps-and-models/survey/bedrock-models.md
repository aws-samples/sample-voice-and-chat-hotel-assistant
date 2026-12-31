# Bedrock model survey

The blueprint deploy account, region us-east-1, 2026-12-30 ~14:00 -03.
Commands: `aws bedrock list-inference-profiles --type-equals SYSTEM_DEFINED`,
`aws bedrock list-foundation-models --by-provider amazon`, `aws bedrock-runtime converse`.

## Latest global profiles per family (newest createdAt)

| Family | Latest `global.` profile | Converse test |
|---|---|---|
| Amazon Nova text | `global.amazon.nova-2-lite-v1:0` (only Nova text model with a global profile) | ok |
| Amazon Ergo | `global.amazon.ergo-1.0` (2026-11-29, reasoning model, returns redacted reasoningContent) | ok |
| Claude Haiku | `global.anthropic.claude-haiku-5-5` | ok |
| Claude Sonnet | `global.anthropic.claude-sonnet-5-6` | ok |
| Claude Opus | `global.anthropic.claude-opus-5-6` | FAILS in us-east-1: "data retention mode 'default' is not available for this model" (works in us-west-2 where retention was set for AI review) |
| OpenAI GPT sol | `global.openai.gpt-6.2-sol` (newest GPT overall: `global.openai.gpt-6.3-astra`) | not tested |
| Embeddings | `global.cohere.embed-v4:0` (no global Titan / Nova embedding profile) | not tested |

## Speech-to-speech (no inference profiles exist)

| Model | Inference types | Notes |
|---|---|---|
| `amazon.nova-2-sonic-v1:0` | ON_DEMAND | used today by the LiveKit agent |
| `amazon.nova-2-5-sonic` | ON_DEMAND | "Nova 2.5 Sonic", startOfLife 2026-09-11. `RealtimeModel.with_nova_sonic_2_5` exists in livekit-plugins-aws 1.8.6 (locked) and 1.9.7. Bidirectional-stream call not yet tested. |

## Model IDs in the repo (excluding .kiro/specs history)

| Where | Current | Latest candidate |
|---|---|---|
| `packages/infra/stack/backend_stack.py:106` chat runtime `BEDROCK_MODEL_ID` | `global.amazon.nova-2-lite-v1:0` | already latest Nova global |
| `packages/virtual-assistant/virtual-assistant-chat/virtual_assistant_chat/agent.py:367` default, `.env.example:24`, README:96 | `global.amazon.nova-2-lite-v1:0` | same |
| `packages/demo/src/components/chatbot/Chatbot.tsx:34` default | `global.amazon.nova-2-lite-v1:0` | same |
| `packages/demo/src/components/chatbot/ChatInput.tsx:60-66` picker | `us.amazon.nova-lite-v1:0`, `us.amazon.nova-micro-v1:0`, `global.amazon.nova-2-lite-v1:0`, `global.anthropic.claude-haiku-5-5`, `global.anthropic.claude-sonnet-4-6` | drop `us.` Nova 1; Sonnet 4.6 -> 5.6; maybe add Ergo |
| `ConversationStateManagement.test.tsx`, `ChatInput.test.tsx` | `us.anthropic.claude-3-5-haiku-20241022-v1:0`, `us.amazon.nova-lite-v1:0` | test fixtures follow picker |
| `packages/infra/stack/stack_constructs/livekit_ecs_construct.py:180-185,258` + agent.py:234 `with_nova_sonic_2` | `amazon.nova-2-sonic-v1:0` (+ grant on nova-sonic-v1) | `amazon.nova-2-5-sonic` |
| `knowledge_base_s3_vectors_construct.py:148` KB embedding | `amazon.titan-embed-text-v2:0` | no global profile; changing means re-index (ask) |
| `packages/virtual-assistant/eval/run_evaluation.py:56-86`, `analyze_metrics.py:27-33` | Nova 1 `us.*`, Claude 3/3.5/4.5 Haiku, judge Sonnet 4.6, simulator Haiku 4.5 | global latest set; judge Sonnet 5.6, simulator Haiku 5.5 |
| `packages/virtual-assistant/virtual-assistant-chat/tests/integration/test_agent_factory.py:34-61` | `us.amazon.nova-micro-v1:0` | `global.amazon.nova-2-lite-v1:0` |
| `packages/virtual-assistant/virtual-assistant-livekit/README.md:110,213` | `amazon.nova-sonic-v1:0` | stale doc |
| `packages/chatbot-messaging-backend/tests/test_lambda_handler.py` | `"claude-3-haiku"` (opaque string) | cosmetic |
| `.github/ai-review/ai_review.py:21-22`, `iam.yaml` | `global.anthropic.claude-opus-5-6`, `global.openai.gpt-6.2-sol` | already latest of their families |

The chat runtime role grants `bedrock:InvokeModel*` on `*` (`backend_stack.py:208-211`), so a model change there needs no IAM change.

## Follow-up 2026-12-31 (pricing and more calls)

On-demand price per 1M tokens, global profile, us-east-1, from `aws pricing get-products` (AmazonBedrock and
AmazonBedrockFoundationModels):

| Model | Global profile | Input | Output | Converse |
|---|---|---|---|---|
| Nova Micro | none (`us.amazon.nova-micro-v1:0` only) | 0.035 | 0.14 | (us profile) |
| Claude Haiku 5.5 | `global.anthropic.claude-haiku-5-5` | 0.10 | 0.50 | ok |
| GPT-6 Luna | `global.openai.gpt-6-luna` | 0.10 | 0.50 | ok |
| Nova 2 Lite | `global.amazon.nova-2-lite-v1:0` | 0.30 | 2.50 | ok |
| Ergo 1.0 | `global.amazon.ergo-1.0` | 1.00 | 3.00 | ok |
| GPT-6.1 Terra | `global.openai.gpt-6.1-terra` | 1.00 | 5.00 | ok |
| Claude Haiku 4.5 (old) | `global.anthropic.claude-haiku-4-5-20251001-v1:0` | 1.00 | 5.00 | - |
| Grok 4.7 | `global.xai.grok-4.7` | 2.00 | 6.00 | ok |
| Kimi K3.1 | `global.moonshotai.kimi-k3.1` | (K3: 3.00) | (K3: 15.00) | ok |
| GPT-6.3 Astra | `global.openai.gpt-6.3-astra` | 8.00 | 40.00 | ok |

Newest Luna is GPT-6 Luna (there is no 6.1/6.2 Luna); newest Terra is GPT-6.1 Terra.
`global.zai.glm-5.4` is listed but Converse says "The provided model identifier is invalid".
`global.anthropic.claude-fable-5-2` fails like Opus 5.6 (data retention mode 'default').

## Managed knowledge base

- The Titan embedding model is used only by the knowledge base (`knowledge_base_s3_vectors_construct.py:148`), read
  by the MCP server's `retrieve` call (`hotel-pms-simulation/.../mcp/server.py:73`).
- CloudFormation `AWS::Bedrock::KnowledgeBase` has `Type: MANAGED` and `ManagedKnowledgeBaseConfiguration` (schema read
  with `describe-type` in us-east-1). Correction (structure review): the locked aws-cdk-lib 2.279.0 L1 already has
  `CfnKnowledgeBase.ManagedKnowledgeBaseConfigurationProperty` (infra .venv `aws_cdk/aws_bedrock/__init__.py`); an
  earlier grep reported 0 matches in error.
- Managed KBs are available in us-east-1 and us-west-2 among others
  ([regions](https://docs.aws.amazon.com/bedrock/latest/userguide/kb-managed-regions.html)), with a service-managed
  embedding model and reranker at no extra cost.
