# Tasks: Chat and eval model IDs

## Autonomy contract

Work the tasks in order without asking. Tick each task as it finishes. Stop only for a decision that changes the
unit's scope or needs access you lack (you have a Bedrock sandbox and no deploy access). When the code disagrees
with this plan, create `divergences.md` next to this file with each entry as Plan, Found, Done, and carry on.

## How the work is checked

- Locally, after each step: `pnpm install`, `pnpm exec nx run-many -t lint`, `pnpm exec nx run-many -t test` and
  `pnpm exec nx run infra:synth` (CONTRIBUTING.md). Changes under `e2e/` also need the e2e lint that
  `ci-checks.yml` runs. Python changes: `uv run ruff check --fix && uv run ruff format` in the package.
- Sandbox calls use the Bedrock sandbox only (no deployed stack). Record their output in the PR description.
- Done-check: on the PR's last commit, `build` and `Branch env: deploy + e2e` pass and both `AI review:` lanes have
  reported (AGENTS.md). CI runs main's e2e suite, so the new per-model e2e test first runs in the Demo deploy after
  merge; the PR asks the person who merges to check that run, apply the demo role changes, and dispatch
  `model-eval.yml` once with one model.
- This unit changes nothing under `.github/`. `model-eval.yml` is on main from PR #118. If the harness needs a
  workflow change, put it as a patch in the PR description and ask @jstrunk.
- Run the gitleaks branch scan from CONTRIBUTING.md before opening the PR and before every push. Branch:
  `feat/deps-and-models-04-chat-and-eval-model-ids`. Open the PR to `main`, not as a draft; a person merges.

## Step 1: Gemma route proof

- [x] 1.1 From the Bedrock sandbox, run one Strands turn with one tool on `google.gemma-3-27b-it` and one call each
  to the Mantle `/v1/chat/completions` and `/v1/responses` routes for `google.gemma-4-26b-a4b` (SigV4 service
  `bedrock-mantle`, 60 s timeout). Put the results in the PR description. _Requirements: 3.2_
- [x] 1.2 If a Gemma model now answers with a tool call, record it in `divergences.md` and add it to the model set
  in every later step with its price; otherwise leave Gemma out. _Requirements: 3.1_
- [x] 1.3 Checkpoint: the PR description has the Gemma results. _Requirements: 3.2_

## Step 2: Chat agent, demo picker, fixtures, docs, per-model e2e

- [x] 2.1 In `virtual-assistant-chat`, add one function that says whether a model ID accepts temperature (true for
  the Nova family, `amazon.nova-` in the ID; false otherwise). In `AgentFactory.create_agent`, drop `temperature`
  from the `BedrockModel` arguments when it returns false. Unit tests: Nova 2 Lite keeps the temperature, Claude
  Haiku 5.5 and GPT-6 Luna get none. The eval also builds agents through `create_agent`, so it is covered.
  _Requirements: 2.1, 2.2_
- [x] 2.2 Add a unit test that a streamed message with a `reasoningContent` block and a `text` block sends the user
  only the text (the loop in `agent.py`). _Requirements: 2.3_
- [x] 2.3 Set the picker in `ChatInput.tsx` to the eight models of the model set, with their labels, ordered by input
  price, and mark which accept temperature. Disable the Temperature field when the selected model does not accept
  it, and make `Chatbot.tsx` send no temperature for those models. Keep Nova 2 Lite the default.
  _Requirements: 1.1, 1.2, 1.3_
- [x] 2.4 Update `ChatInput.test.tsx`: the eight options, Temperature disabled for Claude Haiku 5.5 and enabled for
  Nova 2 Lite. Update `ConversationStateManagement.test.tsx` and the `messaging-api-client` tests to IDs from the
  set. _Requirements: 1.4, 4.1, 4.2_
- [x] 2.5 Replace every retired ID and opaque model string in the Python tests (`virtual-assistant-chat`,
  `virtual-assistant-common`, `virtual-assistant-messaging-lambda`, `chatbot-messaging-backend`), the
  `agent_factory.py` docstrings, `virtual-assistant-chat/README.md` and `virtual-assistant-livekit/README.md`
  (`amazon.nova-sonic-v1:0` becomes the voice model main now uses). Then run
  `git grep -n -E "nova-lite-v1|nova-pro-v1|claude-3|haiku-4-5|sonnet-4-6|nova-sonic-v1" -- ':!.kiro/specs' ':!aidlc' ':!.github/ai-review' ':!scripts/bedrock_subscribe.py' ':!*.lock' ':!pnpm-lock.yaml'`
  and expect no output. _Requirements: 4.1, 4.2, 4.3_
- [x] 2.6 From the sandbox, run one Strands turn with one tool per model in the set through
  `AgentFactory.create_agent`-equivalent code (a `BedrockModel` built the way 2.1 builds it, with
  `temperature=0.2` requested). Record model, seconds, whether the tool was called and the reply in the PR.
  _Requirements: 2.4, NFR-2_
