# Sprint Planning — Mob Elaboration Log

## Intent

"Update dependencies and model versions. models should be the latest available in bedrock with a global inference
profile. What other updates are needed?"

## Understanding

Bring the hotel assistant up to date in three areas, each landing by PR to main with green `build` and
`Branch env: deploy + e2e` (AGENTS.md):

1. **Bedrock models.** Every model the app calls by text should be the newest of its family that has a `global.`
   profile in the blueprint deploy account (us-east-1) and answers a call. Evidence: `survey/bedrock-models.md`. The chat runtime
   default (`global.amazon.nova-2-lite-v1:0`) is already the newest Nova text model with a global profile. Stale IDs
   sit in the demo picker (Nova 1 `us.*`, Sonnet 4.6), test fixtures, the eval harness (Claude 3/3.5/4.5, Sonnet 4.6
   judge) and two READMEs. Nova Sonic has no inference profiles at all; the newest is `amazon.nova-2-5-sonic`
   (on-demand), and the locked livekit-plugins-aws 1.8.6 already has `with_nova_sonic_2_5`. Opus 5.6 fails in
   us-east-1 until data retention is set there. The AI review lanes already use the newest Opus and GPT sol.
2. **Dependencies.** Evidence: `survey/python-docker-runtimes.md`, `survey/js-ci.md`. In-range refreshes are safe
   (strands-agents 1.71, bedrock-agentcore 1.30, aws-cdk-lib 2.280.1, aws-cdk CLI 2.1153). Python's big moves are
   all blocked by one constraint: mcp < 2 (bedrock-agentcore and strands-agents cap it), which holds livekit 1.9,
   fastmcp 4 and boto3 in the voice workspace. JS has many majors (React 19, Vite 8, Vitest 5, Nx 24, TS 7,
   ESLint 10). All four open Dependabot PRs fail: #103 and #71 on a pnpm lockfile mismatch caused by the overrides
   living in package.json, #74 on an mcp import after Dependabot re-resolved the lock, #84 on the license check.
3. **Other updates found.** Python 3.15 is available (Debian slim images and wheels are fine; three bundling
   `--python-version 3.14` flags, 12 Lambdas on 3.14); CI mixes Python 3.13 and 3.14; uv is installed in Dockerfiles
   by an unpinned curl script; there is no `.github/dependabot.yml`; configure-aws-credentials is one patch behind;
   `engines` says node >=18 but the CDK CLI needs 22; a stray member `uv.lock`, stale cdk-nag notes and a stale
   classifier.

