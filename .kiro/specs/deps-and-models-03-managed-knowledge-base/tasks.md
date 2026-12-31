# Tasks: managed knowledge base

## Autonomy contract

Work the tasks in order without asking. Tick each task (`- [x]`) as it finishes and commit with it. Stop only for
a decision that changes the unit's scope or needs access you lack, and say which. You have a Bedrock sandbox only:
you cannot deploy or read the stacks, so local lint, tests and synth are your evidence, and deploy and e2e evidence
comes from the PR's checks. When a premise in [requirements.md](requirements.md) or [design.md](design.md) proves
wrong, add an entry to `divergences.md` next to this file (Plan, Found, Done) and a line under Findings, then
carry on.

Branch: `feat/deps-and-models-03-managed-knowledge-base`, PR to `main`. Commands, from the repository root:

- infra: `cd packages/infra && uv run ruff check --fix && uv run ruff format && uv run pytest`
- MCP server: `cd packages/hotel-pms-simulation && uv run ruff check --fix && uv run ruff format && uv run pytest`
- e2e offline: `uv run --project e2e pytest e2e -m offline`
- synth with cdk-nag: `pnpm exec nx run infra:synth`
- secret scan (before opening the PR and before every push): the two `gitleaks` commands in CONTRIBUTING.md

## Step 1: managed knowledge base construct, ingestion that fails the deploy, IAM

- [x] 1. Save main's synthesized `HotelPmsStack` template for the diff in task 11: before changing any code, run
  the synth and copy `packages/infra/cdk.out/HotelPmsStack.template.json` to a path outside the repository.
  _Requirements: 4.2_
- [x] 2. Write `packages/infra/stack/lambdas/kb_ingestion.py` with `on_event` and `is_complete` as in design.md
  (Create/Update start a job and return `ingestion-<fingerprint>` and `Data.IngestionJobId`; Delete calls nothing;
  `is_complete` is False while `STARTING` or `IN_PROGRESS`, True on `COMPLETE` with no failed documents, and raises
  with status, `failureReasons` and `statistics` otherwise). Add `packages/infra/tests/test_kb_ingestion.py` with a
  stubbed `bedrock-agent` client covering each branch, including a positive control that the stub was called on
  Create. _Requirements: 2.1, 2.2, 2.4_
- [x] 3. Write `packages/infra/stack/stack_constructs/knowledge_base_construct.py` with the `KnowledgeBase`
  construct from design.md: `DocumentBucket` (same ID), `ManagedRole` (Bedrock trust with `aws:SourceAccount`, two
  S3 statements), `ManagedKnowledgeBase` (`MANAGED`, managed embedding, name from its own scope),
  `ManagedDataSource` (managed S3 connector, `inclusionPrefixes`, `DELETE`, no chunking configuration),
  `DocumentsDeployment`, and `DocumentsIngestionJob` on a `cr.Provider` (Python 3.14 handlers, 30 s query interval,
  30-minute total timeout, `bedrock:StartIngestionJob` for `on_event` and `bedrock:GetIngestionJob` for
  `is_complete`, each on the KB ARN only; `s3:GetObject` scoped to the `knowledge-base/` prefix; cdk-nag
  suppressions with reasons). Keep the `bucket_name`, `bucket_arn`, `knowledge_base_id`, `knowledge_base_arn` and
  `data_source_id` properties. _Requirements: 1.1-1.4, 1.6, 2.3, 2.5, 6.1, 6.3, 6.4_
- [x] 4. Switch `packages/infra/stack/hotel_pms_stack.py` to the new construct (same `KnowledgeBase` ID, no
  `non_filterable_metadata_keys`, description without S3 Vectors), keep the four outputs, and delete
  `knowledge_base_s3_vectors_construct.py`. In `hotel_assistant_mcp_construct.py`, drop
  `bedrock:RetrieveAndGenerate`. _Requirements: 1.5, 1.7, 1.8, 6.2_
- [x] 5. Add `packages/infra/tests/test_knowledge_base.py` with the template assertions listed in design.md's
  testing table (managed KB without an embedding ARN; managed connector data source with S3 parameters, `DELETE`
  and no chunking; no `AWS::S3Vectors::*`; no `titan-embed` or `s3vectors:` in any policy; KB role trust and its two
  S3 statements, `GetObject` on `knowledge-base/*` only; each ingestion handler role with only its own Bedrock
  action; MCP `bedrock:Retrieve` only, on the KB ARN; ingestion resource with `Fingerprint` and Python 3.14
  handlers; KB and data source logical IDs differ from main's while `DocumentBucket`'s matches). Update
  `test_knowledge_base_documents_deploy_with_the_stack` in `test_branch_env.py` for the new ingestion resource.
  Reuse the synth fixtures (move them to `tests/conftest.py` if both files need them). _Requirements: 1.1-1.8, 2.5,
  6.1-6.3_
