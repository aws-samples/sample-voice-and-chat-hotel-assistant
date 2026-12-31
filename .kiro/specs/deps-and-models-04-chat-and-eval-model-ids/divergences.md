# Divergences: Chat and eval model IDs

## The picked model never reached the agent

- **Plan:** Dropping the temperature is enough for every picker model to answer.
- **Found:** The Lambdas behind the message buffer dropped `modelId` and `temperature`, so Nova 2 Lite answered every pick.
  The runtime also kept the first model for the whole session, and replaced a temperature of 0 with 0.2.
- **Done:** Both Lambdas forward the values; the newest message in a batch decides. The agent changes model when the
  pick changes, and then drops reasoning blocks from the history, because a model rejects another one's encrypted
  reasoning (measured from Grok to five others). An e2e test sends a model ID that does not exist and expects the
  error reply, which proves the ID is used; the per-model tests alone pass either way.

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
- **Done:** The file name is looked up in the model table.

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

## Amazon Ergo 1.0 not verified from the build sandbox

- **Plan:** One Strands turn per model from the sandbox.
- **Found:** Every Ergo call returned `ThrottlingException: Too many tokens`, over seven attempts in an hour. The other seven
  models answered and called the tool.
- **Done:** Ergo stays in the set on the spec's own measurement in the deploy account. Task 2.6 stays open until the
  per-model e2e test passes for Ergo in the Demo deploy.

## A failed turn locks the user out of chat (not fixed here)

- **Found:** When a turn fails, `HandleFailure` ends the message batcher without clearing `waiting_state`. The buffer is
  keyed by user, so that user gets no replies in any conversation until the item's TTL expires. This is older than this
  unit, but a picked model that fails now triggers it.
- **Done:** Each e2e chat test uses its own user, so one failing model does not fail the tests after it. The state machine
  fix needs its own change, because the retry-limit path also ends in `HandleFailure`.