- [x] 2.7 Add a per-model test to `e2e/test_chat.py` (marker `model`): for each picker model, a new conversation
  sends one message with that `modelId` and a temperature of 0.2 through the messaging API and expects a reply
  naming a hotel within 120 s. List the models in the test with a comment naming `ChatInput.tsx`. Update
  `e2e/README.md`. _Requirements: 2.5_
- [x] 2.8 Checkpoint: lint, tests and synth pass; the grep in 2.5 is empty; the PR has the eight sandbox results.
  _Requirements: 1, 2, 4_

## Step 3: Eval harness

- [x] 3.1 Add one model table in `packages/virtual-assistant/eval/` (label, ID, input and output price) holding the
  model set, and use it for `MODELS` and the prices in both `run_evaluation.py` and `analyze_metrics.py`. Remove the
  old tables. _Requirements: 5.1, 5.4_
- [x] 3.2 Set the simulator to `global.anthropic.claude-haiku-5-5`. Replace `JUDGE_MODEL` with two judges,
  `global.anthropic.claude-sonnet-5-6` and `global.openai.gpt-6.1-terra`, with one instance of each evaluator per
  judge. If an evaluator sends a temperature, pass it a `BedrockModel` built without one.
  _Requirements: 5.2, 5.3_
- [x] 3.3 Report each evaluator's score per judge and the average of the two judges in the per-model files and
  `summary.json`, and in `analyze_metrics.py`'s output. Unit-test the averaging on a fixed input.
  _Requirements: 5.3_
- [x] 3.4 Add `--models` (comma-separated) with `argparse`; no argument runs the whole set, an ID outside the set
  exits non-zero with the valid IDs. Make the script exit non-zero when any model's evaluation fails, keeping the
  forced exit for the background threads. Unit-test the argument parsing. _Requirements: 5.5, 6.1, 6.2_
- [x] 3.5 From the sandbox, run each judge and the simulator once on a short prompt and record that they answer.
  Estimate an all-model run's duration from the case count and the per-call times in 2.6; if it exceeds 60 minutes,
  say so in the PR with the largest subset that fits. _Requirements: 5.2, 5.3, 6.3_
- [x] 3.6 Update `packages/virtual-assistant/eval/README.md`: model count, judges, simulator, `--models`, and the
  `model-eval.yml` workflow. _Requirements: 5.6_
- [x] 3.7 Checkpoint: lint and tests pass; `uv run python eval/run_evaluation.py --models bogus` exits non-zero
  without AWS calls. _Requirements: 5, 6.1, 6.2_

## Step 4: Demo role grants

- [x] 4.1 Read `MCPConfigManager` and the stacks to find the names of the MCP config parameter, the MCP
  client-credentials secret and the reservations table, and whether the secret matches the demo role's existing
  `<stack>/*` grant. _Requirements: 6.5_
- [x] 4.2 Update `documentation/cicd-roles.md`: add `.../model-eval.yml@refs/heads/main` to the demo role's
  `job_workflow_ref`; add to the demo role SSM `GetParameter` on the MCP config parameter, DynamoDB `Query` on the
  reservations table's `guest-email-index` and `BatchWriteItem` on the table, `bedrock:InvokeModel` and
  `bedrock:InvokeModelWithResponseStream` on the model set's inference profiles and their foundation models, and a
  secret grant if 4.1 found the name outside `<stack>/*`. Add `model-eval.yml` to the environments table.
  _Requirements: 6.5_
- [x] 4.3 In the PR description, list every AWS call the harness makes and the grant that covers it, and ask the
  maintainers to apply the trust and grant changes after this PR merges. _Requirements: 6.6, NFR-3_
- [x] 4.4 Checkpoint: `build` and `Branch env: deploy + e2e` pass on the last commit and both AI review lanes have
  reported; each real finding is fixed or answered. _Requirements: NFR-1_

## Findings

See [divergences.md](divergences.md).

- 2.6 and 2.8 are done for seven models. @jstrunk dropped Amazon Ergo 1.0 from them, because the accounts do not have
  access to it yet.
- 4.4: `build` and e2e passed on c6cf3dc, and both AI review lanes reported. Only documentation changed after it.
- 4.1: the harness reads the MCP config parameter `/hotel-assistant/mcp-config`, the secret
  `HotelPmsStack/mcp-credentials` (covered by the `<stack>/*` grant) and the reservations table in the
  `ReservationsTableName` output of `HotelPmsStack`.
- #129: the picked model was dropped in `SNSPublisher.publish_message`, before the hops that #127 fixed, so the per-model
  e2e tests in the first Demo deploy ran on Nova 2 Lite. Fixed with tests over the real SNS JSON; see divergences.md.
