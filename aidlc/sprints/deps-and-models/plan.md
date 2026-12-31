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
**Branch:** `feature/01-python-platform-mcp2-livekit`
**Description:** Drop the `bedrock-agentcore[strands-agents]` extra, move the workspace to mcp 2.3 and LiveKit 1.9.7,
voice to Nova 2.5 Sonic, PMS to fastmcp 4, and refresh the four owned uv locks.
**Key deliverables:**

- `packages/virtual-assistant/uv.lock` with mcp >= 2.2 and livekit 1.9.7; voice image without strands/agentcore
- LiveKit agent on `amazon.nova-2-5-sonic`, ECS grant updated
- hotel-pms-simulation on fastmcp 4; `e2e` and `chatbot-messaging-backend` re-locked; stray member lock removed

**Dependencies:** None — can start immediately
**Suggested assignee:** factory (Python)
**Estimated duration:** one factory build
**Demo checkpoint:** own e2e run green on the branch env; arm64 LiveKit image builds; after merge, Demo deploy ECS
log shows the Nova 2.5 Sonic session opening

### Unit 2: JS majors, pnpm overrides and a single JS test runner

**File:** `aidlc/sprints/deps-and-models/units/02-js-majors-and-pnpm-overrides.md`
**Branch:** `feature/02-js-majors-and-pnpm-overrides`
**Description:** React 19, Vite 8, Vitest 5, Nx 24, TypeScript 7, ESLint 10, pnpm 12; Jest removed; each pnpm override
removed unless still needed.
**Key deliverables:**

- demo builds, lints, type-checks and tests on the new majors
- no Jest packages; overrides removed or moved to `pnpm-workspace.yaml` with evidence
- `engines.node >=22`, `packageManager`, workflows on the same pnpm major, aws-cdk CLI pin bumped

**Dependencies:** None — can start immediately
**Suggested assignee:** factory (frontend)
**Estimated duration:** one factory build
**Demo checkpoint:** demo served against a branch env signs in and chats

### Unit 3: Managed knowledge base

**File:** `aidlc/sprints/deps-and-models/units/03-managed-knowledge-base.md`
**Branch:** `feature/03-managed-knowledge-base`
**Description:** Replace the S3 Vectors + Titan knowledge base with a `Type: MANAGED` knowledge base using
service-managed embedding and reranking; MCP `retrieve` on `managedSearchConfiguration`.
**Key deliverables:**

- managed knowledge base synced from the same S3 documents, ID passed to the MCP server
- S3 Vectors bucket, index and Titan grant removed
- post-deploy MCP integration tests pass on the branch env; upgrade proof recorded (sandbox run or post-merge Demo
  deploy)

**Dependencies:** None — can start immediately
**Suggested assignee:** factory (infra)
**Estimated duration:** one factory build
**Demo checkpoint:** `test_mcp_server_integration.py -m integration` passes against the branch env

### Unit 4: Chat and eval model IDs

**File:** `aidlc/sprints/deps-and-models/units/04-chat-and-eval-model-ids.md`
**Branch:** `feature/04-chat-and-eval-model-ids`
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
**Demo checkpoint:** one branch-env chat turn per picker model recorded in the PR

### Unit 5: Python 3.15 and build hygiene

**File:** `aidlc/sprints/deps-and-models/units/05-python-315-and-build-hygiene.md`
**Branch:** `feature/05-python-315-and-build-hygiene`
**Description:** Images, Lambdas, bundling, CI and `.python-version` on 3.15; uv pinned in Dockerfiles;
configure-aws-credentials v6.3.3; Dependabot for GitHub Actions, weekly; aws-cdk-lib refresh.
**Key deliverables:**

- every repo-owned Python runtime on 3.15 (or a named wheel blocker)
- pinned uv in all three Dockerfiles
- `.github/dependabot.yml` (github-actions only, weekly, `/` and `.github/actions/*`)

**Dependencies:** Unit 1, Unit 2, Unit 3
**Suggested assignee:** factory (infra/CI)
**Estimated duration:** one factory build
**Demo checkpoint:** own e2e run green on 3.15; arm64 LiveKit image builds; first Demo deploy after merge green

### Unit 6: Model comparison eval and default model pick

**File:** `aidlc/sprints/deps-and-models/units/06-model-comparison-eval.md`
**Branch:** `feature/06-model-comparison-eval`
**Description:** Run the eval over the model set on a deployed copy of main, publish the report, and set the chat
default by the planning rule. Runs against the demo env built by Demo deploy from the last merge.
**Key deliverables:**

- `documentation/model-evaluation.md` with scores per judge, cost, latency
- chat default set by the rule in every place it is configured

**Dependencies:** Units 1–5
**Suggested assignee:** factory (Python) with AWS access to the deploy account
**Estimated duration:** one factory build plus the eval run
**Demo checkpoint:** report committed; branch env green with the chosen default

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
| 01 — Python platform | `feature/01-python-platform-mcp2-livekit` |
| 02 — JS majors | `feature/02-js-majors-and-pnpm-overrides` |
| 03 — Managed knowledge base | `feature/03-managed-knowledge-base` |
| 04 — Model IDs | `feature/04-chat-and-eval-model-ids` |
| 05 — Python 3.15 | `feature/05-python-315-and-build-hygiene` |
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
- Unblocks: 06 (once 01–05 are all merged)
- Notes: 05 rebases workflow files over 02's pnpm changes

**Merge 3: Unit 06 → main**

- Who merges: a person
- Prerequisite: eval report committed, new default green on branch env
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
  e2e suite, so units 01, 02 and 05 also record their own e2e run, and Demo deploy after merge is the first real
  run of their CI changes. Branch envs never deploy LiveKit; voice is proven by an arm64 image build pre-merge and
  Demo deploy post-merge.
- **Python 3.15 wheels:** LiveKit's native wheels must exist for cp315 aarch64; Unit 5 holds only the blocked image.
- **Lockfile ownership:** no unit may change a lockfile owned by another unit in the same wave.
- **Eval cost:** Unit 6's run spends Bedrock tokens (estimate $10–30, unmeasured) in the blueprint deploy account.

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

After merge, for units whose checkpoint or NFRs name a Demo deploy check (Units 1 and 5, and Unit 3 when its PR
says the post-merge Demo deploy is the upgrade proof): run that check on the first Demo deploy and record the result
in the unit's PR. A failure is fixed in a follow-up PR.
- [ ] Outcome recorded in the unit's PR — before merging this unit, run unit-completion
