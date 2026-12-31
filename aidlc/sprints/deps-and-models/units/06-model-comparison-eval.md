# Unit: Model comparison eval and default model pick

Before merging this unit, run unit-completion.

**Description:** Run the chat eval harness (`packages/virtual-assistant/eval/run_evaluation.py`) once against the
demo environment that Demo deploy built from the last merge commit of Units 1–5 (the harness reads the fixed stack
names `VirtualAssistantStack` / `HotelPmsStack`, `run_evaluation.py:152`, which are the demo env's; a fresh deploy
under those names would overwrite it, and branch envs use a `pr-<n>-` prefix the harness cannot read), over every model in the sprint's model set and the 9 cases in
`test-cases.jsonl`, with both judges (Claude Sonnet 5.6 and GPT-6.1 Terra) and the Haiku 5.5 simulator. Commit a
report, `documentation/model-evaluation.md`, with per-model scores (per judge and averaged), cost and latency, and let
the result pick the chat's default model by the rule below. Change the default everywhere it is set
(`backend_stack.py:106` `BEDROCK_MODEL_ID`, `virtual_assistant_chat/agent.py:367`, `.env.example`, the chat README,
`Chatbot.tsx:34`).

Selection rule (set during planning): a model qualifies if its multi-turn goal-success rate and its single-turn
output score are each within 5 points of the best model, using the average of the two judges. Among qualifying
models the lowest total eval cost wins; a tie on cost goes to the lower median latency.

**Bounded Context Rationale:** This is the sprint's sync point: it measures what Units 1–5 ship, so it must run after
they merge, and it owns the one decision the person delegated to the data.

**User Stories:**

- WHEN Units 1–5 are merged and Demo deploy has finished for the last of them THE SYSTEM SHALL run the eval over every
  model in the set against the demo environment, recording the Demo deploy run ID and commit, and store the raw results in `eval/results/<timestamp>/`.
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

**Risks:**

- Judges disagree (Sonnet vs Terra) — mitigate by reporting both and selecting on the average, as decided.
- 9 cases are a small sample, so scores within a few points are noise — mitigated by the 5-point band in the rule.
- The demo env could lag main — mitigate by checking the Demo deploy run for the last merge commit succeeded before
  the eval and recording it.

**Dependencies:** Unit 1, Unit 2, Unit 3, Unit 4, Unit 5 (all merged to main).

**Suggested Bolts:**

- Bolt 1: confirm Demo deploy of the last merge commit, run the eval, commit raw results and the report.
- Bolt 2: apply the selection rule, change the default, branch env and e2e green.

## Implementation Reference

> ⚠ **This section applies only after all units are defined, validated, and
> the HANDOFF phase is reached.** Ignore this section during decomposition.

When ready to implement this unit, create three implementation documents:

1. **`requirements.md`** — Full requirements using EARS notation
2. **`design.md`** — Technical design document
3. **`tasks.md`** — Implementation task breakdown with checkpoints

See the handoff reference for detailed instructions on each document.
