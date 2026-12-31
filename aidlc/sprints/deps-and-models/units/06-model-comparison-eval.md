# Unit: Model comparison eval and default model pick

Before merging this unit, run unit-completion.

**Description:** Turn one run of the `model-eval.yml` workflow (added by Unit 4) into the sprint's model report and
default pick. The factory has no access to the deploy account, so it does not run the eval itself. After Units 1–5
are merged and Demo deploy has finished for the last of them, a person dispatches `model-eval.yml` on main. That
run calls the chat eval harness (`packages/virtual-assistant/eval/run_evaluation.py`) against the demo environment
(the harness reads the fixed stack names `VirtualAssistantStack` / `HotelPmsStack`, `run_evaluation.py:152`) over
every model in the sprint's model set and the 9 cases in `test-cases.jsonl`, with both judges (Claude Sonnet 5.6
and GPT-6.1 Terra) and the Haiku 5.5 simulator, and uploads the results as an artifact. The person puts the run ID
in this unit's issue before sending it to the factory. The factory downloads the artifact (`gh run download`) and
commits a report, `documentation/model-evaluation.md`, with per-model scores (per judge and averaged), cost and latency, and let
the result pick the chat's default model by the rule below. Change the default everywhere it is set
(`backend_stack.py:106` `BEDROCK_MODEL_ID`, `virtual_assistant_chat/agent.py:367`, `.env.example`, the chat README,
`Chatbot.tsx:34`).

Selection rule (set during planning): a model qualifies if its multi-turn goal-success rate and its single-turn
output score are each within 5 points of the best model, using the average of the two judges. Among qualifying
models the lowest total eval cost wins; a tie on cost goes to the lower median latency.

**Bounded Context Rationale:** This is the sprint's sync point: it measures what Units 1–5 ship, so it must run after
they merge, and it owns the one decision the person delegated to the data.

**User Stories:**

- WHEN the issue names a `model-eval.yml` run THE SYSTEM SHALL download its artifact, commit the raw results to
  `eval/results/<timestamp>/`, and record the eval run ID, the Demo deploy run ID and the commit both ran on.
- IF the named run failed, or its commit does not contain the last merge of Units 1–5 (`git merge-base
  --is-ancestor <last unit merge> <run commit>` fails), or no successful Demo deploy ran on that commit, THEN the
  factory SHALL stop and say so in the issue rather than report on partial results. Later commits on main (docs,
  other PRs) do not invalidate the run.
- THE SYSTEM SHALL publish `documentation/model-evaluation.md` with, per model: output, trajectory, goal-success and
  conversation-outcome scores per judge and averaged, total cost, median latency, and the commit and date of the run.
- WHEN the selection rule names a model THE SYSTEM SHALL make it the chat default in every place listed above, and
  the report SHALL show the rule's working.
- IF the rule names the current default (Nova 2 Lite) THEN THE SYSTEM SHALL leave the default unchanged and say so in
  the report.
- IF a model errors on more than 2 of the 9 cases THEN THE SYSTEM SHALL mark it "not evaluated" with the error and
  exclude it from selection, rather than scoring it low.

**NFRs:**

- `build` and `Branch env: deploy + e2e` pass on the PR's last commit (with the new default).
- The eval run's Bedrock cost is recorded from the harness's cost table; planning estimate $10–30, unmeasured.

**Why this route:** the harness needs the deployed stack outputs, the PMS MCP gateway, the managed knowledge base and
the reservations table. Running it in the factory sandbox (which can call Bedrock only) would mean building a
simulated PMS and knowledge base, and the scores would then not measure what Units 1–5 ship. A dispatched workflow
on the demo env measures the real stack and needs only the demo-role grants Unit 4 documents, which the
maintainers apply.

**Risks:**

- Judges disagree (Sonnet vs Terra) — mitigate by reporting both and selecting on the average, as decided.
- 9 cases are a small sample, so scores within a few points are noise — mitigated by the 5-point band in the rule.
- The demo env could lag main — mitigate by the person dispatching the eval only after the Demo deploy run for the
  last merge commit succeeded, and the factory checking the commit (above).
- The eval writes test reservations to the shared demo env — the harness already deletes its own reservations before
  each run (`cleanup_test_reservations`); the eval is a one-off, dispatched by a person.

**Dependencies:** Unit 1, Unit 2, Unit 3, Unit 4, Unit 5 (all merged to main), then one successful `model-eval.yml`
run dispatched by a person, named in this unit's issue.

**Suggested steps:**

- Step 1: check the named `model-eval.yml` run and its commit, download the artifact, commit raw results and the
  report.
- Step 2: apply the selection rule, change the default; open the PR and get `Branch env: deploy + e2e` green.

## Implementation Reference

> ⚠ **This section applies only after all units are defined, validated, and
> the HANDOFF phase is reached.** Ignore this section during decomposition.

When ready to implement this unit, create three implementation documents:

1. **`requirements.md`** — Full requirements using EARS notation
2. **`design.md`** — Technical design document
3. **`tasks.md`** — Implementation task breakdown with checkpoints

See the handoff reference for detailed instructions on each document.
