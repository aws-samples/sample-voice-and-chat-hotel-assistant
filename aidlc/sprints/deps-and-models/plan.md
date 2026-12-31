# Implementation Plan: Dependencies and model versions (deps-and-models)

**Generated:** 2026-12-31
**Complexity:** Standard
**Strategy:** Strategy D — Parallel Streams
**Team:** software factory, one build per unit, independent units in parallel; a person reviews and merges every PR
**Target unit duration:** one factory build

---

## Project Summary

The hotel assistant's Python and JS dependencies, runtimes and Bedrock models are brought current. Evidence for every
version and model choice is in `aidlc/sprints/deps-and-models/survey/` (Bedrock profiles, prices and test calls in
the blueprint deploy account, us-east-1; resolver and outdated checks for each uv and pnpm project). Units are split by the
lockfile each one owns, so parallel PRs do not conflict on a lockfile: Unit 1 owns the four uv locks of the agents,
PMS and e2e; Unit 2 owns the pnpm lock and root `package.json`; Unit 3 changes the knowledge base and its one reader and no lockfile; Unit 5 owns
`packages/infra/uv.lock` (the aws-cdk-lib refresh needs Unit 2's CDK CLI, because branch envs deploy with main's
CLI). Units 4 and 5 build on those, and Unit 6 runs the model comparison eval on the result and lets it pick the chat's default model.
Out of scope: the open Dependabot PRs (#103, #84, #74, #71), Claude Opus, agentic retrieval, and the boto3 cap that
aiobotocore holds in the voice workspace. Every unit lands as a PR to main with green `build` and
`Branch env: deploy + e2e`, both AI review lanes reported, and a person merges (AGENTS.md).

---

## Unit Catalogue

### Unit 1: Python platform — mcp 2, LiveKit 1.9.7, Nova 2.5 Sonic

**File:** `aidlc/sprints/deps-and-models/units/01-python-platform-mcp2-livekit.md`
**Branch:** `feat/deps-and-models-01-python-platform-mcp2-livekit`
**Description:** Drop the `bedrock-agentcore[strands-agents]` extra, move the workspace to mcp 2.3 and LiveKit 1.9.7,
voice to Nova 2.5 Sonic, PMS to fastmcp 4, and refresh the four owned uv locks.
**Key deliverables:**

- `packages/virtual-assistant/uv.lock` with mcp >= 2.2 and livekit 1.9.7; voice image without strands/agentcore
- LiveKit agent on `amazon.nova-2-5-sonic`, ECS grant updated
- hotel-pms-simulation on fastmcp 4; `e2e` and `chatbot-messaging-backend` re-locked; stray member lock removed

**Dependencies:** None — can start immediately
**Suggested assignee:** factory (Python)
**Estimated duration:** one factory build
**Demo checkpoint:** `Branch env: deploy + e2e` green; arm64 LiveKit image builds in the sandbox (or in Demo
deploy); after merge, a person confirms Demo deploy is green and its ECS log shows the Nova 2.5 Sonic session opening

### Unit 2: JS majors, pnpm overrides and a single JS test runner

**File:** `aidlc/sprints/deps-and-models/units/02-js-majors-and-pnpm-overrides.md`
**Branch:** `feat/deps-and-models-02-js-majors-and-pnpm-overrides`
**Description:** React 19, Vite 8, Vitest 5, Nx 24, the newest TypeScript that Nx and typescript-eslint accept (6.0.x
when specced; TypeScript 7 is outside both peer ranges), ESLint 10, pnpm 12; Jest removed; each pnpm override removed
unless still needed.
**Key deliverables:**

- demo builds, lints, type-checks and tests on the new majors
- no Jest packages; overrides removed or moved to `pnpm-workspace.yaml` with evidence
- `engines.node >=22`, `packageManager`, workflows on the same pnpm major, aws-cdk CLI pin bumped

**Dependencies:** None — can start immediately
**Suggested assignee:** factory (frontend)
**Estimated duration:** one factory build
**Demo checkpoint:** `build` (demo build, lint, tests) and `Branch env: deploy + e2e` (sign-in and chat) green

### Unit 3: Managed knowledge base

**File:** `aidlc/sprints/deps-and-models/units/03-managed-knowledge-base.md`
**Branch:** `feat/deps-and-models-03-managed-knowledge-base`
**Description:** Replace the S3 Vectors + Titan knowledge base with a `Type: MANAGED` knowledge base using
service-managed embedding and reranking; MCP `retrieve` on `managedSearchConfiguration`.
**Key deliverables:**

- managed knowledge base synced from the same S3 documents, ID passed to the MCP server
- S3 Vectors bucket, index and Titan grant removed
- a knowledge-question e2e test; branch env deploy green (a failed ingestion fails it); the post-merge Demo deploy,
  which upgrades the existing demo stacks, is the upgrade proof, recorded in the PR by a person

**Dependencies:** None — can start immediately
**Suggested assignee:** factory (infra)
**Estimated duration:** one factory build
**Demo checkpoint:** `Branch env: deploy + e2e` green; after merge, a person confirms Demo deploy (upgrade and the
new knowledge e2e test) is green

### Unit 4: Chat and eval model IDs

**File:** `aidlc/sprints/deps-and-models/units/04-chat-and-eval-model-ids.md`
**Branch:** `feat/deps-and-models-04-chat-and-eval-model-ids`
**Description:** Picker, defaults, fixtures and docs on the sprint's model set; eval harness with the same set,
prices, Haiku 5.5 simulator and two judges.
**Key deliverables:**

- picker offers Nova Micro, Nova 2 Lite (default), Haiku 5.5, GPT-6 Luna, GPT-6.1 Terra, Ergo 1.0, Grok 4.7,
  Sonnet 5.6 and Gemma if a route answers
- no retired model ID left in the app's code, tests, config or docs (`.kiro/specs` and `aidlc/` history excluded)
- eval scores per judge (Sonnet 5.6, GPT-6.1 Terra) and averaged

**Dependencies:** Unit 1, Unit 2
**Suggested assignee:** factory (full stack)
**Estimated duration:** one factory build
**Demo checkpoint:** one sandbox Strands call per picker model recorded in the PR; `Branch env: deploy + e2e` green;
after merge, a person confirms the per-model e2e test in Demo deploy and dispatches one smoke run of `model-eval.yml`

### Unit 5: Python 3.15 and build hygiene

**File:** `aidlc/sprints/deps-and-models/units/05-python-315-and-build-hygiene.md`
**Branch:** `feat/deps-and-models-05-python-315-and-build-hygiene`
**Description:** Images, Lambdas, bundling, CI and `.python-version` on 3.15; uv pinned in Dockerfiles;
configure-aws-credentials v6.3.3; Dependabot for GitHub Actions, weekly; aws-cdk-lib refresh.
**Key deliverables:**

- every repo-owned Python runtime on 3.15 (or a named wheel blocker)
- pinned uv in all three Dockerfiles
- `.github/dependabot.yml` (github-actions only, weekly, `/` and `.github/actions/*`)

**Dependencies:** Unit 1, Unit 2, Unit 3
**Suggested assignee:** factory (infra/CI)
**Estimated duration:** one factory build
**Demo checkpoint:** `Branch env: deploy + e2e` green; arm64 LiveKit image builds on 3.15 in the sandbox (or in
Demo deploy); after merge, a person confirms the first Demo deploy is green

### Unit 6: Model comparison eval and default model pick

**File:** `aidlc/sprints/deps-and-models/units/06-model-comparison-eval.md`
**Branch:** `feature/06-model-comparison-eval`
**Description:** After Units 1–5 merge and Demo deploy finishes, a person dispatches `model-eval.yml` (added by
Unit 4) against the demo env and names the run in this unit's issue. The factory downloads the run's results,
publishes the report and sets the chat default by the planning rule. The factory cannot reach the deploy account,
and a sandbox run would need a simulated PMS and knowledge base, so the eval runs in CI against the real stack.
**Key deliverables:**

- `documentation/model-evaluation.md` with scores per judge, cost, latency
- chat default set by the rule in every place it is configured

**Dependencies:** Units 1–5
**Suggested assignee:** factory (Python), after a person dispatches the eval run
**Estimated duration:** one factory build plus the eval run
**Demo checkpoint:** report committed from the named eval run; `Branch env: deploy + e2e` green with the chosen
default

---

## Dependency Graph

```
Stream A (Python)            Stream B (JS)             Stream C (infra)
───────────────────────      ─────────────────────     ─────────────────────
01-python-platform           02-js-majors              03-managed-kb
   │  │                     │    │                    │
   │  └─────────┬───────────┘    │                    │
   │            ▼                │                    │
   │        04-model-ids         │                    │
   └──────────────┬──────────────┴────────────────────┘
                  ▼
           05-python-315 (+ aws-cdk-lib)
                  │
   04 ────────────┤
                  ▼
   06-model-comparison-eval  (all streams merge here)
```

---

## Execution Order and Assignment

| Wave | Unit | Assignee | Parallel With | Gate Before Starting |
|------|------|----------|---------------|----------------------|
| 1 | 01-python-platform-mcp2-livekit | factory | 02, 03 | Nothing — start here |
| 1 | 02-js-majors-and-pnpm-overrides | factory | 01, 03 | Nothing — start here |
| 1 | 03-managed-knowledge-base | factory | 01, 02 | Nothing — start here |
| 2 | 04-chat-and-eval-model-ids | factory | 05 | Units 01 and 02 merged to main |
| 2 | 05-python-315-and-build-hygiene | factory | 04 | Units 01, 02 and 03 merged to main |
| 3 | 06-model-comparison-eval | factory | — | Units 01–05 merged to main |

*Units in the same wave have no mutual dependencies and can be worked simultaneously.*

---

## Branch and Merge Guide

### Branch Naming

| Unit | Suggested Branch |
|------|-----------------|
| 01 — Python platform | `feat/deps-and-models-01-python-platform-mcp2-livekit` |
| 02 — JS majors | `feat/deps-and-models-02-js-majors-and-pnpm-overrides` |
| 03 — Managed knowledge base | `feat/deps-and-models-03-managed-knowledge-base` |
| 04 — Model IDs | `feat/deps-and-models-04-chat-and-eval-model-ids` |
| 05 — Python 3.15 | `feat/deps-and-models-05-python-315-and-build-hygiene` |
| 06 — Model eval | `feature/06-model-comparison-eval` |

### Merge Sequence

**Merge 1a/1b/1c: Units 01, 02, 03 → main** (any order)

- Who merges: a person (repo owner)
- Prerequisite: `build` and `Branch env: deploy + e2e` green on the last commit, AI review lanes reported, branch
  rebased on main
- Unblocks: 01 + 02 unblock 04; 01 + 02 + 03 unblock 05
- Notes: 01 and 03 both change `mcp/server.py`; the second to merge rebases. After each merge, check the Demo
  deploy run: it is the first run of the unit's CI, e2e and voice changes on main's own pipeline

**Merge 2a/2b: Units 04, 05 → main** (any order)

- Who merges: a person
- Prerequisite: as above
- Unblocks: 06 (once 01–05 are all merged, Demo deploy has finished for the last of them, and a person has
  dispatched `model-eval.yml` and named the run in Unit 6's issue)
- Notes: 05 rebases workflow files over 02's pnpm changes

**Merge 3: Unit 06 → main**

- Who merges: a person
- Prerequisite: eval report committed from the named run, `Branch env: deploy + e2e` green with the new default
- Unblocks: sprint close

### Merge Conflict Hotspots

| File / Area | Touched By | Owner for Conflict Resolution |
|-------------|-----------|-------------------------------|
| `packages/hotel-pms-simulation/hotel_pms_simulation/mcp/server.py` (certain) | Units 01, 03 | second unit to merge |
| `packages/virtual-assistant/Dockerfile-*`, `packages/hotel-pms-simulation/Dockerfile-mcp` | Units 01, 05 | Unit 05 |
| `packages/infra/stack/stack_constructs/livekit_ecs_construct.py` | Units 01, 05 | Unit 05 |
| `packages/infra/stack/hotel_pms_stack.py` | Units 03, 05 | second unit to merge |
| `.github/workflows/*.yml` | Units 02, 05 | Unit 05 |
| `packages/demo/src/components/chatbot/ChatInput.tsx` and tests | Units 02, 04 | Unit 04 |
| default model settings (`backend_stack.py:106`, `agent.py:367`, `Chatbot.tsx:34`) | Units 04, 06 | Unit 06 |

---

## Risk and Coordination Notes

- **mcp 2 compatibility:** the AgentCore memory integration and `virtual-assistant-common` are unproven on mcp 2.
  Unit 1 falls back to a separate uv project for the voice package if memory breaks.
- **Gemma route:** no Gemma call answered at planning time; Unit 4 proves a route or drops Gemma with evidence.
- **Managed KB shape:** the managed knowledge base needs `managedSearchConfiguration`, non-semantic chunking and the
  managed connector; whether the connector honors the `.metadata.json` sidecars is unverified (Unit 3 checks).
- **Pre-merge checks run main's CI:** `Branch env: deploy + e2e` checks out main's deploy-env action, CDK CLI and
  e2e suite, so a unit's own e2e and CI changes first run in the Demo deploy after merge; a person checks that run.
  Branch envs never deploy LiveKit; voice is proven by an arm64 image build pre-merge (sandbox, if it can run
  Docker) and Demo deploy post-merge.
- **Python 3.15 wheels:** LiveKit's native wheels must exist for cp315 aarch64; Unit 5 holds only the blocked image.
- **Lockfile ownership:** no unit may change a lockfile owned by another unit in the same wave.
- **Eval cost:** Unit 6's run spends Bedrock tokens (estimate $10–30, unmeasured) in the blueprint deploy account.
- **No deploy access for the factory:** the factory's sandbox can call Bedrock models but cannot create, deploy or
  read any other AWS resource. Deploy and e2e evidence comes only from the PR's CI (`Branch env: deploy + e2e`) and,
  after a person merges, from Demo deploy, which a person checks. The eval needs demo-role grants that the
  maintainers apply (Unit 4 documents them in `documentation/cicd-roles.md`).

---

## Definition of Done

Applies to every unit before it can be merged to main:

- [ ] All user stories from the unit file are implemented
- [ ] All NFRs from the unit file that can be checked before merge are met (with evidence)
- [ ] Unit tests written and passing
- [ ] `build` and `Branch env: deploy + e2e` green on the PR's last commit; both AI review lanes reported and real
      findings fixed or answered
- [ ] Secret scan run on the branch before opening the PR and before every push (CONTRIBUTING.md)
- [ ] No regressions in dependent units
- [ ] Branch rebased on latest main before merge
- [ ] Pre-merge parts of the demo checkpoint verified
- [ ] Reviewed and merged by a person
- [ ] Outcome recorded in the unit's PR — before merging this unit, run unit-completion

After merge, a person runs the post-merge part of the unit's checkpoint on the first Demo deploy and records the
result in the unit's PR: Units 1–5 (Demo deploy green with the unit's own e2e and CI changes; Unit 1 also the ECS
log of the Nova 2.5 Sonic session; Unit 3 the knowledge-base upgrade and the knowledge e2e test; Unit 4 the
per-model e2e test and one `model-eval.yml` smoke run). The factory cannot do this: it has no access to the deploy
account. A failure is fixed in a follow-up PR.
