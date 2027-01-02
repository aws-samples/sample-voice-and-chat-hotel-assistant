# Divergences: Chat and eval model IDs

## The picked model never reached the agent

- **Plan:** Dropping the temperature is enough for every picker model to answer.
- **Found:** The Lambdas behind the message buffer dropped `modelId` and `temperature`, so Nova 2 Lite answered every pick.
  The runtime also kept the first model for the whole session, and replaced a temperature of 0 with 0.2.
- **Done:** Both Lambdas forward the values; the newest message in a batch decides. The agent changes model when the
  pick changes, and then drops reasoning blocks from the history, because a model rejects another one's encrypted
  reasoning (measured from Grok to five others). An e2e test sends a model ID that does not exist and expects the
  error reply, which proves the ID is used; the per-model tests alone pass either way.

## The picked model still did not reach the agent after #127 (#129)

- **Plan:** With the message-buffer Lambdas forwarding `modelId`, the pick reaches Bedrock.
- **Found:** `SNSPublisher.publish_message` in `chatbot-messaging-backend` copied seven named fields into the SNS body, so
  `modelId` and `temperature` were dropped before the first Lambda that #127 fixed. It has done so since the first
  release. The unit tests missed it: the backend's stopped at the service call, and the message-buffer ones started
  from a `MessageEvent` that already had the model. The e2e test that catches it first ran after #127 merged, because
  branch environments run main's e2e suite. Until then the per-model e2e tests passed on Nova 2 Lite.
- **Done:** The publisher sends both fields. Unit tests check the published JSON in the backend, and follow that JSON from
  the SNS event to the AgentCore payload and from the payload to the agent. Each hop logs the model with the message
  ID at INFO. A reply now carries the `modelId` the agent used, and each per-model e2e test checks it. The e2e
  tests read it from the messaging API because the deploy roles cannot read logs or CloudWatch metrics.

## Claude did not answer once it was really picked (#129)

- **Plan:** Every picker model answers with the chat prompt.
- **Found:** With the pick reaching Bedrock, Claude Haiku 5.5 and Sonnet 5.6 gave no reply in the branch environment. In
  the sandbox, Sonnet stopped with `content_filtered` on every try with the real chat prompt, which told the model to
  write its reasoning in `<thinking>` tags. Haiku did the same with a short prompt that asked for it. The agent sent
  nothing for a turn without text.
- **Done:** The chat prompt no longer asks for reasoning in the reply. Both models then answered in all five sandbox
  tries. A turn without text now gets the error reply.

## The eval harness did not run on main

The harness was written for `strands-agents-evals` 0.1; main locks 1.14.1. Task 3.5 asked only for one short call
per judge, but running the whole harness against a stub agent showed four failures that no plan step covered.

- **Found:** `run_evaluations_async` returns one report for all evaluators, not a list, so every score was replaced
  by an error.
  **Done:** Scores are read by the evaluator name on each row.
- **Found:** `ActorSimulator` rejects the profile text in `test-cases.jsonl`, so every multi-turn case failed.
  **Done:** The harness passes the text as an `ActorProfile` context, with the task description as the goal.
- **Found:** Claude Haiku 5.5 often answered the simulator prompt in plain text. Bedrock cannot enforce the SDK's default
  reply schema for it (dict fields), and the prompt asked for a `<stop/>` tag the SDK no longer reads.
  **Done:** A three-field reply schema, and the prompt asks for `stop` in the structured response.
- **Found:** Every model, and every retry after a throttle, ran a case under the same session ID, which selects the spans
  the goal judge reads. Each model was judged on every model's conversations.
  **Done:** Each run of a case gets its own session ID.

## Cost per model was zero for most models

- **Plan:** One price table makes every model's cost non-zero.
- **Found:** Both scripts rebuilt the model ID from the result file name, which fails for IDs without a version suffix.
- **Done:** The ID is read from the results file next to each conversation log.

## What counts as a failed evaluation

- **Plan:** Exit non-zero when any model's evaluation fails.
- **Found:** The SDK does not raise when a case or judge fails; it records a score of 0. The harness's own judge did the
  same.
- **Done:** Those rows are listed as `errors` in the results and make the exit code 1.

## Nova Sonic 1 grant

- **Plan:** The grep in task 2.5, which includes `nova-sonic-v1`, returns nothing.
- **Found:** `livekit_ecs_construct.py` still granted the task role `amazon.nova-sonic-v1:0`. Unit 1 keeps only the Nova 2
  Sonic grant for rollback.
- **Done:** Removed the Nova Sonic 1 grant.

## Amazon Ergo 1.0 is offered but not tested

- **Plan:** One Strands turn per model from the sandbox.
- **Found:** Every Ergo call returned `ThrottlingException: Too many tokens`, over seven attempts in an hour. The other seven
  models answered and called the tool.
  @jstrunk confirmed on 2027-01-01 that neither the sandbox nor the deploy accounts have access to Ergo yet.
- **Done:** By his decision, Ergo stays in the picker and the other seven models meet the per-model checks. The e2e
  test leaves Ergo out, and the eval runs it only when `--models` names it. Once the accounts have access, add it
  to `PICKER_MODELS` in `e2e/test_chat.py` and set `DEFAULT_MODELS = MODELS` in `eval/model_set.py`,
  then update `test_parse_models` and the Ergo notes in the e2e and eval READMEs.

## A failed turn silences its conversation (not fixed here)

- **Found:** When a turn fails, `HandleFailure` ends the message batcher without clearing `waiting_state`, so that
  conversation gets no more replies until the buffer item's TTL expires. This is older than this unit, but a picked
  model that fails now triggers it. Since #128 the buffer is keyed by conversation, so a new conversation still works.
- **Done:** Nothing here. The state machine fix needs its own change, because the retry-limit path also ends in
  `HandleFailure`.