- [x] 6. Checkpoint: infra lint and tests pass, and `pnpm exec nx run infra:synth` passes with no unsuppressed
  cdk-nag finding. Commit.

## Step 2: MCP server `retrieve` on `managedSearchConfiguration`

- [x] 7. In `packages/hotel-pms-simulation/hotel_pms_simulation/mcp/server.py`, send
  `retrievalConfiguration={"managedSearchConfiguration": {"numberOfResults": max_results}}`, adding
  `filter: {"in": {"key": "hotel_id", "value": hotel_ids}}` only when `hotel_ids` is given. Keep the output format
  and error handling. Update `tests/test_mcp_server.py` to assert the new shape with and without `hotel_ids`, and
  that `vectorSearchConfiguration` is absent. The sidecars stay in their current form (measured in requirements.md).
  _Requirements: 3.1-3.4_
- [x] 8. Checkpoint: MCP server lint and tests pass. Commit.

## Step 3: knowledge e2e test, PR and branch env

- [x] 9. Add `e2e/test_knowledge.py` (`model` marker), built like `e2e/test_chat.py`: ask in Spanish who the chef
  of the Desierto restaurant at Paraíso Los Cabos is and pass when a reply contains `olvera` after `fold()`, within
  120 s. If you pick another fact, it must be in one hotel's documents and in no file under
  `hotel_data/hotel_pms_data/`; record the choice under Findings. Add the row to `e2e/README.md`, and an offline
  test for any new helper in `hotel_e2e.py`. _Requirements: 5.1-5.4_
- [x] 10. Checkpoint: `uv run --project e2e pytest e2e -m offline` passes. Commit.
- [x] 11. Compare main's template from task 1 with the branch's synthesized `HotelPmsStack.template.json` and write
  a summary of added, removed and modified logical IDs. Confirm `DocumentBucket` and `DocumentsDeployment` are
  unchanged and the old KB, data source, vector index, vector bucket and `Custom::AWS` ingestion are removed. If
  they are not, fix the construct IDs before going on. _Requirements: 1.4, 4.1, 4.2_
- [x] 12. Run the full checks from CONTRIBUTING.md (`pnpm exec nx run-many -t lint`, `-t test`,
  `pnpm exec nx run infra:synth`) and the gitleaks branch scan, then push the branch and open the PR to `main`, not
  as a draft. The PR body links this spec, includes the template diff summary, and says: branch envs are fresh
  deploys; the Demo deploy after merge upgrades the existing demo stacks and is the upgrade proof; the knowledge
  e2e test first runs in that Demo deploy; a person records both results on the PR. _Requirements: 4.2, NFRs_
- [x] 13. Checkpoint: on the PR's last commit, `build` and `Branch env: deploy + e2e` pass and both `AI review:`
  lanes have reported. Fix each real finding with a new commit (gitleaks scan before each push), or reply with the
  reason it does not hold. If the branch env deploy fails in the ingestion resource, read the check's log, fix,
  and push; if `StartIngestionJob` is refused because the data source is not ready, add a bounded retry in
  `on_event` and record it under Findings. _Requirements: 2, NFRs_

## Findings

- `is_complete` also waits on `STOPPING`, a transient status the design does not list; the job then ends `STOPPED` and
  fails the resource.
- The error message is cut to 1,500 characters, because CloudFormation rejects a custom resource response over 4,096
  bytes. The handler logs the full message.
- `Custom::AWS` stays in the template: `Identity` uses it too, so its singleton Lambda is not removed. The ingestion
  resource of that type is.
- The README cost table replaces the Titan row with the managed knowledge base at $1 per 1,000 retrievals, assuming three
  retrievals per conversation (owner estimate). Storage ($5 per GB-month) is under $0.01 for these documents.
- The e2e test uses the fact the design suggests (chef Enrique Olvera); no file under `hotel_data/hotel_pms_data/`
  names him.
- The MCP runtime depends on the ingestion resource, so an upgrade switches to the new knowledge base only after its
  documents are ingested.
- Not confirmed: after a documents change times out at 30 minutes, the rollback starts another job on the same data
  source while the first may still run. If Bedrock refuses it with a conflict, the stack ends in
  `UPDATE_ROLLBACK_FAILED` and needs a continued rollback once the job finishes.
- Branch env on 293438a: ingestion took 2 min 20 s with `GetObject` scoped to the prefix, and needed no retry in
  `on_event`. The whole fresh deploy took 18 minutes, so the README's "~2.5 min" is corrected.
- Not changed: an AI review finding that `test_knowledge.py` can accept a reply one poll after 120 s. The limit bounds
  the wait, as in `test_chat.py`; it does not measure latency.