Already done on main (not in scope): demo picker Haiku 5.5 (from #64), weekly lockfile refresh workflow (#100),
chat runtime on Nova 2 Lite global.

## Phase: INIT

**Answer (2026-12-31, owner):** "We don't need claude opus for this. We can also add GPT luna and terra models and
others that fit the haiku price range. Changing JS major version is in scope. Python 3.15 is in scope. Nova 2.5 Sonic
is in scope. The titan embedding model is only for the Bedrock Knowledge Base, right? In that case we should consider
changing to the new Bedrock managed knowledge base
(https://docs.aws.amazon.com/bedrock/latest/userguide/kb-build-managed.html). Ignore the dependabot PRs. It should be
in scope to see if we can remove the pnpm overrides. Updating to the latest livekit is important. The voice bot
doesn't need to have bedrock-agentcore or strands-agents installed."
Later: "Amazon Nova Micro is still a current model."

Facts checked after the answer (survey/bedrock-models.md follow-up section):
- Titan embeddings: yes, used only by the knowledge base. CFN supports `Type: MANAGED`; CDK 2.279 L1 lacks it.
- Latest stable LiveKit is livekit-agents / livekit-plugins-aws 1.9.7 (2.0.0b3 is a beta). Its mcp extra needs
  mcp>=2.2,<3. The voice package shares one uv lock with the chat package, whose strands-agents (mcp<2.4) and
  bedrock-agentcore[strands-agents] (mcp<2) pin mcp below 2. virtual-assistant-livekit itself does not depend on
  either; virtual-assistant-common (shared) depends on `mcp>=1.0.0`.
- Haiku 5.5 is $0.10/$0.50 per 1M (global). GPT-6 Luna matches it. GPT-6.1 Terra and Ergo are ~$1/$3-5 (Haiku 4.5's
  old price). Nova Micro has no global profile, only `us.amazon.nova-micro-v1:0`.

## Phase: ASSESS

## Question 1: Demo model picker and eval model set

Proposed: Nova Micro (us. profile), Nova 2 Lite (default), Claude Haiku 5.5, GPT-6 Luna, GPT-6.1 Terra, Ergo 1.0;
drop Nova 1 Lite and Sonnet 4.6; eval harness uses the same list, judge Sonnet 5.6, simulator Haiku 5.5.

## Phase: QUESTIONING (1)

**Answer:** "Add Grok 4.7 and sonnet 5.6 to that set. they fit the sonnet/terra price range. Isn't there a Gemma model
that fits? The global inference profile requirement was only about cost optimization. Strands easily supports both
bedrock and bedrock mantle models." Then: "also, can we have multiple models judging in the eval harness? if so, put
gpt terra there, too."

Facts checked:
- Sonnet 5.6 global: $2.00/$10.00 per 1M. Grok 4.7 global: $2.00/$6.00.
- Gemma on Bedrock: Gemma 3 (4B/12B/27B) are runtime foundation models (on-demand, no profile), e.g. Gemma 3 27B
  $0.23/$0.38. Gemma 4 (`google.gemma-4-26b-a4b` $0.13/$0.40, `google.gemma-4-31b` $0.14/$0.40, `google.gemma-4-e2b`
  $0.04/$0.08) are listed only on the Bedrock Mantle endpoint (`bedrock-mantle.us-east-1.api.aws/v1/models`, SigV4,
  service `bedrock-mantle`). `/v1/chat/completions` answered "model isn't supported on this route" for all three.
- Multiple judges: each strands-evals evaluator takes one `model` (run_evaluation.py:214-269, 538). Several judges
  means one evaluator instance per judge model, with scores reported per judge. Feasible within the harness.

Decision: picker and eval set = Nova Micro, Nova 2 Lite, Claude Haiku 5.5, GPT-6 Luna, GPT-6.1 Terra, Ergo 1.0,
Grok 4.7, Claude Sonnet 5.6, plus the newest Gemma that answers a call. Judges = Sonnet 5.6 and GPT-6.1 Terra.
Global profile is preferred for cost, not required.
- Gemma test calls did not answer: Mantle `/v1/chat/completions` rejected Gemma 4 ("isn't supported on this route"),
  Mantle `/v1/responses` timed out after 60 s, and runtime Converse on `google.gemma-3-27b-it` returned nothing
  within 50 s. The unit that adds Gemma must prove a call works through Strands before shipping it in the picker;
  if no route answers, Gemma is dropped and the PR says so.

## Question 2: Voice package dependency split

Correction (2026-12-31, raised by the owner): strands-agents does not cap mcp below 2. Its range is `mcp>=1.23.0,<2.4`
(PyPI 1.71.0 metadata and harness-sdk main `strands-py/pyproject.toml:37`, which says the range spans both mcp majors
and resolves to 2.x). The only mcp<2 cap is the `strands-agents` extra of bedrock-agentcore 1.30.0
(`mcp<2.0.0,>=1.23.0; extra == "strands-agents"`), which virtual-assistant-chat pulls in as
`bedrock-agentcore[strands-agents]`. The extra only adds that cap and `strands-agents>=1.56.0`; the chat package
already depends on strands-agents directly. Dropping the extra (plain `bedrock-agentcore`) may let one workspace
resolve mcp 2.2/2.3, which fits strands (<2.4), livekit 1.9.7 (>=2.2,<3) and fastmcp 4 (>=2.3). Unverified: that the
AgentCore memory integration (`bedrock_agentcore.memory.integrations.strands`) and virtual-assistant-common work on
mcp 2.

Resolver check (copy of packages/virtual-assistant in /tmp/va, `uv lock --upgrade`): with
`bedrock-agentcore>=1.30.0` (no extra), `livekit-agents[mcp]>=1.9.7,<2`, `livekit-plugins-aws[realtime]>=1.9.7` and the
`aws_sdk_bedrock_runtime<0.13` cap removed, one workspace lock resolves to mcp 2.3.0, livekit-agents 1.9.7,
strands-agents 1.71.0, bedrock-agentcore 1.30.0, boto3 1.44.23 (still capped by aiobotocore). The voice image already
installs only its own closure (`Dockerfile-livekit:39,52`, `uv sync --package virtual-assistant-livekit`), so strands
and agentcore are not in the voice image today; the shared lock was the only coupling.

Recommended: keep one workspace, drop the `[strands-agents]` extra, move to mcp 2.3 and LiveKit 1.9.7; split the voice
package into its own lock only if the AgentCore memory integration breaks on mcp 2.

## Phase: QUESTIONING (2)

**Answer:** "Keep one workspace, split only if needed"

## Question 3: Managed knowledge base shape

Replace the S3 Vectors knowledge base (vector bucket, index, Titan v2 embeddings) with a `Type: MANAGED` knowledge base
using the service-managed embedding model and reranker, the same S3 data source and the existing `retrieve` call in
the MCP server; or keep Titan v2 as the managed KB's custom embedding model.

## Phase: QUESTIONING (3)

**Answer:** "Use service-managed embedding and reranking"

## Question 4: Remaining hygiene items

Proposed: JS majors + pnpm override removal unit; Python 3.15 unit; build hygiene folded in; dependabot.yml for
GitHub Actions only offered, not assumed.

## Phase: QUESTIONING (4)

**Answer:** "better to migrate any jest tests to vitest to have a single test platform for js." / "Some cdk-nag
suppressions will need to stay because upstream libraries manage the runtime version and may not have updated to
3.15 yet." / Asked what the dependabot.yml for Actions would do.

Facts checked: no Jest tests or Jest config exist in the repo (no `jest.config*`, no test file outside
`packages/demo/src`, which runs on Vitest; no `jest.fn`/`jest.mock`/`ts-jest` use). `jest`, `ts-jest` and
`@types/jest` are unused root devDependencies (package.json:46,57,74) and are removed. `@testing-library/jest-dom`
stays: it is the DOM matcher library Vitest uses. Vitest is the single JS test runner.
Decision: Python 3.15 unit keeps cdk-nag suppressions for Lambdas whose runtime an upstream library sets (for
example CDK-provided custom-resource handlers) when that library has not moved to 3.15; only the notes on the repo's
own functions change.

**Answer (follow-up):** "Add Dependabot for Actions, weekly"

## Phase: READY_CHECK

**Answer:** "Can we do evals comparing models in this sprint?"

Facts checked: the harness exists (`packages/virtual-assistant/eval/run_evaluation.py`, README.md). It runs every
model in `MODELS` over 9 cases in `test-cases.jsonl` (single-turn knowledge queries with expected tool trajectories,
multi-turn reservation flows through ActorSimulator), scores output quality, trajectory, goal success and a custom
conversation-outcome judge, and records tokens, cost and latency per model in `eval/results/<timestamp>/`. It needs a
deployed VirtualAssistantStack + HotelPmsStack and AWS credentials. The model-ID unit already updates its model list,
pricing table and judges, so a comparison run is a natural last unit once models, mcp 2 and the managed KB are on main.

## Question 5: Model comparison eval

## Phase: QUESTIONING (5)

**Answer:** "Let the eval pick the default model"

Decision (facilitator default, stated to the owner): the eval picks the chat default by this rule. Candidates are the
models whose goal success rate (multi-turn) and output score (single-turn) are each within 5 points of the best model
on both judges' average; among those, the lowest total cost over the run wins; a tie on cost goes to lower median
latency. The default changes in `backend_stack.py:106`, `agent.py:367`, `.env.example`, README and `Chatbot.tsx:34`,
with the report as evidence. Run once on a deployed copy of main after the other units merge; results and report
committed as `documentation/model-evaluation.md`.

## Phase: READY_CHECK

**Answer:** owner moved on by answering Question 5; readiness taken as confirmed.

## Phase: TEAM_TOPOLOGY

## Team Topology Question: Builder and parallelism

Is the plan one build per unit, with independent units in parallel?

## Phase: TEAM_TOPOLOGY

**Answer:** "This sprint will be implemented by a software factory that can run independent units in parallel."

## Team Topology

**Team structure:** a software factory (agent builders), one build per unit; a person reviews and merges every PR
**Unit delivery expectation:** each unit is a mergeable PR to main with green `build` and `Branch env: deploy + e2e`
**Parallel work:** yes, independent units run in parallel waves
**Target unit duration:** one factory build (hours, not days)
**Integration approach:** units split by the files and lockfiles they own so parallel PRs do not fight over a lockfile;
the shared seams (MCP server file, infra constructs) are named as merge hotspots
**Risk areas:** mcp 2 compatibility of the AgentCore memory integration and virtual-assistant-common; Gemma call route;
managed KB L1 support in CDK; JS majors (TypeScript 7, ESLint 10, Vite 8)
**Selected strategy:** D — Parallel Streams
**Decomposition notes:** lockfile ownership decides unit boundaries: Unit 1 owns `packages/virtual-assistant`,
`hotel-pms-simulation`, `chatbot-messaging-backend` and `e2e` uv locks; Unit 2 owns the pnpm lock and root
package.json (including the aws-cdk CLI pin); Unit 3 owns `packages/infra` uv lock. The final eval unit is the sync
point.

## Phase: DECOMPOSE

### Decomposition summary

Strategy D, six units split by lockfile ownership: 01 Python platform (mcp 2, LiveKit 1.9.7, Nova 2.5 Sonic,
fastmcp 4, four uv locks), 02 JS majors + pnpm overrides + Vitest only (pnpm lock, root package.json, aws-cdk CLI),
03 managed knowledge base + aws-cdk-lib (infra lock), 04 chat and eval model IDs (no lockfile), 05 Python 3.15 +
build hygiene + Dependabot for Actions, 06 model comparison eval and default pick. Waves: {01, 02, 03} -> {04, 05} ->
{06}. Plan in plan.md.

## Phase: VALIDATE

Validation: decision coverage 19/19 decisions mapped to a unit; DAG valid (01-03 roots, no cycles); no functionality
gap found; bounded-context overlap only at file level (hotspots listed in plan.md); NFRs are the repo's merge gate
plus per-unit evidence; plan lists all six units in waves consistent with the DAG. One fix made during validation:
Unit 04's "no retired ID" story now excludes the AI review lanes (Opus 5.6 is CI tooling, not the app).

**Answer:** "Team mode, here is the factory handle: aws-latam-pace-blueprint-maintainer. Also run the independent
review."

Structure review started as a fresh subagent (no `aidlc-structure-reviewer` agent on this host), given only the
sprint folder and file paths.

## Structure Review (independent subagent, 2026-12-31)

Verdict: ⚠ four "will break", four "worth fixing", one suggestion. All nine applied (chat in Trust/YOLO mode; each is
evidence-backed and changes no owner decision):

1. CDK CLI/schema order: aws-cdk-lib 2.280 moves cloud-assembly-schema 55->56 while branch envs deploy with main's CDK
   CLI (`deploy-env/action.yml:3-4,143`). Correction: aws-cdk-lib 2.279.0 already has
   `ManagedKnowledgeBaseConfigurationProperty`, so "CDK 2.279 L1 lacks it" above was wrong. Unit 03 changes no CDK
   version; the aws-cdk-lib refresh moves to Unit 05, which now depends on Unit 02.
2. Managed KB shape: Unit 03 now owns `retrieve` moving to `managedSearchConfiguration`, chunking off `SEMANTIC`, the
   `MANAGED_KNOWLEDGE_BASE_CONNECTOR` data source, and a check that `.metadata.json` sidecars survive ingestion.
   `server.py` is a certain conflict with Unit 01.
3. No e2e test asks a knowledge question (`e2e/test_chat.py:18`): Unit 03's gate is now
   `test_mcp_server_integration.py -m integration` against its branch env.
4. Branch envs never deploy LiveKit (`demo-deploy.yml:2-4`): Units 01 and 05 record an arm64 `Dockerfile-livekit`
   build pre-merge; Unit 01's voice smoke is a post-merge Demo deploy check.
5. `Branch env: deploy + e2e` runs main's e2e, CLI and deploy-env: Units 01 and 05 record their own e2e run; Unit 01
   lists the mcp 1 client / mcp 2 server interop risk; plan says Demo deploy is the first run of CI changes.
6. Unit 06 runs against the demo env built by Demo deploy (harness reads fixed stack names, `run_evaluation.py:152`).
7. Unit 03 gives the managed KB a new construct ID (replacement creates before delete; name from construct path);
   upgrade proof is a sandbox run or the post-merge Demo deploy.
8. Unit 05 also depends on Unit 03 (a new ingestion-wait Lambda must be on 3.15).
9. Counts fixed: 11 Python Lambdas; Unit 04 fixture list found by `git grep`, extra files named.

Validator re-run: DAG valid (01, 02, 03 roots; 04 <- 01,02; 05 <- 01,02,03; 06 <- 01-05; no cycles), plan waves
match ({01,02,03} -> {04,05} -> {06}), every decision still mapped.

## Correction: factory has no deploy access (plan PR review, 2026-12-31)

Decision (source: Owner, 2026-12-31): the software factory has no access to the AWS deploy account. Its sandbox can
call Bedrock models but cannot create, deploy or read any other resource. A factory unit gets deploy and e2e
evidence only by opening its PR and waiting for `Branch env: deploy + e2e`, and after a person merges, from Demo
deploy, which a person checks. The plan wrongly assumed sandbox deploys, runs against branch envs and AWS access for
Unit 6. Changes:

- Unit 3: the MCP integration test against the branch env and the sandbox upgrade run are gone. It adds a
  knowledge-question e2e test; the post-merge Demo deploy (an upgrade of the existing demo stacks) is the upgrade
  proof and first run of that test, recorded by a person. This supersedes items 3 and 7 of the structure review.
- Units 1 and 5: "own e2e run against the branch env" becomes the first Demo deploy after merge, checked by a
  person; the arm64 LiveKit image build runs in the sandbox if it can run Docker, otherwise Demo deploy builds it.
- Unit 2: the "demo served against a branch env" check becomes `build` plus `Branch env: deploy + e2e`.
- Unit 4: one Strands call per picker model from the sandbox (Bedrock only) plus a per-model e2e test that first
  runs in Demo deploy; it also adds `model-eval.yml` (`workflow_dispatch`, demo environment) and documents the
  demo-role grants the eval needs in `documentation/cicd-roles.md`.
- Unit 6 (re-planned): after Units 1–5 merge and Demo deploy finishes, a person dispatches `model-eval.yml` and names
  the run in Unit 6's issue; the factory downloads the artifact, writes the report and sets the default. Chosen over
  a sandbox run because the harness needs the deployed stack outputs, PMS gateway, knowledge base and reservations
  table; simulating them would be a build of its own and would not measure what Units 1–5 ship. This supersedes
  item 6 of the structure review.

Terminology (source: Owner, 2026-12-31): a bolt is the whole iteration this plan describes, so the units' "Suggested
Bolts" are now "Suggested steps".

## Phase: HANDOFF

Mode: team, factory handle `aws-latam-pace-blueprint-maintainer`, base `main`.
